"""Exact two-stop pointing predicates for Family A (URU).

Only physical joints 1 (shoulder yaw) and 3 (elbow) are restricted here.
Joints 2, 4 and 5 remain unrestricted.  Input angle intervals are closed,
lifted intervals in radians; their turns are meaningful and are not wrapped
before validation.

The module uses finite direction probes only to construct positive and
negative witnesses after the analytical containment test.  A failed probe is
never used as a set certificate.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import (
    acos,
    asin,
    atan2,
    ceil,
    cos,
    floor,
    hypot,
    isfinite,
    pi,
    sin,
    sqrt,
    tau,
)
from typing import Any, Literal, TypeAlias, cast

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .source import fk

Vector = NDArray[np.float64]
Lengths: TypeAlias = tuple[float, float, float]
AngleBounds: TypeAlias = tuple[float, float]
PointDecision = Literal["YES", "NO", "UNKNOWN"]
SetDecision = Literal["FULL", "PARTIAL", "NONE", "UNKNOWN"]


@dataclass(frozen=True, order=True)
class ClosedInterval:
    """A finite, ordered, inclusive real interval."""

    low: float
    high: float

    def __post_init__(self) -> None:
        if not isfinite(self.low) or not isfinite(self.high) or self.low > self.high:
            raise ValueError("Expected a finite, ordered, closed interval")


@dataclass(frozen=True)
class CircularSet:
    """Closed arcs in the canonical phase range ``[0, 2*pi]``."""

    arcs: tuple[ClosedInterval, ...]
    full: bool = False

    def contains(self, angle: float) -> bool:
        if self.full:
            return True
        phase = angle % tau
        return any(arc.low <= phase <= arc.high for arc in self.arcs) or (
            phase == 0.0 and any(arc.high == tau for arc in self.arcs)
        )


@dataclass(frozen=True)
class BearingRequirement:
    """Bearings of nonzero points in the target's projected wrist disk."""

    kind: Literal["empty", "singleton", "arc", "semicircle", "full"]
    arcs: tuple[ClosedInterval, ...]
    center: float | None = None
    half_width: float | None = None


@dataclass(frozen=True)
class DirectionResult:
    decision: PointDecision
    method: str
    wrist: tuple[float, float, float]
    wrist_radius: float
    wrist_bearing: float | None
    radial_intervals: tuple[ClosedInterval, ...]
    yaw_arcs: tuple[ClosedInterval, ...]
    q: tuple[float, float, float, float, float] | None = None
    position_residual: float | None = None
    direction_residual: float | None = None


@dataclass(frozen=True)
class SphereResult:
    kind: SetDecision
    method: str
    radial_requirement: ClosedInterval
    radial_intervals: tuple[ClosedInterval, ...]
    bearing_requirement: BearingRequirement
    yaw_arcs: tuple[ClosedInterval, ...]
    radial_contained: bool
    bearings_contained: bool
    feasible_direction: tuple[float, float, float] | None = None
    excluded_direction: tuple[float, float, float] | None = None


def _raw_components(domain: object) -> object:
    """Unwrap the common domain/profile containers without importing limits.py."""
    if hasattr(domain, "source_domain"):
        domain = cast(Any, domain).source_domain()
    if hasattr(domain, "domain"):
        domain = cast(Any, domain).domain
    name = type(domain).__name__
    if name == "Unrestricted" or getattr(domain, "unrestricted", False):
        return ((0.0, tau),)
    if name == "LockedAngle" or hasattr(domain, "value") and not hasattr(domain, "low"):
        value = float(cast(Any, domain).value)
        return ((value, value),)
    for attribute in ("intervals", "components"):
        if hasattr(domain, attribute):
            return getattr(domain, attribute)
    if hasattr(domain, "lower") and hasattr(domain, "upper"):
        candidate = cast(Any, domain)
        return ((float(candidate.lower), float(candidate.upper)),)
    if hasattr(domain, "low") and hasattr(domain, "high"):
        candidate = cast(Any, domain)
        return ((float(candidate.low), float(candidate.high)),)
    return domain


