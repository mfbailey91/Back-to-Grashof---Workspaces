"""Exact marked planar records and explicit Work05 source lifts.

This module establishes only the three axis-restricted planar embeddings from
``docs/pointing_program/05_PLANAR_SLICE.md``.  It does not run continuation and
does not turn a sampled section into a global spatial certificate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, TypeAlias

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .section_frame import FAMILY_B_EQUATOR_FRAME, SectionFrame
from .source import fk, task_jacobian

Array = NDArray[np.float64]
Lengths: TypeAlias = tuple[float, float, float]
Angles5: TypeAlias = tuple[float, float, float, float, float]
Vector3: TypeAlias = tuple[float, float, float]
Role = Literal["g", "a", "b", "c"]
PlanarFamily = Literal["A", "B", "C"]
NumericalReturn = Literal["NOT_RUN"]

_Z = np.array((0.0, 0.0, 1.0))
_ROLES: tuple[Role, ...] = ("g", "a", "b", "c")


def _fraction(value: float) -> Fraction:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Four-bar lengths must be finite")
    return Fraction(str(number))


def _ordered_lengths(
    a: float, b: float, c: float, g: float
) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    ground, first, second, terminal = (_fraction(value) for value in (g, a, b, c))
    values = ground, first, second, terminal
    if values[1] <= 0 or values[2] <= 0 or values[0] < 0 or values[3] < 0:
        raise ValueError("Require a,b > 0 and c,g >= 0")
    return values


def _tuple3(values: ArrayLike) -> Vector3:
    vector = np.asarray(values, dtype=float)
    if vector.shape != (3,):
        raise ValueError("Expected a three-vector")
    return float(vector[0]), float(vector[1]), float(vector[2])


def _tuple5(values: ArrayLike) -> Angles5:
    vector = np.asarray(values, dtype=float)
    if vector.shape != (5,):
        raise ValueError("Expected five angles")
    return (
        float(vector[0]),
        float(vector[1]),
        float(vector[2]),
        float(vector[3]),
        float(vector[4]),
    )


@dataclass(frozen=True, slots=True)
class ShortestRoleDecision:
    """Independent classical role test, without using wrist margins."""

    applicable: bool
    assembly: bool
    G: Fraction
    shortest_roles: tuple[Role, ...]
    longest_roles: tuple[Role, ...]
    designated_full: bool | None


def classify_shortest_role(a: float, b: float, c: float, g: float) -> ShortestRoleDecision:
    """Classify the designated terminal by sorted roles and the Grashof index.

    Decimal input tokens are interpreted exactly.  The implementation is
    intentionally independent of the direct inner/outer wrist inequalities.
    """

    values = _ordered_lengths(a, b, c, g)
    shortest, longest = min(values), max(values)
    shortest_roles = tuple(
        role for role, value in zip(_ROLES, values, strict=True) if value == shortest
    )
    longest_roles = tuple(
        role for role, value in zip(_ROLES, values, strict=True) if value == longest
    )
    middle_sum = sum(values, Fraction()) - shortest - longest
    grashof_index = middle_sum - shortest - longest
    assembly = 2 * longest <= sum(values, Fraction())
    applicable = values[0] > 0 and values[3] > 0
    designated = (
        assembly and grashof_index >= 0 and bool(set(shortest_roles).intersection(("g", "c")))
    )
    return ShortestRoleDecision(
        applicable,
        assembly,
        grashof_index,
        shortest_roles,
        longest_roles,
        designated if applicable else None,
    )


@dataclass(frozen=True, slots=True)
class MarkedGrashofRecord:
    """Ordered four-bar decision with equality and provenance kept explicit."""

    a: float
    b: float
    c: float
    g: float
    G: Fraction
    inversion: str
    assembly: bool
    assembly_margin: Fraction
    inner_margin: Fraction
    outer_margin: Fraction
    contacts: tuple[str, ...]
    shortest_roles: tuple[Role, ...]
    longest_roles: tuple[Role, ...]
    designated_full: bool
    role_classifier_full: bool | None
    planar_winding: int | None
    numerical_return: NumericalReturn = "NOT_RUN"


def _inversion(decision: ShortestRoleDecision, c: Fraction, g: Fraction) -> str:
    if g == 0 or c == 0:
        return "NOT_APPLICABLE_ZERO_MEMBER"
    if not decision.assembly:
        return "NOT_ASSEMBLED"
    if decision.G < 0:
        return "NON_GRASHOF_ROCKER"
    if decision.G == 0:
        return "GRASHOF_CHANGE_POINT"
    selected = set(decision.shortest_roles)
    if {"g", "c"}.issubset(selected):
        return "GROUND_TERMINAL_SHORTEST_TIE"
    if "c" in selected:
        return "TERMINAL_CRANK" if len(selected) == 1 else "TERMINAL_SHORTEST_TIE"
    if "g" in selected:
        return "GROUND_DOUBLE_CRANK" if len(selected) == 1 else "GROUND_SHORTEST_TIE"
    return "OTHER_SHORTEST_INVERSION"


def marked_grashof_record(a: float, b: float, c: float, g: float) -> MarkedGrashofRecord:
    """Build the direct marked-heading record and cross-check its role result."""

    ground, first, second, terminal = _ordered_lengths(a, b, c, g)
    role = classify_shortest_role(a, b, c, g)
    total = sum((ground, first, second, terminal), Fraction())
    assembly_margin = total - 2 * max(ground, first, second, terminal)
    inner_margin = abs(ground - terminal) - abs(first - second)
    outer_margin = first + second - ground - terminal
    assembly = assembly_margin >= 0
    designated_full = assembly and inner_margin >= 0 and outer_margin >= 0
    if role.applicable and role.designated_full != designated_full:
        raise AssertionError("Independent role and wrist-margin classifiers disagree")

    contacts: list[str] = []
    if assembly_margin == 0:
        contacts.append("ASSEMBLY")
    if role.G == 0:
        contacts.append("GRASHOF_CHANGE_POINT")
    if inner_margin == 0:
        contacts.append("INNER_WRIST")
    if outer_margin == 0:
        contacts.append("OUTER_WRIST")
    if len(role.shortest_roles) > 1:
        contacts.append("SHORTEST_TIE")
    if ground == 0:
        contacts.append("ZERO_GROUND")
    if terminal == 0:
        contacts.append("ZERO_TERMINAL")

    strict_planar_circuit = (
        designated_full and ground > 0 and terminal > 0 and inner_margin > 0 and outer_margin > 0
    )
    return MarkedGrashofRecord(
        float(first),
        float(second),
        float(terminal),
        float(ground),
        role.G,
        _inversion(role, terminal, ground),
        assembly,
        assembly_margin,
        inner_margin,
        outer_margin,
        tuple(contacts),
        role.shortest_roles,
        role.longest_roles,
        designated_full,
        role.designated_full,
        1 if strict_planar_circuit else None,
    )


@dataclass(frozen=True, slots=True)
class PlanarLift:
    """One explicit two-circle source pose, not a continuation measurement."""

    family: PlanarFamily
    lengths: Lengths
    target: Vector3
    theta: float
    section_lambda: float
    elbow_sign: Literal[-1, 1]
    q: Angles5
    wrist: Vector3
    elbow: Vector3
    direction: Vector3
    frame_digest: str
    virtual_beta: float
    virtual_alpha: float
    contact: str | None
    position_residual: float
    direction_residual: float
    locally_regular: bool
    planar_winding: int | None
    numerical_return: NumericalReturn = "NOT_RUN"


def _geometry(lengths: Lengths, target: ArrayLike) -> tuple[Lengths, Array, float]:
    values = tuple(float(value) for value in lengths)
    point = np.asarray(target, dtype=float)
    if (
        len(values) != 3
        or values[0] <= 0.0
        or values[1] <= 0.0
        or values[2] < 0.0
        or not np.isfinite(values).all()
        or point.shape != (3,)
        or not np.isfinite(point).all()
    ):
        raise ValueError("Expected finite a,b > 0, c >= 0 and a finite target")
    return (values[0], values[1], values[2]), point, sum(values)


def _plane_data(
    family: PlanarFamily, target: Array, theta: float, lam: float
) -> tuple[Array, Array, Array, Array, SectionFrame, float, float]:
    if not math.isfinite(theta) or not math.isfinite(lam):
        raise ValueError("Section angles must be finite")
    if family == "B":
        first = np.array((1.0, 0.0, 0.0))
        second = np.array((0.0, 1.0, 0.0))
        normal = _Z
        direction = math.cos(theta) * first + math.sin(theta) * second
        frame = FAMILY_B_EQUATOR_FRAME
        return first, second, normal, direction, frame, theta, -math.pi / 2.0
    if family not in ("A", "C"):
        raise ValueError("Planar slices are defined only for Families A, B and C")
    radial = np.array((math.cos(lam), math.sin(lam), 0.0))
    transverse = np.array((-math.sin(lam), math.cos(lam), 0.0))
    direction = math.cos(theta) * radial - math.sin(theta) * _Z
    frame = SectionFrame.world_meridian(lam)
    return radial, _Z, transverse, direction, frame, theta + math.pi / 2.0, 0.0


def planar_lifts(
    family: PlanarFamily,
    lengths: Lengths,
    target: ArrayLike,
    theta: float,
    *,
    lam: float = 0.0,
) -> tuple[PlanarLift, PlanarLift]:
    """Intersect the two proximal circles and lift both elbow signs to source FK.

    A and C require the target in the vertical plane at ``lam``.  B requires a
    horizontal target.  Equality contacts are returned explicitly; an
    infeasible direction raises ``ValueError`` instead of creating a sampled
    negative certificate.
    """

    checked, point, scale = _geometry(lengths, target)
    a, b, c = checked
    first, second, normal, direction, frame, beta, alpha = _plane_data(family, point, theta, lam)
    plane_error = abs(float(np.dot(point, normal)))
    tolerance = 128.0 * math.ulp(max(1.0, scale, float(np.linalg.norm(point))))
    if plane_error > tolerance:
        raise ValueError("Target does not lie in the selected planar section")

    target_2d = np.array((float(np.dot(point, first)), float(np.dot(point, second))))
    direction_2d = np.array((float(np.dot(direction, first)), float(np.dot(direction, second))))
    wrist_2d = target_2d - c * direction_2d
    wrist_radius = math.hypot(float(wrist_2d[0]), float(wrist_2d[1]))
    inner, outer = abs(a - b), a + b
    if wrist_radius < inner - tolerance or wrist_radius > outer + tolerance:
        raise ValueError("Requested direction has no two-circle intersection")
    if wrist_radius < inner or wrist_radius > outer:
        raise ValueError("Two-circle contact is numerically unresolved")

    contact: str | None = None
    if wrist_radius == 0.0:
        if a != b:
            raise ValueError("Coincident circle centers require equal proximal lengths")
        contact = "COINCIDENT_CIRCLES"
        base = math.atan2(float(direction_2d[1]), float(direction_2d[0]))
        elbow_angles = {-1: base - math.pi / 2.0, 1: base + math.pi / 2.0}
    else:
        base = math.atan2(float(wrist_2d[1]), float(wrist_2d[0]))
        radius_token = _fraction(wrist_radius)
        first_token, second_token = _fraction(a), _fraction(b)
        if radius_token == abs(first_token - second_token):
            contact = "INNER_WRIST"
        elif radius_token == first_token + second_token:
            contact = "OUTER_WRIST"

        # Evaluate the two-circle angle through factored half-angle gaps.
        # The usual law-of-cosines numerator rounds to one at a one-ulp
        # interior point and can collapse two regular elbows into a contact.
        if contact == "OUTER_WRIST":
            offset = 0.0
        elif contact == "INNER_WRIST":
            offset = 0.0 if a >= b else math.pi
        else:
            denominator = 4.0 * a * wrist_radius
            sine_half_squared = (
                (outer - wrist_radius) * (b + wrist_radius - a) / denominator
            )
            cosine_half_squared = (
                (a + wrist_radius - b) * (a + wrist_radius + b) / denominator
            )
            if sine_half_squared < 0.0 or cosine_half_squared < 0.0:
                raise ValueError("Two-circle half-angle left its roundoff enclosure")
            offset = 2.0 * math.atan2(
                math.sqrt(sine_half_squared), math.sqrt(cosine_half_squared)
            )
        elbow_angles = {-1: base - offset, 1: base + offset}

    ground = math.hypot(float(target_2d[0]), float(target_2d[1]))
    analytical_winding = marked_grashof_record(a, b, c, ground).planar_winding
    locally_regular = contact is None and inner < wrist_radius < outer and wrist_radius > 0.0
    results: list[PlanarLift] = []
    for sign in (-1, 1):
        proximal_heading = elbow_angles[sign]
        elbow_2d = a * np.array((math.cos(proximal_heading), math.sin(proximal_heading)))
        forearm_2d = wrist_2d - elbow_2d
        forearm_heading = math.atan2(float(forearm_2d[1]), float(forearm_2d[0]))
        if family == "B":
            q_array = np.array(
                (
                    proximal_heading,
                    forearm_heading - proximal_heading,
                    0.0,
                    theta - forearm_heading,
                    0.0,
                )
            )
        elif family == "A":
            q_array = np.array(
                (
                    lam,
                    -proximal_heading,
                    proximal_heading - forearm_heading,
                    0.0,
                    theta + forearm_heading,
                )
            )
        else:
            q_array = np.array(
                (
                    lam,
                    -proximal_heading,
                    0.0,
                    proximal_heading - forearm_heading,
                    theta + forearm_heading,
                )
            )
        pose = fk(family, checked, q_array)
        position_residual = float(np.linalg.norm(pose.position - point))
        direction_residual = float(np.linalg.norm(pose.direction - direction))
        if position_residual > 4.0 * tolerance or direction_residual > 4.0 * tolerance:
            raise AssertionError("Explicit planar angles failed production source FK")
        elbow = first * elbow_2d[0] + second * elbow_2d[1]
        wrist = point - c * direction
        results.append(
            PlanarLift(
                family,
                checked,
                _tuple3(point),
                float(theta),
                float(lam),
                sign,
                _tuple5(q_array),
                _tuple3(wrist),
                _tuple3(elbow),
                _tuple3(direction),
                frame.digest,
                beta,
                alpha,
                contact,
                position_residual,
                direction_residual,
                locally_regular,
                analytical_winding,
            )
        )
    return results[0], results[1]


def section_task_jacobian(
    family: PlanarFamily, lengths: Lengths, q: ArrayLike, plane_normal: ArrayLike
) -> Array:
    """Differentiate ``(p, n dot d)`` for a source pose on a fixed section."""

    angles = np.asarray(q, dtype=float)
    normal = np.asarray(plane_normal, dtype=float)
    if angles.shape != (5,) or normal.shape != (3,) or not np.isfinite(normal).all():
        raise ValueError("Expected five angles and a finite plane normal")
    pose = fk(family, lengths, angles)
    source_jacobian = task_jacobian(pose)
    return np.vstack((source_jacobian[:3], normal @ source_jacobian[3:]))


@dataclass(frozen=True, slots=True)
class TiltedCircleInterval:
    minimum_wrist_squared: float
    maximum_wrist_squared: float


def tilted_circle_wrist_interval(
    target: ArrayLike, terminal: float, plane_normal: ArrayLike
) -> TiltedCircleInterval:
    """Exact-form wrist-distance range on a great circle with fixed normal."""

    point = np.array(target, dtype=float, copy=True)
    normal = np.array(plane_normal, dtype=float, copy=True)
    if (
        point.shape != (3,)
        or normal.shape != (3,)
        or not np.isfinite(point).all()
        or not np.isfinite(normal).all()
    ):
        raise ValueError("Expected finite target and plane normal")
    magnitude = float(np.linalg.norm(normal))
    if magnitude == 0.0 or not math.isfinite(magnitude) or not math.isfinite(terminal):
        raise ValueError("Expected a finite nonzero normal and finite terminal length")
    normal /= magnitude
    radius_squared = float(np.dot(point, point))
    # A direct cross product retains a small in-plane component when the
    # target is nearly parallel to the section normal.  Subtracting two
    # nearly equal squared norms can erase the entire physical variation.
    in_plane = float(np.linalg.norm(np.cross(normal, point)))
    center = radius_squared + terminal * terminal
    span = 2.0 * terminal * in_plane
    return TiltedCircleInterval(center - span, center + span)


def family_c_control_bound() -> float:
    """Return a rationally certified strict lower bound for the C exclusion."""

    h = Fraction(199, 200)
    dx, dy = Fraction(-112, 113), Fraction(15, 113)
    sine_squared = 1 - h * h
    rational_part = h * dy * (1 - 2 * sine_squared)
    lower = Fraction(30453, 1_000_000)
    remainder = rational_part - lower
    # ``rational_part - |dx|*sqrt(sine_squared) > lower`` follows by
    # squaring only after retaining the positive-side guard.
    if remainder <= 0 or remainder * remainder <= dx * dx * sine_squared:
        raise AssertionError("chosen Family-C lower bound is not strictly certified")
    return float(lower)
