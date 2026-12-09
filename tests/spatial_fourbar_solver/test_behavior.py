from __future__ import annotations

import hashlib
import math
from dataclasses import replace

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.backends.base import (
    BackendIdentity,
    DomainOutcome,
    DomainRegion,
    EvidenceScope,
    GlobalAccountingRecord,
    RegionDisposition,
    WitnessEvidence,
)
from grashof_workspace.spatial_fourbar_solver.behavior import (
    BehaviorEvidenceScope,
    IntegerStatus,
    Verdict,
    VerificationMode,
    aggregate_specimen_behavior,
    build_component_behavior,
    verify_component_behavior,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    ContinuationEvent,
    EventKind,
    IndependentPointAudit,
    RefinementEvidence,
    SeedCorrection,
    SeedStatus,
    SF4BranchPoint,
    SF4ComponentTrace,
    SF4ContinuationSettings,
    SF4RayTrace,
    TerminationReason,
    trace_component,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.models import (
    DesignatedAxisName,
    SpatialFourBarGeometry,
)

CONFIG_SHA = hashlib.sha256(b"sf4-test-config").hexdigest()
OTHER_SHA = hashlib.sha256(b"other").hexdigest()


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_all_six_emit_both_axis_records_from_the_same_real_trace(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    fast = FastLoopProblem(geometry)
    trace = trace_component(
        fast,
        IndependentBodyProblem(geometry),
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=4),
    )
    record = build_component_behavior(
        fast,
        trace,
        solver_config_sha256=CONFIG_SHA,
        component_id=f"{family.value}-component-0",
    )

    assert tuple(axis.axis for axis in record.axes) == (
        DesignatedAxisName.A,
        DesignatedAxisName.B,
    )
    assert record.axes[0].source_trace_sha256 == record.axes[1].source_trace_sha256
    assert record.axes[0].source_trace_sha256 == record.source_trace_sha256
    assert all(axis.evidence_scope is BehaviorEvidenceScope.LOCAL_TRACE for axis in record.axes)
    assert all(axis.winding.status is IntegerStatus.UNKNOWN for axis in record.axes)
    assert all(axis.monotone_driveable.verdict is Verdict.UNKNOWN for axis in record.axes)


def test_refined_cycle_separates_winding_full_circle_and_monotone_driveability() -> None:
    problem, trace, refinement = _synthetic_refined_cycle()
    record = build_component_behavior(
        problem,
        trace,
        solver_config_sha256=CONFIG_SHA,
        component_id="synthetic-cycle",
        refinement=refinement,
    )
    axis_a, axis_b = record.axes

    assert axis_a.winding.status is IntegerStatus.KNOWN
    assert axis_a.winding.value == 1
    assert axis_a.covers_full_circle.verdict is Verdict.TRUE
    assert axis_a.monotone_driveable.verdict is Verdict.TRUE
    assert axis_a.input_covering_degree.value == 1

    # B reaches every angle and returns with zero winding.  It is not inferred
    # to be a rocker; the separate fields carry the actual evidence.
    assert axis_b.winding.status is IntegerStatus.KNOWN
    assert axis_b.winding.value == 0
    assert axis_b.covers_full_circle.verdict is Verdict.TRUE
    assert axis_b.monotone_driveable.verdict is Verdict.FALSE
    assert axis_b.input_covering_degree.status is IntegerStatus.KNOWN
    assert axis_b.input_covering_degree.value == 0
    assert axis_b.turning_events


def test_return_flag_without_physical_return_evidence_cannot_create_winding() -> None:
    problem, trace, refinement = _synthetic_refined_cycle()
    bad_trace = replace(
        trace,
        rays=(replace(trace.rays[0], events=()), replace(trace.rays[1], events=())),
    )
    bad_refinement = replace(
        refinement,
        traces=tuple(
            replace(
                item,
                rays=(
                    replace(item.rays[0], events=()),
                    replace(item.rays[1], events=()),
                ),
            )
            for item in refinement.traces
        ),
    )
    record = build_component_behavior(
        problem,
        bad_trace,
        solver_config_sha256=CONFIG_SHA,
        component_id="false-return",
        refinement=bad_refinement,
    )

    assert all(axis.winding.status is IntegerStatus.UNKNOWN for axis in record.axes)
    assert all(axis.covers_full_circle.verdict is Verdict.UNKNOWN for axis in record.axes)
    assert all(axis.monotone_driveable.verdict is Verdict.UNKNOWN for axis in record.axes)


def test_missing_components_cannot_create_negative_global_claims() -> None:
    problem, trace, refinement = _synthetic_refined_cycle()
    component = build_component_behavior(
        problem,
        trace,
        solver_config_sha256=CONFIG_SHA,
        component_id="observed-only",
        refinement=refinement,
    )
    summary = aggregate_specimen_behavior(
        problem.geometry.geometry_sha256,
        (component,),
    )

    assert summary.components_observed == 1
    assert summary.all_components_accounted.verdict is Verdict.UNKNOWN
    assert summary.certified_component_count.status is IntegerStatus.UNKNOWN
    assert summary.no_assembly.verdict is Verdict.FALSE
    # Positive existential capability is retained, but completeness is not.
    assert all(
        axis.any_component_covers_full_circle.verdict is Verdict.TRUE
        for axis in summary.axes
    )
    assert summary.certified_behavior_available.verdict is Verdict.UNKNOWN


def test_certified_count_without_trace_to_graph_mapping_stays_unknown() -> None:
    problem, trace, refinement = _synthetic_refined_cycle()
    component = build_component_behavior(
        problem,
        trace,
        solver_config_sha256=CONFIG_SHA,
        component_id="numerical-component",
        refinement=refinement,
    )
    accounting = _certified_feasible_accounting(problem.geometry)
    summary = aggregate_specimen_behavior(
        problem.geometry.geometry_sha256,
        (component,),
        accounting=accounting,
    )

    assert summary.certified_component_count.status is IntegerStatus.UNKNOWN
    assert summary.all_components_accounted.verdict is Verdict.UNKNOWN
    assert summary.certified_behavior_available.verdict is Verdict.UNKNOWN


def test_finite_but_unclosed_accepted_point_is_rejected() -> None:
    problem, trace, _ = _synthetic_refined_cycle()
    point = replace(trace.rays[0].points[1], fast_residual_norm=1e-3)
    ray = replace(
        trace.rays[0],
        points=(trace.rays[0].points[0], point, *trace.rays[0].points[2:]),
    )
    with pytest.raises(ValueError, match="unclosed"):
        build_component_behavior(
            problem,
            replace(trace, rays=(ray, trace.rays[1])),
            solver_config_sha256=CONFIG_SHA,
            component_id="unclosed",
        )


def test_empty_trace_set_is_not_no_assembly_without_global_exclusion() -> None:
    geometry = make_planted_reference(OrderedFamily.UURU).geometry
    unknown = aggregate_specimen_behavior(geometry.geometry_sha256, ())
    assert unknown.no_assembly.verdict is Verdict.UNKNOWN
    assert unknown.certified_component_count.status is IntegerStatus.UNKNOWN

    certified_empty = _certified_empty_accounting(geometry)
    empty = aggregate_specimen_behavior(
        geometry.geometry_sha256,
        (),
        accounting=certified_empty,
    )
    assert empty.no_assembly.verdict is Verdict.TRUE
    assert empty.all_components_accounted.verdict is Verdict.TRUE
    assert empty.certified_component_count.value == 0
    assert all(
        axis.any_component_covers_full_circle.verdict is Verdict.NOT_APPLICABLE
        for axis in empty.axes
    )


def test_invalid_numbers_and_stale_hashes_are_rejected_or_reported() -> None:
    problem, trace, refinement = _synthetic_refined_cycle()
    bad_point = replace(trace.rays[0].points[1], fast_residual_norm=float("nan"))
    bad_ray = replace(
        trace.rays[0],
        points=(trace.rays[0].points[0], bad_point, *trace.rays[0].points[2:]),
    )
    with pytest.raises(ValueError, match="non-finite"):
        build_component_behavior(
            problem,
            replace(trace, rays=(bad_ray, trace.rays[1])),
            solver_config_sha256=CONFIG_SHA,
            component_id="nan",
        )

    record = build_component_behavior(
        problem,
        trace,
        solver_config_sha256=CONFIG_SHA,
        component_id="stale-check",
        refinement=refinement,
    )
    verification = verify_component_behavior(
        record,
        expected_geometry_sha256=OTHER_SHA,
        expected_solver_config_sha256=OTHER_SHA,
    )
    assert not verification.valid
    assert verification.errors == (
        "stale or mismatched geometry hash",
        "stale or mismatched solver-config hash",
    )


def test_certified_mode_is_explicitly_gated() -> None:
    problem, trace, _ = _synthetic_refined_cycle()
    with pytest.raises(ValueError, match="SF4-04"):
        build_component_behavior(
            problem,
            trace,
            solver_config_sha256=CONFIG_SHA,
            component_id="premature-certificate",
            verification_mode=VerificationMode.CERTIFIED,
        )


def _synthetic_refined_cycle() -> tuple[
    FastLoopProblem,
    SF4ComponentTrace,
    RefinementEvidence,
]:
    problem = FastLoopProblem(make_planted_reference(OrderedFamily.UUUR).geometry)
    traces = tuple(_synthetic_cycle(problem, samples) for samples in (9, 17, 33))
    return (
        problem,
        traces[0],
        RefinementEvidence(
            divisors=(1, 2, 4),
            traces=traces,
            return_labels_stable=True,
            termination_labels_stable=True,
        ),
    )


def _synthetic_cycle(problem: FastLoopProblem, sample_count: int) -> SF4ComponentTrace:
    settings = SF4ContinuationSettings()
    points: list[SF4BranchPoint] = []
    for index, parameter in enumerate(np.linspace(0.0, 1.0, sample_count)):
        a = 2.0 * math.pi * float(parameter)
        b = (
            4.0 * math.pi * float(parameter)
            if parameter <= 0.5
            else 4.0 * math.pi * (1.0 - float(parameter))
        )
        b_derivative = 0.0 if parameter == 0.5 else (0.75 if parameter < 0.5 else -0.75)
        lifted = (a, b, 0.0, 0.0, 0.0, 0.0, 0.0)
        coordinates = tuple(math.atan2(math.sin(value), math.cos(value)) for value in lifted)
        points.append(
            SF4BranchPoint(
                arclength=2.0 * float(index) / (sample_count - 1),
                coordinates=coordinates,
                lifted_coordinates=lifted,
                tangent=(0.5, b_derivative, 0.0, 0.0, 0.0, 0.0, 0.0),
                step_size=0.04,
                newton_iterations=2,
                fast_residual_norm=0.0,
                smallest_singular_value=0.2,
                independent_audit=IndependentPointAudit(
                    maximum_normalized_translation_error=0.0,
                    maximum_angular_constraint_error=0.0,
                    maximum_quaternion_norm_error=0.0,
                    residual_norm=0.0,
                    revolute_orientation_hemisphere_ok=True,
                ),
            )
        )
    physical_return = ContinuationEvent(
        kind=EventKind.PHYSICAL_RETURN,
        arclength=2.0,
        coordinates=points[-1].coordinates,
        details=(
            ("physical_distance", "0"),
            ("section", "0"),
            ("tangent_dot", "1"),
            ("u_cross_distance", "0"),
        ),
    )
    turning_b = ContinuationEvent(
        kind=EventKind.TURNING_B,
        arclength=0.5,
        coordinates=points[sample_count // 2].coordinates,
        details=(("localization", "synthetic_exact"),),
    )
    positive = SF4RayTrace(
        direction=1,
        points=tuple(points),
        rejections=(),
        events=(turning_b, physical_return),
        termination=TerminationReason.RETURNED_PHYSICAL,
        returned=True,
    )
    negative = replace(positive, direction=-1)
    seed = SeedCorrection(
        status=SeedStatus.ACCEPTED,
        initial_coordinates=(0.0,) * 7,
        coordinates=(0.0,) * 7,
        initial_residual_norm=0.0,
        final_residual_norm=0.0,
        iterations=0,
        reason=None,
    )
    return SF4ComponentTrace(
        problem_id=problem.problem_id,
        geometry_sha256=problem.geometry.geometry_sha256,
        seed=seed,
        seed_tangent=(0.5, 0.75, 0.0, 0.0, 0.0, 0.0, 0.0),
        rays=(positive, negative),
        settings=settings,
    )


def _certified_empty_accounting(
    geometry: SpatialFourBarGeometry,
) -> GlobalAccountingRecord:
    artifact = hashlib.sha256(b"empty-proof").hexdigest()
    domain = hashlib.sha256(b"periodic-domain").hexdigest()
    return GlobalAccountingRecord(
        geometry_sha256=geometry.geometry_sha256,
        intrinsic_sha256=geometry.intrinsic_sha256,
        domain_sha256=domain,
        backend=BackendIdentity(
            name="test_exact_exclusion",
            version="1",
            method="test-only exact exclusion fixture",
            certifying=True,
        ),
        evidence_scope=EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED,
        outcome=DomainOutcome.EMPTY,
        regions=(
            DomainRegion(
                region_id="full-domain",
                parent_id=None,
                bounds=tuple((-math.pi, math.pi) for _ in range(7)),
                disposition=RegionDisposition.EXCLUDED,
                proof_kind="test_exact_exclusion",
                artifact_sha256=artifact,
            ),
        ),
        certified_component_count=0,
        component_graph_complete=True,
        no_assembly=True,
    )


def _certified_feasible_accounting(
    geometry: SpatialFourBarGeometry,
) -> GlobalAccountingRecord:
    artifact = hashlib.sha256(b"covered-chart-proof").hexdigest()
    domain = hashlib.sha256(b"periodic-domain").hexdigest()
    return GlobalAccountingRecord(
        geometry_sha256=geometry.geometry_sha256,
        intrinsic_sha256=geometry.intrinsic_sha256,
        domain_sha256=domain,
        backend=BackendIdentity(
            name="test_interval_cover",
            version="1",
            method="test-only complete regular chart cover",
            certifying=True,
        ),
        evidence_scope=EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED,
        outcome=DomainOutcome.FEASIBLE,
        regions=(
            DomainRegion(
                region_id="full-domain",
                parent_id=None,
                bounds=tuple((-math.pi, math.pi) for _ in range(7)),
                disposition=RegionDisposition.COVERED,
                proof_kind="test_interval_chart",
                artifact_sha256=artifact,
            ),
        ),
        witnesses=(
            WitnessEvidence(
                witness_id="component-witness",
                source="test",
                coordinates=(0.0,) * 7,
                physical_state_sha256=artifact,
                fast_residual_norm=0.0,
                independent_residual_norm=0.0,
                fast_rank=6,
                independent_rank=20,
            ),
        ),
        certified_component_count=1,
        component_graph_complete=True,
    )