def closed_intervals(domain: object) -> tuple[ClosedInterval, ...]:
    """Coerce one interval or an interval union while preserving lifted turns."""
    raw = _raw_components(domain)
    if isinstance(raw, ClosedInterval):
        return (raw,)
    if isinstance(raw, (tuple, list)) and len(raw) == 2 and all(
        isinstance(value, (int, float)) for value in raw
    ):
        return (ClosedInterval(float(raw[0]), float(raw[1])),)
    try:
        values: Iterable[object] = raw  # type: ignore[assignment]
        components = tuple(values)
    except TypeError as error:
        raise ValueError("Expected a closed lifted interval or interval union") from error
    if not components:
        raise ValueError("An angle domain must contain at least one component")
    result: list[ClosedInterval] = []
    for component in components:
        if isinstance(component, ClosedInterval):
            result.append(component)
        elif hasattr(component, "lower") and hasattr(component, "upper"):
            candidate = cast(Any, component)
            result.append(ClosedInterval(float(candidate.lower), float(candidate.upper)))
        elif hasattr(component, "low") and hasattr(component, "high"):
            candidate = cast(Any, component)
            result.append(ClosedInterval(float(candidate.low), float(candidate.high)))
        else:
            try:
                pair = tuple(cast(Iterable[object], component))
            except TypeError as error:
                raise ValueError("Expected a two-value interval component") from error
            if len(pair) != 2:
                raise ValueError("Expected a two-value interval component")
            result.append(ClosedInterval(float(cast(float, pair[0])),
                                         float(cast(float, pair[1]))))
    return tuple(result)


def _validate_geometry(lengths: Lengths, target: ArrayLike) -> tuple[Lengths, Vector, float]:
    if len(lengths) != 3 or not all(isfinite(value) for value in lengths):
        raise ValueError("Expected three finite lengths")
    a, b, c = lengths
    if a <= 0 or b <= 0 or c < 0:
        raise ValueError("Expected a,b > 0 and c >= 0")
    point = np.asarray(target, dtype=np.float64)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected a finite Cartesian target")
    scale = max(a, b, c, float(np.max(np.abs(point))), 1.0)
    return lengths, point, scale


def _merge_linear(intervals: Iterable[ClosedInterval]) -> tuple[ClosedInterval, ...]:
    ordered = sorted(intervals)
    if not ordered:
        return ()
    merged = [ordered[0]]
    for interval in ordered[1:]:
        previous = merged[-1]
        if interval.low <= previous.high:
            merged[-1] = ClosedInterval(previous.low, max(previous.high, interval.high))
        else:
            merged.append(interval)
    return tuple(merged)


def _contains_multiple(low: float, high: float, offset: float, period: float = tau) -> bool:
    return ceil((low - offset) / period) <= floor((high - offset) / period)


def elbow_radius_intervals(
    a: float, b: float, elbow_domain: object
) -> tuple[ClosedInterval, ...]:
    """Map a union of physical elbow intervals to its exact radial image."""
    if not isfinite(a) or not isfinite(b) or a <= 0 or b <= 0:
        raise ValueError("Expected finite positive proximal lengths")
    images: list[ClosedInterval] = []
    for interval in closed_intervals(elbow_domain):
        low, high = interval.low, interval.high
        if high - low >= tau:
            images.append(ClosedInterval(abs(a - b), a + b))
            continue

        # ``1 + cos(q3)`` rounds to zero through a finite neighborhood of a
        # folded equal-link arm.  The half-angle form retains that nonzero
        # radial image and is equally valid away from the fold.
        def radius(angle: float) -> float:
            phase = math.remainder(angle, tau)
            if phase == 0.0:
                return a + b
            if abs(phase) == pi:
                return abs(a - b)
            transverse = 2.0 * sqrt(a * b) * abs(cos(angle / 2.0))
            return hypot(a - b, transverse)

        values = [radius(low), radius(high)]
        if _contains_multiple(low, high, 0.0):
            values.append(a + b)
        if _contains_multiple(low, high, pi):
            values.append(abs(a - b))
        lower, upper = min(values), max(values)
        exact_fold = _contains_multiple(low, high, pi)
        exact_extension = _contains_multiple(low, high, 0.0)
        if low != high or not (exact_fold or exact_extension):
            if not exact_fold:
                lower = max(0.0, math.nextafter(lower, -math.inf))
            if not exact_extension:
                upper = math.nextafter(upper, math.inf)
        images.append(ClosedInterval(lower, upper))
    return _merge_linear(images)


