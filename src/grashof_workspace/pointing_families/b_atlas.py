"""Exact point predicates and ray events for unrestricted Family B (RUU).

The physical source is the reviewed ``z | zy | zy`` chain.  Point decisions
use the original signed squared inequalities.  Cartesian decimal inputs stay
rational and the cylindrical radius is carried as a quadratic surd, so an
azimuth rotation does not pass through a rounded ``hypot`` before the sign
test.  No display tolerance is allowed to turn a nearby point into a contact.
Ray-root coordinates are numerical representations of analytical quadratic
events.  Ordinary roots are re-evaluated by the point predicate; exceptional
irrational rings retain their exact squared coordinate and branch conditions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike

from .source import fk

Lengths = tuple[float, float, float]
WorkspaceKind = Literal["FULL", "PARTIAL", "NONE"]
DirectionKind = Literal["YES", "NO", "UNKNOWN"]


def _fraction(value: float) -> Fraction:
    """Interpret public decimal floats by their shortest round-trip token."""

    return Fraction(str(float(value)))


@dataclass(frozen=True, slots=True)
class QuadraticSurd:
    """Exact ``rational + coefficient*sqrt(radicand)`` sign carrier."""

    rational: Fraction
    coefficient: Fraction
    radicand: Fraction

    def __post_init__(self) -> None:
        if self.radicand < 0:
            raise ValueError("quadratic-surd radicand must be nonnegative")

    @property
    def sign(self) -> int:
        if self.coefficient == 0 or self.radicand == 0:
            return (self.rational > 0) - (self.rational < 0)
        if self.rational == 0:
            return (self.coefficient > 0) - (self.coefficient < 0)
        rational_sign = (self.rational > 0) - (self.rational < 0)
        coefficient_sign = (self.coefficient > 0) - (self.coefficient < 0)
        if rational_sign == coefficient_sign:
            return rational_sign
        difference = (
            self.rational * self.rational
            - self.coefficient * self.coefficient * self.radicand
        )
        comparison = (difference > 0) - (difference < 0)
        return comparison if rational_sign > 0 else -comparison

    def __float__(self) -> float:
        return float(self.rational) + float(self.coefficient) * math.sqrt(
            float(self.radicand)
        )


ExactMargin = Fraction | QuadraticSurd


def _rational_square_root(value: Fraction) -> Fraction | None:
    numerator = math.isqrt(value.numerator)
    denominator = math.isqrt(value.denominator)
    if (
        numerator * numerator == value.numerator
        and denominator * denominator == value.denominator
    ):
        return Fraction(numerator, denominator)
    return None


def _margin(
    rational: Fraction, coefficient: Fraction, radicand: Fraction
) -> ExactMargin:
    root = _rational_square_root(radicand)
    if root is not None:
        return rational + coefficient * root
    return QuadraticSurd(rational, coefficient, radicand)


def _sign(value: ExactMargin) -> int:
    if isinstance(value, QuadraticSurd):
        return value.sign
    return (value > 0) - (value < 0)


def _geometry(lengths: Lengths, target: ArrayLike) -> tuple[Lengths, np.ndarray, float, float]:
    values = tuple(float(value) for value in lengths)
    point = np.asarray(target, dtype=np.float64)
    if (
        len(values) != 3
        or point.shape != (3,)
        or not np.isfinite(values).all()
        or not np.isfinite(point).all()
        or values[0] <= 0.0
        or values[1] <= 0.0
        or values[2] < 0.0
    ):
        raise ValueError("Expected finite a,b > 0, c >= 0 and a finite target")
    radial = float(np.hypot(point[0], point[1]))
    return values, point, radial, float(point[2])


@dataclass(frozen=True, slots=True)
class PointDecision:
    """Exact-decimal classification of one cylindrical target."""

    kind: WorkspaceKind
    branch: str
    radial: float
    height: float
    reach_margins_squared: tuple[ExactMargin, ExactMargin]
    full_margins_squared: tuple[ExactMargin, ...]
    generators: tuple[str, ...]
    method: str = "EXACT_CARTESIAN_QUADRATIC_SURD_SIGNS"

    @property
    def contact(self) -> bool:
        return bool(self.generators)


def classify(lengths: Lengths, target: ArrayLike) -> PointDecision:
    """Classify ideal all-assembly pointing at a Family-B target.

    The decimal tokens represented by the inputs are treated as exact.  This
    is deliberate for authored controls; derived rotations should retain their
    own numerical provenance rather than be promoted by this interface.
    """

    (a0, b0, c0), point, radial, height = _geometry(lengths, target)
    a, b, c = map(_fraction, (a0, b0, c0))
    x, y, z = map(_fraction, point)
    radial_squared = x * x + y * y
    common = radial_squared + a * a + z * z
    reach_near = _margin((b + c) ** 2 - common, 2 * a, radial_squared)
    reach_far = _margin(common - (b - c) ** 2, 2 * a, radial_squared)
    reach = (reach_near, reach_far)
    reach_generators = tuple(
        name
        for name, value in (
            ("reach:D_minus=b+c", reach_near),
            ("reach:D_plus=abs(b-c)", reach_far),
        )
        if _sign(value) == 0
    )
    if any(_sign(value) < 0 for value in reach):
        return PointDecision(
            "NONE", "unreachable", radial, height, reach, (), reach_generators
        )

    if radial_squared >= c * c:
        ordinary_near = _margin((b - c) ** 2 - common, 2 * a, radial_squared)
        ordinary_far = _margin(common - (b + c) ** 2, 2 * a, radial_squared)
        ordinary = (b - c, ordinary_near, ordinary_far)
        full = all(_sign(value) >= 0 for value in ordinary)
        full_generators = tuple(
            name
            for name, value in (
                ("full:b=c", b - c),
                ("full:D_minus=b-c", ordinary_near),
                ("full:D_plus=b+c", ordinary_far),
                ("branch:r=c", radial_squared - c * c),
            )
            if _sign(value) == 0
        )
        return PointDecision(
            "FULL" if full else "PARTIAL",
            "ordinary-r>=c",
            radial,
            height,
            reach,
            ordinary,
            tuple(dict.fromkeys((*reach_generators, *full_generators))),
        )

    exceptional_equality = b**2 - a**2 - c**2 + radial_squared
    exceptional_radius = _margin(a, Fraction(-1), radial_squared)
    exceptional = (-abs(z), -abs(exceptional_equality), exceptional_radius)
    full = z == 0 and exceptional_equality == 0 and radial_squared <= a * a
    full_generators = tuple(
        name
        for name, condition in (
            ("exceptional:z=0", z == 0),
            ("exceptional:b2=a2+c2-r2", exceptional_equality == 0),
            ("exceptional:r=a", radial_squared == a * a),
        )
        if condition
    )
    return PointDecision(
        "FULL" if full else "PARTIAL",
        "exceptional-r<c",
        radial,
        height,
        reach,
        exceptional,
        tuple(dict.fromkeys((*reach_generators, *full_generators))),
    )


@dataclass(frozen=True, slots=True)
class DirectionBranch:
    q: tuple[float, float, float, float, float]
    position_error: float
    direction_error: float
    base_sheet: int
    wrist_sheet: int


@dataclass(frozen=True, slots=True)
class DirectionDecision:
    decision: DirectionKind
    branches: tuple[DirectionBranch, ...]
    exclusion_margins_squared: tuple[float, float]
    method: str = "ANALYTICAL_BRANCHES_WITH_SOURCE_FK"


def _rz(vector: np.ndarray, angle: float) -> np.ndarray:
    cosine, sine = math.cos(angle), math.sin(angle)
    x, y, z = vector
    return np.array((cosine * x - sine * y, sine * x + cosine * y, z))


def _ry(vector: np.ndarray, angle: float) -> np.ndarray:
    cosine, sine = math.cos(angle), math.sin(angle)
    x, y, z = vector
    return np.array((cosine * x + sine * z, y, -sine * x + cosine * z))


def _exact_direction_margin_signs(
    lengths: Lengths, target: ArrayLike, requested: ArrayLike
) -> tuple[int, int] | None:
    """Return exact authored-unit-vector circle-intersection signs.

    General direction inputs are normalized numerically and therefore retain
    their numerical provenance.  Decimal vectors that are already exactly
    unit length can instead use the same rational/quadratic-surd signs as the
    point classifier, which prevents a tangent from becoming a strict NO
    through ``hypot`` roundoff.
    """

    a, b, c = map(_fraction, lengths)
    point_array = np.asarray(target, dtype=np.float64)
    heading_array = np.asarray(requested, dtype=np.float64)
    point = tuple(_fraction(float(point_array[index])) for index in range(3))
    heading = tuple(_fraction(float(heading_array[index])) for index in range(3))
    if sum(value * value for value in heading) != 1:
        return None
    wrist = tuple(
        coordinate - c * direction
        for coordinate, direction in zip(point, heading, strict=True)
    )
    radial_squared = wrist[0] * wrist[0] + wrist[1] * wrist[1]
    common = radial_squared + a * a + wrist[2] * wrist[2]
    near = _margin(b * b - common, 2 * a, radial_squared)
    far = _margin(common - b * b, 2 * a, radial_squared)
    return _sign(near), _sign(far)


def direction(lengths: Lengths, target: ArrayLike, requested: ArrayLike) -> DirectionDecision:
    """Enumerate and independently source-FK check ideal B direction branches."""

    (a, b, c), point, _, _ = _geometry(lengths, target)
    heading = np.asarray(requested, dtype=np.float64)
    magnitude = float(np.linalg.norm(heading))
    if heading.shape != (3,) or not np.isfinite(heading).all() or magnitude == 0.0:
        raise ValueError("Expected a finite nonzero requested direction")
    exact_margin_signs = _exact_direction_margin_signs(lengths, target, requested)
    heading /= magnitude
    wrist = point - c * heading
    horizontal = float(np.hypot(wrist[0], wrist[1]))
    z = float(wrist[2])
    near_margin = (b - abs(horizontal - a)) * (b + abs(horizontal - a)) - z * z
    far_margin = (horizontal + a - b) * (horizontal + a + b) + z * z
    margins = (near_margin, far_margin)
    tolerance = 64.0 * math.ulp(1.0) * max(1.0, a, b, c, float(np.linalg.norm(point)))
    margin_guard = tolerance * max(1.0, a, b, c, float(np.linalg.norm(point)))
    if exact_margin_signs is not None and min(exact_margin_signs) < 0:
        return DirectionDecision("NO", (), margins)
    if exact_margin_signs is None and min(margins) < -margin_guard:
        return DirectionDecision("NO", (), margins)
    base_angles: tuple[tuple[int, float], ...]
    if horizontal == 0.0:
        base_angles = ((0, 0.0),)
    else:
        denominator = 2.0 * a * horizontal
        cosine = (horizontal * horizontal + a * a + z * z - b * b) / denominator
        if cosine < -1.0 - tolerance or cosine > 1.0 + tolerance:
            return DirectionDecision("UNKNOWN", (), margins)
        offset = math.acos(max(-1.0, min(1.0, cosine)))
        azimuth = math.atan2(float(wrist[1]), float(wrist[0]))
        base_angles = ((1, azimuth + offset), (-1, azimuth - offset))

    branches: list[DirectionBranch] = []
    for base_sheet, q1 in base_angles:
        local_wrist = _rz(wrist, -q1) - np.array((a, 0.0, 0.0))
        q2 = math.atan2(float(local_wrist[1]), float(local_wrist[0]))
        q3 = math.atan2(-float(local_wrist[2]), float(np.hypot(*local_wrist[:2])))
        local_direction = _ry(_rz(heading, -q1 - q2), -q3)
        principal_q4 = math.atan2(float(local_direction[1]), float(local_direction[0]))
        principal_q5 = math.atan2(
            -float(local_direction[2]), float(np.hypot(*local_direction[:2]))
        )
        for wrist_sheet, (q4, q5) in enumerate(
            (
                (principal_q4, principal_q5),
                (principal_q4 + math.pi, math.pi - principal_q5),
            )
        ):
            q = (q1, q2, q3, q4, q5)
            pose = fk("B", lengths, q)
            position_error = float(np.linalg.norm(pose.position - point))
            direction_error = float(np.linalg.norm(pose.direction - heading))
            if position_error <= tolerance and direction_error <= tolerance:
                branches.append(
                    DirectionBranch(
                        q, position_error, direction_error, base_sheet, wrist_sheet
                    )
                )
    if branches:
        # Coincident contacts can produce duplicate angle tuples.  Preserve
        # sheet provenance only where the physical source states differ.
        unique: dict[tuple[float, ...], DirectionBranch] = {}
        for branch in branches:
            key = tuple(round(math.remainder(value, math.tau), 14) for value in branch.q)
            unique.setdefault(key, branch)
        return DirectionDecision("YES", tuple(unique.values()), margins)
    return DirectionDecision("UNKNOWN", (), margins)


@dataclass(frozen=True, slots=True)
class RayInterval:
    kind: WorkspaceKind
    lower_radius: float
    upper_radius: float
    lower_inclusive: bool
    upper_inclusive: bool
    lower_normalized: float
    upper_normalized: float
    dimension: int = 1


@dataclass(frozen=True, slots=True)
class RayEvent:
    radius: float
    normalized_radius: float
    kind: WorkspaceKind
    generators: tuple[str, ...]
    isolated: bool
    inclusion: str = "closed"
    # Dimension in the one-dimensional generating ray and after revolving
    # that event about the physical vertical axis are intentionally distinct.
    dimension: int = 0
    revolved_dimension: int = 0
    # An irrational event is displayed at a binary64 coordinate, but its set
    # membership is decided from this exact squared coordinate and the named
    # branch conditions.  ``None`` marks an ordinary rational/quadratic event
    # whose displayed coordinate is rechecked by the point predicate.
    algebraic_radius_squared: Fraction | None = None
    algebraic_conditions: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RayAtlas:
    lengths: Lengths
    inclination: float
    intervals: tuple[RayInterval, ...]
    events: tuple[RayEvent, ...]
    method: str = "ANALYTICAL_QUADRATIC_EVENTS"

    @property
    def full_intervals(self) -> tuple[RayInterval, ...]:
        return tuple(interval for interval in self.intervals if interval.kind == "FULL")

    @property
    def full_points(self) -> tuple[RayEvent, ...]:
        return tuple(event for event in self.events if event.kind == "FULL" and event.isolated)


def _quadratic_roots(linear: float, constant: float) -> tuple[float, ...]:
    discriminant = linear * linear - 4.0 * constant
    if discriminant < 0.0:
        return ()
    root = math.sqrt(discriminant)
    if root == 0.0:
        return (-linear / 2.0,)
    q = -0.5 * (linear + math.copysign(root, linear))
    if q == 0.0:
        return ((-linear + root) / 2.0, (-linear - root) / 2.0)
    return (q, constant / q)


def ray_atlas(lengths: Lengths, inclination: float) -> RayAtlas:
    """Enumerate exact-predicate strata on a fixed cylindrical ray.

    ``inclination`` is measured from the horizontal radial direction and must
    lie in ``[-pi/2, pi/2]``.  Event coordinates are generated analytically;
    ordinary points and open cells are classified from the original signed
    predicates, while exceptional roots keep their exact squared coordinate.
    No midpoint result is used as a global certificate outside this
    one-dimensional polynomial partition.
    """

    (a, b, c), _, _, _ = _geometry(lengths, (0.0, 0.0, 0.0))
    angle = float(inclination)
    if not math.isfinite(angle) or not -math.pi / 2 <= angle <= math.pi / 2:
        raise ValueError("inclination must be finite and lie in [-pi/2, pi/2]")
    cosine, sine = math.cos(angle), math.sin(angle)
    candidates: dict[float, set[str]] = {0.0: {"origin"}}
    algebraic_full: dict[float, tuple[Fraction, tuple[str, ...]]] = {}

    def add(radius: float, generator: str) -> None:
        if math.isfinite(radius) and radius >= 0.0:
            candidates.setdefault(radius, set()).add(generator)

    def boundary(sign: int, distance: float, generator: str) -> None:
        linear = 2.0 * sign * a * cosine
        constant = a * a - distance * distance
        for radius in _quadratic_roots(linear, constant):
            add(radius, generator)

    boundary(-1, b + c, "reach:D_minus=b+c")
    boundary(+1, abs(b - c), "reach:D_plus=abs(b-c)")
    if b >= c:
        boundary(-1, b - c, "full:D_minus=b-c")
        boundary(+1, b + c, "full:D_plus=b+c")
    if c > 0.0 and cosine > 0.0:
        add(c / cosine, "branch:r=c")
    if sine == 0.0:
        # Do not feed sqrt(r^2) back through the exact-decimal point API.  An
        # irrational root would then be treated as the rounded decimal and
        # could never satisfy its defining equality.  Keep r^2 and all branch
        # conditions exact; round only the displayed coordinate.
        a_exact, b_exact, c_exact = map(_fraction, (a, b, c))
        radicand = a_exact * a_exact + c_exact * c_exact - b_exact * b_exact
        if 0 <= radicand < c_exact * c_exact and radicand <= a_exact * a_exact:
            exceptional = math.sqrt(float(radicand))
            add(exceptional, "exceptional:b2=a2+c2-r2")
            algebraic_full[exceptional] = (
                radicand,
                (
                    "inclination=0",
                    "0<=r2<c2",
                    "r2<=a2",
                    "b2=a2+c2-r2",
                ),
            )

    radii = tuple(sorted(candidates))
    perimeter = a + b + c

    def target(radius: float) -> tuple[float, float, float]:
        return radius * cosine, 0.0, radius * sine

    point_decisions = {radius: classify(lengths, target(radius)) for radius in radii}
    point_kinds = {
        radius: "FULL" if radius in algebraic_full else decision.kind
        for radius, decision in point_decisions.items()
    }
    segment_kinds: list[WorkspaceKind] = []
    intervals: list[RayInterval] = []
    for lower, upper in pairwise(radii):
        if upper <= lower:
            segment_kinds.append(point_decisions[lower].kind)
            continue
        kind = classify(lengths, target((lower + upper) / 2.0)).kind
        segment_kinds.append(kind)
        intervals.append(
            RayInterval(
                kind,
                lower,
                upper,
                point_kinds[lower] == kind,
                point_kinds[upper] == kind,
                lower / (perimeter + lower),
                upper / (perimeter + upper),
            )
        )

    # A final exterior probe is retained as a bounded NONE interval only when
    # the analytical reach events have already closed the physical set.
    exterior = radii[-1] + max(1.0, perimeter)
    exterior_kind = classify(lengths, target(exterior)).kind
    segment_kinds.append(exterior_kind)
    if exterior_kind != "NONE":
        raise RuntimeError("ray event enumeration did not close the reachable set")

    events: list[RayEvent] = []
    for index, radius in enumerate(radii):
        left = segment_kinds[index - 1] if index else None
        right = segment_kinds[index] if index < len(segment_kinds) else None
        decision = point_decisions[radius]
        kind = point_kinds[radius]
        provenance = algebraic_full.get(radius)
        generators = tuple(sorted(set(candidates[radius]) | set(decision.generators)))
        events.append(
            RayEvent(
                radius,
                radius / (perimeter + radius),
                kind,
                generators,
                kind not in (left, right),
                revolved_dimension=(
                    1
                    if radius > 0.0 and angle not in (-math.pi / 2, math.pi / 2)
                    else 0
                ),
                algebraic_radius_squared=provenance[0] if provenance else None,
                algebraic_conditions=provenance[1] if provenance else (),
            )
        )
    return RayAtlas(lengths, angle, tuple(intervals), tuple(events))
