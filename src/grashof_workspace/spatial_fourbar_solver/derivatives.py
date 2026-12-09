"""Finite-difference, rank and mapped-tangent controls for SF4 equations."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .constraints import FastLoopProblem, IndependentBodyProblem

Array = NDArray[np.float64]
VectorFunction = Callable[[Array], Array]


@dataclass(frozen=True, slots=True)
class RankSummary:
    rank: int
    nullity: int
    threshold: float
    singular_values: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class JacobianSweepEntry:
    step: float
    relative_error_to_five_point: float


@dataclass(frozen=True, slots=True)
class EquationPathComparison:
    fast_rank: int
    fast_nullity: int
    body_rank: int
    body_nullity: int
    mapped_tangent_angle_rad: float
    chain_rule_tangent_residual: float
    composed_jacobian_relative_error: float
    body_residual_norm: float
    chart_singular_joint_ids: tuple[str, ...]


def central_difference_jacobian(
    function: VectorFunction,
    point: Array,
    *,
    step: float,
) -> Array:
    if not np.isfinite(step) or step <= 0.0:
        raise ValueError("finite-difference step must be finite and positive")
    x = np.asarray(point, dtype=float).reshape(-1)
    value = np.asarray(function(x), dtype=float).reshape(-1)
    jacobian = np.zeros((value.size, x.size), dtype=float)
    for index in range(x.size):
        plus = x.copy()
        minus = x.copy()
        plus[index] += step
        minus[index] -= step
        jacobian[:, index] = (
            np.asarray(function(plus), dtype=float).reshape(-1)
            - np.asarray(function(minus), dtype=float).reshape(-1)
        ) / (2.0 * step)
    return jacobian


def five_point_jacobian(
    function: VectorFunction,
    point: Array,
    *,
    step: float,
) -> Array:
    if not np.isfinite(step) or step <= 0.0:
        raise ValueError("finite-difference step must be finite and positive")
    x = np.asarray(point, dtype=float).reshape(-1)
    value = np.asarray(function(x), dtype=float).reshape(-1)
    jacobian = np.zeros((value.size, x.size), dtype=float)
    for index in range(x.size):
        plus_one = x.copy()
        plus_two = x.copy()
        minus_one = x.copy()
        minus_two = x.copy()
        plus_one[index] += step
        plus_two[index] += 2.0 * step
        minus_one[index] -= step
        minus_two[index] -= 2.0 * step
        jacobian[:, index] = (
            -np.asarray(function(plus_two), dtype=float).reshape(-1)
            + 8.0 * np.asarray(function(plus_one), dtype=float).reshape(-1)
            - 8.0 * np.asarray(function(minus_one), dtype=float).reshape(-1)
            + np.asarray(function(minus_two), dtype=float).reshape(-1)
        ) / (12.0 * step)
    return jacobian


def jacobian_step_sweep(
    function: VectorFunction,
    point: Array,
    *,
    steps: Sequence[float] = (1e-5, 1e-6, 1e-7),
) -> tuple[JacobianSweepEntry, ...]:
    if not steps:
        raise ValueError("Jacobian sweep requires at least one step")
    reference_step = min(float(step) for step in steps)
    reference = five_point_jacobian(function, point, step=reference_step)
    return tuple(
        JacobianSweepEntry(
            step=float(step),
            relative_error_to_five_point=relative_matrix_error(
                central_difference_jacobian(function, point, step=float(step)),
                reference,
            ),
        )
        for step in steps
    )


def rank_summary(
    matrix: Array,
    *,
    absolute_tolerance: float = 1e-10,
    relative_tolerance: float = 1e-9,
) -> RankSummary:
    values = np.linalg.svd(np.asarray(matrix, dtype=float), compute_uv=False)
    maximum = float(values[0]) if values.size else 0.0
    threshold = max(absolute_tolerance, relative_tolerance * maximum)
    rank = int(np.sum(values > threshold))
    return RankSummary(
        rank=rank,
        nullity=int(np.asarray(matrix).shape[1] - rank),
        threshold=threshold,
        singular_values=tuple(float(value) for value in values),
    )


def null_tangent(matrix: Array) -> Array:
    report = rank_summary(matrix)
    if report.nullity != 1:
        raise ValueError(f"expected nullity one, got {report.nullity}")
    _, _, vh = np.linalg.svd(np.asarray(matrix, dtype=float), full_matrices=True)
    tangent = np.asarray(vh[-1, :], dtype=float)
    return tangent / float(np.linalg.norm(tangent))


def principal_angle(left: Array, right: Array) -> float:
    a = np.asarray(left, dtype=float).reshape(-1)
    b = np.asarray(right, dtype=float).reshape(-1)
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        raise ValueError("principal angle requires nonzero vectors")
    cosine = float(np.clip(abs(np.dot(a / norm_a, b / norm_b)), 0.0, 1.0))
    return float(np.arccos(cosine))


def relative_matrix_error(left: Array, right: Array) -> float:
    a = np.asarray(left, dtype=float)
    b = np.asarray(right, dtype=float)
    denominator = max(float(np.linalg.norm(a)), float(np.linalg.norm(b)), 1e-15)
    return float(np.linalg.norm(a - b) / denominator)


def directional_taylor_error(
    function: VectorFunction,
    point: Array,
    jacobian: Array,
    direction: Array,
    *,
    step: float,
) -> float:
    x = np.asarray(point, dtype=float).reshape(-1)
    vector = np.asarray(direction, dtype=float).reshape(-1)
    vector /= float(np.linalg.norm(vector))
    actual = np.asarray(function(x + step * vector), dtype=float).reshape(-1)
    linear = np.asarray(function(x), dtype=float).reshape(-1) + step * jacobian @ vector
    return float(np.linalg.norm(actual - linear))


def pose_map_jacobian(
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    coordinates: Array,
    *,
    step: float = 1e-6,
) -> Array:
    """Differentiate the spanning-tree pose map with quaternion sign alignment."""

    q = np.asarray(coordinates, dtype=float).reshape(7)
    base = independent.pose_vector_from_coordinates(q)
    jacobian = np.zeros((21, 7), dtype=float)
    for index in range(7):
        plus = q.copy()
        minus = q.copy()
        plus[index] += step
        minus[index] -= step
        x_plus = _align_pose_quaternions(
            independent.pose_vector_from_coordinates(plus),
            base,
        )
        x_minus = _align_pose_quaternions(
            independent.pose_vector_from_coordinates(minus),
            base,
        )
        jacobian[:, index] = (x_plus - x_minus) / (2.0 * step)
    return jacobian


def coordinate_map_jacobian(
    independent: IndependentBodyProblem,
    pose_vector: Array,
    *,
    step: float = 1e-6,
) -> Array:
    """Differentiate the independent pose-to-joint-coordinate map."""

    x = np.asarray(pose_vector, dtype=float).reshape(21)
    base = np.asarray(independent.extract_coordinates(x).coordinates, dtype=float)
    jacobian = np.zeros((7, 21), dtype=float)
    for index in range(21):
        plus = x.copy()
        minus = x.copy()
        plus[index] += step
        minus[index] -= step
        q_plus = np.asarray(independent.extract_coordinates(plus).coordinates, dtype=float)
        q_minus = np.asarray(independent.extract_coordinates(minus).coordinates, dtype=float)
        delta_plus = _wrapped_delta(q_plus, base)
        delta_minus = _wrapped_delta(q_minus, base)
        jacobian[:, index] = (delta_plus - delta_minus) / (2.0 * step)
    return jacobian


def compare_equation_paths(
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    coordinates: Array,
    *,
    step: float = 1e-6,
) -> EquationPathComparison:
    """Compare regular ranks and tangents through explicit bidirectional maps."""

    q = np.asarray(coordinates, dtype=float).reshape(7)
    fast_jacobian = fast.jacobian(q, step=step)
    fast_report = rank_summary(fast_jacobian)
    fast_tangent = null_tangent(fast_jacobian)
    x = independent.pose_vector_from_coordinates(q)
    body_jacobian = independent.jacobian(x, step=step)
    body_report = rank_summary(body_jacobian)
    body_tangent = null_tangent(body_jacobian)
    dphi = pose_map_jacobian(fast, independent, q, step=step)
    dpsi = coordinate_map_jacobian(independent, x, step=step)
    mapped_body_tangent = dpsi @ body_tangent
    composed = body_jacobian @ dphi

    def composed_residual(values: Array) -> Array:
        return independent.residual(independent.pose_vector_from_coordinates(values))

    direct_composed = central_difference_jacobian(composed_residual, q, step=step)
    extraction = independent.extract_coordinates(x)
    return EquationPathComparison(
        fast_rank=fast_report.rank,
        fast_nullity=fast_report.nullity,
        body_rank=body_report.rank,
        body_nullity=body_report.nullity,
        mapped_tangent_angle_rad=principal_angle(fast_tangent, mapped_body_tangent),
        chain_rule_tangent_residual=float(np.linalg.norm(composed @ fast_tangent)),
        composed_jacobian_relative_error=relative_matrix_error(composed, direct_composed),
        body_residual_norm=float(np.linalg.norm(independent.residual(x))),
        chart_singular_joint_ids=extraction.chart_singular_joint_ids,
    )


def _align_pose_quaternions(vector: Array, reference: Array) -> Array:
    aligned = np.asarray(vector, dtype=float).reshape(21).copy()
    base = np.asarray(reference, dtype=float).reshape(21)
    for start in (3, 10, 17):
        if float(np.dot(aligned[start : start + 4], base[start : start + 4])) < 0.0:
            aligned[start : start + 4] *= -1.0
    return aligned


def _wrapped_delta(values: Array, reference: Array) -> Array:
    delta = np.asarray(values, dtype=float) - np.asarray(reference, dtype=float)
    wrapped: Array = np.asarray(np.arctan2(np.sin(delta), np.cos(delta)), dtype=float)
    return wrapped