def _split_periodic_arc(start: float, width: float) -> tuple[ClosedInterval, ...]:
    if width >= tau:
        return (ClosedInterval(0.0, tau),)
    phase = start % tau
    end = phase + width
    if end <= tau:
        return (ClosedInterval(phase, end),)
    return (ClosedInterval(0.0, end - tau), ClosedInterval(phase, tau))


def yaw_bearing_set(yaw_domain: object) -> CircularSet:
    """Return ``(I1 union (I1+pi)) mod 2*pi`` as closed arcs."""
    intervals = closed_intervals(yaw_domain)
    if any(interval.high - interval.low >= pi for interval in intervals):
        return CircularSet((ClosedInterval(0.0, tau),), full=True)
    arcs = [
        arc
        for interval in intervals
        for shift in (0.0, pi)
        for arc in _split_periodic_arc(interval.low + shift, interval.high - interval.low)
    ]
    merged = _merge_linear(arcs)
    if merged and merged[0].low == 0.0 and merged[-1].high == tau:
        # Join through the periodic seam for containment checks.  Keep the
        # split representation but detect a full cover below.
        covered = sum(arc.high - arc.low for arc in merged)
        if covered >= tau:
            return CircularSet((ClosedInterval(0.0, tau),), full=True)
    return CircularSet(merged)


def _linear_subset(required: ClosedInterval, available: tuple[ClosedInterval, ...]) -> bool:
    cursor = required.low
    for interval in available:
        if interval.high < cursor:
            continue
        if interval.low > cursor:
            return False
        cursor = max(cursor, interval.high)
        if cursor >= required.high:
            return True
    return False


def _linear_intersects(required: ClosedInterval, available: tuple[ClosedInterval, ...]) -> bool:
    return any(max(required.low, interval.low) <= min(required.high, interval.high)
               for interval in available)


def _periodic_arcs(center: float, half_width: float) -> tuple[ClosedInterval, ...]:
    if half_width >= pi:
        return (ClosedInterval(0.0, tau),)
    return _split_periodic_arc(center - half_width, 2 * half_width)


def bearing_requirement(target: ArrayLike, c: float) -> BearingRequirement:
    point = np.asarray(target, dtype=np.float64)
    r = hypot(float(point[0]), float(point[1]))
    if r == 0.0 and c == 0.0:
        return BearingRequirement("empty", ())
    if r < c:
        return BearingRequirement("full", (ClosedInterval(0.0, tau),))
    center = atan2(float(point[1]), float(point[0]))
    if r == c and c > 0.0:
        return BearingRequirement("semicircle", _periodic_arcs(center, pi / 2), center, pi / 2)
    half_width = asin(c / r) if c else 0.0
    kind: Literal["singleton", "arc"] = "singleton" if half_width == 0.0 else "arc"
    return BearingRequirement(kind, _periodic_arcs(center, half_width), center, half_width)


def _arcs_subset(required: BearingRequirement, available: CircularSet) -> bool:
    if required.kind == "empty" or available.full:
        return True
    if required.kind == "full":
        return available.full
    return all(_linear_subset(arc, available.arcs) for arc in required.arcs)


def _arcs_intersect(required: BearingRequirement, available: CircularSet) -> bool:
    if required.kind == "empty":
        return False
    if available.full:
        return True
    if any(_linear_intersects(arc, available.arcs) for arc in required.arcs):
        return True
    required_touches_seam = any(
        arc.low == 0.0 or arc.high == tau for arc in required.arcs
    )
    available_touches_seam = any(
        arc.low == 0.0 or arc.high == tau for arc in available.arcs
    )
    return required_touches_seam and available_touches_seam


