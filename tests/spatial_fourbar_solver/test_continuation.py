from __future__ import annotations

import json
import math
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.geometry import JointKind, canonical_geometry
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.branch_continuation import (
    UnitCircleProblem,
    continue_implicit_branch,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
    coordinate_slices,
    joint_motion_rotation,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    EventKind,
    SeedStatus,
    SF4ContinuationSettings,
    TerminationReason,
    _localize_seed_section,
    compare_trace_overlap,
    correct_arbitrary_seed,
    physical_state_distance,
    retrace_from_point,
    run_refinement_schedule,
    trace_component,
    verify_reversal_overlap,
)
from grashof_workspace.spatial_fourbar_solver.geometry import (
    adapt_reference_geometry,
    compose,
    make_planted_reference,
)
from grashof_workspace.spatial_fourbar_solver.models import AngularInterval, RigidTransform

ROOT = Path(__file__).resolve().parents[2]


def test_seed_section_localization_also_meets_fast_closure() -> None:
    class LinearClosure:
        periodic_coordinates = (False, False)

        def residual(self, q):
            return q[:1]

        def jacobian(self, _q):
            return np.array([[1.0, 0.0]])

    settings = SF4ContinuationSettings(newton_max_iterations=1)
    start = np.array([5e-9, 0.0])
    assert (
        settings.corrector_residual_tolerance
        < np.linalg.norm(start)
        < settings.section_localization_tolerance
    )
    localized = _localize_seed_section(
        LinearClosure(), start, np.zeros(2), np.array([0.0, 1.0]), settings
    )
    assert np.linalg.norm(localized) <= settings.corrector_residual_tolerance


def test_settings_load_exactly_from_sf4_owned_config() -> None:
    payload = json.loads((ROOT / "configs/sf4/solver_v1.json").read_text())
    settings = SF4ContinuationSettings.from_solver_config(payload)

    assert settings.initial_step == 0.04
    assert settings.minimum_step == 1e-5
    assert settings.maximum_step == 0.1
    assert settings.maximum_steps_per_ray == 512
    assert settings.maximum_step_reductions == 8
    assert settings.return_minimum_abs_tangent_dot == 0.99
    assert settings.require_section_crossing is True


def test_shared_legacy_engine_default_contract_is_unchanged() -> None:
    trace = continue_implicit_branch(
        UnitCircleProblem(),
        np.asarray((1.0, 0.0)),
        max_steps=200,
        step_size=0.08,
    )
    assert trace.returned
    assert trace.branch_status == "returned"
    assert len(trace.ray_records) == 1
    assert trace.ray_records[0].termination == "RETURNED_TO_SEED"
    assert trace.ray_records[0].accepted_step_count == 31


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_all_six_keep_both_nontrivial_independently_audited_rays(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    trace = trace_component(
        fast,
        independent,
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=8),
    )

    assert trace.seed.status is SeedStatus.ACCEPTED
    assert tuple(ray.direction for ray in trace.rays) == (1, -1)
    for ray in trace.rays:
        assert ray.termination is TerminationReason.RAY_BUDGET
        assert len(ray.points) == 9
        assert ray.accepted_arclength > 0.3
        assert max(point.fast_residual_norm for point in ray.points) < 1e-9
        assert max(
            point.independent_audit.maximum_normalized_translation_error
            for point in ray.points
        ) < 1e-8
        assert max(
            point.independent_audit.maximum_angular_constraint_error
            for point in ray.points
        ) < 1e-8
        assert physical_state_distance(
            fast,
            ray.points[0].coordinates,
            ray.points[-1].coordinates,
        ).maximum > 1e-3


def test_arbitrary_seed_projection_and_full_physical_return_keep_both_rays() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    approximate = np.asarray((2e-3, -1e-3, 1.5e-3, -2e-3, 1e-3, 0.5e-3, -1e-3))
    correction = correct_arbitrary_seed(
        fast,
        independent,
        approximate,
        SF4ContinuationSettings(),
    )
    assert correction.status is SeedStatus.ACCEPTED
    assert correction.coordinates is not None
    assert correction.final_residual_norm < 1e-10

    trace = trace_component(fast, independent, correction.coordinates)
    assert trace.returned
    assert all(ray.returned for ray in trace.rays)
    assert all(ray.termination is TerminationReason.RETURNED_PHYSICAL for ray in trace.rays)
    assert verify_reversal_overlap(fast, trace, tolerance=0.2).mutually_recovered
    for ray in trace.rays:
        event = next(item for item in ray.events if item.kind is EventKind.PHYSICAL_RETURN)
        details = dict(event.details)
        assert float(details["physical_distance"]) < 1e-6
        assert float(details["u_cross_distance"]) < 1e-6
        assert float(details["tangent_dot"]) >= 0.99
        assert float(details["section"]) < 1e-8


