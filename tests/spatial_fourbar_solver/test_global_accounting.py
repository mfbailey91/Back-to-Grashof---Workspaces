from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.assembly import (
    ReducedUniversalCutProblem,
    UniversalPhaseState,
    build_global_control_cases,
    evaluate_family_global_quota,
    physical_state,
    physical_state_distance,
    reduced_global_problem,
)
from grashof_workspace.spatial_fourbar_solver.backends.base import (
    BackendIdentity,
    ComponentEdgeEvidence,
    DomainOutcome,
    DomainRegion,
    EvidenceScope,
    GlobalAccountingRecord,
    RegionDisposition,
    verify_global_accounting,
)
from grashof_workspace.spatial_fourbar_solver.backends.scipy_discovery import (
    DiscoverySettings,
    SciPySobolDiscoveryBackend,
    certified_polygon_exclusion_accounting,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.geometry import (
    make_no_assembly_fixture,
    make_planted_reference,
)

SHA = "0" * 64


@pytest.mark.parametrize("family", tuple(OrderedFamily))
def test_reduced_global_problem_lifts_to_both_equation_paths(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    problem = reduced_global_problem(geometry)
    zero = np.zeros(problem.ambient_dimension, dtype=float)
    assert np.linalg.norm(problem.residual(zero)) < 1e-12
    lifted = problem.lift(zero).full_coordinates
    q = np.asarray(lifted, dtype=float)
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    pose = independent.pose_vector_from_coordinates(q)
    assert np.linalg.norm(fast.residual(q)) < 1e-10
    assert np.linalg.norm(independent.residual(pose)) < 1e-10
    if family in (OrderedFamily.UUUR, OrderedFamily.UURU, OrderedFamily.URUU):
        assert isinstance(problem, ReducedUniversalCutProblem)
        assert problem.ambient_dimension == 5
        assert problem.constraint_dimension == 4
    else:
        assert problem.ambient_dimension == 4
        assert problem.constraint_dimension == 3


@pytest.mark.parametrize("family", tuple(OrderedFamily))
def test_sobol_discovery_is_deterministic_verified_and_explicitly_incomplete(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    backend = SciPySobolDiscoveryBackend()
    settings = DiscoverySettings(sobol_power=0, maximum_function_evaluations=100)
    first = backend.account(geometry, settings=settings)
    second = backend.account(geometry, settings=settings)
    assert first.accounting.to_json_dict() == second.accounting.to_json_dict()
    assert first.deduplicated_witness_count >= 1
    assert first.accounting.evidence_scope is EvidenceScope.DISCOVERY_ONLY
    assert first.accounting.outcome is DomainOutcome.FEASIBLE
    assert first.accounting.no_assembly is False
    assert first.accounting.certified_component_count is None
    assert first.accounting.regions[0].disposition is RegionDisposition.UNRESOLVED
    for witness in first.accounting.witnesses:
        assert witness.fast_residual_norm <= settings.fast_residual_tolerance
        assert witness.independent_residual_norm <= settings.independent_residual_tolerance


def test_physical_state_dedup_ignores_periodic_coordinate_copies() -> None:
    geometry = make_planted_reference(OrderedFamily.USRR).geometry
    q0 = np.zeros(7, dtype=float)
    q_copy = q0.copy()
    q_copy[0] += 2.0 * math.pi
    left = physical_state(geometry, q0)
    right = physical_state(geometry, q_copy)
    distance = physical_state_distance(left, right)
    assert distance.maximum_translation_over_reference < 1e-12
    assert distance.maximum_rotation_rad < 1e-12
    assert distance.maximum_universal_phase_rad < 1e-12
    assert distance.maximum_intermediate_rotation_rad < 1e-12


def test_cardan_cross_phase_prevents_body_pose_only_deduplication() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    state = physical_state(geometry, np.zeros(7, dtype=float))
    first = state.universal_phases[0]
    alternate_first = UniversalPhaseState(
        joint_id=first.joint_id,
        phase_vector=(-1.0, 0.0, first.phase_vector[2], first.phase_vector[3]),
        intermediate_quaternion=first.intermediate_quaternion,
    )
    alternate = replace(
        state,
        universal_phases=(alternate_first, *state.universal_phases[1:]),
        state_sha256="1" * 64,
    )
    distance = physical_state_distance(state, alternate)
    assert distance.maximum_translation_over_reference == 0.0
    assert distance.maximum_rotation_rad == 0.0
    assert distance.maximum_universal_phase_rad == pytest.approx(math.pi)


@pytest.mark.parametrize("family", tuple(OrderedFamily))
def test_polygon_proof_is_a_real_whole_domain_empty_certificate(
    family: OrderedFamily,
) -> None:
    geometry = make_no_assembly_fixture(family)
    accounting = certified_polygon_exclusion_accounting(geometry)
    verification = verify_global_accounting(
        accounting,
        expected_geometry_sha256=geometry.geometry_sha256,
        expected_intrinsic_sha256=geometry.intrinsic_sha256,
    )
    assert verification.valid
    assert verification.specimen_domain_certified
    assert verification.no_assembly_supported
    assert accounting.certified_component_count == 0


def test_failed_discovery_cannot_be_relabelled_no_assembly() -> None:
    forged = GlobalAccountingRecord(
        geometry_sha256=SHA,
        intrinsic_sha256=SHA,
        domain_sha256=SHA,
        backend=BackendIdentity("mock", "1", "failed seed search", False),
        evidence_scope=EvidenceScope.DISCOVERY_ONLY,
        outcome=DomainOutcome.EMPTY,
        regions=(
            DomainRegion(
                "root",
                None,
                ((-math.pi, math.pi),),
                disposition=RegionDisposition.EXCLUDED,
                proof_kind="mock",
                artifact_sha256=SHA,
            ),
        ),
        certified_component_count=0,
        component_graph_complete=True,
        no_assembly=True,
    )
    verification = verify_global_accounting(forged)
    assert not verification.valid
    assert not verification.no_assembly_supported
    assert any("discovery-only" in error for error in verification.errors)


def test_strict_ledger_detects_partition_gap_and_stale_identity() -> None:
    record = GlobalAccountingRecord(
        geometry_sha256=SHA,
        intrinsic_sha256=SHA,
        domain_sha256=SHA,
        backend=BackendIdentity("mock", "1", "partition control", False),
        evidence_scope=EvidenceScope.DISCOVERY_ONLY,
        outcome=DomainOutcome.UNRESOLVED,
        regions=(
            DomainRegion("root", None, ((-1.0, 1.0),), children=("left", "right")),
            DomainRegion(
                "left",
                "root",
                ((-1.0, -0.1),),
                disposition=RegionDisposition.UNRESOLVED,
                reason="control",
            ),
            DomainRegion(
                "right",
                "root",
                ((0.1, 1.0),),
                disposition=RegionDisposition.UNRESOLVED,
                reason="control",
            ),
        ),
        unresolved_obligations=("control",),
    )
    verification = verify_global_accounting(record, expected_geometry_sha256="1" * 64)
    assert not verification.valid
    assert "stale or mismatched geometry hash" in verification.errors
    assert any("gap or overlap" in error for error in verification.errors)


def test_box_adjacency_is_rejected_as_component_evidence() -> None:
    with pytest.raises(ValueError, match="adjacency"):
        ComponentEdgeEvidence("edge", "a", "b", "BOX_ADJACENCY_ONLY", SHA)


def test_regular_control_is_not_silently_given_an_empty_certificate() -> None:
    regular = next(
        case
        for case in build_global_control_cases()
        if case.control_kind == "regular_full_periodic_candidate"
    )
    with pytest.raises(ValueError, match="no certified"):
        certified_polygon_exclusion_accounting(regular.geometry)


def test_global_quota_retains_missing_regular_denominator() -> None:
    cases = build_global_control_cases()
    family_cases = tuple(case for case in cases if case.family is OrderedFamily.UUUR)
    empty_records = tuple(
        certified_polygon_exclusion_accounting(case.geometry)
        for case in family_cases
        if case.control_kind == "polygon_excluded_full_periodic"
    )
    report = evaluate_family_global_quota(OrderedFamily.UUUR, cases, empty_records)
    assert report.attempted == 4
    assert report.bank_denominator == 16
    assert report.unattempted == 12
    assert report.specimen_domain_certified == 4
    assert report.attempted_unresolved == 0
    assert report.empty_full_periodic == 4
    assert report.feasible_full_periodic == 0
    assert report.unresolved == 12
    assert report.passes is False
    assert any("0/8" in reason for reason in report.reasons)


def test_global_quota_separates_six_case_pilot_attempts_from_frozen_bank() -> None:
    cases = build_global_control_cases()
    family_cases = tuple(case for case in cases if case.family is OrderedFamily.UUUR)
    selected = tuple(
        case
        for case in family_cases
        if case.control_kind == "polygon_excluded_full_periodic"
        or (
            case.control_kind == "regular_full_periodic_candidate"
            and case.case_index < 2
        )
    )
    records = tuple(
        (
            SciPySobolDiscoveryBackend()
            .account(
                case.geometry,
                settings=DiscoverySettings(sobol_power=0),
            )
            .accounting
            if case.control_kind == "regular_full_periodic_candidate"
            else certified_polygon_exclusion_accounting(case.geometry)
        )
        for case in selected
    )

    report = evaluate_family_global_quota(OrderedFamily.UUUR, cases, records)

    assert report.attempted == 6
    assert report.bank_denominator == 16
    assert report.unattempted == 10
    assert report.specimen_domain_certified == 4
    assert report.attempted_unresolved == 2
    assert report.unresolved == 12
    assert report.passes is False


def test_certified_feasible_scope_rejects_missing_component_coverage() -> None:
    record = GlobalAccountingRecord(
        geometry_sha256=SHA,
        intrinsic_sha256=SHA,
        domain_sha256=SHA,
        backend=BackendIdentity("mock", "1", "forged tube", True),
        evidence_scope=EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED,
        outcome=DomainOutcome.FEASIBLE,
        regions=(
            DomainRegion(
                "root",
                None,
                ((-math.pi, math.pi),),
                disposition=RegionDisposition.EXCLUDED,
                proof_kind="forged",
                artifact_sha256=SHA,
            ),
        ),
        witnesses=(
            SciPySobolDiscoveryBackend()
            .account(
                make_planted_reference(OrderedFamily.UUUR).geometry,
                settings=DiscoverySettings(sobol_power=0),
            )
            .accounting.witnesses[0],
        ),
    )
    verification = verify_global_accounting(record)
    assert not verification.valid
    assert any("covered solution region" in error for error in verification.errors)
    assert any("component" in error for error in verification.errors)