def _exact_wrist_gaps(
    lengths: Lengths, point: Vector, direction: Vector
) -> tuple[Fraction, Fraction] | None:
    """Signed inner/outer squared gaps for an exact-unit authored decimal direction."""
    authored = tuple(Fraction(str(float(value))) for value in direction)
    if sum(value * value for value in authored) != 1:
        return None
    first, second, terminal = (Fraction(str(value)) for value in lengths)
    squared = sum(
        (
            (Fraction(str(float(x))) - terminal * d) ** 2
            for x, d in zip(point, authored, strict=True)
        ),
        Fraction(),
    )
    return squared - (first - second) ** 2, (first + second) ** 2 - squared


def _elbow_sincos(gaps: tuple[Fraction, Fraction]) -> tuple[float, float]:
    """Positive elbow sheet from nonnegative gaps, with zeros only at contact."""
    inner, outer = gaps
    total = inner + outer
    return (
        2.0 * sqrt(float(inner / total)) * sqrt(float(outer / total)),
        float((inner - outer) / total),
    )


def _radial_bounds(
    lengths: Lengths, radial: tuple[ClosedInterval, ...]
) -> tuple[tuple[Fraction, Fraction], ...]:
    """Recover authored shell extrema without moving general trigonometric bounds.

    A component can touch just one ideal endpoint, or reduce to that endpoint
    for a locked joint. Outward-rounded trigonometric images remain numerical
    enclosures. Clip them to the exact physical shell before comparing.
    """
    a, b, _ = lengths
    first, second = Fraction(str(a)), Fraction(str(b))
    inner, outer = abs(first - second), first + second
    result = []
    for interval in radial:
        low = inner if interval.low <= abs(a - b) else Fraction(interval.low)
        high = outer if interval.high >= a + b else Fraction(interval.high)
        if interval.low == interval.high:
            if interval.low == abs(a - b):
                high = inner
            elif interval.low == a + b:
                low = outer
        result.append((low, high))
    return tuple(result)


def _has_angle(elbow: tuple[ClosedInterval, ...], value: float) -> bool:
    """Exact contact requires the physical extremum even if its radius rounded in."""
    return any(_contains_multiple(item.low, item.high, value) for item in elbow)


def _radial_tests(
    lengths: Lengths,
    point: Vector,
    radial: tuple[ClosedInterval, ...],
    elbow: tuple[ClosedInterval, ...],
) -> tuple[bool, bool]:
    """Compare [abs(rho-c), rho+c] to the merged wrist image before rounding.

    Containment needs a single connected interval. For overlap the target
    must satisfy max(0, L-c, c-U) <= rho <= U+c for at least one interval.
    """
    first, second, terminal = (Fraction(str(value)) for value in lengths)
    squared = sum((Fraction(str(float(x))) ** 2 for x in point), Fraction())
    intersects = False
    for low, high in _radial_bounds(lengths, radial):
        outer_ok = terminal <= high and squared <= (high - terminal) ** 2
        inner_ok = squared >= (terminal + low) ** 2 or (
            terminal >= low and squared <= (terminal - low) ** 2
        )
        # An outward trigonometric enclosure can meet the ideal endpoint
        # even if the physical angle interval stops just short of it.
        if high == first + second and squared == (high - terminal) ** 2:
            outer_ok = outer_ok and _has_angle(elbow, 0.0)
        if low == abs(first - second) and squared in (
            (terminal + low) ** 2, (terminal - low) ** 2
        ):
            inner_ok = inner_ok and _has_angle(elbow, pi)
        if outer_ok and inner_ok:
            return True, True
        lower = max(Fraction(), low - terminal, terminal - high)
        if lower**2 <= squared <= (high + terminal) ** 2:
            intersects = True
    return False, intersects


