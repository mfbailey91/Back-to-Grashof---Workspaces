"""Exact and bounded Family C (UUR) section decisions.

This module deliberately implements only the decidable strata from Work 03.3:
the zero-tool whole-sphere reduction, vertical-axis targets, and one horizontal
heading at an equatorial target.  A finite collection of equatorial headings is
never promoted to a whole-sphere certificate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, TypeAlias

import numpy as np
from numpy.typing import ArrayLike

from .c import direction as source_direction
from .source import fk

Lengths: TypeAlias = tuple[float, float, float]
Vector3: TypeAlias = tuple[float, float, float]
Angles5: TypeAlias = tuple[float, float, float, float, float]
DirectionDecision = Literal["YES", "NO", "UNKNOWN"]
SetDecision = Literal["FULL", "PARTIAL", "NONE", "UNKNOWN"]


@dataclass(frozen=True, slots=True)
class QuadraticRange:
    """Outward-rounded range of ``c0 + c1*t + c2*t**2`` on ``[-1,1]``."""

    coefficients: tuple[float, float, float]
    lower: float
    upper: float
    outward_lower: float
    outward_upper: float
    minimizers: tuple[float, ...]
    maximizers: tuple[float, ...]
    error_bound: float

    @property
    def strict_sign_bound(self) -> float | None:
        if self.outward_lower > 0.0:
            return self.outward_lower
        if self.outward_upper < 0.0:
            return -self.outward_upper
        return None


@dataclass(frozen=True, slots=True)
class DirectionCertificate:
    """One equatorial scalar decision with its original quadratic support."""

    decision: DirectionDecision
    method: str
    target: Vector3
    direction: Vector3
    wrist_radius: float
    triangle_interval: tuple[float, float]
    polynomial: QuadraticRange | None
    strict_sign_bound: float | None = None
    witness_q: Angles5 | None = None
    position_residual: float | None = None
    direction_residual: float | None = None
    contact: str | None = None
    unresolved_inequality: str | None = None


@dataclass(frozen=True, slots=True)
class SectionDecision:
    """Whole-sphere decision on a proved exact stratum."""

    kind: SetDecision
    method: str
    target: Vector3
    decisive_direction: Vector3 | None = None
    polynomial: QuadraticRange | None = None
    strict_sign_bound: float | None = None
    witness_q: Angles5 | None = None
    inclusion_direction: Vector3 | None = None
    exclusion_direction: Vector3 | None = None
    unresolved_inequality: str | None = None


def _geometry(lengths: Lengths, target: ArrayLike) -> tuple[Lengths, np.ndarray, float]:
    if len(lengths) != 3 or not all(math.isfinite(value) for value in lengths):
        raise ValueError("Expected three finite lengths")
    a, b, c = (float(value) for value in lengths)
    if a <= 0.0 or b <= 0.0 or c < 0.0:
        raise ValueError("Expected a,b > 0 and c >= 0")
    point = np.asarray(target, dtype=np.float64)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected a finite Cartesian target")
    scale = max(a, b, c, float(np.max(np.abs(point))), 1.0)
    return (a, b, c), point, scale


def _tuple3(value: ArrayLike) -> Vector3:
    vector = np.asarray(value, dtype=np.float64)
    if vector.shape != (3,):
        raise ValueError("Expected three vector entries")
    return float(vector[0]), float(vector[1]), float(vector[2])


def _tuple5(value: ArrayLike) -> Angles5:
    vector = np.asarray(value, dtype=np.float64)
    if vector.shape != (5,):
        raise ValueError("Expected five angle entries")
    return (
        float(vector[0]),
        float(vector[1]),
        float(vector[2]),
        float(vector[3]),
        float(vector[4]),
    )


def quadratic_range(c0: float, c1: float, c2: float) -> QuadraticRange:
    """Bound a quadratic on the closed unit interval with retained extrema."""

    coefficients = float(c0), float(c1), float(c2)
    if not all(math.isfinite(value) for value in coefficients):
        raise ValueError("Quadratic coefficients must be finite")
    candidates = [-1.0, 1.0]
    if c2 != 0.0:
        vertex = -c1 / (2.0 * c2)
        if -1.0 <= vertex <= 1.0:
            candidates.append(vertex)
    values = tuple(c0 + c1 * value + c2 * value * value for value in candidates)
    lower, upper = min(values), max(values)
    magnitude = max(1.0, *(abs(value) for value in (*coefficients, *values)))
    error = 128.0 * math.ulp(magnitude)
    minimizers = tuple(
        value for value, result in zip(candidates, values, strict=True) if result == lower
    )
    maximizers = tuple(
        value for value, result in zip(candidates, values, strict=True) if result == upper
    )
    return QuadraticRange(
        coefficients,
        lower,
        upper,
        math.nextafter(lower - error, -math.inf),
        math.nextafter(upper + error, math.inf),
        minimizers,
        maximizers,
        error,
    )


def _source_witness(
    lengths: Lengths, target: np.ndarray, pointing: np.ndarray
) -> tuple[Angles5, float, float] | None:
    result = source_direction(lengths, target, pointing)
    if result.feasible is not True or result.q is None:
        return None
    q = _tuple5(result.q)
    pose = fk("C", lengths, q)
    position_error = float(np.linalg.norm(pose.position - target))
    direction_error = float(np.linalg.norm(pose.direction - pointing))
    scale = max(*lengths, float(np.linalg.norm(target)), 1.0)
    if position_error > 3e-10 * scale or direction_error > 3e-10:
        return None
    return q, position_error, direction_error


def _position_reach(lengths: Lengths, radius: float, scale: float) -> Literal[
    "YES", "NO", "UNKNOWN"
]:
    outer = sum(lengths)
    inner = max(0.0, 2.0 * max(lengths) - outer)
    guard = 64.0 * math.ulp(max(scale, outer, radius, 1.0))
    if radius < inner - guard or radius > outer + guard:
        return "NO"
    if radius < inner or radius > outer:
        return "UNKNOWN"
    return "YES"


def zero_tool_quadratic(lengths: Lengths, target: ArrayLike) -> QuadraticRange:
    """Return the decisive ``d=e_y`` quadratic for a zero-tool target."""

    (a, b, c), point, _ = _geometry(lengths, target)
    if c != 0.0:
        raise ValueError("The zero-tool quadratic requires c=0")
    radius = float(np.linalg.norm(point))
    if radius == 0.0:
        return quadratic_range(0.0, 0.0, 0.0)
    r = math.hypot(float(point[0]), float(point[1]))
    vertical = float(point[2]) / radius
    horizontal = r / radius
    lower_gap = (radius - abs(a - b)) * (radius + abs(a - b))
    upper_gap = (a + b - radius) * (a + b + radius)
    if lower_gap < 0.0 or upper_gap < 0.0:
        raise ValueError("Target does not form the proximal triangle")
    h = (radius * radius + a * a - b * b) / (2.0 * a * radius)
    # The factored signed gaps establish membership before h is rounded.  At
    # a true inner/outer contact the quotient can lie one ulp outside [-1,1].
    h = max(-1.0, min(1.0, h))
    sine_squared = (lower_gap * upper_gap) / (4.0 * a * a * radius * radius)
    sine = math.sqrt(max(0.0, sine_squared))
    return quadratic_range(
        horizontal * (radius - a * h),
        sine * vertical * (radius * h - a),
        -radius * sine * sine * horizontal,
    )


def _tangent_direction(point: np.ndarray) -> np.ndarray:
    r = math.hypot(float(point[0]), float(point[1]))
    if r == 0.0:
        return np.array((1.0, 0.0, 0.0))
    return np.array((-float(point[1]) / r, float(point[0]) / r, 0.0))


def zero_tool_classify(lengths: Lengths, target: ArrayLike) -> SectionDecision:
    """Classify the complete zero-tool sphere using its decisive quadratic."""

    checked, point, scale = _geometry(lengths, target)
    a, b, c = checked
    if c != 0.0:
        raise ValueError("zero_tool_classify requires c=0")
    target_tuple = _tuple3(point)
    radius = float(np.linalg.norm(point))
    reach = _position_reach(checked, radius, scale)
    if reach == "NO":
        return SectionDecision("NONE", "ordinary three-link shell exclusion", target_tuple)
    if reach == "UNKNOWN":
        return SectionDecision(
            "UNKNOWN",
            "position-shell comparison unresolved",
            target_tuple,
            unresolved_inequality="inner <= ||p|| <= outer",
        )

    decisive = _tangent_direction(point)
    decisive_tuple = _tuple3(decisive)
    if radius == 0.0 and a != b:
        return SectionDecision("NONE", "zero wrist requires equal proximal links", target_tuple)
    polynomial = zero_tool_quadratic(checked, point)
    strict = polynomial.strict_sign_bound
    if strict is not None:
        inclusion = point / radius if radius else np.array((1.0, 0.0, 0.0))
        witness = _source_witness(checked, point, inclusion)
        if witness is None:
            return SectionDecision(
                "UNKNOWN",
                "decisive heading excluded but inclusion witness did not verify",
                target_tuple,
                decisive_tuple,
                polynomial,
                strict,
                exclusion_direction=decisive_tuple,
                unresolved_inequality="reachable alternative direction",
            )
        return SectionDecision(
            "PARTIAL",
            "decisive tangent heading has a strict constant-sign polynomial",
            target_tuple,
            decisive_tuple,
            polynomial,
            strict,
            witness[0],
            _tuple3(inclusion),
            decisive_tuple,
        )

    witness = _source_witness(checked, point, decisive)
    if witness is not None:
        method = "zero-tool decisive quadratic contains zero"
        if a == b:
            method += "; equal-link union-of-balls formula"
        return SectionDecision(
            "FULL",
            method,
            target_tuple,
            decisive_tuple,
            polynomial,
            witness_q=witness[0],
            inclusion_direction=decisive_tuple,
        )
    return SectionDecision(
        "UNKNOWN",
        "quadratic enclosure touches zero without an FK-verified decisive witness",
        target_tuple,
        decisive_tuple,
        polynomial,
        unresolved_inequality="min(g_y) <= 0 <= max(g_y)",
    )


def axial_classify(lengths: Lengths, target: ArrayLike) -> SectionDecision:
    """Classify the complete sphere on the physical vertical axis."""

    checked, point, scale = _geometry(lengths, target)
    if point[0] != 0.0 or point[1] != 0.0:
        raise ValueError("axial_classify requires a target on the vertical axis")
    target_tuple = _tuple3(point)
    radius = abs(float(point[2]))
    reach = _position_reach(checked, radius, scale)
    if reach == "NO":
        return SectionDecision("NONE", "ordinary three-link shell exclusion", target_tuple)
    if reach == "UNKNOWN":
        return SectionDecision(
            "UNKNOWN", "position-shell comparison unresolved", target_tuple,
            unresolved_inequality="inner <= |z| <= outer",
        )
    # Authored axial decimals admit an exact rational containment test.  A
    # numerical guard here used to turn a target just beyond the outer wrist
    # radius into FULL, changing the physical answer.
    a_exact, b_exact, c_exact = (Fraction(str(value)) for value in checked)
    radius_exact = abs(Fraction(str(float(point[2]))))
    inner_exact, outer_exact = abs(a_exact - b_exact), a_exact + b_exact
    required_exact = (abs(radius_exact - c_exact), radius_exact + c_exact)
    if required_exact[0] >= inner_exact and required_exact[1] <= outer_exact:
        pointing = np.array((1.0, 0.0, 0.0))
        witness = _source_witness(checked, point, pointing)
        if witness is None:
            return SectionDecision(
                "UNKNOWN",
                "axial radial containment passed but representative witness did not verify",
                target_tuple,
                unresolved_inequality="physical coplanar lift",
            )
        return SectionDecision(
            "FULL",
            "axial coplanar construction and complete radial containment",
            target_tuple,
            witness_q=witness[0],
            inclusion_direction=(1.0, 0.0, 0.0),
        )

    admitted: Vector3 | None = None
    excluded: Vector3 | None = None
    admitted_q: Angles5 | None = None
    for pointing in (
        np.array((0.0, 0.0, 1.0)),
        np.array((0.0, 0.0, -1.0)),
        np.array((1.0, 0.0, 0.0)),
    ):
        decision = source_direction(checked, point, pointing)
        values = _tuple3(pointing)
        if decision.feasible is True and decision.q is not None and admitted is None:
            admitted = values
            admitted_q = _tuple5(decision.q)
        elif decision.feasible is False and excluded is None:
            excluded = values
    if admitted is not None and excluded is not None:
        return SectionDecision(
            "PARTIAL",
            "axial radial interval has an admitted endpoint and an excluded endpoint",
            target_tuple,
            witness_q=admitted_q,
            inclusion_direction=admitted,
            exclusion_direction=excluded,
        )
    return SectionDecision(
        "UNKNOWN",
        "failed axial containment without both pointwise witnesses",
        target_tuple,
        witness_q=admitted_q,
        inclusion_direction=admitted,
        exclusion_direction=excluded,
        unresolved_inequality="closed axial wrist-radius interval",
    )


def equatorial_heading(
    lengths: Lengths,
    radius: float,
    mu: float,
    *,
    azimuth: float = 0.0,
) -> DirectionCertificate:
    """Decide one horizontal heading at a horizontal target.

    ``mu`` is ``p_hat dot d``.  This pointwise result may falsify whole-sphere
    fullness, but no finite collection of such calls can certify FULL.
    """

    if not all(math.isfinite(value) for value in (radius, mu, azimuth)):
        raise ValueError("Equatorial scalar inputs must be finite")
    if radius < 0.0 or not -1.0 <= mu <= 1.0:
        raise ValueError("Require radius >= 0 and -1 <= mu <= 1")
    checked, _, scale = _geometry(lengths, (radius, 0.0, 0.0))
    a, b, c = checked
    radial = np.array((math.cos(azimuth), math.sin(azimuth), 0.0))
    tangent = np.array((-math.sin(azimuth), math.cos(azimuth), 0.0))
    pointing = mu * radial + math.sqrt(max(0.0, (1.0 - mu) * (1.0 + mu))) * tangent
    target = radius * radial
    target_tuple = _tuple3(target)
    direction_tuple = _tuple3(pointing)
    wrist = target - c * pointing
    wrist_radius = float(np.linalg.norm(wrist))
    triangle = (abs(a - b), a + b)
    guard = 64.0 * math.ulp(max(scale, *triangle, wrist_radius, 1.0))
    if wrist_radius < triangle[0] - guard or wrist_radius > triangle[1] + guard:
        distance = (
            triangle[0] - wrist_radius
            if wrist_radius < triangle[0]
            else wrist_radius - triangle[1]
        )
        return DirectionCertificate(
            "NO",
            "proximal triangle shell exclusion",
            target_tuple,
            direction_tuple,
            wrist_radius,
            triangle,
            None,
            distance,
        )
    if wrist_radius < triangle[0] or wrist_radius > triangle[1]:
        return DirectionCertificate(
            "UNKNOWN",
            "triangle contact comparison unresolved",
            target_tuple,
            direction_tuple,
            wrist_radius,
            triangle,
            None,
            unresolved_inequality="|a-b| <= W <= a+b",
        )
    if wrist_radius == 0.0:
        if a != b:
            return DirectionCertificate(
                "NO", "zero wrist requires equal proximal links", target_tuple,
                direction_tuple, wrist_radius, triangle, None, abs(a - b), contact="W=0",
            )
        witness = _source_witness(checked, target, pointing)
        if witness is not None:
            return DirectionCertificate(
                "YES", "equal-link zero-wrist construction", target_tuple, direction_tuple,
                wrist_radius, triangle, None, witness_q=witness[0],
                position_residual=witness[1], direction_residual=witness[2], contact="W=0",
            )
        return DirectionCertificate(
            "UNKNOWN", "zero-wrist lift did not verify", target_tuple, direction_tuple,
            wrist_radius, triangle, None, contact="W=0",
            unresolved_inequality="equal-link shoulder/wrist construction",
        )

    wrist2 = wrist_radius * wrist_radius
    h = (wrist2 + a * a - b * b) / (2.0 * a * wrist_radius)
    if h < -1.0 or h > 1.0:
        return DirectionCertificate(
            "UNKNOWN", "triangle cosine left its roundoff enclosure", target_tuple,
            direction_tuple, wrist_radius, triangle, None,
            unresolved_inequality="-1 <= h <= 1",
        )
    sine = math.sqrt(max(0.0, (1.0 - h) * (1.0 + h)))
    alpha = (radius * mu - c) / wrist_radius
    eta = radius * math.sqrt(max(0.0, (1.0 - mu) * (1.0 + mu))) / wrist_radius
    polynomial = quadratic_range(
        (wrist_radius - a * h) * eta - wrist_radius * eta * sine * sine,
        a * sine * alpha,
        wrist_radius * eta * sine * sine,
    )
    strict = polynomial.strict_sign_bound
    contact = None
    if sine == 0.0:
        contact = "collapsed proximal triangle"
    if strict is not None:
        return DirectionCertificate(
            "NO",
            "equatorial compatibility polynomial has strict constant sign",
            target_tuple,
            direction_tuple,
            wrist_radius,
            triangle,
            polynomial,
            strict,
            contact=contact,
        )

    witness = _source_witness(checked, target, pointing)
    if witness is not None:
        return DirectionCertificate(
            "YES",
            "equatorial compatibility polynomial contains zero with verified lift",
            target_tuple,
            direction_tuple,
            wrist_radius,
            triangle,
            polynomial,
            witness_q=witness[0],
            position_residual=witness[1],
            direction_residual=witness[2],
            contact=contact,
        )
    return DirectionCertificate(
        "UNKNOWN",
        "polynomial enclosure touches zero without a verified physical lift",
        target_tuple,
        direction_tuple,
        wrist_radius,
        triangle,
        polynomial,
        contact=contact,
        unresolved_inequality="min(G) <= 0 <= max(G)",
    )


def classify_exact_section(lengths: Lengths, target: ArrayLike) -> SectionDecision:
    """Dispatch only proved whole-sphere strata; retain everything else UNKNOWN."""

    checked, point, _ = _geometry(lengths, target)
    if checked[2] == 0.0:
        return zero_tool_classify(checked, point)
    if point[0] == 0.0 and point[1] == 0.0:
        return axial_classify(checked, point)
    return SectionDecision(
        "UNKNOWN",
        "generic positive-tool off-axis cap is outside the exact-section release",
        _tuple3(point),
        unresolved_inequality="validated mu-interval cover and inclination minimax",
    )
