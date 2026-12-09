from __future__ import annotations

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.derivatives import (
    null_tangent,
    principal_angle,
    rank_summary,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.reduced import ReducedSphericalCenterProblem

S_FAMILIES = (OrderedFamily.USRR, OrderedFamily.URSR, OrderedFamily.URRS)


@pytest.mark.parametrize("family", S_FAMILIES)
def test_reduced_s_center_path_lifts_to_full_equations_at_nonzero_witness(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    reduced = ReducedSphericalCenterProblem(geometry)
    coordinates = _correct_reduced_witness(reduced)
    lift = reduced.lift(coordinates)
    full = np.asarray(lift.full_coordinates)
    fast = FastLoopProblem(geometry)

    assert np.linalg.norm(coordinates) > 0.1
    assert np.linalg.norm(reduced.residual(coordinates)) < 2e-11
    assert rank_summary(reduced.jacobian(coordinates, step=1e-6)).rank == 3
    assert not lift.chart_singular
    assert lift.orientation_reconstruction_error_rad < 2e-11
    assert np.linalg.norm(fast.residual(full)) < 2e-11

    reduced_tangent = null_tangent(reduced.jacobian(coordinates, step=1e-6))
    fast_tangent = null_tangent(fast.jacobian(full, step=1e-6))
    lift_jacobian = _lift_jacobian(reduced, coordinates)
    mapped = lift_jacobian @ reduced_tangent
    assert principal_angle(fast_tangent, mapped) < 1e-6
    assert np.linalg.norm(fast.jacobian(full, step=1e-6) @ mapped) < 2e-8


def test_reduced_equations_reject_non_spherical_family() -> None:
    geometry = make_planted_reference(OrderedFamily.UURU).geometry
    with pytest.raises(ValueError, match="exactly one spherical"):
        ReducedSphericalCenterProblem(geometry)


def _correct_reduced_witness(problem: ReducedSphericalCenterProblem) -> np.ndarray:
    seed = np.zeros(4)
    tangent = null_tangent(problem.jacobian(seed, step=1e-6))
    predictor = seed + 0.18 * tangent
    coordinates = predictor.copy()
    for _ in range(20):
        residual = problem.residual(coordinates)
        gauge = float(np.dot(tangent, coordinates - predictor))
        augmented = np.vstack((problem.jacobian(coordinates, step=1e-6), tangent))
        coordinates += np.linalg.solve(
            augmented,
            -np.concatenate((residual, (gauge,))),
        )
        if np.linalg.norm(np.concatenate((residual, (gauge,)))) < 1e-12:
            break
    return coordinates


def _lift_jacobian(
    problem: ReducedSphericalCenterProblem,
    coordinates: np.ndarray,
) -> np.ndarray:
    step = 1e-6
    jacobian = np.zeros((7, 4))
    for index in range(4):
        plus = coordinates.copy()
        minus = coordinates.copy()
        plus[index] += step
        minus[index] -= step
        q_plus = np.asarray(problem.lift(plus).full_coordinates)
        q_minus = np.asarray(problem.lift(minus).full_coordinates)
        delta = np.arctan2(np.sin(q_plus - q_minus), np.cos(q_plus - q_minus))
        jacobian[:, index] = delta / (2.0 * step)
    return jacobian