def test_u_cross_phase_prevents_body_pose_only_false_return() -> None:
    fast = FastLoopProblem(make_planted_reference(OrderedFamily.UUUR).geometry)
    left = np.zeros(7)
    right = left.copy()
    # J0 is the reconstruction cut, so its coordinates do not change the
    # reconstructed body poses.  They do change the physical U cross phase.
    right[0] = 0.3
    distance = physical_state_distance(fast, left, right)
    assert distance.maximum_normalized_translation < 1e-12
    assert distance.maximum_rotation_rad < 1e-12
    assert distance.maximum_u_cross_rotation_rad == pytest.approx(0.3)
    assert distance.maximum == pytest.approx(0.3)


def test_reversal_reseed_and_refinement_helpers_preserve_arc_evidence() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    settings = SF4ContinuationSettings(maximum_steps_per_ray=12)
    trace = trace_component(fast, independent, np.zeros(7), settings)
    overlap = verify_reversal_overlap(fast, trace, tolerance=0.5)
    assert overlap.left_covered_fraction > 0.0
    assert overlap.right_covered_fraction > 0.0

    retraced = retrace_from_point(
        fast,
        independent,
        trace,
        ray_index=0,
        point_index=4,
        settings=settings,
    )
    assert retraced.seed.status is SeedStatus.ACCEPTED
    assert all(len(ray.points) > 2 for ray in retraced.rays)
    assert compare_trace_overlap(
        fast,
        trace,
        retraced,
        tolerance=0.2,
    ).mutually_recovered

    refinement = run_refinement_schedule(
        fast,
        independent,
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=6),
    )
    assert refinement.divisors == (1, 2, 4)
    assert refinement.return_labels_stable
    assert refinement.termination_labels_stable
    assert all(
        compare_trace_overlap(
            fast,
            refinement.traces[0],
            item,
            tolerance=0.2,
        ).mutually_recovered
        for item in refinement.traces
    )


def test_overlap_comparison_does_not_alias_shifted_sample_grids() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    trace = trace_component(
        fast,
        independent,
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=8),
    )
    first = trace.rays[0].points[0]
    second = trace.rays[0].points[-1]
    assert physical_state_distance(fast, first.coordinates, second.coordinates).maximum > 0.1
    left_points = (first, second) * 61
    right_points = (second, first) * 61
    left = replace(
        trace,
        rays=(
            replace(trace.rays[0], points=left_points),
            replace(trace.rays[1], points=left_points),
        ),
    )
    right = replace(
        trace,
        rays=(
            replace(trace.rays[0], points=right_points),
            replace(trace.rays[1], points=right_points),
        ),
    )

    overlap = compare_trace_overlap(fast, left, right, tolerance=1e-8)

    assert overlap.left_point_count == 244
    assert overlap.right_point_count == 244
    assert overlap.left_covered_fraction == 1.0
    assert overlap.right_covered_fraction == 1.0


def test_joint_limit_is_localized_and_not_reported_as_solver_failure() -> None:
    geometry = make_planted_reference(OrderedFamily.UURU).geometry
    limited_joints = []
    for joint in geometry.joints:
        limited_coordinates = tuple(
            replace(
                coordinate,
                physical_limit=AngularInterval(-0.02, 0.02),
            )
            for coordinate in joint.coordinates
        )
        limited_joints.append(replace(joint, coordinates=limited_coordinates))
    limited = replace(
        geometry,
        joints=(
            limited_joints[0],
            limited_joints[1],
            limited_joints[2],
            limited_joints[3],
        ),
    )
    trace = trace_component(
        FastLoopProblem(limited),
        IndependentBodyProblem(limited),
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=20),
    )
    assert all(ray.termination is TerminationReason.JOINT_LIMIT for ray in trace.rays)
    assert all(any(event.kind is EventKind.JOINT_LIMIT for event in ray.events) for ray in trace.rays)


def test_ray_can_depart_a_joint_limit_boundary_toward_the_admissible_interior() -> None:
    geometry = make_planted_reference(OrderedFamily.USRR).geometry
    joints = list(geometry.joints)
    coordinates = list(joints[0].coordinates)
    coordinates[0] = replace(
        coordinates[0],
        physical_limit=AngularInterval(0.0, 0.5),
    )
    joints[0] = replace(joints[0], coordinates=tuple(coordinates))
    limited = replace(
        geometry,
        joints=(joints[0], joints[1], joints[2], joints[3]),
    )
    trace = trace_component(
        FastLoopProblem(limited),
        IndependentBodyProblem(limited),
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=3),
    )

    assert sorted(ray.termination for ray in trace.rays) == sorted(
        (TerminationReason.JOINT_LIMIT, TerminationReason.RAY_BUDGET),
        key=lambda item: item.value,
    )
    interior = next(ray for ray in trace.rays if ray.termination is TerminationReason.RAY_BUDGET)
    assert len(interior.points) == 4
    assert interior.points[-1].coordinates[0] > 0.0


