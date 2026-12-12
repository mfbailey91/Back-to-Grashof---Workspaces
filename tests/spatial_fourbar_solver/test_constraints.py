from __future__ import annotations

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver import constraints
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.derivatives import (
    compare_equation_paths,
    jacobian_step_sweep,
    null_tangent,
    rank_summary,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_fast_and_independent_equations_are_regular_at_all_six_planted_witnesses(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    fast = FastLoopProblem(geometry)
    body = IndependentBodyProblem(geometry)
    q = np.zeros(7)
    x = body.pose_vector_from_coordinates(q)

    assert np.linalg.norm(fast.residual(q)) < 2e-12
    fast_rank = rank_summary(fast.jacobian(q, step=1e-6))
    assert (fast_rank.rank, fast_rank.nullity) == (6, 1)

    assert x.shape == (21,)
    assert body.residual(x).shape == (20,)
    assert np.linalg.norm(body.residual(x)) < 2e-12
    body_rank = rank_summary(body.jacobian(x, step=1e-6))
    assert (body_rank.rank, body_rank.nullity) == (20, 1)
    report = body.error_report(x)
    assert report.maximum_raw_translation_error < 2e-12
    assert report.maximum_angular_constraint_error < 2e-12
    assert report.maximum_quaternion_norm_error < 2e-12
    assert report.revolute_orientation_hemisphere_ok

    comparison = compare_equation_paths(fast, body, q, step=1e-6)
    assert comparison.fast_rank == 6
    assert comparison.body_rank == 20
    assert comparison.mapped_tangent_angle_rad < 1e-6
    assert comparison.chain_rule_tangent_residual < 2e-8
    assert comparison.composed_jacobian_relative_error < 2e-7
    assert comparison.chart_singular_joint_ids == ()


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_each_equation_path_has_its_own_three_scale_finite_difference_control(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    fast = FastLoopProblem(geometry)
    body = IndependentBodyProblem(geometry)
    q = np.zeros(7)
    x = body.pose_vector_from_coordinates(q)

    fast_sweep = jacobian_step_sweep(fast.residual, q)
    body_sweep = jacobian_step_sweep(body.residual, x)

    assert tuple(entry.step for entry in fast_sweep) == (1e-5, 1e-6, 1e-7)
    assert tuple(entry.step for entry in body_sweep) == (1e-5, 1e-6, 1e-7)
    assert max(entry.relative_error_to_five_point for entry in fast_sweep) < 1e-5
    assert max(entry.relative_error_to_five_point for entry in body_sweep) < 1e-5


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_nonzero_witness_exposes_wrong_universal_order_and_preserves_mapped_tangent(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    fast = FastLoopProblem(geometry)
    q = _correct_nonzero_witness(fast)
    body = IndependentBodyProblem(geometry)
    x = body.pose_vector_from_coordinates(q)

    assert np.linalg.norm(q) > 0.1
    assert np.linalg.norm(fast.residual(q)) < 2e-11
    assert np.linalg.norm(body.residual(x)) < 2e-11
    extracted = np.asarray(body.extract_coordinates(x).coordinates)
    wrapped_error = np.arctan2(np.sin(extracted - q), np.cos(extracted - q))
    assert np.linalg.norm(wrapped_error) < 2e-8

    wrong_fast = FastLoopProblem(geometry, universal_order="yx")
    wrong_body = IndependentBodyProblem(geometry, universal_axis_convention="yx")
    assert np.linalg.norm(wrong_fast.residual(q)) > 1e-5
    assert np.linalg.norm(wrong_body.residual(x)) > 1e-5

    comparison = compare_equation_paths(fast, body, q, step=1e-6)
    assert comparison.mapped_tangent_angle_rad < 1e-6
    assert comparison.chain_rule_tangent_residual < 2e-8
    assert comparison.composed_jacobian_relative_error < 2e-7


def test_translation_and_rotation_errors_are_separate_and_scale_normalized() -> None:
    geometry = make_planted_reference(OrderedFamily.UURU).geometry
    scaled = geometry.scaled(3.75)
    q = np.asarray((0.12, -0.08, 0.05, 0.03, -0.11, 0.07, 0.02))
    original_report = FastLoopProblem(geometry).error_report(q)
    scaled_report = FastLoopProblem(scaled).error_report(q)

    assert scaled_report.raw_translation_norm == pytest.approx(
        3.75 * original_report.raw_translation_norm,
        rel=1e-11,
        abs=1e-13,
    )
    assert scaled_report.normalized_translation_norm == pytest.approx(
        original_report.normalized_translation_norm,
        rel=1e-11,
        abs=1e-13,
    )
    assert scaled_report.rotation_error_rad == pytest.approx(
        original_report.rotation_error_rad,
        rel=1e-11,
        abs=1e-13,
    )


def test_independent_body_residual_does_not_call_fast_residual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    body = IndependentBodyProblem(geometry)
    x = body.pose_vector_from_coordinates(np.zeros(7))

    def forbidden(*_args: object, **_kwargs: object) -> np.ndarray:
        raise AssertionError("independent residual called the fast residual")

    monkeypatch.setattr(constraints, "fast_closure_residual", forbidden)
    assert np.linalg.norm(body.residual(x)) < 2e-12


def _correct_nonzero_witness(problem: FastLoopProblem) -> np.ndarray:
    seed = np.zeros(7)
    tangent = null_tangent(problem.jacobian(seed, step=1e-6))
    predictor = seed + 0.12 * tangent
    q = predictor.copy()
    for _ in range(20):
        residual = problem.residual(q)
        gauge = float(np.dot(tangent, q - predictor))
        augmented = np.vstack((problem.jacobian(q, step=1e-6), tangent))
        q += np.linalg.solve(augmented, -np.concatenate((residual, (gauge,))))
        if np.linalg.norm(np.concatenate((residual, (gauge,)))) < 1e-12:
            break
    return q
