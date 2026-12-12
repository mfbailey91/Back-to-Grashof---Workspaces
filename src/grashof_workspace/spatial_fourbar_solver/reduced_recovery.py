"""Spherical-center continuation used to cross local XYZ chart seams.

The seven-coordinate SF4 continuation intentionally stops before an S Euler
chart seam.  This module supplies the prescribed overlap chart: continue the
four physical U/R coordinates using the three spherical-center equations, then
lift every accepted point back to the full equations and independently audit
the reconstructed body poses.  The adapter is evidence for the same standalone
mechanism; it does not change the global-completeness scope.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import Enum
from typing import cast

import numpy as np
from numpy.typing import NDArray

from grashof_workspace.spatial_experiments.branch_continuation import (
    ImplicitBranchProblem,
    branch_tangent,
    take_branch_step,
    wrap_state,
)
from grashof_workspace.spatial_experiments.implicit_manifold import wrapped_delta

from .constraints import FastLoopProblem, IndependentBodyProblem
from .continuation import (
    OverlapEvidence,
    SF4ComponentTrace,
    compare_physical_coordinate_sets,
    physical_state_distance,
)
from .models import SpatialFourBarGeometry
from .reduced import ReducedSphericalCenterProblem

Array = NDArray[np.float64]
ReducedPhysicalPoint = tuple[tuple[float, ...], tuple[float, ...]]


class ReducedTermination(str, Enum):
    RETURNED_PHYSICAL = "RETURNED_PHYSICAL"
    PHYSICAL_LIMIT = "PHYSICAL_LIMIT"
    CORRECTOR_FAILURE = "CORRECTOR_FAILURE"
    INDEPENDENT_AUDIT_FAILED = "INDEPENDENT_AUDIT_FAILED"
    RAY_BUDGET = "RAY_BUDGET"


@dataclass(frozen=True, slots=True)
class ReducedRecoverySettings:
    step_size: float = 0.08
    maximum_steps_per_ray: int = 512
    maximum_step_reductions: int = 8
    return_minimum_arclength: float = 1.5
    return_physical_tolerance: float = 1e-6
    return_tangent_dot_minimum: float = 0.99
    section_tolerance: float = 1e-8
    residual_tolerance: float = 1e-8
    independent_tolerance: float = 1e-8
    chart_seam_abs_cos_pitch: float = 0.1

    def __post_init__(self) -> None:
        positive = (
            self.step_size,
            self.return_minimum_arclength,
            self.return_physical_tolerance,
            self.return_tangent_dot_minimum,
            self.section_tolerance,
            self.residual_tolerance,
            self.independent_tolerance,
            self.chart_seam_abs_cos_pitch,
        )
        if any(not math.isfinite(value) or value <= 0.0 for value in positive):
            raise ValueError("reduced-recovery settings must be finite and positive")
        if self.maximum_steps_per_ray <= 0 or self.maximum_step_reductions < 0:
            raise ValueError("reduced-recovery budgets are invalid")
        if self.return_tangent_dot_minimum > 1.0:
            raise ValueError("return tangent threshold cannot exceed one")
        if self.chart_seam_abs_cos_pitch >= 1.0:
            raise ValueError("chart seam cosine threshold must be below one")


@dataclass(frozen=True, slots=True)
class ReducedRecoveryPoint:
    arclength: float
    reduced_coordinates: tuple[float, float, float, float]
    full_coordinates: tuple[float, float, float, float, float, float, float]
    fast_residual_norm: float
    independent_residual_norm: float
    maximum_independent_translation: float
    maximum_independent_angular_error: float
    orientation_reconstruction_error_rad: float
    near_s_chart_seam: bool


@dataclass(frozen=True, slots=True)
class ReducedRecoveryRay:
    direction: int
    points: tuple[ReducedRecoveryPoint, ...]
    termination: ReducedTermination
    returned: bool
    rejection_reason_counts: tuple[tuple[str, int], ...]
    return_physical_distance: float | None
    return_tangent_dot: float | None
    return_section_residual: float | None
    physical_limit_coordinate: str | None
    physical_limit_boundary: float | None

    @property
    def accepted_arclength(self) -> float:
        return self.points[-1].arclength if self.points else 0.0

    @property
    def near_seam_point_count(self) -> int:
        return sum(point.near_s_chart_seam for point in self.points)


@dataclass(frozen=True, slots=True)
class ReducedRecoveryTrace:
    problem_id: str
    geometry_sha256: str
    seed_full_coordinates: tuple[float, float, float, float, float, float, float]
    rays: tuple[ReducedRecoveryRay, ReducedRecoveryRay]
    settings: ReducedRecoverySettings

    @property
    def returned(self) -> bool:
        return all(ray.returned for ray in self.rays)


@dataclass(frozen=True, slots=True)
class ReducedRefinementEvidence:
    divisors: tuple[int, ...]
    traces: tuple[ReducedRecoveryTrace, ...]
    overlaps_to_base: tuple[OverlapEvidence, ...]
    return_labels_stable: bool
    termination_labels_stable: bool
    physical_overlaps_stable: bool


@dataclass(frozen=True, slots=True)
class CrossChartOverlapEvidence:
    direct_sample_count: int
    reduced_sample_count: int
    reduced_seam_sample_count: int
    direct_covered_fraction: float
    reduced_seam_covered_fraction: float
    seed_physical_distance: float
    tolerance: float
    minimum_coverage: float = 0.8

    @property
    def identity_verified(self) -> bool:
        return (
            self.direct_covered_fraction >= self.minimum_coverage
            and self.reduced_seam_covered_fraction >= self.minimum_coverage
            and self.seed_physical_distance <= self.tolerance
        )


def trace_spherical_center_component(
    geometry: SpatialFourBarGeometry,
    full_seed: tuple[float, float, float, float, float, float, float] | Array,
    settings: ReducedRecoverySettings | None = None,
) -> ReducedRecoveryTrace:
    """Trace both reduced rays and lift/audit every accepted physical state."""

    policy = settings or ReducedRecoverySettings()
    reduced = ReducedSphericalCenterProblem(geometry)
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    full = np.asarray(full_seed, dtype=float).reshape(7)
    reduced_seed = full[np.asarray(reduced.reduced_coordinate_indices, dtype=int)]
    if float(np.linalg.norm(reduced.residual(reduced_seed))) > policy.residual_tolerance:
        raise ValueError("full seed does not satisfy the reduced spherical-center equations")
    lifted_seed = np.asarray(reduced.lift(reduced_seed).full_coordinates, dtype=float)
    if physical_state_distance(fast, full, lifted_seed).maximum > policy.return_physical_tolerance:
        raise ValueError("reduced seed lift does not reproduce the supplied physical state")
    violated = _violated_limit(reduced, lifted_seed)
    if violated is not None:
        raise ValueError(f"reduced seed violates physical limit for {violated}")
    tangent = np.asarray(
        branch_tangent(cast(ImplicitBranchProblem, reduced), reduced_seed),
        dtype=float,
    )
    pivot = int(np.argmax(np.abs(tangent)))
    if float(tangent[pivot]) < 0.0:
        tangent = -tangent
    rays = (
        _trace_reduced_ray(reduced, fast, independent, reduced_seed, tangent, 1, policy),
        _trace_reduced_ray(reduced, fast, independent, reduced_seed, tangent, -1, policy),
    )
    seed_tuple = tuple(float(value) for value in lifted_seed)
    return ReducedRecoveryTrace(
        problem_id=reduced.problem_id,
        geometry_sha256=geometry.geometry_sha256,
        seed_full_coordinates=(
            seed_tuple[0],
            seed_tuple[1],
            seed_tuple[2],
            seed_tuple[3],
            seed_tuple[4],
            seed_tuple[5],
            seed_tuple[6],
        ),
        rays=rays,
        settings=policy,
    )


def compare_reduced_trace_overlap(
    geometry: SpatialFourBarGeometry,
    left: ReducedRecoveryTrace,
    right: ReducedRecoveryTrace,
    *,
    tolerance: float = 1e-4,
    minimum_coverage: float = 0.8,
) -> OverlapEvidence:
    """Compare two reduced traces using reconstructed physical body states."""

    if not math.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("overlap tolerance must be finite and positive")
    if not math.isfinite(minimum_coverage) or not 0.0 < minimum_coverage <= 1.0:
        raise ValueError("minimum overlap coverage must lie in (0, 1]")
    if left.geometry_sha256 != geometry.geometry_sha256:
        raise ValueError("left reduced trace geometry identity mismatch")
    if right.geometry_sha256 != geometry.geometry_sha256:
        raise ValueError("right reduced trace geometry identity mismatch")
    fast = FastLoopProblem(geometry)
    left_all = _all_reduced_physical_points(left)
    right_all = _all_reduced_physical_points(right)
    return compare_physical_coordinate_sets(
        fast,
        tuple(item[1] for item in left_all),
        tuple(item[1] for item in right_all),
        tolerance=tolerance,
        minimum_coverage=minimum_coverage,
    )


def verify_reduced_reversal_overlap(
    geometry: SpatialFourBarGeometry,
    trace: ReducedRecoveryTrace,
    *,
    tolerance: float = 1e-4,
    minimum_coverage: float = 0.8,
) -> OverlapEvidence:
    """Verify that the two retained ray orientations recover one physical arc."""

    positive = replace(trace, rays=(trace.rays[0], trace.rays[0]))
    negative = replace(trace, rays=(trace.rays[1], trace.rays[1]))
    return compare_reduced_trace_overlap(
        geometry,
        positive,
        negative,
        tolerance=tolerance,
        minimum_coverage=minimum_coverage,
    )


def verify_full_reduced_chart_overlap(
    geometry: SpatialFourBarGeometry,
    direct: SF4ComponentTrace,
    reduced_trace: ReducedRecoveryTrace,
    *,
    tolerance: float = 0.1,
    minimum_coverage: float = 0.8,
) -> CrossChartOverlapEvidence:
    """Verify physical identity where the seven-coordinate and reduced charts overlap."""

    if not math.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("overlap tolerance must be finite and positive")
    if not math.isfinite(minimum_coverage) or not 0.0 < minimum_coverage <= 1.0:
        raise ValueError("minimum overlap coverage must lie in (0, 1]")
    if direct.geometry_sha256 != geometry.geometry_sha256:
        raise ValueError("direct trace geometry identity mismatch")
    if reduced_trace.geometry_sha256 != geometry.geometry_sha256:
        raise ValueError("reduced trace geometry identity mismatch")
    reduced = ReducedSphericalCenterProblem(geometry)
    fast = FastLoopProblem(geometry)
    indices = np.asarray(reduced.reduced_coordinate_indices, dtype=int)
    direct_all: tuple[ReducedPhysicalPoint, ...] = tuple(
        (
            tuple(float(value) for value in np.asarray(point.coordinates)[indices]),
            point.coordinates,
        )
        for ray in direct.rays
        for point in ray.points
    )
    reduced_all = _all_reduced_physical_points(reduced_trace)
    reduced_seam = tuple(
        (point.reduced_coordinates, point.full_coordinates)
        for ray in reduced_trace.rays
        for point in ray.points
        if point.near_s_chart_seam
    )
    if not direct_all or not reduced_all or not reduced_seam:
        raise ValueError("cross-chart verification requires direct and reduced seam samples")
    return CrossChartOverlapEvidence(
        direct_sample_count=len(direct_all),
        reduced_sample_count=len(reduced_all),
        reduced_seam_sample_count=len(reduced_seam),
        direct_covered_fraction=compare_physical_coordinate_sets(
            fast,
            tuple(item[1] for item in direct_all),
            tuple(item[1] for item in reduced_all),
            tolerance=tolerance,
            minimum_coverage=minimum_coverage,
        ).left_covered_fraction,
        reduced_seam_covered_fraction=compare_physical_coordinate_sets(
            fast,
            tuple(item[1] for item in reduced_seam),
            tuple(item[1] for item in direct_all),
            tolerance=tolerance,
            minimum_coverage=minimum_coverage,
        ).left_covered_fraction,
        seed_physical_distance=physical_state_distance(
            fast,
            direct_all[0][1],
            reduced_trace.seed_full_coordinates,
        ).maximum,
        tolerance=tolerance,
        minimum_coverage=minimum_coverage,
    )


def retrace_reduced_from_point(
    geometry: SpatialFourBarGeometry,
    trace: ReducedRecoveryTrace,
    *,
    ray_index: int,
    point_index: int,
    settings: ReducedRecoverySettings | None = None,
) -> ReducedRecoveryTrace:
    """Start the same reduced formulation from an audited lifted trace point."""

    if ray_index not in (0, 1):
        raise ValueError("ray_index must be 0 or 1")
    if trace.geometry_sha256 != geometry.geometry_sha256:
        raise ValueError("reduced trace geometry identity mismatch")
    point = trace.rays[ray_index].points[point_index]
    return trace_spherical_center_component(
        geometry,
        point.full_coordinates,
        settings or trace.settings,
    )


def run_reduced_refinement_schedule(
    geometry: SpatialFourBarGeometry,
    full_seed: tuple[float, float, float, float, float, float, float] | Array,
    settings: ReducedRecoverySettings,
    *,
    divisors: Sequence[int] = (1, 2, 4),
    overlap_tolerance: float = 0.1,
    minimum_overlap_coverage: float = 0.8,
) -> ReducedRefinementEvidence:
    """Retrace at h/h2/h4 and compare both labels and physical coverage."""

    parsed = tuple(int(value) for value in divisors)
    if not parsed or any(value <= 0 for value in parsed):
        raise ValueError("refinement divisors must be positive")
    if not math.isfinite(overlap_tolerance) or overlap_tolerance <= 0.0:
        raise ValueError("overlap tolerance must be finite and positive")
    if (
        not math.isfinite(minimum_overlap_coverage)
        or not 0.0 < minimum_overlap_coverage <= 1.0
    ):
        raise ValueError("minimum overlap coverage must lie in (0, 1]")
    traces = tuple(
        trace_spherical_center_component(
            geometry,
            full_seed,
            replace(
                settings,
                step_size=settings.step_size / divisor,
                maximum_steps_per_ray=settings.maximum_steps_per_ray * divisor,
            ),
        )
        for divisor in parsed
    )
    base = traces[0]
    overlaps = tuple(
        compare_reduced_trace_overlap(
            geometry,
            base,
            trace,
            tolerance=overlap_tolerance,
            minimum_coverage=minimum_overlap_coverage,
        )
        for trace in traces
    )
    return ReducedRefinementEvidence(
        divisors=parsed,
        traces=traces,
        overlaps_to_base=overlaps,
        return_labels_stable=len({trace.returned for trace in traces}) == 1,
        termination_labels_stable=(
            len(
                {
                    tuple(ray.termination for ray in trace.rays)
                    for trace in traces
                }
            )
            == 1
        ),
        physical_overlaps_stable=all(item.mutually_recovered for item in overlaps),
    )


def _trace_reduced_ray(
    reduced: ReducedSphericalCenterProblem,
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    seed: Array,
    seed_tangent: Array,
    direction: int,
    settings: ReducedRecoverySettings,
) -> ReducedRecoveryRay:
    current = seed.copy()
    tangent = seed_tangent.copy()
    seed_full = np.asarray(reduced.lift(seed).full_coordinates, dtype=float)
    points = [_audited_point(reduced, fast, independent, seed, 0.0, settings)]
    rejection_counts: dict[str, int] = {}
    arclength = 0.0
    previous_section = 0.0
    left_seed = False
    for _ in range(settings.maximum_steps_per_ray):
        step, next_tangent, rejected = take_branch_step(
            cast(ImplicitBranchProblem, reduced),
            current,
            tangent,
            direction * settings.step_size,
            s0=direction * arclength,
            max_reductions=settings.maximum_step_reductions,
        )
        for item in rejected:
            reason = item.rejection_reason or "unclassified"
            rejection_counts[reason] = rejection_counts.get(reason, 0) + 1
        if step is None or step.x is None:
            return _ray(
                direction,
                points,
                ReducedTermination.CORRECTOR_FAILURE,
                rejection_counts,
            )
        candidate = np.asarray(step.x, dtype=float)
        increment = float(
            np.linalg.norm(wrapped_delta(candidate, current, reduced.periodic_coordinates))
        )
        next_arclength = arclength + increment
        limit = _first_limit_crossing(reduced, current, candidate)
        if limit is not None:
            _, coordinate_index, coordinate_name, boundary = limit
            try:
                localized = _localize_full_coordinate(
                    reduced,
                    current,
                    candidate,
                    coordinate_index,
                    boundary,
                    settings,
                )
                localized_increment = float(
                    np.linalg.norm(
                        wrapped_delta(
                            localized,
                            current,
                            reduced.periodic_coordinates,
                        )
                    )
                )
                points.append(
                    _audited_point(
                        reduced,
                        fast,
                        independent,
                        localized,
                        arclength + localized_increment,
                        settings,
                    )
                )
            except ValueError:
                # The retained endpoint is the last independently audited point
                # inside the declared domain; the boundary remains an explicit
                # conservative bracket rather than an invented physical pose.
                pass
            return _ray(
                direction,
                points,
                ReducedTermination.PHYSICAL_LIMIT,
                rejection_counts,
                physical_limit_coordinate=coordinate_name,
                physical_limit_boundary=boundary,
            )
        try:
            point = _audited_point(
                reduced,
                fast,
                independent,
                candidate,
                next_arclength,
                settings,
            )
        except ValueError:
            return _ray(
                direction,
                points,
                ReducedTermination.INDEPENDENT_AUDIT_FAILED,
                rejection_counts,
            )
        candidate_full = np.asarray(point.full_coordinates, dtype=float)
        distance = physical_state_distance(fast, seed_full, candidate_full)
        if distance.maximum > 10.0 * settings.return_physical_tolerance:
            left_seed = True
        section = float(
            np.dot(
                seed_tangent,
                wrapped_delta(candidate, seed, reduced.periodic_coordinates),
            )
        )
        crossed_section = (
            abs(previous_section) > settings.section_tolerance
            and previous_section * section <= 0.0
        )
        if (
            left_seed
            and next_arclength >= settings.return_minimum_arclength
            and distance.maximum <= 0.2
            and crossed_section
        ):
            try:
                localized = _localize_seed_section(
                    reduced,
                    candidate,
                    seed,
                    seed_tangent,
                    settings,
                )
                localized_tangent = np.asarray(
                    branch_tangent(
                        cast(ImplicitBranchProblem, reduced),
                        localized,
                        previous=next_tangent,
                    ),
                    dtype=float,
                )
                localized_point = _audited_point(
                    reduced,
                    fast,
                    independent,
                    localized,
                    next_arclength,
                    settings,
                )
            except ValueError:
                localized = candidate
                localized_tangent = next_tangent
                localized_point = point
            localized_full = np.asarray(localized_point.full_coordinates, dtype=float)
            localized_distance = physical_state_distance(
                fast,
                seed_full,
                localized_full,
            ).maximum
            tangent_dot = abs(float(np.dot(seed_tangent, localized_tangent)))
            section_residual = abs(
                float(
                    np.dot(
                        seed_tangent,
                        wrapped_delta(localized, seed, reduced.periodic_coordinates),
                    )
                )
            )
            if (
                localized_distance <= settings.return_physical_tolerance
                and tangent_dot >= settings.return_tangent_dot_minimum
                and section_residual <= settings.section_tolerance
            ):
                points.extend((point, localized_point))
                return ReducedRecoveryRay(
                    direction=direction,
                    points=tuple(points),
                    termination=ReducedTermination.RETURNED_PHYSICAL,
                    returned=True,
                    rejection_reason_counts=tuple(sorted(rejection_counts.items())),
                    return_physical_distance=localized_distance,
                    return_tangent_dot=tangent_dot,
                    return_section_residual=section_residual,
                    physical_limit_coordinate=None,
                    physical_limit_boundary=None,
                )
        points.append(point)
        current = candidate
        tangent = np.asarray(next_tangent, dtype=float)
        arclength = next_arclength
        previous_section = section
    return _ray(direction, points, ReducedTermination.RAY_BUDGET, rejection_counts)


def _audited_point(
    reduced: ReducedSphericalCenterProblem,
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    coordinates: Array,
    arclength: float,
    settings: ReducedRecoverySettings,
) -> ReducedRecoveryPoint:
    lift = reduced.lift(coordinates)
    full = np.asarray(lift.full_coordinates, dtype=float)
    fast_residual = float(np.linalg.norm(fast.residual(full)))
    body_vector = independent.pose_vector_from_coordinates(full)
    audit = independent.error_report(body_vector)
    if (
        fast_residual > settings.residual_tolerance
        or audit.residual_norm > settings.residual_tolerance
        or audit.maximum_normalized_translation_error > settings.independent_tolerance
        or audit.maximum_angular_constraint_error > settings.independent_tolerance
        or not audit.revolute_orientation_hemisphere_ok
    ):
        raise ValueError("lifted reduced point failed the independent full-equation audit")
    spherical_pitch = full[reduced.spherical_slice.start + 1]
    reduced_values = tuple(float(value) for value in coordinates)
    full_values = tuple(float(value) for value in full)
    return ReducedRecoveryPoint(
        arclength=arclength,
        reduced_coordinates=(
            reduced_values[0],
            reduced_values[1],
            reduced_values[2],
            reduced_values[3],
        ),
        full_coordinates=(
            full_values[0],
            full_values[1],
            full_values[2],
            full_values[3],
            full_values[4],
            full_values[5],
            full_values[6],
        ),
        fast_residual_norm=fast_residual,
        independent_residual_norm=audit.residual_norm,
        maximum_independent_translation=audit.maximum_normalized_translation_error,
        maximum_independent_angular_error=audit.maximum_angular_constraint_error,
        orientation_reconstruction_error_rad=lift.orientation_reconstruction_error_rad,
        near_s_chart_seam=(
            abs(math.cos(float(spherical_pitch)))
            < settings.chart_seam_abs_cos_pitch
        ),
    )


def _localize_seed_section(
    reduced: ReducedSphericalCenterProblem,
    start: Array,
    seed: Array,
    seed_tangent: Array,
    settings: ReducedRecoverySettings,
) -> Array:
    coordinates = np.asarray(start, dtype=float).copy()
    for _ in range(25):
        section = float(
            np.dot(
                seed_tangent,
                wrapped_delta(coordinates, seed, reduced.periodic_coordinates),
            )
        )
        residual = np.concatenate((reduced.residual(coordinates), (section,)))
        if float(np.linalg.norm(residual)) <= settings.section_tolerance:
            return np.asarray(
                wrap_state(coordinates, reduced.periodic_coordinates),
                dtype=float,
            )
        augmented = np.vstack((reduced.jacobian(coordinates), seed_tangent))
        correction = np.asarray(
            np.linalg.lstsq(augmented, -residual, rcond=None)[0],
            dtype=float,
        )
        coordinates = np.asarray(
            wrap_state(coordinates + correction, reduced.periodic_coordinates),
            dtype=float,
        )
    raise ValueError("reduced seed-section localization exhausted its Newton budget")


def _violated_limit(
    reduced: ReducedSphericalCenterProblem,
    full_coordinates: Array,
) -> str | None:
    specifications = tuple(
        coordinate
        for joint in reduced.geometry.joints
        for coordinate in joint.coordinates
    )
    for index, specification in enumerate(specifications):
        limit = specification.physical_limit
        if limit is None:
            continue
        value = float(full_coordinates[index])
        if value < limit.lower - 1e-10 or value > limit.upper + 1e-10:
            return specification.name
    return None


def _first_limit_crossing(
    reduced: ReducedSphericalCenterProblem,
    left: Array,
    right: Array,
) -> tuple[float, int, str, float] | None:
    left_full = np.asarray(reduced.lift(left).full_coordinates, dtype=float)
    right_full = np.asarray(reduced.lift(right).full_coordinates, dtype=float)
    specifications = tuple(
        coordinate
        for joint in reduced.geometry.joints
        for coordinate in joint.coordinates
    )
    candidates: list[tuple[float, int, str, float]] = []
    for index, specification in enumerate(specifications):
        limit = specification.physical_limit
        if limit is None:
            continue
        left_value = float(left_full[index])
        right_value = float(right_full[index])
        for boundary, outside_sign in ((limit.lower, -1.0), (limit.upper, 1.0)):
            left_offset = left_value - boundary
            right_offset = right_value - boundary
            crossed = left_offset * right_offset < 0.0
            reached = right_offset == 0.0 and left_offset != 0.0
            departed_outward = left_offset == 0.0 and outside_sign * right_offset > 0.0
            if crossed or reached or departed_outward:
                denominator = abs(left_offset) + abs(right_offset)
                fraction = 0.0 if denominator == 0.0 else abs(left_offset) / denominator
                candidates.append((fraction, index, specification.name, boundary))
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])


def _localize_full_coordinate(
    reduced: ReducedSphericalCenterProblem,
    left: Array,
    right: Array,
    coordinate_index: int,
    boundary: float,
    settings: ReducedRecoverySettings,
) -> Array:
    left_full = np.asarray(reduced.lift(left).full_coordinates, dtype=float)
    right_full = np.asarray(reduced.lift(right).full_coordinates, dtype=float)
    denominator = float(right_full[coordinate_index] - left_full[coordinate_index])
    fraction = (
        0.5
        if denominator == 0.0
        else (boundary - float(left_full[coordinate_index])) / denominator
    )
    coordinates = np.asarray(
        wrap_state(
            left + float(np.clip(fraction, 0.0, 1.0)) * (right - left),
            reduced.periodic_coordinates,
        ),
        dtype=float,
    )
    step = 1e-7
    for _ in range(25):
        full = np.asarray(reduced.lift(coordinates).full_coordinates, dtype=float)
        boundary_residual = _angle_delta(float(full[coordinate_index]), boundary)
        residual = np.concatenate(
            (reduced.residual(coordinates), (boundary_residual,))
        )
        if float(np.linalg.norm(residual)) <= settings.section_tolerance:
            return coordinates
        gradient = np.empty(4, dtype=float)
        for axis in range(4):
            plus = coordinates.copy()
            minus = coordinates.copy()
            plus[axis] += step
            minus[axis] -= step
            plus_value = float(reduced.lift(plus).full_coordinates[coordinate_index])
            minus_value = float(reduced.lift(minus).full_coordinates[coordinate_index])
            gradient[axis] = _angle_delta(plus_value, minus_value) / (2.0 * step)
        augmented = np.vstack((reduced.jacobian(coordinates), gradient))
        correction = np.asarray(
            np.linalg.lstsq(augmented, -residual, rcond=None)[0],
            dtype=float,
        )
        coordinates = np.asarray(
            wrap_state(coordinates + correction, reduced.periodic_coordinates),
            dtype=float,
        )
    raise ValueError("physical-limit localization exhausted its Newton budget")


def _angle_delta(left: float, right: float) -> float:
    return math.atan2(math.sin(left - right), math.cos(left - right))


def _all_reduced_physical_points(
    trace: ReducedRecoveryTrace,
) -> tuple[ReducedPhysicalPoint, ...]:
    return tuple(
        (point.reduced_coordinates, point.full_coordinates)
        for ray in trace.rays
        for point in ray.points
    )


def _ray(
    direction: int,
    points: list[ReducedRecoveryPoint],
    termination: ReducedTermination,
    rejection_counts: dict[str, int],
    *,
    physical_limit_coordinate: str | None = None,
    physical_limit_boundary: float | None = None,
) -> ReducedRecoveryRay:
    return ReducedRecoveryRay(
        direction=direction,
        points=tuple(points),
        termination=termination,
        returned=False,
        rejection_reason_counts=tuple(sorted(rejection_counts.items())),
        return_physical_distance=None,
        return_tangent_dot=None,
        return_section_residual=None,
        physical_limit_coordinate=physical_limit_coordinate,
        physical_limit_boundary=physical_limit_boundary,
    )


__all__ = [
    "CrossChartOverlapEvidence",
    "ReducedRecoveryPoint",
    "ReducedRecoveryRay",
    "ReducedRecoverySettings",
    "ReducedRecoveryTrace",
    "ReducedRefinementEvidence",
    "ReducedTermination",
    "compare_reduced_trace_overlap",
    "retrace_reduced_from_point",
    "run_reduced_refinement_schedule",
    "trace_spherical_center_component",
    "verify_full_reduced_chart_overlap",
    "verify_reduced_reversal_overlap",
]