def _find_lift(angle: float, intervals: tuple[ClosedInterval, ...]) -> float | None:
    for interval in intervals:
        low_turn = ceil((interval.low - angle) / tau)
        high_turn = floor((interval.high - angle) / tau)
        if low_turn <= high_turn:
            return angle + tau * low_turn
    return None


def _rotation_z(angle: float) -> Vector:
    c, s = cos(angle), sin(angle)
    return np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))


def _rotation_y(angle: float) -> Vector:
    c, s = cos(angle), sin(angle)
    return np.array(((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)))


def _construct_pose(
    lengths: Lengths,
    target: Vector,
    pointing: Vector,
    wrist: Vector,
    yaw: tuple[ClosedInterval, ...],
    elbow: tuple[ClosedInterval, ...],
    gaps: tuple[Fraction, Fraction] | None,
) -> tuple[tuple[float, float, float, float, float], float, float] | None:
    a, b, _ = lengths
    horizontal = hypot(float(wrist[0]), float(wrist[1]))
    radius = float(np.linalg.norm(wrist))
    if horizontal == 0.0:
        q1_candidates = [(interval.low, 0.0) for interval in yaw]
    else:
        phase = atan2(float(wrist[1]), float(wrist[0]))
        q1_candidates = []
        for angle, signed_horizontal in ((phase, horizontal), (phase + pi, -horizontal)):
            lifted = _find_lift(angle, yaw)
            if lifted is not None:
                q1_candidates.append((lifted, signed_horizontal))
    if gaps is None:
        cosine = (radius * radius - a * a - b * b) / (2 * a * b)
        cosine = max(-1.0, min(1.0, cosine))
        principal = acos(cosine)
    else:
        sine, cosine = _elbow_sincos(gaps)
        principal = atan2(sine, cosine)
    q3_candidates: list[float] = []
    for angle in (principal, -principal):
        lifted = _find_lift(angle, elbow)
        if lifted is not None and not any(abs(lifted - old) <= 2e-15 for old in q3_candidates):
            q3_candidates.append(lifted)
    for interval in elbow:
        for endpoint in (interval.low, interval.high):
            if abs(cos(endpoint) - cosine) <= 8e-15 and not any(
                abs(endpoint - old) <= 2e-15 for old in q3_candidates
            ):
                q3_candidates.append(endpoint)
    for q1, signed_horizontal in q1_candidates:
        for q3 in q3_candidates:
            q2 = atan2(-float(wrist[2]), signed_horizontal) - atan2(
                b * sin(q3), a + b * cos(q3)
            )
            proximal = _rotation_z(q1) @ _rotation_y(q2 + q3)
            local = proximal.T @ pointing
            q4 = atan2(float(local[1]), float(local[0]))
            q5 = atan2(-float(local[2]), hypot(float(local[0]), float(local[1])))
            angles = (q1, q2, q3, q4, q5)
            pose = fk("A", lengths, angles)
            position_error = float(np.linalg.norm(pose.position - target))
            direction_error = float(np.linalg.norm(pose.direction - pointing))
            scale = max(*lengths, float(np.linalg.norm(target)), 1.0)
            if position_error <= 2e-11 * scale and direction_error <= 2e-11:
                return angles, position_error, direction_error
    return None


