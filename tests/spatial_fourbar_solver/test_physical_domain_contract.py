from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.backends.base import (
    DomainOutcome,
    EvidenceScope,
    verify_global_accounting,
)
from grashof_workspace.spatial_fourbar_solver.backends.scipy_discovery import (
    DiscoverySettings,
    SciPySobolDiscoveryBackend,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    EventKind,
    SeedStatus,
    SF4ContinuationSettings,
    TerminationReason,
    correct_arbitrary_seed,
    trace_component,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.models import (
    AngularInterval,
    SpatialFourBarGeometry,
)
from grashof_workspace.spatial_fourbar_solver.physical_domain import (
    physical_domain_violations,
    select_admissible_seed_lift,
)


def _limited_geometry(
    lower: float,
    upper: float,
    *,
    periodic: bool,
    family: OrderedFamily = OrderedFamily.UURU,
) -> SpatialFourBarGeometry:
    geometry = make_planted_reference(family).geometry
    first = geometry.joints[0]
    coordinate = replace(
        first.coordinates[0],
        periodic=periodic,
        physical_limit=AngularInterval(lower, upper),
    )
    joint = replace(first, coordinates=(coordinate, *first.coordinates[1:]))
    return replace(geometry, joints=(joint, *geometry.joints[1:]))


@pytest.mark.parametrize("periodic", (False, True))
def test_outside_limit_closed_seed_cannot_be_accepted_or_traced(periodic: bool) -> None:
    geometry = _limited_geometry(1.0, 2.0, periodic=periodic)
    fast = FastLoopProblem(geometry)
    assert np.linalg.norm(fast.residual(np.zeros(7))) < 1e-12
    trace = trace_component(
        fast,
        IndependentBodyProblem(geometry),
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=3),
    )

    assert trace.seed.status is SeedStatus.INVALID
    assert "physical joint limits" in str(trace.seed.reason)
    assert all(ray.termination is TerminationReason.INVALID_SEED for ray in trace.rays)
    assert all(not ray.points for ray in trace.rays)


def test_seed_projection_cannot_escape_a_limit_even_if_unrestricted_root_exists() -> None:
    seed = np.asarray((2e-3, -1e-3, 1.5e-3, -2e-3, 1e-3, 0.5e-3, -1e-3))
    geometry = _limited_geometry(1.8e-3, 2.2e-3, periodic=False, family=OrderedFamily.UUUR)
    assert not physical_domain_violations(geometry, seed)
    correction = correct_arbitrary_seed(
        FastLoopProblem(geometry),
        IndependentBodyProblem(geometry),
        seed,
        SF4ContinuationSettings(),
    )

    assert correction.status is SeedStatus.CORRECTOR_FAILED
    assert correction.iterations > 0
    assert "projection left the physical domain" in str(correction.reason)
    assert correction.coordinates is not None
    assert physical_domain_violations(geometry, correction.coordinates)


@pytest.mark.parametrize("periodic", (False, True))
def test_admissible_closed_seed_still_traces(periodic: bool) -> None:
    geometry = _limited_geometry(-0.2, 0.2, periodic=periodic)
    settings = SF4ContinuationSettings(maximum_steps_per_ray=3)
    trace = trace_component(
        FastLoopProblem(geometry), IndependentBodyProblem(geometry), np.zeros(7), settings
    )

    assert trace.seed.status is SeedStatus.ACCEPTED
    for ray in trace.rays:
        assert len(ray.points) > 1
        assert ray.termination is TerminationReason.RAY_BUDGET
        assert all(
            not physical_domain_violations(
                geometry, point.lifted_coordinates, tolerance=settings.event_localization_tolerance
            )
            for point in ray.points
        )


@pytest.mark.parametrize("periodic", (False, True))
def test_only_periodic_coordinates_can_select_an_equivalent_admissible_seed(periodic: bool) -> None:
    geometry = _limited_geometry(-0.1, 0.1, periodic=periodic)
    seed = np.zeros(7)
    seed[0] = math.tau
    correction = correct_arbitrary_seed(
        FastLoopProblem(geometry),
        IndependentBodyProblem(geometry),
        seed,
        SF4ContinuationSettings(),
    )

    assert correction.status is (SeedStatus.ACCEPTED if periodic else SeedStatus.INVALID)
    if periodic:
        assert correction.coordinates is not None
        assert correction.coordinates[0] == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize("periodic", (False, True))