def test_s_chart_seam_is_not_mislabeled_as_physical_singularity() -> None:
    family = OrderedFamily.USRR
    geometry = make_planted_reference(family).geometry
    spherical_index = next(
        index for index, joint in enumerate(geometry.joints) if joint.kind is JointKind.S
    )
    spherical_joint = geometry.joints[spherical_index]
    rotation = joint_motion_rotation(
        JointKind.S,
        np.asarray((0.0, math.pi / 2.0, 0.0)),
    )
    motion = RigidTransform(
        rotation=tuple(tuple(float(value) for value in row) for row in rotation),  # type: ignore[arg-type]
        translation=(0.0, 0.0, 0.0),
    )
    joints = list(geometry.joints)
    joints[spherical_index] = replace(
        spherical_joint,
        attachment_b=compose(spherical_joint.attachment_b, motion),
    )
    modified = replace(geometry, joints=(joints[0], joints[1], joints[2], joints[3]))
    q = np.zeros(7)
    spherical_slice = coordinate_slices(modified)[spherical_index]
    q[spherical_slice.start + 1] = math.pi / 2.0

    correction = correct_arbitrary_seed(
        FastLoopProblem(modified),
        IndependentBodyProblem(modified),
        q,
        SF4ContinuationSettings(),
    )
    assert correction.status is SeedStatus.CHART_TRANSITION_REQUIRED
    assert correction.reason is not None
    assert "physical body rank is regular" in correction.reason


def test_real_usrr_singular_threshold_bracket_is_stable_at_h_h2_h4() -> None:
    geometry = make_planted_reference(OrderedFamily.USRR).geometry
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    threshold = 0.2
    tolerance = 1e-8
    refinement = run_refinement_schedule(
        fast,
        independent,
        np.zeros(7),
        SF4ContinuationSettings(
            initial_step=0.04,
            maximum_step=0.04,
            maximum_steps_per_ray=20,
            singular_value_absolute_threshold=threshold,
            event_localization_tolerance=tolerance,
        ),
    )

    assert refinement.divisors == (1, 2, 4)
    localized_brackets: list[tuple[np.ndarray, np.ndarray]] = []
    for trace in refinement.traces:
        ray = trace.rays[0]
        assert ray.termination is TerminationReason.SINGULAR_NEIGHBORHOOD
        assert not any(
            event.kind is EventKind.S_CHART_TRANSITION_REQUIRED
            for event in ray.events
        )
        event = next(
            event for event in ray.events if event.kind is EventKind.SINGULAR_BRACKET
        )
        details = dict(event.details)
        initial_left = np.fromstring(details["initial_left_coordinates"], sep=",")
        initial_right = np.fromstring(details["initial_right_coordinates"], sep=",")
        left = np.fromstring(details["left_coordinates"], sep=",")
        right = np.fromstring(details["right_coordinates"], sep=",")

        assert details["classification"] == "numerical_singular_value_threshold"
        assert details["localization"] == "converged"
        assert float(details["bracket_width"]) <= tolerance
        assert float(details["initial_bracket_width"]) > float(
            details["bracket_width"]
        )
        assert int(details["left_fast_rank"]) == 6
        assert int(details["right_fast_rank"]) == 6
        assert float(details["left_fast_sigma_min"]) > threshold
        assert float(details["right_fast_sigma_min"]) <= threshold
        assert float(details["left_fast_residual_norm"]) <= 1e-10
        assert float(details["right_fast_residual_norm"]) <= 1e-10
        assert int(details["left_independent_body_rank"]) == 20
        assert int(details["right_independent_body_rank"]) == 20
        assert details["left_s_chart_joint_ids"] == ""
        assert details["right_s_chart_joint_ids"] == ""
        assert "does not certify a physical singularity" in details["reason"]
        assert initial_left == pytest.approx(ray.points[-1].coordinates)
        assert initial_right == pytest.approx(
            ray.rejections[-1].candidate_coordinates
        )
        assert left.shape == (7,)
        assert right.shape == (7,)
        assert event.coordinates == pytest.approx(right)
        localized_brackets.append((left, right))

    assert refinement.termination_labels_stable
    for left_bracket, right_bracket in pairwise(localized_brackets):
        assert (
            physical_state_distance(
                fast,
                left_bracket[0],
                right_bracket[0],
            ).maximum
            < 1e-6
        )
        assert (
            physical_state_distance(
                fast,
                left_bracket[1],
                right_bracket[1],
            ).maximum
            < 1e-6
        )


def test_declared_physical_rank_loss_is_not_called_a_chart_transition() -> None:
    reference = canonical_geometry(OrderedFamily.UUUR)
    centers = (
        (0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        (1.0, 1.0, 0.0),
        (0.0, 1.0, 0.0),
    )
    frame = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    aligned = tuple(
        replace(joint, center=centers[index], frame=frame)
        for index, joint in enumerate(reference.joints)
    )
    reference = replace(
        reference,
        joints=(aligned[0], aligned[1], aligned[2], aligned[3]),
    )
    geometry = adapt_reference_geometry(reference).geometry
    correction = correct_arbitrary_seed(
        FastLoopProblem(geometry),
        IndependentBodyProblem(geometry),
        np.zeros(7),
        SF4ContinuationSettings(),
    )
    assert correction.status is SeedStatus.PHYSICAL_SINGULAR