def direction(
    lengths: Lengths,
    target: ArrayLike,
    pointing: ArrayLike,
    yaw_domain: object,
    elbow_domain: object,
) -> DirectionResult:
    """Decide one direction under physical q1 and q3 interval unions."""
    lengths, point, _ = _validate_geometry(lengths, target)
    vector = np.asarray(pointing, dtype=np.float64)
    if vector.shape != (3,) or not np.isfinite(vector).all():
        raise ValueError("Expected a finite unit direction")
    norm = float(np.linalg.norm(vector))
    if abs(norm - 1.0) > 2e-12:
        raise ValueError("Expected a unit direction")
    vector = vector / norm
    a, b, c = lengths
    yaw = closed_intervals(yaw_domain)
    elbow = closed_intervals(elbow_domain)
    radial = elbow_radius_intervals(a, b, elbow)
    bearings = yaw_bearing_set(yaw)
    wrist = point - c * vector
    radius = float(np.linalg.norm(wrist))
    horizontal = hypot(float(wrist[0]), float(wrist[1]))
    bearing = None if horizontal == 0.0 else atan2(float(wrist[1]), float(wrist[0]))
    radius_ok = any(interval.low <= radius <= interval.high for interval in radial)
    bearing_ok = horizontal == 0.0 or bearing is not None and bearings.contains(bearing)
    wrist_tuple = (float(wrist[0]), float(wrist[1]), float(wrist[2]))
    gaps = _exact_wrist_gaps(lengths, point, vector)
    if gaps is not None and min(gaps) < 0:
        return DirectionResult(
            "NO", "exact authored wrist lies outside the ideal shell", wrist_tuple, radius,
            bearing, radial, bearings.arcs,
        )
    if gaps is not None:
        wrist_squared = gaps[0] + (Fraction(str(a)) - Fraction(str(b))) ** 2
        radius_ok = any(
            low**2 <= wrist_squared <= high**2 for low, high in _radial_bounds(lengths, radial)
        )
        if gaps[0] == 0:
            radius_ok = radius_ok and _has_angle(elbow, pi)
        if gaps[1] == 0:
            radius_ok = radius_ok and _has_angle(elbow, 0.0)
    if not radius_ok:
        return DirectionResult(
            "NO", "elbow radial image excludes the wrist", wrist_tuple, radius,
            bearing, radial, bearings.arcs,
        )
    if not bearing_ok:
        return DirectionResult(
            "NO", "yaw sectors exclude the wrist bearing", wrist_tuple, radius,
            bearing, radial, bearings.arcs,
        )
    pose = _construct_pose(lengths, point, vector, wrist, yaw, elbow, gaps)
    if pose is None:
        return DirectionResult(
            "UNKNOWN", "analytical membership passed but the physical lift did not verify",
            wrist_tuple, radius, bearing, radial, bearings.arcs,
        )
    q, position_error, direction_error = pose
    return DirectionResult(
        "YES",
        "closed radial and yaw membership with FK-verified constructive lift",
        wrist_tuple,
        radius,
        bearing,
        radial,
        bearings.arcs,
        q,
        position_error,
        direction_error,
    )


def _candidate_directions(point: Vector) -> tuple[Vector, ...]:
    vectors = [
        np.array((x, y, z), dtype=np.float64)
        for x in (-1.0, 0.0, 1.0)
        for y in (-1.0, 0.0, 1.0)
        for z in (-1.0, 0.0, 1.0)
        if (x, y, z) != (0.0, 0.0, 0.0)
    ]
    rho = float(np.linalg.norm(point))
    if rho:
        vectors.extend((point / rho, -point / rho))
    unique: dict[tuple[float, float, float], Vector] = {}
    for vector in vectors:
        vector = vector / np.linalg.norm(vector)
        key = tuple(float(round(vector[index], 15)) for index in range(3))
        unique[cast(tuple[float, float, float], key)] = vector
    return tuple(unique.values())


def _centered_reach_margin(
    point: Vector,
    c: float,
    yaw: tuple[ClosedInterval, ...],
    radial: tuple[ClosedInterval, ...],
) -> float | None:
    """Exact signed existence margin for one centered yaw interval and shell.

    The reduction is deliberately unavailable for disjoint domains; those
    continue through the conservative UNKNOWN path.
    """

    if len(yaw) != 1 or len(radial) != 1:
        return None
    lo, hi = yaw[0].low, yaw[0].high
    width = hi - lo
    if width < 0.0 or width >= pi:
        return None
    center, eta = (lo + hi) / 2.0, width / 2.0
    lower, upper = radial[0].low, radial[0].high
    x, y, z = (float(value) for value in point)
    rho = sqrt(x * x + y * y + z * z)
    reach_min = max(0.0, lower - c, c - upper)
    reach_max = upper + c
    shell = min(reach_max - rho, rho - reach_min if reach_min > 0.0 else math.inf)
    along = x * cos(center) + y * sin(center)
    across = -x * sin(center) + y * cos(center)
    lateral = abs(along) * sin(eta) - abs(across) * cos(eta)
    if lateral >= 0.0:
        return min(shell, lateral + c)
    projected = abs(along) * cos(eta) + abs(across) * sin(eta)
    plane_radius = hypot(z, projected)
    nearest_radial = min(upper, max(lower, plane_radius))
    radial_gap = plane_radius - nearest_radial
    return min(
        shell,
        c - hypot(lateral, radial_gap),
        hypot(lateral, plane_radius + upper) - c,
    )


