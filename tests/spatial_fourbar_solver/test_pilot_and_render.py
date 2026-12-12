from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SF4ContinuationSettings,
    trace_component,
)
from grashof_workspace.spatial_fourbar_solver.corpus import (
    CorpusSplit,
    generate_regular_case,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.models import AngularInterval
from grashof_workspace.spatial_fourbar_solver.pilot import PilotCaseRun, PilotSuite
from grashof_workspace.spatial_fourbar_solver.reduced_recovery import (
    ReducedRecoverySettings,
    ReducedTermination,
    compare_reduced_trace_overlap,
    retrace_reduced_from_point,
    run_reduced_refinement_schedule,
    trace_spherical_center_component,
    verify_full_reduced_chart_overlap,
    verify_reduced_reversal_overlap,
)
from grashof_workspace.spatial_fourbar_solver.render import (
    motion_frame_geometry,
    render_motion_gif,
)

ROOT = Path(__file__).resolve().parents[2]


def test_reduced_spherical_overlap_crosses_chart_seam_and_returns() -> None:
    geometry = make_planted_reference(OrderedFamily.URRS).geometry
    trace = trace_spherical_center_component(geometry, np.zeros(7))

    assert trace.returned
    assert tuple(ray.direction for ray in trace.rays) == (1, -1)
    for ray in trace.rays:
        assert ray.termination is ReducedTermination.RETURNED_PHYSICAL
        assert ray.near_seam_point_count > 0
        assert ray.return_physical_distance is not None
        assert ray.return_physical_distance < 1e-6
        assert ray.return_tangent_dot is not None
        assert ray.return_tangent_dot >= 0.99
        assert max(point.fast_residual_norm for point in ray.points) < 1e-8
        assert max(point.independent_residual_norm for point in ray.points) < 1e-8

    direct = trace_component(
        FastLoopProblem(geometry),
        IndependentBodyProblem(geometry),
        np.zeros(7),
    )
    cross_chart = verify_full_reduced_chart_overlap(
        geometry,
        direct,
        trace,
        tolerance=0.1,
    )
    assert cross_chart.identity_verified
    assert cross_chart.direct_covered_fraction >= 0.8
    assert cross_chart.reduced_seam_covered_fraction >= 0.8
    assert verify_reduced_reversal_overlap(
        geometry,
        trace,
        tolerance=0.1,
    ).mutually_recovered
    reseeded = retrace_reduced_from_point(
        geometry,
        trace,
        ray_index=0,
        point_index=len(trace.rays[0].points) // 3,
    )
    assert compare_reduced_trace_overlap(
        geometry,
        trace,
        reseeded,
        tolerance=0.1,
    ).mutually_recovered


def test_reduced_refinement_preserves_labels_and_physical_overlap() -> None:
    geometry = make_planted_reference(OrderedFamily.URRS).geometry
    refinement = run_reduced_refinement_schedule(
        geometry,
        np.zeros(7),
        ReducedRecoverySettings(),
        divisors=(1, 2),
        overlap_tolerance=0.1,
    )

    assert refinement.divisors == (1, 2)
    assert refinement.return_labels_stable
    assert refinement.termination_labels_stable
    assert refinement.physical_overlaps_stable
    assert all(item.mutually_recovered for item in refinement.overlaps_to_base)


def test_reduced_recovery_settings_reject_invalid_budget() -> None:
    with pytest.raises(ValueError, match="budgets"):
        ReducedRecoverySettings(maximum_steps_per_ray=0)


def test_reduced_recovery_stops_at_declared_physical_limit() -> None:
    geometry = make_planted_reference(OrderedFamily.USRR).geometry
    joints = tuple(
        replace(
            joint,
            coordinates=tuple(
                replace(
                    coordinate,
                    physical_limit=AngularInterval(-0.02, 0.02),
                )
                for coordinate in joint.coordinates
            ),
        )
        for joint in geometry.joints
    )
    limited = replace(geometry, joints=(joints[0], joints[1], joints[2], joints[3]))
    trace = trace_spherical_center_component(
        limited,
        np.zeros(7),
        ReducedRecoverySettings(maximum_steps_per_ray=12),
    )

    for ray in trace.rays:
        assert ray.termination is ReducedTermination.PHYSICAL_LIMIT
        assert ray.physical_limit_coordinate is not None
        assert ray.physical_limit_boundary is not None
        for point in ray.points:
            assert max(abs(value) for value in point.full_coordinates) <= 0.0200001


def test_reduced_ray_can_leave_a_limit_boundary_toward_the_interior() -> None:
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
    trace = trace_spherical_center_component(
        limited,
        np.zeros(7),
        ReducedRecoverySettings(maximum_steps_per_ray=3),
    )

    assert sorted(ray.termination for ray in trace.rays) == sorted(
        (ReducedTermination.PHYSICAL_LIMIT, ReducedTermination.RAY_BUDGET),
        key=lambda item: item.value,
    )
    interior = next(ray for ray in trace.rays if ray.termination is ReducedTermination.RAY_BUDGET)
    assert len(interior.points) == 4
    assert interior.points[-1].full_coordinates[0] > 0.0


def test_render_frame_keeps_ground_fixed_and_reports_raw_closure() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    trace = trace_component(
        FastLoopProblem(geometry),
        IndependentBodyProblem(geometry),
        np.zeros(7),
        SF4ContinuationSettings(maximum_steps_per_ray=3),
    )
    first = motion_frame_geometry(geometry, trace.rays[0].points[0].coordinates)
    last = motion_frame_geometry(geometry, trace.rays[0].points[-1].coordinates)
    first_ground = next(
        segment for segment in first.body_segments if segment[0] == geometry.ground_body_id
    )
    last_ground = next(
        segment for segment in last.body_segments if segment[0] == geometry.ground_body_id
    )
    assert first_ground == last_ground
    assert first.normalized_translation_error < 1e-9
    assert last.normalized_translation_error < 1e-9
    assert first.rotation_error_rad < 1e-9
    assert last.rotation_error_rad < 1e-9
    assert math.isfinite(last.independent_residual_norm)


def test_real_solved_pose_gif_and_report_scope(tmp_path: Path) -> None:
    case = generate_regular_case(OrderedFamily.UURU, CorpusSplit.PILOT, 0)
    settings = SF4ContinuationSettings(maximum_steps_per_ray=3)
    direct = trace_component(
        FastLoopProblem(case.geometry),
        IndependentBodyProblem(case.geometry),
        np.zeros(7),
        settings,
    )
    coordinates = tuple(point.coordinates for point in direct.rays[0].points)
    output = render_motion_gif(
        case.geometry,
        coordinates,
        tmp_path / "motion.gif",
        maximum_frames=4,
        fps=4,
        dpi=60,
    )
    with Image.open(output) as image:
        assert image.format == "GIF"
        assert getattr(image, "n_frames", 1) >= 2

    run = PilotCaseRun(case, direct, 0.1, None, None, None, None)
    suite = PilotSuite((run,), (), (), settings)
    report = suite.report(ROOT, "a" * 40)
    assert report["input_split"] == "pilot"
    assert report["continuation_evidence_config_sha256"]
    evidence_policy = report["continuation_evidence_policy"]
    assert isinstance(evidence_policy, dict)
    assert evidence_policy["minimum_bidirectional_coverage"] == 0.8
    assert evidence_policy["refinement_step_divisors"] == [1, 2, 4]
    heldout = report["heldout_freeze"]
    assert isinstance(heldout, dict)
    assert heldout["outcomes_consulted"] is False
    scope = report["scope"]
    assert isinstance(scope, dict)
    assert scope["component_completeness_claimed"] is False
