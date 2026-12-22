"""Branch-complete regular inverse for physically limited Family A (URU).

The inverse enumerates the two proximal yaw sheets, both elbow sheets and the
two distal wrist sheets before selecting physical turns.  It is complete for
regular requests: a non-axial wrist center, a nondegenerate proximal triangle
and a local pointing direction away from the wrist poles.  Singular requests
remain explicit UNKNOWNs unless this module constructs and verifies a witness.

Existence uses production source FK.  Independent product-of-exponentials
checks belong to the caller's verification path and are deliberately not
shared with this implementation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, TypeAlias

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .limited_a import _elbow_sincos, _exact_wrist_gaps
from .limits import AdmissibleLift, IntegerLiftRange, LimitProfile, LockedAngle, Unrestricted
from .source import fk

Vector = NDArray[np.float64]
Lengths: TypeAlias = tuple[float, float, float]
Decision = Literal["YES", "NO", "UNKNOWN"]

_ANGLE_TOL = 2e-12
_FK_TOL = 2e-10
_LIMIT_TOL = 0.0


@dataclass(frozen=True, slots=True)
class BranchLift:
    """Complete turn information and one deterministic representative."""

    joint_name: str
    geometric_angle: float
    ranges: tuple[IntegerLiftRange, ...]
    selected: AdmissibleLift | None


@dataclass(frozen=True, slots=True)
class BranchRecord:
    """One geometric inverse branch before or after physical admission."""

    branch_id: str
    yaw_sheet: int
    elbow_sign: int
    wrist_sheet: int
    geometric_angles: tuple[float, float, float, float, float]
    lifts: tuple[BranchLift, ...]
    accepted: bool
    rejection_reasons: tuple[str, ...]
    source_angles: tuple[float, float, float, float, float] | None = None
    physical_angles: tuple[float, float, float, float, float] | None = None
    frame: tuple[float, ...] | None = None
    position_residual: float | None = None
    direction_residual: float | None = None
    contact: str | None = None


@dataclass(frozen=True, slots=True)
class DegeneracyRecord:
    """A singular stratum deliberately kept out of a regular NO claim."""

    stratum: str
    dimension: int
    disposition: Literal["HANDLED", "UNKNOWN"]
    required_evidence: str


@dataclass(frozen=True, slots=True)
class DirectionDecision:
    """Limited point-direction result over all enumerated assemblies."""

    decision: Decision
    ideal_decision: Decision
    method: str
    exhaustive: bool
    profile_digest: str
    branches: tuple[BranchRecord, ...]
    degeneracies: tuple[DegeneracyRecord, ...]
    witness: BranchRecord | None = None
    exclusion: str | None = None


def _geometry(
    lengths: Lengths,
    target: ArrayLike,
    direction: ArrayLike,
) -> tuple[Lengths, Vector, Vector, float]:
    if len(lengths) != 3 or not all(math.isfinite(value) for value in lengths):
        raise ValueError("Expected three finite lengths")
    a, b, c = lengths
    if a <= 0.0 or b <= 0.0 or c < 0.0:
        raise ValueError("Expected a,b > 0 and c >= 0")
    point = np.asarray(target, dtype=np.float64)
    pointing = np.asarray(direction, dtype=np.float64)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("Expected a finite Cartesian target")
    if pointing.shape != (3,) or not np.isfinite(pointing).all():
        raise ValueError("Expected a finite unit direction")
    norm = float(np.linalg.norm(pointing))
    if abs(norm - 1.0) > _ANGLE_TOL:
        raise ValueError("Expected a unit direction")
    pointing = pointing / norm
    scale = max(a, b, c, float(np.max(np.abs(point))), 1.0)
    return lengths, point, pointing, scale


def _profile(profile: LimitProfile) -> None:
    if profile.family != "A" or len(profile.joints) != 5:
        raise ValueError("Expected a five-joint Family A limit profile")


def _authored_bearing(
    lengths: Lengths, point: Vector, direction: Vector
) -> float | None:
    """Form a wrist bearing after exact authored-decimal subtraction.

    Cardinal and diagonal equalities are canonicalized before conversion.
    Nearby bearings are converted from their exact rational differences and
    are never rounded onto a physical stop.
    """

    authored = tuple(Fraction(str(float(value))) for value in direction)
    if sum(value * value for value in authored) != 1:
        return None
    terminal = Fraction(str(lengths[2]))
    x = Fraction(str(float(point[0]))) - terminal * authored[0]
    y = Fraction(str(float(point[1]))) - terminal * authored[1]
    if x == 0 and y == 0:
        return None
    if y == 0:
        return 0.0 if x > 0 else math.pi
    if x == 0:
        return math.pi / 2.0 if y > 0 else -math.pi / 2.0
    if abs(x) == abs(y):
        if x > 0 and y > 0:
            return math.pi / 4.0
        if x < 0 < y:
            return 3.0 * math.pi / 4.0
        if x < 0 and y < 0:
            return -3.0 * math.pi / 4.0
        return -math.pi / 4.0
    return math.atan2(float(y), float(x))


def _any_source_angle(profile: LimitProfile, index: int) -> float | None:
    """Choose a literal source value when a geometric angle is free."""

    joint = profile.joints[index]
    domain = joint.domain
    if isinstance(domain, Unrestricted):
        return 0.0
    if isinstance(domain, LockedAngle):
        return joint.source_value(domain.value)
    component = domain.components[0]
    return joint.source_value((component.lower + component.upper) / 2.0)


def _branch(
    *,
    profile: LimitProfile,
    lengths: Lengths,
    target: Vector,
    direction: Vector,
    scale: float,
    branch_id: str,
    yaw_sheet: int,
    elbow_sign: int,
    wrist_sheet: int,
    angles: tuple[float, float, float, float, float],
    contact: str | None,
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
    missing = tuple(lift.joint_name for lift in lifts if lift.selected is None)
    if missing:
        return BranchRecord(
            branch_id,
            yaw_sheet,
            elbow_sign,
            wrist_sheet,
            angles,
            lifts,
            False,
            tuple(f"{name}: no admitted physical lift" for name in missing),
            contact=contact,
        )

    selected = tuple(lift.selected for lift in lifts)
    if any(item is None for item in selected):  # pragma: no cover - narrowed above
        raise AssertionError("selected lift narrowing failed")
    admitted = tuple(item for item in selected if item is not None)
    source_angles = tuple(item.source_angle for item in admitted)
    physical_angles = tuple(item.physical_angle for item in admitted)
    if len(source_angles) != 5 or len(physical_angles) != 5:  # pragma: no cover
        raise AssertionError("Family A requires five admitted coordinates")
    source = (
        source_angles[0],
        source_angles[1],
        source_angles[2],
        source_angles[3],
        source_angles[4],
    )
    physical = (
        physical_angles[0],
        physical_angles[1],
        physical_angles[2],
        physical_angles[3],
        physical_angles[4],
    )
    pose = fk("A", lengths, source)
    position_residual = float(np.linalg.norm(pose.position - target))
    direction_residual = float(np.linalg.norm(pose.direction - direction))
    rejection_reasons: list[str] = []
    if not profile.admits_literal(source, tolerance=_LIMIT_TOL):
        rejection_reasons.append("selected source tuple fails literal physical admission")
    if position_residual > _FK_TOL * scale:
        rejection_reasons.append("production FK position residual exceeds gate")
    if direction_residual > _FK_TOL:
        rejection_reasons.append("production FK direction residual exceeds gate")
    return BranchRecord(
        branch_id,
        yaw_sheet,
        elbow_sign,
        wrist_sheet,
        angles,
        lifts,
        not rejection_reasons,
        tuple(rejection_reasons),
        source,
        physical,
        tuple(float(value) for value in pose.rotation.ravel()),
        position_residual,
        direction_residual,
        contact,
    )


def direction(
    lengths: Lengths,
    target: ArrayLike,
    pointing: ArrayLike,
    profile: LimitProfile,
) -> DirectionDecision:
    """Decide a limited Family A direction on every regular inverse branch.

    A regular all-branch rejection is a proved NO for this structured source.
    Singular requests are never converted to NO merely because this regular
    chart cannot finish the search.
    """

    _profile(profile)
    geometry, point, requested, scale = _geometry(lengths, target, pointing)
    a, b, c = geometry
    wrist = point - c * requested
    horizontal = math.hypot(float(wrist[0]), float(wrist[1]))
    radius = float(np.linalg.norm(wrist))
    inner, outer = abs(a - b), a + b
    length_tol = 64.0 * math.ulp(scale)

    gaps = _exact_wrist_gaps(geometry, point, requested)
    if gaps is not None and min(gaps) < 0:
        return DirectionDecision(
            "NO",
            "NO",
            "ideal-shell-exclusion",
            True,
            profile.digest,
            (),
            (),
            exclusion="exact authored wrist lies outside the ideal proximal shell",
        )

    if gaps is None and (radius < inner - length_tol or radius > outer + length_tol):
        return DirectionDecision(
            "NO",
            "NO",
            "ideal-shell-exclusion",
            True,
            profile.digest,
            (),
            (),
            exclusion=f"wrist radius {radius:.17g} lies outside [{inner:.17g},{outer:.17g}]",
        )
    if gaps is None and (radius < inner or radius > outer):
        degeneracy = DegeneracyRecord(
            "uncertain-proximal-contact",
            0,
            "UNKNOWN",
            "outward-rounded shell inequalities or an exact authored contact",
        )
        return DirectionDecision(
            "UNKNOWN",
            "UNKNOWN",
            "uncertain-shell-boundary",
            False,
            profile.digest,
            (),
            (degeneracy,),
        )

    if radius <= length_tol:
        degeneracy = DegeneracyRecord(
            "wrist-center-at-shoulder",
            2,
            "UNKNOWN",
            "joint shoulder-pair and wrist-domain coverage with an admitted odd-pi elbow",
        )
        return DirectionDecision(
            "UNKNOWN",
            "YES",
            "singular-ledger",
            False,
            profile.digest,
            (),
            (degeneracy,),
        )
    if horizontal <= length_tol:
        degeneracy = DegeneracyRecord(
            "vertical-wrist-free-yaw",
            1,
            "UNKNOWN",
            "complete allowed-yaw arc intersection including wrist chart changes",
        )
        return DirectionDecision(
            "UNKNOWN",
            "YES",
            "singular-ledger",
            False,
            profile.digest,
            (),
            (degeneracy,),
        )

    if gaps is None:
        cosine = (radius * radius - a * a - b * b) / (2.0 * a * b)
    else:
        # A rounded wrist norm can move a locked elbow off an exact contact.
        # Form both triangle coordinates from the same exact signed gaps.
        sine_magnitude, cosine = _elbow_sincos(gaps)
    if cosine < -1.0 - _ANGLE_TOL or cosine > 1.0 + _ANGLE_TOL:
        degeneracy = DegeneracyRecord(
            "uncertain-triangle-cosine",
            0,
            "UNKNOWN",
            "outward-rounded factored triangle product",
        )
        return DirectionDecision(
            "UNKNOWN",
            "UNKNOWN",
            "uncertain-shell-boundary",
            False,
            profile.digest,
            (),
            (degeneracy,),
        )
    cosine = max(-1.0, min(1.0, cosine))
    if gaps is None:
        product = (
            (radius + a + b)
            * (radius + a - b)
            * (radius - a + b)
            * (-radius + a + b)
        )
        if product < -length_tol * scale**3:
            degeneracy = DegeneracyRecord(
                "uncertain-triangle-product",
                0,
                "UNKNOWN",
                "outward-rounded factored triangle product",
            )
            return DirectionDecision(
                "UNKNOWN",
                "UNKNOWN",
                "uncertain-shell-boundary",
                False,
                profile.digest,
                (),
                (degeneracy,),
            )
        sine_magnitude = math.sqrt(max(0.0, product)) / (2.0 * a * b)
        sine_magnitude = max(0.0, min(1.0, sine_magnitude))
    contact = None
    elbow_sines: tuple[tuple[int, float], ...]
    at_contact = min(gaps) == 0 if gaps is not None else sine_magnitude <= _ANGLE_TOL
    if at_contact:
        contact = "outer" if cosine >= 0.0 else "inner"
        elbow_sines = ((1, 0.0),)
    else:
        elbow_sines = ((1, sine_magnitude), (-1, -sine_magnitude))

    authored_bearing = _authored_bearing(geometry, point, requested)
    azimuth = (
        authored_bearing
        if authored_bearing is not None
        else math.atan2(float(wrist[1]), float(wrist[0]))
    )
    yaw_sheets = ((1, azimuth, horizontal), (-1, azimuth + math.pi, -horizontal))
    records: list[BranchRecord] = []
    construction_failed = False
    pole_degeneracies: list[DegeneracyRecord] = []
    for yaw_sheet, q1, signed_horizontal in yaw_sheets:
        for elbow_sign, sine in elbow_sines:
            q3 = math.atan2(sine, cosine)
            q2 = math.atan2(-float(wrist[2]), signed_horizontal) - math.atan2(
                b * sine, a + b * cosine
            )
            cq1, sq1 = math.cos(q1), math.sin(q1)
            proximal = np.array(
                [
                    [cq1, -sq1, 0.0],
                    [sq1, cq1, 0.0],
                    [0.0, 0.0, 1.0],
                ]
            ) @ np.array(
                [
                    [math.cos(q2 + q3), 0.0, math.sin(q2 + q3)],
                    [0.0, 1.0, 0.0],
                    [-math.sin(q2 + q3), 0.0, math.cos(q2 + q3)],
                ]
            )
            local = proximal.T @ requested
            local_horizontal = math.hypot(float(local[0]), float(local[1]))
            prefix = f"yaw{yaw_sheet:+d}-elbow{elbow_sign:+d}"
            if local_horizontal <= _ANGLE_TOL:
                q4 = _any_source_angle(profile, 3)
                if q4 is None:  # pragma: no cover - every valid domain is nonempty
                    construction_failed = True
                    continue
                q5 = -math.pi / 2.0 if local[2] > 0.0 else math.pi / 2.0
                record = _branch(
                    profile=profile,
                    lengths=geometry,
                    target=point,
                    direction=requested,
                    scale=scale,
                    branch_id=f"{prefix}-wrist-free",
                    yaw_sheet=yaw_sheet,
                    elbow_sign=elbow_sign,
                    wrist_sheet=0,
                    angles=(q1, q2, q3, q4, q5),
                    contact=contact,
                )
                records.append(record)
                pole_degeneracies.append(
                    DegeneracyRecord(
                        "local-wrist-pole",
                        1,
                        "HANDLED" if record.accepted else "UNKNOWN",
                        "fixed wrist-pitch lift plus complete free-yaw domain intersection",
                    )
                )
                continue

            u = math.atan2(float(local[1]), float(local[0]))
            t = math.atan2(-float(local[2]), local_horizontal)
            wrist_sheets = ((1, u, t), (-1, u + math.pi, math.pi - t))
            for wrist_sheet, q4, q5 in wrist_sheets:
                records.append(
                    _branch(
                        profile=profile,
                        lengths=geometry,
                        target=point,
                        direction=requested,
                        scale=scale,
                        branch_id=f"{prefix}-wrist{wrist_sheet:+d}",
                        yaw_sheet=yaw_sheet,
                        elbow_sign=elbow_sign,
                        wrist_sheet=wrist_sheet,
                        angles=(q1, q2, q3, q4, q5),
                        contact=contact,
                    )
                )

    branches = tuple(records)
    witness = next((record for record in branches if record.accepted), None)
    degeneracies = tuple(pole_degeneracies)
    if witness is not None:
        return DirectionDecision(
            "YES",
            "YES",
            "regular-all-branch-inverse",
            not construction_failed,
            profile.digest,
            branches,
            degeneracies,
            witness,
        )
    if construction_failed or any(
        reason.startswith(("production FK", "selected source tuple"))
        for record in branches
        for reason in record.rejection_reasons
    ):
        return DirectionDecision(
            "UNKNOWN",
            "YES",
            "incomplete-or-unverified-branch",
            False,
            profile.digest,
            branches,
            degeneracies,
        )
    if any(record.wrist_sheet == 0 for record in branches):
        return DirectionDecision(
            "UNKNOWN",
            "YES",
            "singular-ledger",
            False,
            profile.digest,
            branches,
            degeneracies,
        )
    return DirectionDecision(
        "NO",
        "YES",
        "exhaustive-regular-limit-exclusion",
        True,
        profile.digest,
        branches,
        (),
        exclusion="every regular geometric branch has at least one joint with no physical lift",
    )
