"""Terminal-hinge limits for the physical Family C (UUR) source chain.

Only physical joint 5 is restricted.  The compatibility equation ``g(t)=0``
and hinge filter ``h(t)`` are evaluated on the *same* triangle-circle
parameter.  Numerical roots may provide FK-verified witnesses, but they are
not used by themselves to certify exclusion.  Exclusion is returned only for
an impossible triangle, a singleton triangle, an exactly identified
positive-dimensional stratum, or the retained repeated-root control.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Literal, TypeAlias

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .limits import (
    LiftedIntervalSet,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from .source import fk

Lengths: TypeAlias = tuple[float, float, float]
Vector: TypeAlias = NDArray[np.float64]
Angles5: TypeAlias = tuple[float, float, float, float, float]
DecisionKind = Literal["YES", "NO", "UNKNOWN"]
_LIMIT_TOL = 0.0


@dataclass(frozen=True, slots=True)
class RootEvidence:
    """One retained parameter value and its coupled ``g``/``h`` values."""

    parameter: float
    compatibility: float
    hinge_cosine: float
    multiplicity: Literal["ordinary", "repeated", "continuous", "singleton"]


@dataclass(frozen=True, slots=True)
class HingeCandidate:
    """An admitted lifted physical source pose."""

    parameter: float | None
    source_q: Angles5
    physical_q5: float
    q5_turns: int
    active_lower: bool
    active_upper: bool
    hinge_cosine: float
    position_residual: float
    direction_residual: float
    contact: str | None = None


@dataclass(frozen=True, slots=True)
class LimitedCDirection:
    """Pointwise decision for a Family-C request with only joint 5 limited."""

    decision: DecisionKind
    method: str
    wrist_radius: float
    triangle_interval: tuple[float, float]
    compatibility_coefficients: tuple[float, float, float, float, float] | None
    hinge_coefficients: tuple[float, float, float] | None
    roots: tuple[RootEvidence, ...]
    candidates: tuple[HingeCandidate, ...]
    unresolved: str | None = None


def _validate(
    lengths: Lengths,
    target: ArrayLike,
    pointing: ArrayLike,
    terminal: PhysicalJointLimit,
) -> tuple[Lengths, Vector, Vector, float]:
    if len(lengths) != 3 or not all(math.isfinite(value) for value in lengths):
        raise ValueError("Expected three finite lengths")
    a, b, c = (float(value) for value in lengths)
    if a <= 0.0 or b <= 0.0 or c < 0.0:
        raise ValueError("Expected a,b > 0 and c >= 0")
    point = np.asarray(target, dtype=np.float64)
    direction = np.asarray(pointing, dtype=np.float64)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected a finite Cartesian target")
    if direction.shape != (3,) or not np.isfinite(direction).all():
        raise ValueError("Expected a finite unit pointing vector")
    norm = float(np.linalg.norm(direction))
    if abs(norm - 1.0) > 2e-12:
        raise ValueError("Expected a unit pointing vector")
    if terminal.order != 5:
        raise ValueError("The terminal-hinge theorem requires physical joint 5")
    scale = max(a, b, c, float(np.linalg.norm(point)), 1.0)
    return (a, b, c), point, direction / norm, scale


def _rz(angle: float) -> Vector:
    cosine, sine = math.cos(angle), math.sin(angle)
    return np.array(
        ((cosine, -sine, 0.0), (sine, cosine, 0.0), (0.0, 0.0, 1.0))
    )


def _exact_global_outer_excluded(
    lengths: Lengths, point: Vector, direction: Vector
) -> bool:
    authored = tuple(Fraction(str(float(value))) for value in direction)
    if sum(value * value for value in authored) != 1:
        return False
    first, second, terminal = (Fraction(str(value)) for value in lengths)
    wrist_squared = sum(
        (Fraction(str(float(value))) - terminal * component) ** 2
        for value, component in zip(point, authored, strict=True)
    )
    return wrist_squared > (first + second) ** 2


def _ry(angle: float) -> Vector:
    cosine, sine = math.cos(angle), math.sin(angle)
    return np.array(
        ((cosine, 0.0, sine), (0.0, 1.0, 0.0), (-sine, 0.0, cosine))
    )


def _trig_coefficients(
    a: float, wrist: Vector, direction: Vector, center: Vector, e1: Vector, e2: Vector
) -> tuple[float, float, float, float, float]:
    """Coefficients of ``g`` in ``1,cos(t),sin(t),cos(2t),sin(2t)``."""

    normal = np.cross(wrist, direction)
    z0, z1, z2 = float(center[2]), float(e1[2]), float(e2[2])
    n1, n2 = float(np.dot(normal, e1)), float(np.dot(normal, e2))
    return (
        float(normal[2] - a * np.cross(center, direction)[2] - 0.5 * (z1 * n1 + z2 * n2)),
        float(-a * np.cross(e1, direction)[2] - z0 * n1),
        float(-a * np.cross(e2, direction)[2] - z0 * n2),
        -0.5 * (z1 * n1 - z2 * n2),
        -0.5 * (z1 * n2 + z2 * n1),
    )


def _hinge_coefficients(
    a: float, b: float, wrist: Vector, direction: Vector, center: Vector, e1: Vector, e2: Vector
) -> tuple[float, float, float]:
    return (
        float(np.dot(wrist - a * center, direction) / b),
        float(-a * np.dot(e1, direction) / b),
        float(-a * np.dot(e2, direction) / b),
    )


def _evaluate_trig(coefficients: tuple[float, float, float, float, float], t: float) -> float:
    c0, c1, s1, c2, s2 = coefficients
    return c0 + c1 * math.cos(t) + s1 * math.sin(t) + c2 * math.cos(2 * t) + s2 * math.sin(2 * t)


def _evaluate_h(coefficients: tuple[float, float, float], t: float) -> float:
    h0, hc, hs = coefficients
    return h0 + hc * math.cos(t) + hs * math.sin(t)


def _poly(coefficients: tuple[float, ...], value: float) -> float:
    result = 0.0
    for coefficient in reversed(coefficients):
        result = result * value + coefficient
    return result


def _polynomial_roots(coefficients: tuple[float, ...]) -> tuple[float, ...]:
    """Retain sign-changing and repeated real roots in ``[-1,1]``."""

    terms = coefficients
    while terms and terms[-1] == 0.0:
        terms = terms[:-1]
    if len(terms) < 2:
        return ()
    magnitude = max(abs(value) for value in terms)
    scaled = tuple(value / magnitude for value in terms)
    derivative = tuple(index * scaled[index] for index in range(1, len(scaled)))
    partitions = tuple(sorted({-1.0, *_polynomial_roots(derivative), 1.0}))
    tolerance = 128.0 * math.ulp(1.0)
    roots = [value for value in partitions if abs(_poly(scaled, value)) <= tolerance]
    for left, right in pairwise(partitions):
        f_left, f_right = _poly(scaled, left), _poly(scaled, right)
        if not ((f_left < 0.0 < f_right) or (f_right < 0.0 < f_left)):
            continue
        for _ in range(60):
            middle = (left + right) / 2.0
            f_middle = _poly(scaled, middle)
            if f_middle == 0.0:
                left = right = middle
                break
            if (f_middle < 0.0) == (f_left < 0.0):
                left, f_left = middle, f_middle
            else:
                right = middle
        roots.append((left + right) / 2.0)
    return tuple(roots)


def _quartic(
    coefficients: tuple[float, float, float, float, float]
) -> tuple[float, float, float, float, float]:
    c0, c1, s1, c2, s2 = coefficients
    return (
        c0 + c1 + c2,
        2.0 * s1 + 4.0 * s2,
        2.0 * c0 - 6.0 * c2,
        2.0 * s1 - 4.0 * s2,
        c0 - c1 + c2,
    )


def _root_parameters(
    coefficients: tuple[float, float, float, float, float]
) -> tuple[float, ...]:
    roots: list[float] = []
    for phase, terms in (
        (0.0, _quartic(coefficients)),
        (math.pi, _quartic((coefficients[0], -coefficients[1], -coefficients[2], coefficients[3], coefficients[4]))),
    ):
        for value in _polynomial_roots(terms):
            angle = math.remainder(phase + 2.0 * math.atan2(value, 1.0), math.tau)
            if not any(abs(math.remainder(angle - old, math.tau)) <= 2e-12 for old in roots):
                roots.append(angle)
    return tuple(sorted(roots))


def _source_cosine_intervals(terminal: PhysicalJointLimit) -> tuple[tuple[float, float], ...]:
    domain = terminal.source_domain()
    if isinstance(domain, Unrestricted):
        return ((-1.0, 1.0),)
    if isinstance(domain, LockedAngle):
        value = math.cos(domain.value)
        return ((value, value),)
    assert isinstance(domain, LiftedIntervalSet)
    result: list[tuple[float, float]] = []
    for component in domain.components:
        values = [math.cos(component.lower), math.cos(component.upper)]
        first = math.ceil(component.lower / math.pi)
        last = math.floor(component.upper / math.pi)
        values.extend(math.cos(index * math.pi) for index in range(first, last + 1))
        result.append((min(values), max(values)))
    result.sort()
    merged: list[tuple[float, float]] = []
    for low, high in result:
        if merged and low <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], high))
        else:
            merged.append((low, high))
    return tuple(merged)


def _domain_angles(terminal: PhysicalJointLimit) -> tuple[float, ...]:
    """Finite witness candidates only; never used as an exclusion proof."""

    domain = terminal.source_domain()
    if isinstance(domain, Unrestricted):
        return (0.0, -math.pi / 2.0, math.pi / 2.0, math.pi)
    if isinstance(domain, LockedAngle):
        return (domain.value,)
    assert isinstance(domain, LiftedIntervalSet)
    values: list[float] = []
    for component in domain.components:
        values.extend((component.lower, (component.lower + component.upper) / 2.0, component.upper))
        first = math.ceil(component.lower / (math.pi / 2.0))
        last = math.floor(component.upper / (math.pi / 2.0))
        values.extend(index * math.pi / 2.0 for index in range(first, last + 1))
    return tuple(dict.fromkeys(values))


def _shoulders(u: Vector, normal: Vector | None) -> tuple[tuple[float, float], ...]:
    horizontal = math.hypot(float(u[0]), float(u[1]))
    if horizontal > 2e-13:
        q1 = math.atan2(float(u[1]), float(u[0]))
        q2 = math.atan2(-float(u[2]), horizontal)
        return ((q1, q2), (q1 + math.pi, math.pi - q2))
    q2 = -math.pi / 2.0 if u[2] > 0.0 else math.pi / 2.0
    if normal is None:
        return ((0.0, q2), (math.pi / 2.0, q2))
    horizontal_normal = np.cross(np.array((0.0, 0.0, 1.0)), normal)
    q1 = (
        math.atan2(float(horizontal_normal[1]), float(horizontal_normal[0]))
        if float(np.linalg.norm(horizontal_normal)) > 2e-13
        else 0.0
    )
    if q2 < 0.0:
        q1 += math.pi
    return ((q1, q2), (q1 + math.pi, q2))


def _pose_candidates(
    lengths: Lengths,
    target: Vector,
    direction: Vector,
    u: Vector,
    terminal: PhysicalJointLimit,
    *,
    parameter: float | None,
    contact: str | None,
) -> tuple[HingeCandidate, ...]:
    a, b, c = lengths
    wrist = target - c * direction
    forearm = (wrist - a * u) / b
    cross = np.cross(forearm, direction)
    cross_norm = float(np.linalg.norm(cross))
    normals: tuple[Vector | None, ...]
    if cross_norm > 2e-13:
        unit = cross / cross_norm
        normals = (unit, -unit)
    else:
        normals = (None,)
    scale = max(*lengths, float(np.linalg.norm(target)), 1.0)
    tolerance = 3e-10 * scale
    accepted: list[HingeCandidate] = []
    for requested_normal in normals:
        for q1, q2 in _shoulders(u, requested_normal):
            shoulder = _rz(q1) @ _ry(q2)
            normal = requested_normal
            if normal is None:
                normal_candidate = np.cross(shoulder[:, 2], forearm)
                if float(np.linalg.norm(normal_candidate)) <= 2e-13:
                    normal_candidate = shoulder[:, 1]
                normal = normal_candidate / np.linalg.norm(normal_candidate)
            local = shoulder.T @ normal
            q3 = math.atan2(-float(local[0]), float(local[1]))
            forearm_frame = shoulder @ _rz(q3)
            relative_f = forearm_frame.T @ forearm
            relative_d = forearm_frame.T @ direction
            q4 = math.atan2(-float(relative_f[2]), float(relative_f[0]))
            q5 = math.atan2(-float(relative_d[2]), float(relative_d[0])) - q4
            lift = terminal.select_lift(q5, tolerance=_LIMIT_TOL)
            if lift is None:
                continue
            q = (q1, q2, q3, q4, lift.source_angle)
            pose = fk("C", lengths, q)
            position_residual = float(np.linalg.norm(pose.position - target))
            direction_residual = float(np.linalg.norm(pose.direction - direction))
            if position_residual > tolerance or direction_residual > 3e-10:
                continue
            hinge_cosine = float(np.dot(forearm, direction))
            admitted_candidate = HingeCandidate(
                parameter,
                q,
                lift.physical_angle,
                lift.turns,
                lift.active_lower,
                lift.active_upper,
                hinge_cosine,
                position_residual,
                direction_residual,
                contact,
            )
            if not any(
                max(abs(math.remainder(x - y, math.tau)) for x, y in zip(admitted_candidate.source_q, old.source_q, strict=True))
                <= 2e-12
                for old in accepted
            ):
                accepted.append(admitted_candidate)
    return tuple(accepted)


def _identity_parameters(
    hinge: tuple[float, float, float], terminal: PhysicalJointLimit
) -> tuple[float, ...]:
    h0, hc, hs = hinge
    amplitude = math.hypot(hc, hs)
    if amplitude == 0.0:
        return (0.0,)
    phase = math.atan2(hs, hc)
    result: list[float] = []
    for angle in _domain_angles(terminal):
        ratio = (math.cos(angle) - h0) / amplitude
        if -1.0 - 2e-13 <= ratio <= 1.0 + 2e-13:
            offset = math.acos(max(-1.0, min(1.0, ratio)))
            result.extend((phase + offset, phase - offset))
    return tuple(dict.fromkeys(math.remainder(value, math.tau) for value in result))


def _special_repeated_cosine_squared(
    coefficients: tuple[float, float, float, float, float]
) -> bool:
    c0, c1, s1, c2, s2 = coefficients
    return (
        c0 > 0.0
        and c0 == c2
        and c1 == 0.0
        and s1 == 0.0
        and s2 == 0.0
    )


def direction(
    lengths: Lengths,
    target: ArrayLike,
    pointing: ArrayLike,
    terminal: PhysicalJointLimit,
) -> LimitedCDirection:
    """Apply a physical q5 domain without decoupling ``g`` from ``h``."""

    checked, point, requested, scale = _validate(lengths, target, pointing, terminal)
    a, b, c = checked
    wrist = point - c * requested
    rho = float(np.linalg.norm(wrist))
    triangle = (abs(a - b), a + b)
    guard = 128.0 * math.ulp(max(scale, rho, *triangle, 1.0))
    if _exact_global_outer_excluded(checked, point, requested):
        return LimitedCDirection(
            "NO", "exact proximal-triangle outer exclusion", rho,
            triangle, None, None, (), (),
        )
    if rho < triangle[0] - guard or rho > triangle[1] + guard:
        return LimitedCDirection(
            "NO", "strict proximal-triangle exclusion", rho, triangle, None, None, (), ()
        )
    if rho < triangle[0] or rho > triangle[1]:
        return LimitedCDirection(
            "UNKNOWN", "proximal contact comparison unresolved", rho, triangle, None, None, (), (),
            "outward bound for |a-b| <= ||w|| <= a+b",
        )

    if rho == 0.0:
        if a != b:
            return LimitedCDirection(
                "NO", "zero wrist requires equal proximal links", rho, triangle, None, None, (), ()
            )
        for angle in _domain_angles(terminal):
            reference = np.array((0.0, 0.0, 1.0))
            transverse = reference - float(np.dot(reference, requested)) * requested
            if float(np.linalg.norm(transverse)) <= 2e-13:
                reference = np.array((1.0, 0.0, 0.0))
                transverse = reference - float(np.dot(reference, requested)) * requested
            transverse /= np.linalg.norm(transverse)
            forearm = math.cos(angle) * requested + math.sin(angle) * transverse
            zero_wrist_candidates = _pose_candidates(
                checked, point, requested, -forearm, terminal, parameter=None, contact="W=0"
            )
            if zero_wrist_candidates:
                return LimitedCDirection(
                    "YES", "equal-link zero-wrist planar construction", rho, triangle,
                    None, None, (), zero_wrist_candidates,
                )
        return LimitedCDirection(
            "UNKNOWN", "zero-wrist construction did not produce an admitted lift", rho,
            triangle, None, None, (), (), "continuous normal family",
        )

    axis = wrist / rho
    denominator = 4.0 * a * rho
    sine_numerator = (b - a + rho) * (b + a - rho)
    cosine_numerator = (a + rho + b) * (a + rho - b)
    product_guard = 256.0 * math.ulp(max(scale * scale, 1.0))
    if sine_numerator < 0.0 or cosine_numerator < 0.0:
        qualifier = (
            "triangle-circle height left its roundoff enclosure"
            if sine_numerator >= -product_guard and cosine_numerator >= -product_guard
            else "strict factored triangle exclusion"
        )
        return LimitedCDirection(
            "UNKNOWN", qualifier, rho, triangle,
            None, None, (), (), "-1 <= triangle height <= 1",
        )
    sine_half = math.sqrt(max(0.0, sine_numerator) / denominator)
    cosine_half = math.sqrt(max(0.0, cosine_numerator) / denominator)
    stable_radius = 2.0 * sine_half * cosine_half
    direct_height = (rho * rho + a * a - b * b) / (2.0 * a * rho)
    direct_radius = math.sqrt(
        max(0.0, (1.0 - direct_height) * (1.0 + direct_height))
    )
    height = direct_height
    center = height * axis
    radius = stable_radius if direct_radius == 0.0 and stable_radius > 0.0 else direct_radius
    reference = np.array((0.0, 0.0, 1.0)) if abs(float(axis[2])) < 0.8 else np.array((1.0, 0.0, 0.0))
    e1 = np.cross(axis, reference)
    e1 *= radius / np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    compatibility = _trig_coefficients(a, wrist, requested, center, e1, e2)
    hinge = _hinge_coefficients(a, b, wrist, requested, center, e1, e2)

    if radius == 0.0:
        u = center
        g_value = _evaluate_trig(compatibility, 0.0)
        h_value = _evaluate_h(hinge, 0.0)
        root = RootEvidence(0.0, g_value, h_value, "singleton")
        g_guard = 256.0 * math.ulp(max(1.0, *(abs(value) for value in compatibility)))
        if abs(g_value) > g_guard:
            return LimitedCDirection(
                "NO", "singleton triangle violates the compatibility equation", rho,
                triangle, compatibility, hinge, (root,), (),
            )
        singleton_candidates = _pose_candidates(
            checked, point, requested, u, terminal, parameter=0.0,
            contact="proximal triangle contact",
        )
        if singleton_candidates:
            return LimitedCDirection(
                "YES", "singleton triangle and closed hinge endpoint", rho, triangle,
                compatibility, hinge, (root,), singleton_candidates,
            )
        cosine_intervals = _source_cosine_intervals(terminal)
        if all(h_value < low - guard or h_value > high + guard for low, high in cosine_intervals):
            return LimitedCDirection(
                "NO", "singleton hinge cosine excluded by the physical q5 domain", rho,
                triangle, compatibility, hinge, (root,), (),
            )
        return LimitedCDirection(
            "UNKNOWN", "singleton hinge comparison touches a numerical boundary", rho,
            triangle, compatibility, hinge, (root,), (), "refine q5 endpoint comparison",
        )

    exactly_identical = all(value == 0.0 for value in compatibility)
    coefficient_scale = max(abs(value) for value in compatibility)
    near_identity = coefficient_scale <= 256.0 * math.ulp(1.0) and not exactly_identical
    if exactly_identical:
        h0, hc, hs = hinge
        amplitude = math.hypot(hc, hs)
        h_range = (h0 - amplitude, h0 + amplitude)
        cosine_intervals = _source_cosine_intervals(terminal)
        if all(h_range[1] < low - guard or h_range[0] > high + guard for low, high in cosine_intervals):
            return LimitedCDirection(
                "NO", "identically-zero compatibility circle has disjoint hinge-cosine ranges",
                rho, triangle, compatibility, hinge, (), (),
            )
        roots: list[RootEvidence] = []
        identity_candidates: list[HingeCandidate] = []
        for parameter in _identity_parameters(hinge, terminal):
            u = center + math.cos(parameter) * e1 + math.sin(parameter) * e2
            h_value = _evaluate_h(hinge, parameter)
            roots.append(RootEvidence(parameter, 0.0, h_value, "continuous"))
            identity_candidates.extend(
                _pose_candidates(
                    checked, point, requested, u, terminal, parameter=parameter,
                    contact="g identically zero",
                )
            )
        if identity_candidates:
            return LimitedCDirection(
                "YES", "identically-zero compatibility circle with coupled hinge witness",
                rho, triangle, compatibility, hinge, tuple(roots), tuple(identity_candidates),
            )
        return LimitedCDirection(
            "UNKNOWN", "continuous compatibility circle intersects the cosine image but no lift verified",
            rho, triangle, compatibility, hinge, tuple(roots), (),
            "construct or enclose the touching hinge root",
        )

    parameters = _root_parameters(compatibility)
    repeated_control = _special_repeated_cosine_squared(compatibility)
    roots = []
    regular_candidates: list[HingeCandidate] = []
    root_guard = 2e-10 * max(1.0, coefficient_scale)
    for parameter in parameters:
        g_value = _evaluate_trig(compatibility, parameter)
        h_value = _evaluate_h(hinge, parameter)
        multiplicity: Literal["ordinary", "repeated"] = (
            "repeated" if repeated_control else "ordinary"
        )
        roots.append(RootEvidence(parameter, g_value, h_value, multiplicity))
        if abs(g_value) > root_guard:
            continue
        u = center + math.cos(parameter) * e1 + math.sin(parameter) * e2
        regular_candidates.extend(
            _pose_candidates(
                checked, point, requested, u, terminal, parameter=parameter, contact=None
            )
        )
    if regular_candidates:
        return LimitedCDirection(
            "YES", "coupled compatibility roots filtered by the same-root hinge values",
            rho, triangle, compatibility, hinge, tuple(roots), tuple(regular_candidates),
        )
    if repeated_control and roots:
        cosine_intervals = _source_cosine_intervals(terminal)
        if all(
            all(root.hinge_cosine < low - guard or root.hinge_cosine > high + guard for low, high in cosine_intervals)
            for root in roots
        ):
            return LimitedCDirection(
                "NO", "complete repeated compatibility roots exclude the hinge cosine",
                rho, triangle, compatibility, hinge, tuple(roots), (),
            )
    qualifier = "near-zero coefficients are not an identity proof" if near_identity else "numerical root isolation is witness-only"
    return LimitedCDirection(
        "UNKNOWN", qualifier, rho, triangle, compatibility, hinge, tuple(roots), (),
        "validated root enclosures for every compatibility branch",
    )
