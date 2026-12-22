"""Analytical physical-stop controls for Family B (RUU).

This module implements the exact one-stop height and base-arc results from
Work 04.1 and a branch-complete inverse on the regular strata.  Angle domains
are the lifted physical domains defined in :mod:`.limits`; geometric angles
are periodic only while a candidate lift is selected.

The interval helpers are proofs on their stated one-dimensional domains.  The
inverse never turns an unsuccessful finite search on a singular free set into
an exclusion: axial wrists and distal poles remain ``UNKNOWN`` unless an
admitted source-FK witness is constructed.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, TypeAlias

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .b_atlas import classify
from .limits import (
    AdmissibleLift,
    IntegerLiftRange,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from .source import fk

Vector = NDArray[np.float64]
Lengths: TypeAlias = tuple[float, float, float]
Decision = Literal["YES", "NO", "UNKNOWN"]
SphereKind = Literal["FULL", "PARTIAL", "NONE", "UNKNOWN"]

_ANGLE_TOL = 2e-12
_FK_TOL = 2e-10
_LIMIT_TOL = 0.0


@dataclass(frozen=True, slots=True, order=True)
class ClosedInterval:
    """One finite inclusive scalar interval."""

    lower: float
    upper: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.lower) or not math.isfinite(self.upper):
            raise ValueError("interval endpoints must be finite")
        if self.lower > self.upper:
            raise ValueError("interval endpoints must be ordered")


@dataclass(frozen=True, slots=True)
class PitchSphereDecision:
    """Whole-direction-sphere result for a q3-only physical stop."""

    kind: SphereKind
    ideal_kind: Literal["FULL", "PARTIAL", "NONE"]
    required_height: ClosedInterval
    allowed_heights: tuple[ClosedInterval, ...]
    contained: bool
    intersects: bool
    contacts: tuple[str, ...]
    method: str = "EXACT_PITCH_HEIGHT_UNION"


@dataclass(frozen=True, slots=True)
class BaseArcRange:
    """Squared shoulder-to-wrist distance image of one q1 component."""

    component_index: int | None
    squared: ClosedInterval
    minimizing_angles: tuple[float, ...]
    maximizing_angles: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class BranchLift:
    joint_name: str
    geometric_angle: float
    ranges: tuple[IntegerLiftRange, ...]
    selected: AdmissibleLift | None


@dataclass(frozen=True, slots=True)
class BranchRecord:
    branch_id: str
    base_sheet: int
    shoulder_sheet: int
    wrist_sheet: int
    geometric_angles: tuple[float, float, float, float, float]
    lifts: tuple[BranchLift, ...]
    accepted: bool
    rejection_reasons: tuple[str, ...]
    source_angles: tuple[float, float, float, float, float] | None = None
    physical_angles: tuple[float, float, float, float, float] | None = None
    position_residual: float | None = None
    direction_residual: float | None = None
    contacts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DegeneracyRecord:
    stratum: str
    dimension: int
    disposition: Literal["HANDLED", "UNKNOWN"]
    required_evidence: str


@dataclass(frozen=True, slots=True)
class DirectionDecision:
    decision: Decision
    ideal_decision: Decision
    method: str
    exhaustive: bool
    profile_digest: str
    base_ranges: tuple[BaseArcRange, ...]
    branches: tuple[BranchRecord, ...]
    degeneracies: tuple[DegeneracyRecord, ...]
    witness: BranchRecord | None = None
    exclusion: str | None = None


def _merge(intervals: Iterable[ClosedInterval]) -> tuple[ClosedInterval, ...]:
    ordered = sorted(intervals)
    if not ordered:
        return ()
    result = [ordered[0]]
    for interval in ordered[1:]:
        previous = result[-1]
        if interval.lower <= previous.upper:
            result[-1] = ClosedInterval(previous.lower, max(previous.upper, interval.upper))
        else:
            result.append(interval)
    return tuple(result)


def _contains_multiple(lower: float, upper: float, phase: float) -> bool:
    return math.ceil((lower - phase) / math.tau) <= math.floor(
        (upper - phase) / math.tau
    )


def _source_components(
    domain: PhysicalJointLimit | Unrestricted | LockedAngle | LiftedIntervalSet,
) -> tuple[tuple[int | None, ClosedInterval | None], ...]:
    source = domain.source_domain() if isinstance(domain, PhysicalJointLimit) else domain
    if isinstance(source, Unrestricted):
        return ((None, None),)
    if isinstance(source, LockedAngle):
        interval = ClosedInterval(source.value, source.value)
        return ((0, interval),)
    if not isinstance(source, LiftedIntervalSet):
        raise TypeError("Expected a physical joint or lifted angle domain")
    return tuple(
        (index, ClosedInterval(component.lower, component.upper))
        for index, component in enumerate(source.components)
    )


def pitch_height_intervals(
    b: float,
    domain: PhysicalJointLimit | Unrestricted | LockedAngle | LiftedIntervalSet,
) -> tuple[ClosedInterval, ...]:
    """Return the exact image ``{-b*sin(q3)}`` of a lifted domain union."""

    if not math.isfinite(b) or b <= 0.0:
        raise ValueError("b must be finite and positive")
    images: list[ClosedInterval] = []
    for _, component in _source_components(domain):
        if component is None or component.upper - component.lower >= math.tau:
            images.append(ClosedInterval(-b, b))
            continue
        values = [math.sin(component.lower), math.sin(component.upper)]
        if _contains_multiple(component.lower, component.upper, math.pi / 2.0):
            values.append(1.0)
        if _contains_multiple(component.lower, component.upper, -math.pi / 2.0):
            values.append(-1.0)
        images.append(ClosedInterval(-b * max(values), -b * min(values)))
    return _merge(images)


def _interval_subset(required: ClosedInterval, available: tuple[ClosedInterval, ...]) -> bool:
    cursor = required.lower
    for interval in available:
        if interval.upper < cursor:
            continue
        if interval.lower > cursor:
            return False
        cursor = max(cursor, interval.upper)
        if cursor >= required.upper:
            return True
    return False


def _interval_intersects(required: ClosedInterval, available: tuple[ClosedInterval, ...]) -> bool:
    return any(
        max(required.lower, item.lower) <= min(required.upper, item.upper)
        for item in available
    )


def classify_pitch_sphere(
    lengths: Lengths,
    target: ArrayLike,
    pitch: PhysicalJointLimit | Unrestricted | LockedAngle | LiftedIntervalSet,
) -> PitchSphereDecision:
    """Classify the exact q3-only height slab for a Family-B target.

    A ``NONE`` from disjoint height ranges is an exact stop exclusion.  Where
    the unrestricted target is merely PARTIAL, a height intersection alone
    does not prove an admitted direction, so this routine conservatively
    returns ``UNKNOWN``; :func:`direction` can provide a verified witness.
    """

    geometry, point, _direction, _scale = _geometry(lengths, target, (1.0, 0.0, 0.0))
    _a, b, c = geometry
    ideal = classify(geometry, point).kind
    required = ClosedInterval(float(point[2]) - c, float(point[2]) + c)
    allowed = pitch_height_intervals(b, pitch)
    contained = _interval_subset(required, allowed)
    intersects = _interval_intersects(required, allowed)
    contacts: list[str] = []
    for endpoint_name, endpoint in (("lower", required.lower), ("upper", required.upper)):
        if any(endpoint == item.lower or endpoint == item.upper for item in allowed):
            contacts.append(f"sphere-{endpoint_name}:pitch-height-endpoint")
    if ideal == "NONE" or not intersects:
        kind: SphereKind = "NONE"
    elif ideal == "FULL" and contained:
        kind = "FULL"
    elif ideal == "FULL":
        kind = "PARTIAL"
    else:
        kind = "UNKNOWN"
    return PitchSphereDecision(
        kind,
        ideal,
        required,
        allowed,
        contained,
        intersects,
        tuple(contacts),
    )


def _critical_lifts(lower: float, upper: float, phase: float) -> tuple[float, ...]:
    first = math.ceil((lower - phase) / math.tau)
    last = math.floor((upper - phase) / math.tau)
    return tuple(phase + turn * math.tau for turn in range(first, last + 1))


def base_arc_ranges(
    lengths: Lengths,
    wrist: ArrayLike,
    base: PhysicalJointLimit | Unrestricted | LockedAngle | LiftedIntervalSet,
) -> tuple[BaseArcRange, ...]:
    """Return exact connected images of ``D^2(q1)`` on the allowed base arcs."""

    geometry, point, _direction, _scale = _geometry(lengths, wrist, (1.0, 0.0, 0.0))
    a, _b, _c = geometry
    radial = math.hypot(float(point[0]), float(point[1]))
    height = float(point[2])
    azimuth = math.atan2(float(point[1]), float(point[0])) if radial else 0.0
    constant = radial * radial + height * height + a * a

    result: list[BaseArcRange] = []
    for index, component in _source_components(base):
        if radial == 0.0:
            value = constant
            result.append(BaseArcRange(index, ClosedInterval(value, value), (), ()))
            continue
        if component is None or component.upper - component.lower >= math.tau:
            result.append(
                BaseArcRange(
                    index,
                    ClosedInterval((radial - a) ** 2 + height * height,
                                   (radial + a) ** 2 + height * height),
                    (azimuth,),
                    (azimuth + math.pi,),
                )
            )
            continue
        candidates = [component.lower, component.upper]
        minima = _critical_lifts(component.lower, component.upper, azimuth)
        maxima = _critical_lifts(component.lower, component.upper, azimuth + math.pi)
        candidates.extend(minima)
        candidates.extend(maxima)

        def squared(angle: float) -> float:
            return constant - 2.0 * a * radial * math.cos(angle - azimuth)

        values = tuple((angle, squared(angle)) for angle in candidates)
        low = min(value for _, value in values)
        high = max(value for _, value in values)
        roundoff = 16.0 * max(math.ulp(low), math.ulp(high), math.ulp(constant))
        minimizing = tuple(angle for angle, value in values if abs(value - low) <= roundoff)
        maximizing = tuple(angle for angle, value in values if abs(value - high) <= roundoff)
        result.append(
            BaseArcRange(
                index,
                ClosedInterval(low, high),
                tuple(dict.fromkeys(minimizing)),
                tuple(dict.fromkeys(maximizing)),
            )
        )
    return tuple(result)


def _geometry(
    lengths: Lengths, target: ArrayLike, requested: ArrayLike
) -> tuple[Lengths, Vector, Vector, float]:
    if len(lengths) != 3 or not all(math.isfinite(value) for value in lengths):
        raise ValueError("Expected three finite lengths")
    a, b, c = lengths
    if a <= 0.0 or b <= 0.0 or c < 0.0:
        raise ValueError("Expected a,b > 0 and c >= 0")
    point = np.asarray(target, dtype=np.float64)
    heading = np.asarray(requested, dtype=np.float64)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected a finite target")
    if heading.shape != (3,) or not np.isfinite(heading).all():
        raise ValueError("Expected a finite unit direction")
    magnitude = float(np.linalg.norm(heading))
    if abs(magnitude - 1.0) > _ANGLE_TOL:
        raise ValueError("Expected a unit direction")
    heading /= magnitude
    scale = max(a, b, c, float(np.max(np.abs(point))), 1.0)
    return lengths, point, heading, scale


def _profile(profile: LimitProfile) -> None:
    if profile.family != "B" or len(profile.joints) != 5:
        raise ValueError("Expected a five-joint Family B limit profile")


def _exact_global_outer_excluded(
    lengths: Lengths, point: Vector, heading: Vector
) -> bool:
    authored = tuple(Fraction(str(float(value))) for value in heading)
    if sum(value * value for value in authored) != 1:
        return False
    first, second, terminal = (Fraction(str(value)) for value in lengths)
    wrist_squared = sum(
        (Fraction(str(float(value))) - terminal * component) ** 2
        for value, component in zip(point, authored, strict=True)
    )
    return wrist_squared > (first + second) ** 2


def _any_source_angle(joint: PhysicalJointLimit) -> float:
    source = joint.source_domain()
    if isinstance(source, Unrestricted):
        return 0.0
    if isinstance(source, LockedAngle):
        return source.value
    component = source.components[0]
    return (component.lower + component.upper) / 2.0


def _branch(
    *,
    profile: LimitProfile,
    lengths: Lengths,
    target: Vector,
    requested: Vector,
    scale: float,
    branch_id: str,
    base_sheet: int,
    shoulder_sheet: int,
    wrist_sheet: int,
    angles: tuple[float, float, float, float, float],
    contacts: tuple[str, ...],
) -> BranchRecord:
    lifts = tuple(
        BranchLift(
            joint.name,
            angle,
            joint.lift_ranges(angle, tolerance=_LIMIT_TOL),
            joint.select_lift(angle, tolerance=_LIMIT_TOL),
        )
        for joint, angle in zip(profile.joints, angles, strict=True)
    )
    missing = tuple(item.joint_name for item in lifts if item.selected is None)
    if missing:
        return BranchRecord(
            branch_id,
            base_sheet,
            shoulder_sheet,
            wrist_sheet,
            angles,
            lifts,
            False,
            tuple(f"{name}: no admitted physical lift" for name in missing),
            contacts=contacts,
        )
    selected = tuple(item.selected for item in lifts)
    admitted = tuple(item for item in selected if item is not None)
    source_values = tuple(item.source_angle for item in admitted)
    physical_values = tuple(item.physical_angle for item in admitted)
    if len(source_values) != 5 or len(physical_values) != 5:  # pragma: no cover
        raise AssertionError("Family B requires five selected lifts")
    source = (
        source_values[0],
        source_values[1],
        source_values[2],
        source_values[3],
        source_values[4],
    )
    physical = (
        physical_values[0],
        physical_values[1],
        physical_values[2],
        physical_values[3],
        physical_values[4],
    )
    pose = fk("B", lengths, source)
    position_error = float(np.linalg.norm(pose.position - target))
    direction_error = float(np.linalg.norm(pose.direction - requested))
    reasons: list[str] = []
    if not profile.admits_literal(source, tolerance=_LIMIT_TOL):
        reasons.append("selected source tuple fails literal physical admission")
    if position_error > _FK_TOL * scale:
        reasons.append("production FK position residual exceeds gate")
    if direction_error > _FK_TOL:
        reasons.append("production FK direction residual exceeds gate")
    return BranchRecord(
        branch_id,
        base_sheet,
        shoulder_sheet,
        wrist_sheet,
        angles,
        lifts,
        not reasons,
        tuple(reasons),
        source,
        physical,
        position_error,
        direction_error,
        contacts,
    )


def _base_roots(
    a: float, b: float, wrist: Vector, scale: float
) -> tuple[tuple[tuple[int, float], ...], bool]:
    radial = math.hypot(float(wrist[0]), float(wrist[1]))
    height = float(wrist[2])
    height_product = (b - height) * (b + height)
    slack = 64.0 * math.ulp(scale * scale)
    if height_product < 0.0:
        return (), height_product >= -slack
    in_plane = math.sqrt(max(0.0, height_product))
    denominator = 4.0 * a * radial
    sine_numerator = (in_plane - a + radial) * (in_plane + a - radial)
    cosine_numerator = (a + radial + in_plane) * (a + radial - in_plane)
    if sine_numerator < 0.0 or cosine_numerator < 0.0:
        return (), sine_numerator >= -slack and cosine_numerator >= -slack
    sine_half = math.sqrt(max(0.0, sine_numerator) / denominator)
    cosine_half = math.sqrt(max(0.0, cosine_numerator) / denominator)
    offset = 2.0 * math.atan2(sine_half, cosine_half)
    azimuth = math.atan2(float(wrist[1]), float(wrist[0]))
    if offset == 0.0 or offset == math.pi:
        return ((0, azimuth + offset),), False
    return ((1, azimuth + offset), (-1, azimuth - offset)), False


def direction(
    lengths: Lengths,
    target: ArrayLike,
    requested: ArrayLike,
    profile: LimitProfile,
) -> DirectionDecision:
    """Decide every regular Family-B inverse branch under physical stops."""

    _profile(profile)
    geometry, point, heading, scale = _geometry(lengths, target, requested)
    a, b, c = geometry
    wrist = point - c * heading
    radial = math.hypot(float(wrist[0]), float(wrist[1]))
    base_ranges = base_arc_ranges(geometry, wrist, profile.joints[0])
    if _exact_global_outer_excluded(geometry, point, heading):
        return DirectionDecision(
            "NO",
            "NO",
            "ideal-global-reach-exclusion",
            True,
            profile.digest,
            base_ranges,
            (),
            (),
            exclusion="exact authored wrist radius exceeds a+b",
        )
    b_squared = b * b
    range_slack = 64.0 * math.ulp(max(scale * scale, b_squared, 1.0))
    ideal_lower = (radial - a) ** 2 + float(wrist[2]) ** 2
    ideal_upper = (radial + a) ** 2 + float(wrist[2]) ** 2
    if b_squared < ideal_lower - range_slack or b_squared > ideal_upper + range_slack:
        return DirectionDecision(
            "NO",
            "NO",
            "ideal-distance-exclusion",
            True,
            profile.digest,
            base_ranges,
            (),
            (),
            exclusion="b^2 lies outside the unrestricted base-circle distance image",
        )
    if all(
        b_squared < item.squared.lower - range_slack
        or b_squared > item.squared.upper + range_slack
        for item in base_ranges
    ):
        return DirectionDecision(
            "NO",
            "YES",
            "exact-base-arc-exclusion",
            True,
            profile.digest,
            base_ranges,
            (),
            (),
            exclusion="b^2 lies outside every connected allowed base-arc image",
        )

    if radial <= 64.0 * math.ulp(scale):
        # q1 is a continuous free variable here.  A representative is enough
        # for YES, but a failed representative cannot certify the free set.
        q1 = _any_source_angle(profile.joints[0])
        base_candidates: tuple[tuple[int, float], ...] = ((0, q1),)
        axial = True
        base_roots_unresolved = False
    else:
        base_candidates, base_roots_unresolved = _base_roots(a, b, wrist, scale)
        axial = False
    if not base_candidates:
        if base_roots_unresolved:
            return DirectionDecision(
                "UNKNOWN",
                "UNKNOWN",
                "unresolved-base-root-count",
                False,
                profile.digest,
                base_ranges,
                (),
                (
                    DegeneracyRecord(
                        "near-tangent-base-roots",
                        0,
                        "UNKNOWN",
                        "signed squared-gap enclosure for every base root",
                    ),
                ),
            )
        return DirectionDecision(
            "NO",
            "NO",
            "ideal-distance-exclusion",
            True,
            profile.digest,
            base_ranges,
            (),
            (),
            exclusion="the ideal shoulder-to-wrist distance equation has no root",
        )

    records: list[BranchRecord] = []
    degeneracies: list[DegeneracyRecord] = []
    distal_pole = False
    for base_sheet, q1 in base_candidates:
        local_wrist = np.array(
            (
                math.cos(q1) * wrist[0] + math.sin(q1) * wrist[1] - a,
                -math.sin(q1) * wrist[0] + math.cos(q1) * wrist[1],
                wrist[2],
            ),
            dtype=np.float64,
        )
        horizontal = math.hypot(float(local_wrist[0]), float(local_wrist[1]))
        principal_q2 = math.atan2(float(local_wrist[1]), float(local_wrist[0]))
        principal_q3 = math.atan2(-float(local_wrist[2]), horizontal)
        shoulder_candidates: tuple[tuple[int, float, float], ...] = (
            (1, principal_q2, principal_q3),
        )
        if horizontal > 64.0 * math.ulp(scale):
            shoulder_candidates += ((-1, principal_q2 + math.pi, math.pi - principal_q3),)
        else:
            degeneracies.append(
                DegeneracyRecord(
                    "shoulder-pitch-pole",
                    1,
                    "UNKNOWN",
                    "complete coupled q2/q3 free-azimuth domain intersection",
                )
            )

        for shoulder_sheet, q2, q3 in shoulder_candidates:
            cosine, sine = math.cos(q1 + q2), math.sin(q1 + q2)
            world_local = np.array(
                (
                    cosine * heading[0] + sine * heading[1],
                    -sine * heading[0] + cosine * heading[1],
                    heading[2],
                )
            )
            pitch_cosine, pitch_sine = math.cos(q3), math.sin(q3)
            local_heading = np.array(
                (
                    pitch_cosine * world_local[0] - pitch_sine * world_local[2],
                    world_local[1],
                    pitch_sine * world_local[0] + pitch_cosine * world_local[2],
                )
            )
            distal_horizontal = math.hypot(
                float(local_heading[0]), float(local_heading[1])
            )
            contacts: list[str] = []
            if abs(abs(float(wrist[2])) - b) <= 64.0 * math.ulp(scale):
                contacts.append("pitch-pole")
            if distal_horizontal <= 64.0 * math.ulp(1.0):
                distal_pole = True
                q4 = _any_source_angle(profile.joints[3])
                q5 = -math.pi / 2.0 if local_heading[2] > 0.0 else math.pi / 2.0
                record = _branch(
                    profile=profile,
                    lengths=geometry,
                    target=point,
                    requested=heading,
                    scale=scale,
                    branch_id=f"base{base_sheet:+d}-shoulder{shoulder_sheet:+d}-wrist-free",
                    base_sheet=base_sheet,
                    shoulder_sheet=shoulder_sheet,
                    wrist_sheet=0,
                    angles=(q1, q2, q3, q4, q5),
                    contacts=(*contacts, "distal-pole"),
                )
                records.append(record)
                continue
            q4 = math.atan2(float(local_heading[1]), float(local_heading[0]))
            q5 = math.atan2(-float(local_heading[2]), distal_horizontal)
            for wrist_sheet, candidate_q4, candidate_q5 in (
                (1, q4, q5),
                (-1, q4 + math.pi, math.pi - q5),
            ):
                records.append(
                    _branch(
                        profile=profile,
                        lengths=geometry,
                        target=point,
                        requested=heading,
                        scale=scale,
                        branch_id=(
                            f"base{base_sheet:+d}-shoulder{shoulder_sheet:+d}"
                            f"-wrist{wrist_sheet:+d}"
                        ),
                        base_sheet=base_sheet,
                        shoulder_sheet=shoulder_sheet,
                        wrist_sheet=wrist_sheet,
                        angles=(q1, q2, q3, candidate_q4, candidate_q5),
                        contacts=tuple(contacts),
                    )
                )

    branches = tuple(records)
    witness = next((record for record in branches if record.accepted), None)
    if axial:
        degeneracies.append(
            DegeneracyRecord(
                "axial-wrist-free-base",
                1,
                "HANDLED" if witness is not None else "UNKNOWN",
                "complete free-q1 domain coverage coupled to shoulder and wrist stops",
            )
        )
    if distal_pole:
        degeneracies.append(
            DegeneracyRecord(
                "distal-direction-pole",
                1,
                "HANDLED" if witness is not None else "UNKNOWN",
                "complete free-q4 domain intersection at fixed q5",
            )
        )
    degeneracy_tuple = tuple(dict.fromkeys(degeneracies))
    if witness is not None:
        return DirectionDecision(
            "YES",
            "YES",
            "verified-source-fk-witness",
            not axial and not any(item.disposition == "UNKNOWN" for item in degeneracy_tuple),
            profile.digest,
            base_ranges,
            branches,
            degeneracy_tuple,
            witness,
        )
    if axial or degeneracy_tuple:
        return DirectionDecision(
            "UNKNOWN",
            "YES",
            "singular-free-set-unresolved",
            False,
            profile.digest,
            base_ranges,
            branches,
            degeneracy_tuple,
        )
    return DirectionDecision(
        "NO",
        "YES",
        "exhaustive-regular-limit-exclusion",
        True,
        profile.digest,
        base_ranges,
        branches,
        (),
        exclusion="all regular base, shoulder and wrist sheets fail a physical stop",
    )


def unrestricted_profile(*, name: str = "family-b-free") -> LimitProfile:
    """Construct the canonical free five-joint Family-B profile."""

    return LimitProfile(
        name,
        "B",
        tuple(PhysicalJointLimit(f"q{index}", index, Unrestricted()) for index in range(1, 6)),
    )


__all__ = [
    "BaseArcRange",
    "BranchRecord",
    "ClosedInterval",
    "DirectionDecision",
    "PitchSphereDecision",
    "base_arc_ranges",
    "classify_pitch_sphere",
    "direction",
    "pitch_height_intervals",
    "unrestricted_profile",
]