def _position_witness_direction(
    lengths: Lengths,
    point: Vector,
    yaw_domain: object,
    elbow_domain: object,
    radial: tuple[ClosedInterval, ...],
    bearings: CircularSet,
) -> tuple[float, float, float] | None:
    """Construct one position witness; a miss never becomes an exclusion."""

    c = lengths[2]
    if c <= 0.0:
        return None
    px, py, pz = (float(value) for value in point)
    target_bearing = atan2(py, px) % tau if px or py else 0.0
    for arc in bearings.arcs:
        angles = [arc.low + (arc.high - arc.low) * index / 64.0 for index in range(65)]
        if arc.low <= target_bearing <= arc.high:
            angles.append(target_bearing)
        for theta in angles:
            cosine, sine = cos(theta), sin(theta)
            along = px * cosine + py * sine
            perpendicular = -px * sine + py * cosine
            circle_squared = c * c - perpendicular * perpendicular
            if circle_squared < -64.0 * math.ulp(max(c * c, 1.0)):
                continue
            circle_radius = sqrt(max(0.0, circle_squared))
            center_distance = hypot(along, pz)
            for interval in radial:
                radius_low = max(interval.low, abs(center_distance - circle_radius))
                radius_high = min(interval.high, center_distance + circle_radius)
                if radius_low > radius_high:
                    continue
                radius = (radius_low + radius_high) / 2.0
                plane_points: tuple[tuple[float, float], ...]
                if center_distance == 0.0:
                    plane_points = ((radius, 0.0),) if radius == circle_radius else ()
                else:
                    foot = (
                        radius * radius
                        - circle_radius * circle_radius
                        + center_distance * center_distance
                    ) / (2.0 * center_distance)
                    offset = sqrt(max(0.0, radius * radius - foot * foot))
                    ux, uz = along / center_distance, pz / center_distance
                    plane_points = (
                        (foot * ux - offset * uz, foot * uz + offset * ux),
                        (foot * ux + offset * uz, foot * uz - offset * ux),
                    )
                for horizontal, height in plane_points:
                    if horizontal < -64.0 * math.ulp(max(radius, 1.0)):
                        continue
                    wrist = np.array((horizontal * cosine, horizontal * sine, height))
                    candidate = (point - wrist) / c
                    norm = float(np.linalg.norm(candidate))
                    if not math.isfinite(norm) or norm == 0.0:
                        continue
                    candidate = candidate / norm
                    result = direction(lengths, point, candidate, yaw_domain, elbow_domain)
                    if result.decision == "YES":
                        return cast(
                            tuple[float, float, float],
                            tuple(float(value) for value in candidate),
                        )
    return None