def test_an_explicit_admissible_turn_is_preserved(periodic: bool) -> None:
    geometry = _limited_geometry(math.tau - 0.1, math.tau + 0.1, periodic=periodic)
    seed = np.zeros(7)
    seed[0] = math.tau
    correction = correct_arbitrary_seed(
        FastLoopProblem(geometry),
        IndependentBodyProblem(geometry),
        seed,
        SF4ContinuationSettings(),
    )

    assert correction.status is SeedStatus.ACCEPTED
    assert correction.coordinates is not None
    assert correction.coordinates[0] == pytest.approx(math.tau)
    assert not physical_domain_violations(geometry, correction.coordinates)


def test_periodic_seed_selection_does_not_redefine_continuation_lift_membership() -> None:
    geometry = _limited_geometry(math.tau - 0.1, math.tau + 0.1, periodic=True)
    representative = select_admissible_seed_lift(geometry, np.zeros(7))
    assert representative is not None
    assert representative[0] == pytest.approx(math.tau)
    assert not physical_domain_violations(geometry, representative)
    assert physical_domain_violations(geometry, np.zeros(7))


@pytest.mark.parametrize("periodic, boundary", ((False, 0.0), (True, math.tau)))
def test_boundary_seed_keeps_inward_motion_and_stops_outward_motion(
    periodic: bool, boundary: float
) -> None:
    geometry = _limited_geometry(
        boundary, boundary + 0.5, periodic=periodic, family=OrderedFamily.USRR
    )
    settings = SF4ContinuationSettings(maximum_steps_per_ray=3)
    trace = trace_component(
        FastLoopProblem(geometry), IndependentBodyProblem(geometry), np.zeros(7), settings
    )

    assert trace.seed.status is SeedStatus.ACCEPTED
    assert {ray.termination for ray in trace.rays} == {
        TerminationReason.JOINT_LIMIT,
        TerminationReason.RAY_BUDGET,
    }
    interior = next(ray for ray in trace.rays if ray.termination is TerminationReason.RAY_BUDGET)
    assert interior.points[-1].lifted_coordinates[0] > boundary
    stopped = next(ray for ray in trace.rays if ray.termination is TerminationReason.JOINT_LIMIT)
    assert stopped.points[-1].lifted_coordinates[0] == pytest.approx(boundary, abs=1e-8)
    assert any(event.kind is EventKind.JOINT_LIMIT for event in stopped.events)
    for ray in trace.rays:
        assert all(
            not physical_domain_violations(
                geometry, point.lifted_coordinates, tolerance=settings.event_localization_tolerance
            )
            for point in ray.points
        )


def test_discovery_cannot_use_an_outside_limit_planted_root_as_feasibility_evidence() -> None:
    geometry = _limited_geometry(1.0, 2.0, periodic=False)
    result = SciPySobolDiscoveryBackend().account(
        geometry, settings=DiscoverySettings(sobol_power=0, maximum_function_evaluations=8)
    )

    assert result.accounting.outcome is DomainOutcome.UNRESOLVED
    assert result.accounting.witnesses == ()
    assert result.raw_candidate_count == result.deduplicated_witness_count == 0
    assert result.accounting.no_assembly is False
    assert result.accounting.regions[0].bounds[0] == (1.0, 2.0)
    assert any("admission-filtered" in item for item in result.accounting.unresolved_obligations)
    assert verify_global_accounting(result.accounting).valid


@pytest.mark.parametrize("offset", (0.0, math.tau))
def test_discovery_accepts_only_admissible_periodic_witness_lifts(offset: float) -> None:
    geometry = _limited_geometry(offset - 0.1, offset + 0.1, periodic=True)
    result = SciPySobolDiscoveryBackend().account(
        geometry, settings=DiscoverySettings(sobol_power=0, maximum_function_evaluations=8)
    )

    assert result.accounting.outcome is DomainOutcome.FEASIBLE
    assert result.accounting.evidence_scope is EvidenceScope.DISCOVERY_ONLY
    assert result.accounting.no_assembly is False
    assert result.accounting.witnesses
    for witness in result.accounting.witnesses:
        assert not physical_domain_violations(geometry, witness.coordinates)
        assert abs(witness.coordinates[0] - offset) <= 0.1
        assert witness.fast_residual_norm < 1e-8
        assert witness.independent_residual_norm < 1e-8
