"""Analytic four-bar chart in physical order (l1, l2, l3, r)."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite, ulp
from typing import Literal

from ..planar3r import DEFAULT_TOL, Planar3R, RadialInterval

SCHEMA_VERSION = "planar_parameter_atlas_v1"
Normalized = tuple[float, float, float, float]
Contrasts = tuple[float, float, float]
AssemblyClass = Literal["interior", "assembly-boundary", "degenerate-ground", "non-assemblable"]
GrashofClass = Literal["grashof", "non-grashof", "change-point", "not-applicable"]
CoverageClass = Literal["incomplete", "full-boundary", "full-strict"]


def _lengths(l1: float, l2: float, l3: float, r: float) -> tuple[Normalized, float]:
    if any(not isfinite(link) or link <= 0.0 for link in (l1, l2, l3)):
        raise ValueError("l1, l2, and l3 must be finite and positive")
    if not isfinite(r) or r < 0.0:
        raise ValueError("r must be finite and nonnegative")
    lengths = (l1, l2, l3, 0.0 if r == 0.0 else r)
    perimeter = sum(lengths)
    if not isfinite(perimeter):
        raise ValueError("the perimeter must be finite")
    return lengths, perimeter


def _normalized(lengths: Normalized, perimeter: float) -> Normalized:
    l1, l2, l3, r = lengths
    return (l1 / perimeter, l2 / perimeter, l3 / perimeter, r / perimeter)


def normalize_lengths(l1: float, l2: float, l3: float, r: float) -> Normalized:
    """Divide the ordered physical lengths and virtual ground by their perimeter."""
    lengths, perimeter = _lengths(l1, l2, l3, r)
    return _normalized(lengths, perimeter)


def to_contrasts(x: Normalized) -> Contrasts:
    """Map a point in the closed normalized simplex to the three pair contrasts."""
    if any(not isfinite(value) or value < 0.0 for value in x) or not isclose(
        sum(x), 1.0, rel_tol=0.0, abs_tol=DEFAULT_TOL
    ):
        raise ValueError("normalized coordinates must be nonnegative and sum to one")
    x1, x2, x3, x4 = x
    return ((x1 + x2) - (x3 + x4), (x1 + x3) - (x2 + x4), (x1 + x4) - (x2 + x3))


def from_contrasts(uvw: Contrasts) -> Normalized:
    """Invert the chart on the closed simplex, including non-assemblable points."""
    u, v, w = uvw
    if not all(isfinite(value) and abs(value) <= 1.0 + DEFAULT_TOL for value in uvw):
        raise ValueError("contrasts must be finite and map into the normalized simplex")
    x1 = (1 + u + v + w) / 4
    x2 = (1 + u - v - w) / 4
    x3 = (1 - u + v - w) / 4
    x4 = (1 - u - v + w) / 4
    minimum = min(x1, x2, x3, x4)
    if minimum < -DEFAULT_TOL:
        raise ValueError("contrasts must map into the normalized simplex")
    if minimum >= 0.0:
        return (x1, x2, x3, x4)
    # Project tiny negative roundoff at a simplex face back onto the simplex.
    a, b, c, d = (max(value, 0.0) for value in (x1, x2, x3, x4))
    return _normalized((a, b, c, d), a + b + c + d)


@dataclass(frozen=True, slots=True)
class PlanarPoint:
    l1: float
    l2: float
    l3: float
    r: float
    perimeter: float
    normalized: Normalized
    contrasts: Contrasts
    assembly_class: AssemblyClass
    grashof_class: GrashofClass
    terminal_coverage: CoverageClass
    continuous_nonsingular_traversal: bool
    assembly_boundary: bool
    degenerate_ground: bool
    contrast_boundary_planes: tuple[str, ...]
    inner_wrist_boundary: bool
    outer_wrist_boundary: bool
    tol: float
    schema_version: str = SCHEMA_VERSION


def classify_planar(
    l1: float, l2: float, l3: float, r: float, *, tol: float = DEFAULT_TOL
) -> PlanarPoint:
    """Classify assembly, Grashof behavior, and designated terminal coverage.

    Equality bands have half-width `tol` in chart/margin coordinates, or
    `tol * perimeter` in physical wrist distances. Full-boundary includes
    heading reachability on either wrist boundary to that tolerance.
    """
    if not isfinite(tol) or not 0.0 <= tol < 1.0:
        raise ValueError("tol must be finite and in [0, 1)")
    lengths, perimeter = _lengths(l1, l2, l3, r)
    r = lengths[3]
    x = _normalized(lengths, perimeter)
    uvw = to_contrasts(x)
    assembly_margin = 1.0 - 2.0 * max(x)
    assembly_boundary = abs(assembly_margin) <= tol
    degenerate_ground = r == 0.0
    assembly: AssemblyClass
    if assembly_margin < -tol:
        assembly = "non-assemblable"
    elif assembly_boundary:
        assembly = "assembly-boundary"
    elif degenerate_ground:
        assembly = "degenerate-ground"
    else:
        assembly = "interior"

    planes = tuple(name for name, value in zip("uvw", uvw) if abs(value) <= tol)
    grashof: GrashofClass
    if degenerate_ground or assembly == "non-assemblable":
        grashof = "not-applicable"
    elif planes:
        grashof = "change-point"
    else:
        grashof = "grashof" if sum(value < 0.0 for value in uvw) % 2 else "non-grashof"

    # The wrist annulus applies at r=0 as well as at positive ground lengths.
    robot = Planar3R(l1, l2, l3)
    wrist_min, wrist_max = robot.wrist_distance_bounds(r)
    inner_margin = wrist_min - robot.two_link_inner_radius
    outer_margin = robot.two_link_outer_radius - wrist_max
    physical_tol = tol * perimeter
    margin = min(inner_margin, outer_margin)
    coverage: CoverageClass
    if assembly == "non-assemblable" or margin < -physical_tol:
        coverage = "incomplete"
    elif margin > physical_tol:
        coverage = "full-strict"
    else:
        coverage = "full-boundary"
    # Strict wrist margins keep the wrist nonzero and the elbow away from both
    # collinear configurations. Either elbow branch is smooth for the whole
    # heading circle in joint-angle space modulo 2*pi, including at the origin.
    return PlanarPoint(
        l1=l1,
        l2=l2,
        l3=l3,
        r=r,
        perimeter=perimeter,
        normalized=x,
        contrasts=uvw,
        assembly_class=assembly,
        grashof_class=grashof,
        terminal_coverage=coverage,
        continuous_nonsingular_traversal=coverage == "full-strict",
        assembly_boundary=assembly_boundary,
        degenerate_ground=degenerate_ground,
        contrast_boundary_planes=planes,
        inner_wrist_boundary=abs(inner_margin) <= physical_tol,
        outer_wrist_boundary=abs(outer_margin) <= physical_tol,
        tol=tol,
    )


@dataclass(frozen=True, slots=True)
class TrajectoryPoint:
    t: float
    point: PlanarPoint


@dataclass(frozen=True, slots=True)
class CoverageInterval:
    """Closed radial component and its image in the affine path parameter."""

    r: RadialInterval
    t: tuple[float, float]
    zero_width: bool


@dataclass(frozen=True, slots=True)
class FixedArmTrajectory:
    reachable_r: RadialInterval
    full_coverage: tuple[CoverageInterval, ...]
    samples: tuple[TrajectoryPoint, ...]


def fixed_arm_trajectory(
    l1: float, l2: float, l3: float, *, samples: int = 101, tol: float = DEFAULT_TOL
) -> FixedArmTrajectory:
    """Sample from the origin to maximum reach, retaining analytic event radii."""
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 2:
        raise ValueError("samples must be an integer of at least two")
    _, arm_length = _lengths(l1, l2, l3, 0.0)
    _lengths(l1, l2, l3, arm_length)
    robot = Planar3R(l1, l2, l3)
    reachable = robot.reachable_radial_interval()
    radii = {arm_length * (i / (samples - 1)) for i in range(samples)}
    radii.update(reachable)

    # Add the positive-radius chart-plane crossings, including an inner wrist
    # tangency when equal proximal links make the two radial branches meet.
    radii.update(r for r in (l1 + l2 - l3, l1 + l3 - l2, l2 + l3 - l1) if r >= 0.0)

    # Use a roundoff allowance only for interval endpoints, so the point
    # classification tolerance does not grow the analytic radial components.
    intervals = []
    for start, end in robot.dexterous_radial_intervals(tol=2 * ulp(arm_length)):
        if end < start:
            start = end = end + (start - end) / 2
        radii.update((start, end))
        intervals.append(
            CoverageInterval(
                (start, end),
                (start / (arm_length + start), end / (arm_length + end)),
                start == end,
            )
        )
    points = tuple(
        TrajectoryPoint(r / (arm_length + r), classify_planar(l1, l2, l3, r, tol=tol))
        for r in sorted(radii)
    )
    return FixedArmTrajectory(reachable, tuple(intervals), points)