def classify(
    lengths: Lengths,
    target: ArrayLike,
    yaw_domain: object,
    elbow_domain: object,
) -> SphereResult:
    """Classify the whole pointing sphere for the exact two-stop theorem.

    ``FULL`` follows only from both analytical containments. ``NONE`` follows
    only from a global radial or bearing disjointness argument (or the exact
    zero-offset constant-wrist branch). ``PARTIAL`` requires an FK-verified
    admitted direction and an analytically excluded direction. All remaining
    cases are ``UNKNOWN``.
    """
    lengths, point, _ = _validate_geometry(lengths, target)
    a, b, c = lengths
    yaw = closed_intervals(yaw_domain)
    elbow = closed_intervals(elbow_domain)
    radial = elbow_radius_intervals(a, b, elbow)
    bearings = yaw_bearing_set(yaw)
    rho = float(np.linalg.norm(point))
    required_radial = ClosedInterval(abs(rho - c), rho + c)
    required_bearings = bearing_requirement(point, c)
    radial_contained, radial_intersects = _radial_tests(lengths, point, radial, elbow)
    bearings_contained = _arcs_subset(required_bearings, bearings)
    if radial_contained and bearings_contained:
        return SphereResult(
            "FULL", "radial interval and bearing disk are contained", required_radial,
            radial, required_bearings, bearings.arcs, radial_contained, bearings_contained,
        )

    radial_disjoint = not radial_intersects
    r = hypot(float(point[0]), float(point[1]))
    bearing_disjoint = r > c and not _arcs_intersect(required_bearings, bearings)
    if radial_disjoint:
        return SphereResult(
            "NONE", "wrist-sphere radii are disjoint from the elbow image",
            required_radial, radial, required_bearings, bearings.arcs,
            radial_contained, bearings_contained,
        )
    if bearing_disjoint:
        return SphereResult(
            "NONE", "all nonvertical wrist bearings miss the yaw sectors", required_radial,
            radial, required_bearings, bearings.arcs, radial_contained, bearings_contained,
        )

    position_margin = _centered_reach_margin(point, c, yaw, radial)
    scale = max(*lengths, rho, 1.0)
    if position_margin is not None and position_margin < -64.0 * math.ulp(scale):
        return SphereResult(
            "NONE",
            "exact centered-yaw position reduction excludes every wrist point",
            required_radial,
            radial,
            required_bearings,
            bearings.arcs,
            radial_contained,
            bearings_contained,
        )

    admitted: tuple[float, float, float] | None = None
    excluded: tuple[float, float, float] | None = None
    for candidate in _candidate_directions(point):
        result = direction(lengths, point, candidate, yaw_domain, elbow_domain)
        values = (float(candidate[0]), float(candidate[1]), float(candidate[2]))
        if result.decision == "YES" and admitted is None:
            admitted = values
        elif result.decision == "NO" and excluded is None:
            excluded = values
        if admitted is not None and excluded is not None:
            return SphereResult(
                "PARTIAL",
                "one FK-verified direction and one analytically excluded direction",
                required_radial,
                radial,
                required_bearings,
                bearings.arcs,
                radial_contained,
                bearings_contained,
                admitted,
                excluded,
            )

    if admitted is None and position_margin is not None and position_margin > 0.0:
        admitted = _position_witness_direction(
            lengths, point, yaw, elbow, radial, bearings
        )
        if admitted is not None and excluded is not None:
            return SphereResult(
                "PARTIAL",
                "exact position reduction plus FK witness and an excluded direction",
                required_radial,
                radial,
                required_bearings,
                bearings.arcs,
                radial_contained,
                bearings_contained,
                admitted,
                excluded,
            )

    if c == 0.0:
        # Every direction has the same wrist. The unrestricted distal U then
        # makes a successful constant-wrist request FULL and a failure NONE.
        if admitted is not None:
            return SphereResult(
                "FULL",
                "zero terminal offset: one admitted wrist supports every direction",
                required_radial,
                radial,
                required_bearings,
                bearings.arcs,
                radial_contained,
                bearings_contained,
                admitted,
            )
        if excluded is not None:
            return SphereResult(
                "NONE",
                "zero terminal offset: the fixed wrist is excluded",
                required_radial,
                radial,
                required_bearings,
                bearings.arcs,
                radial_contained,
                bearings_contained,
                None,
                excluded,
            )
    return SphereResult(
        "UNKNOWN",
        "failed FULL containment without both pointwise witnesses or a global exclusion",
        required_radial,
        radial,
        required_bearings,
        bearings.arcs,
        radial_contained,
        bearings_contained,
        admitted,
        excluded,
    )


two_stop_direction = direction
two_stop_sphere = classify
