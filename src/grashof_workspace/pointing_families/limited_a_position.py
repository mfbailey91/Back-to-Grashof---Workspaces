"""Direct position reach and the reviewed five-stop full-pointing exclusion.

Position reach is deliberately independent of direction sampling.  A ``YES``
contains a literal lifted source witness checked by both the production source
chain and a separate space-frame product-of-exponentials calculation.  ``NO``
is returned only by an analytical bound or an exhaustive fixed-wrist reduction;
all unfinished continuous-wrist searches remain ``UNKNOWN``.

The five-stop theorem in this module answers only the Boolean question "is the
target full-pointing?".  It never classifies position reach.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, TypeAlias

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .limited_a_bounds import BoxAudit, exclude_five_stop_boxes
from .limits import (
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from .source import fk

Lengths: TypeAlias = tuple[float, float, float]
Vector = NDArray[np.float64]
PositionDecision = Literal["YES", "NO", "UNKNOWN"]
ShellStatus = Literal["EXACT", "CONSTRUCTIVE_LOWER_BOUND", "UNKNOWN"]

_FK_TOL = 2e-10
_FIVE_LIMITS = (
    (-60.0, 60.0), (-135.0, 120.0), (15.0, 145.0), (-165.0, 165.0), (-165.0, 165.0)
)


def _literal_subset(joint: PhysicalJointLimit, bounds: tuple[float, float]) -> bool:
    """No periodic reduction or calibration rounding in the exclusion path."""

    if joint.calibration_sign != 1 or joint.calibration_zero != 0.0:
        return False
    domain = joint.domain
    lo, hi = map(math.radians, bounds)
    if isinstance(domain, LockedAngle):
        return lo <= domain.value <= hi
    return isinstance(domain, LiftedIntervalSet) and all(
        lo <= part.lower and part.upper <= hi for part in domain.components
    )


@dataclass(frozen=True, slots=True)
class RadialShell:
    """Radial position evidence independent of any direction discretization."""

    status: ShellStatus
    intervals: tuple[tuple[float, float], ...]
    volume: float | None
    method: str

    @property
    def volume_lower_bound(self) -> float | None:
        """Volume established by the reported exact or constructive shell."""

        return self.volume


@dataclass(frozen=True, slots=True)
class PositionWitness:
    """One literal physical source state verified through two FK routes."""

    branch_id: str
    source_angles: tuple[float, float, float, float, float]
    physical_angles: tuple[float, float, float, float, float]
    production_position_error: float
    independent_position_error: float


@dataclass(frozen=True, slots=True)
class PositionResult:
    """Conservative position-only decision for a limited Family-A source."""

    decision: PositionDecision
    method: str
    exhaustive: bool
    profile_digest: str
    proof_status: Literal["PROVED", "NOT_PROVED"]
    sample_status: Literal["NOT_USED", "OBSERVED"]
    witness: PositionWitness | None = None
    unresolved_reason: str | None = None
    direction_count_used: int = 0
    refinement: BoxAudit | None = None

    @property
    def production_position_error(self) -> float:
        return (
            self.witness.production_position_error
            if self.witness is not None
            else math.inf
        )

    @property
    def independent_position_error(self) -> float:
        return (
            self.witness.independent_position_error
            if self.witness is not None
            else math.inf
        )


@dataclass(frozen=True, slots=True)
class FullPointingExclusion:
    """A proof result for the Boolean full-pointing question only."""

    decision: Literal["NO", "UNKNOWN"]
    direction: tuple[float, float, float] | None
    method: str
    reason: str


@dataclass(frozen=True, slots=True)
class FiveStopFullPointingExclusion:
    """Reviewed exclusion for the exact shipped five-stop source domains."""

    lengths: Lengths
    profile: LimitProfile
    applicable: bool
    reason: str

    @classmethod
    def from_profile(
        cls, lengths: Lengths, profile: LimitProfile
    ) -> FiveStopFullPointingExclusion:
        geometry = _validate_lengths(lengths)
        expected = _FIVE_LIMITS
        applicable = (
            geometry[2] > 0.0
            and profile.family == "A"
            and len(profile.joints) == 5
            and all(
                _is_source_subset_of_degree_interval(joint, bounds)
                for joint, bounds in zip(profile.joints, expected, strict=True)
            )
        )
        reason = (
            "exact positive-length z-y-y-z-y five-stop theorem"
            if applicable
            else "profile or geometry does not match the reviewed theorem"
        )
        return cls(geometry, profile, applicable, reason)

    def excluded_direction(self, target: ArrayLike) -> FullPointingExclusion:
        """Construct the reviewed missing heading when its strict case applies.

        Earlier necessary-condition failures still prove that full pointing is
        absent, but do not fabricate a numerical direction witness.
        """

        point = _validate_target(target)
        if not self.applicable:
            return FullPointingExclusion(
                "UNKNOWN", None, "five-stop-not-applicable", self.reason
            )
        a, b, c = self.lengths
        # The reviewed parent yaw interval is centred on +x.  On the negative-x
        # side its legal signed plane uses the antiparallel horizontal bearing.
        # Reflecting both the target and the final heading selects that sheet
        # without changing the geometric exclusion.
        reflected = float(point[0]) < 0.0
        working = -point if reflected else point
        rho = float(np.linalg.norm(working))
        horizontal = math.hypot(float(working[0]), float(working[1]))
        q3_low, q3_high = (math.radians(value) for value in (15.0, 145.0))
        upper = math.sqrt(a * a + b * b + 2.0 * a * b * math.cos(q3_low))
        lower = math.sqrt(a * a + b * b + 2.0 * a * b * math.cos(q3_high))
        if (
            rho == 0.0
            or horizontal <= c
            or b <= c
            or rho < lower + c
            or rho > upper - c
        ):
            return FullPointingExclusion(
                "NO",
                None,
                "five-stop-necessary-condition",
                "a reviewed necessary condition for full pointing fails",
            )

        reduced = b - c
        if reduced <= 0.0 or not abs(a - reduced) < rho < a + reduced:
            return FullPointingExclusion(
                "NO",
                None,
                "five-stop-reduced-triangle-condition",
                "the strict reduced-link construction is unnecessary because an earlier bound excludes full pointing",
            )

        radial = np.array(
            [float(working[0]) / horizontal, float(working[1]) / horizontal, 0.0]
        )
        point_hat = working / rho
        perpendicular = (-float(working[2]) / rho) * radial + np.array(
            [0.0, 0.0, horizontal / rho]
        )
        along = (rho * rho + a * a - reduced * reduced) / (2.0 * rho)
        height_squared = a * a - along * along
        if height_squared < 0.0:
            if height_squared < -64.0 * math.ulp(max(a * a, 1.0)):
                return FullPointingExclusion(
                    "UNKNOWN",
                    None,
                    "five-stop-roundoff",
                    "the reduced-triangle height needs an outward bound",
                )
            height_squared = 0.0
        elbow = along * point_hat + math.sqrt(height_squared) * perpendicular
        forearm = (working - elbow) / reduced
        missing = -forearm
        missing /= np.linalg.norm(missing)
        if reflected:
            missing = -missing
        direction = tuple(float(value) for value in missing)
        return FullPointingExclusion(
            "NO",
            (direction[0], direction[1], direction[2]),
            "five-stop-constructive-missing-direction",
            "the required local wrist -x needs q4 or q5 at a forbidden half-turn",
        )


def _validate_lengths(lengths: Lengths) -> Lengths:
    if len(lengths) != 3 or not all(math.isfinite(value) for value in lengths):
        raise ValueError("expected three finite lengths")
    geometry = tuple(float(value) for value in lengths)
    a, b, c = geometry
    if a <= 0.0 or b <= 0.0 or c < 0.0:
        raise ValueError("Family A requires a,b > 0 and c >= 0")
    return (a, b, c)


def _validate_target(target: ArrayLike) -> Vector:
    point = np.asarray(target, dtype=np.float64)
    if point.shape != (3,) or not np.isfinite(point).all():
        raise ValueError("expected one finite Cartesian target")
    return point


def _profile(profile: LimitProfile) -> None:
    if profile.family != "A" or len(profile.joints) != 5:
        raise ValueError("expected a five-joint Family A profile")


def _is_exact_degree_interval(
    joint: PhysicalJointLimit, bounds: tuple[float, float]
) -> bool:
    if joint.calibration_sign != 1 or joint.calibration_zero != 0.0:
        return False
    domain = joint.domain
    if not isinstance(domain, LiftedIntervalSet) or len(domain.components) != 1:
        return False
    component = domain.components[0]
    return component.lower == math.radians(bounds[0]) and component.upper == math.radians(
        bounds[1]
    )


def _is_source_subset_of_degree_interval(
    joint: PhysicalJointLimit, bounds: tuple[float, float]
) -> bool:
    """Return whether every admitted source angle lies in the reviewed parent stop."""

    if joint.calibration_sign != 1 or joint.calibration_zero != 0.0:
        return False
    domain = joint.source_domain()
    lower, upper = (math.radians(value) for value in bounds)
    def contained(lo: float, hi: float) -> bool:
        first = math.ceil((hi - upper) / math.tau)
        last = math.floor((lo - lower) / math.tau)
        return first <= last

    if isinstance(domain, Unrestricted):
        return False
    if isinstance(domain, LockedAngle):
        return contained(domain.value, domain.value)
    return all(contained(component.lower, component.upper) for component in domain.components)


def _zero_pitch_bands(lengths: Lengths) -> tuple[tuple[float, float], ...]:
    """Solid radial bands proved by q4=0 and q4=pi, for a free prefix.

    The squared radius is bilinear in cos(q3), cos(q4), hence its global
    extrema occur at corners. Each endpoint wrist yaw sweeps a complete
    radial band because its lateral displacement vanishes. The bands only
    separate if a < min(b,c). Intermediate radii then have polar holes.
    """

    a, b, c = lengths
    large, small = max(b, c), min(b, c)
    lower = abs(math.fsum((a, -large, small)))
    upper = math.fsum((a, large, -small))
    other_lower = abs(math.fsum((a, -large, -small)))
    outer = math.fsum(lengths)
    if a < small:
        return ((lower, upper), (other_lower, outer))
    return ((min(lower, other_lower), outer),)


def _gap_wrist_cosines(lengths: Lengths, point: Vector) -> tuple[float, ...]:
    """Return attainable cos(q4) endpoints for a separated-band target.

    For q5=0, each fixed cos(q4) gives an interval in radius squared
    bounded by q3=0 or pi. Its lateral component c sin(q4) must fit in
    the target horizontal radius. The smallest absolute lateral component
    occurs at an endpoint in cos(q4), including either ±1 or an elbow
    contact. Check all four cases by integer arithmetic on binary inputs.
    """

    inputs = (*lengths, *(float(value) for value in point))
    ratios = [value.as_integer_ratio() for value in inputs]
    scale = max(den for _, den in ratios)
    a, b, c, x, y, z = (num * (scale // den) for num, den in ratios)
    horizontal = x*x + y*y
    r2 = horizontal + z*z
    candidates = []
    for t in (-1, 1):
        d = b+c*t
        if (abs(d)-a)**2 <= r2 <= (abs(d)+a)**2:
            candidates.append(float(t))
    for d in (b-a, b+a):
        num, den = r2-d*d-c*c, 2*c*d
        if abs(num) <= den and c*c*(den*den-num*num) <= horizontal*den*den:
            candidates.append(num/den)
    return tuple(candidates)


def _outside_radial_band(
    lengths: Lengths, point: Vector, radius: float, lower: float, upper: float, *, locked: bool
) -> bool:
    """Compare authored decimal radii exactly when endpoint rounding matters."""
    if min(abs(radius - lower), abs(radius - upper)) > 32 * math.ulp(upper):
        return radius < lower or radius > upper
    a, b, c = (Fraction(str(float(v))) for v in lengths)
    r2 = sum(Fraction(str(float(v))) ** 2 for v in point)
    lo = (
        min(abs(a - b - c), abs(a - abs(b - c)))
        if locked
        else max(Fraction(0), 2 * max(a, b, c) - a - b - c)
    )
    return bool(r2 < lo**2 or r2 > (a + b + c) ** 2)


def radial_shell(lengths: Lengths, profile: LimitProfile) -> RadialShell:
    """Return exact or constructive radial evidence for the locked-q5 control."""

    geometry = _validate_lengths(lengths)
    _profile(profile)
    if not all(isinstance(joint.domain, Unrestricted) for joint in profile.joints[:4]):
        return RadialShell(
            "UNKNOWN", (), None, "additional proximal or wrist-yaw stops break radial symmetry"
        )
    q5 = profile.joints[4]
    source_domain = q5.source_domain()
    exact_lock = isinstance(source_domain, LockedAngle) and math.remainder(
        source_domain.value, math.tau
    ) == 0.0
    contains_zero = q5.select_lift(0.0) is not None
    if not exact_lock and not contains_zero:
        return RadialShell(
            "UNKNOWN", (), None, "the q5 domain does not contain the locked zero-pitch control"
        )
    bands = _zero_pitch_bands(geometry)
    volume = 4.0 * math.pi / 3.0 * sum(hi**3 - lo**3 for lo, hi in bands)
    if exact_lock and len(bands) == 1:
        return RadialShell(
            "EXACT", bands, volume,
            "analytical q5=0 radial image with overlapping solid bands",
        )
    return RadialShell(
        "CONSTRUCTIVE_LOWER_BOUND", bands, volume,
        "q5=0 and q4=0 or pi retain solid bands. Intermediate positions need a lateral test.",
    )


def _rotation(axis: Vector, angle: float) -> Vector:
    """Rodrigues rotation used only by the independent POE verifier."""

    x, y, z = (float(value) for value in axis)
    cosine, sine = math.cos(angle), math.sin(angle)
    complement = 1.0 - cosine
    return np.array(
        [
            [cosine + x * x * complement, x * y * complement - z * sine, x * z * complement + y * sine],
            [y * x * complement + z * sine, cosine + y * y * complement, y * z * complement - x * sine],
            [z * x * complement - y * sine, z * y * complement + x * sine, cosine + z * z * complement],
        ],
        dtype=np.float64,
    )


def _independent_position(lengths: Lengths, q: tuple[float, ...]) -> Vector:
    """Literal fixed-specification space-frame POE position calculation."""

    a, b, c = lengths
    axes = (
        np.array([0.0, 0.0, 1.0]),
        np.array([0.0, 1.0, 0.0]),
        np.array([0.0, 1.0, 0.0]),
        np.array([0.0, 0.0, 1.0]),
        np.array([0.0, 1.0, 0.0]),
    )
    origins = (0.0, 0.0, a, a + b, a + b)
    transform = np.eye(4)
    for axis, origin, angle in zip(axes, origins, q, strict=True):
        rotation = _rotation(axis, angle)
        point = np.array([origin, 0.0, 0.0])
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    home = np.array([a + b + c, 0.0, 0.0, 1.0])
    result: Vector = np.asarray((transform @ home)[:3], dtype=np.float64)
    return result


def _representatives(
    joint: PhysicalJointLimit, critical: tuple[float, ...]
) -> tuple[float, ...]:
    domain = joint.source_domain()
    if isinstance(domain, Unrestricted):
        return critical
    if isinstance(domain, LockedAngle):
        return (domain.value,)
    values: list[float] = []
    for component in domain.components:
        values.extend((component.lower, (component.lower + component.upper) / 2.0, component.upper))
        for base in critical:
            first = math.ceil((component.lower - base) / math.tau)
            last = math.floor((component.upper - base) / math.tau)
            values.extend(base + turn * math.tau for turn in range(first, last + 1))
    unique: list[float] = []
    for value in values:
        if not any(abs(value - old) <= 8.0 * math.ulp(max(abs(value), abs(old), 1.0)) for old in unique):
            unique.append(value)
    return tuple(unique)


def _verified_witness(
    lengths: Lengths,
    point: Vector,
    profile: LimitProfile,
    angles: tuple[float, float, float, float, float],
    branch_id: str,
) -> PositionWitness | None:
    lifts = profile.select_lifts(angles, tolerance=0.0)
    if lifts is None:
        return None
    source = tuple(item.source_angle for item in lifts)
    physical = tuple(item.physical_angle for item in lifts)
    if len(source) != 5 or len(physical) != 5:  # pragma: no cover - profile checked
        raise AssertionError("Family A requires five lifted coordinates")
    source_q = (source[0], source[1], source[2], source[3], source[4])
    physical_q = (physical[0], physical[1], physical[2], physical[3], physical[4])
    production_error = float(np.linalg.norm(fk("A", lengths, source_q).position - point))
    independent_error = float(np.linalg.norm(_independent_position(lengths, source_q) - point))
    scale = max(*lengths, float(np.linalg.norm(point)), 1.0)
    if production_error > _FK_TOL * scale or independent_error > _FK_TOL * scale:
        return None
    return PositionWitness(
        branch_id,
        source_q,
        physical_q,
        production_error,
        independent_error,
    )


def _fixed_wrist_witness(
    lengths: Lengths,
    point: Vector,
    profile: LimitProfile,
    q4: float,
    q5: float,
) -> PositionWitness | None:
    """Exhaustively enumerate the regular and handled singular fixed-pair roots."""

    a, b, c = lengths
    vx = b + c * math.cos(q4) * math.cos(q5)
    vy = c * math.sin(q4) * math.cos(q5)
    vz = -c * math.sin(q5)
    squared_v = vx * vx + vy * vy + vz * vz
    squared_p = float(point @ point)
    d_value = (squared_p - a * a - squared_v) / (2.0 * a)
    amplitude = math.hypot(vx, vz)
    scale_squared = max(squared_p, a * a, squared_v, 1.0)
    tolerance = 64.0 * math.ulp(scale_squared)
    if amplitude <= tolerance:
        if abs(d_value) > tolerance:
            return None
        q3_values = _representatives(profile.joints[2], (0.0, math.pi, -math.pi))
    else:
        ratio = d_value / amplitude
        ratio_tolerance = 64.0 * math.ulp(max(abs(ratio), 1.0))
        if ratio < -1.0 - ratio_tolerance or ratio > 1.0 + ratio_tolerance:
            return None
        ratio = max(-1.0, min(1.0, ratio))
        phase = math.atan2(vz, vx)
        delta = math.acos(ratio)
        roots = (phase - delta,) if delta == 0.0 else (phase - delta, phase + delta)
        # An acos root one ulp inside a tangent must not displace a literal
        # lock or endpoint.  Add the authored representatives and retain only
        # values satisfying the unsquared elbow equation at scale.
        candidates = (*roots, *_representatives(profile.joints[2], (0.0, math.pi, -math.pi)))
        equation_tolerance = 256.0 * math.ulp(max(abs(d_value), amplitude, 1.0))
        q3_values = tuple(
            value
            for index, value in enumerate(candidates)
            if abs(amplitude * math.cos(value - phase) - d_value) <= equation_tolerance
            and not any(
                abs(value - previous)
                <= 8.0 * math.ulp(max(abs(value), abs(previous), 1.0))
                for previous in candidates[:index]
            )
        )

    horizontal_squared = float(point[0] * point[0] + point[1] * point[1])
    for elbow_index, q3 in enumerate(q3_values):
        cosine, sine = math.cos(q3), math.sin(q3)
        ux = a + cosine * vx + sine * vz
        uy = vy
        uz = -sine * vx + cosine * vz
        h_squared = horizontal_squared - uy * uy
        if h_squared < -tolerance:
            continue
        h_magnitude = math.sqrt(max(0.0, h_squared))
        h_values = (h_magnitude,) if h_magnitude == 0.0 else (-h_magnitude, h_magnitude)
        for h_index, h_value in enumerate(h_values):
            horizontal = math.sqrt(horizontal_squared)
            if horizontal <= tolerance:
                if abs(uy) > tolerance:
                    continue
                q1_values = _representatives(profile.joints[0], (0.0,))
            else:
                q1_values = (
                    math.atan2(float(point[1]), float(point[0])) - math.atan2(uy, h_value),
                )

            source_norm = math.hypot(ux, uz)
            target_norm = math.hypot(h_value, float(point[2]))
            if abs(source_norm - target_norm) > 128.0 * math.ulp(
                max(source_norm, target_norm, 1.0)
            ):
                continue
            if source_norm <= tolerance and target_norm <= tolerance:
                q2_values = _representatives(profile.joints[1], (0.0,))
            else:
                q2_values = (
                    math.atan2(uz, ux) - math.atan2(float(point[2]), h_value),
                )
            for q1 in q1_values:
                for q2 in q2_values:
                    witness = _verified_witness(
                        lengths,
                        point,
                        profile,
                        (q1, q2, q3, q4, q5),
                        f"fixed-wrist-e{elbow_index}-h{h_index}",
                    )
                    if witness is not None:
                        return witness
    return None


def _lift_into(angle: float, lower: float, upper: float) -> float | None:
    value = angle + math.tau * math.ceil((lower - angle) / math.tau)
    return value if value <= upper else None


def _five_stop_distance_range(
    lengths: Lengths,
    point: Vector,
    yaw_lower: float,
    yaw_upper: float,
    pitch_lower: float,
    pitch_upper: float,
) -> tuple[float, float, tuple[float, float, float], tuple[float, float, float]]:
    """Exact-extrema construction for the relaxed shipped proximal box."""

    a, b, _ = lengths
    x, y, z = (float(value) for value in point)
    elbow_lower, elbow_upper = (math.radians(value) for value in (15.0, 145.0))
    minimum, maximum = math.inf, -math.inf
    minimum_q: tuple[float, float, float] | None = None
    maximum_q: tuple[float, float, float] | None = None
    bearing = math.atan2(y, x)
    yaw_values = (
        yaw_lower,
        yaw_upper,
        _lift_into(bearing, yaw_lower, yaw_upper),
        _lift_into(bearing + math.pi, yaw_lower, yaw_upper),
    )
    for yaw in yaw_values:
        if yaw is None:
            continue
        planar_x = x * math.cos(yaw) + y * math.sin(yaw)
        planar_y = -z

        def add(
            pitch: float | None,
            elbow: float | None,
            *,
            active_yaw: float = yaw,
            active_planar_y: float = planar_y,
        ) -> None:
            nonlocal minimum, maximum, minimum_q, maximum_q
            if pitch is None or elbow is None:
                return
            wrist_x = a * math.cos(pitch) + b * math.cos(pitch + elbow)
            wrist_z = a * math.sin(pitch) + b * math.sin(pitch + elbow)
            squared = (
                (x - wrist_x * math.cos(active_yaw)) ** 2
                + (y - wrist_x * math.sin(active_yaw)) ** 2
                + (active_planar_y - wrist_z) ** 2
            )
            candidate = (active_yaw, pitch, elbow)
            if squared < minimum:
                minimum, minimum_q = squared, candidate
            if squared > maximum:
                maximum, maximum_q = squared, candidate

        for elbow in (elbow_lower, elbow_upper):
            pitch = math.atan2(planar_y, planar_x) - math.atan2(
                b * math.sin(elbow), a + b * math.cos(elbow)
            )
            add(pitch_lower, elbow)
            add(pitch_upper, elbow)
            add(_lift_into(pitch, pitch_lower, pitch_upper), elbow)
            add(_lift_into(pitch + math.pi, pitch_lower, pitch_upper), elbow)
        for pitch in (pitch_lower, pitch_upper):
            elbow = math.atan2(
                planar_y - a * math.sin(pitch),
                planar_x - a * math.cos(pitch),
            ) - pitch
            add(pitch, _lift_into(elbow, elbow_lower, elbow_upper))
            add(pitch, _lift_into(elbow + math.pi, elbow_lower, elbow_upper))
        cosine = (planar_x**2 + planar_y**2 - a * a - b * b) / (2.0 * a * b)
        if abs(cosine) <= 1.0:
            elbow = math.acos(cosine)
            pitch = math.atan2(planar_y, planar_x) - math.atan2(
                b * math.sin(elbow), a + b * math.cos(elbow)
            )
            if elbow_lower <= elbow <= elbow_upper:
                add(_lift_into(pitch, pitch_lower, pitch_upper), elbow)
    if minimum_q is None or maximum_q is None:  # pragma: no cover - nonempty reviewed box
        raise AssertionError("reviewed proximal box produced no extrema")
    return math.sqrt(minimum), math.sqrt(maximum), minimum_q, maximum_q


def _five_stop_crossing_witness(
    lengths: Lengths,
    point: Vector,
    profile: LimitProfile,
    lower_q: tuple[float, float, float],
    upper_q: tuple[float, float, float],
    branch_id: str,
) -> PositionWitness | None:
    """Bracket one terminal-radius crossing and verify both wrist sheets."""

    a, b, c = lengths

    def radius(q: tuple[float, float, float]) -> float:
        yaw, pitch, elbow = q
        horizontal = a * math.cos(pitch) + b * math.cos(pitch + elbow)
        return math.hypot(
            float(point[0]) - horizontal * math.cos(yaw),
            float(point[1]) - horizontal * math.sin(yaw),
            float(point[2]) + a * math.sin(pitch) + b * math.sin(pitch + elbow),
        )

    if radius(lower_q) > c or radius(upper_q) < c:
        return None
    low, high = 0.0, 1.0
    angles = lower_q
    delta = np.zeros(3, dtype=np.float64)
    for _ in range(60):
        value = 0.5 * (low + high)
        angles = (
            lower_q[0] + value * (upper_q[0] - lower_q[0]),
            lower_q[1] + value * (upper_q[1] - lower_q[1]),
            lower_q[2] + value * (upper_q[2] - lower_q[2]),
        )
        yaw, pitch, elbow = angles
        horizontal = a * math.cos(pitch) + b * math.cos(pitch + elbow)
        wrist_z = -a * math.sin(pitch) - b * math.sin(pitch + elbow)
        delta = np.array(
            [
                float(point[0]) - horizontal * math.cos(yaw),
                float(point[1]) - horizontal * math.sin(yaw),
                float(point[2]) - wrist_z,
            ]
        )
        if float(np.linalg.norm(delta)) < c:
            low = value
        else:
            high = value
    norm = float(np.linalg.norm(delta))
    if norm == 0.0:  # pragma: no cover - c is positive for the reviewed theorem
        return None
    direction = delta / norm
    yaw, pitch, elbow = angles
    local_x = math.cos(yaw) * direction[0] + math.sin(yaw) * direction[1]
    local_y = -math.sin(yaw) * direction[0] + math.cos(yaw) * direction[1]
    total_pitch = pitch + elbow
    wrist_x = local_x * math.cos(total_pitch) - direction[2] * math.sin(total_pitch)
    wrist_y = local_y
    wrist_z = local_x * math.sin(total_pitch) + direction[2] * math.cos(total_pitch)
    yaw_wrist = math.atan2(wrist_y, wrist_x)
    pitch_wrist = math.atan2(-wrist_z, math.hypot(wrist_x, wrist_y))
    for sheet, (q4, q5) in enumerate(
        ((yaw_wrist, pitch_wrist), (yaw_wrist + math.pi, math.pi - pitch_wrist))
    ):
        witness = _verified_witness(
            lengths,
            point,
            profile,
            (yaw, pitch, elbow, q4, q5),
            f"five-stop-crossing-{branch_id}-w{sheet}",
        )
        if witness is not None:
            return witness
    return None


def _bounded_exclusion(
    lengths: Lengths, point: Vector, profile: LimitProfile
) -> PositionResult | None:
    """Certified parent exclusion also rules out all admitted subprofiles."""

    audit = exclude_five_stop_boxes(
        lengths, (float(point[0]), float(point[1]), float(point[2]))
    )
    if not audit.excluded:
        return None
    return PositionResult(
        "NO", "outward rational shoulder and wrist exclusion", True,
        profile.digest, "PROVED", "NOT_USED", refinement=audit,
    )


def _reviewed_five_stop_position(
    lengths: Lengths, point: Vector, profile: LimitProfile
) -> PositionResult | None:
    """Distance crossings with a positive-sheet elbow and single shoulder intervals.

    Wrist limits may be tighter or wider. Only invoke the integer exclusion
    for profiles literally contained within the five-stop parent.
    """

    if not _is_exact_degree_interval(profile.joints[2], (15.0, 145.0)):
        return None
    yaw, pitch = (j.source_domain() for j in profile.joints[:2])
    if not isinstance(yaw, LiftedIntervalSet) or not isinstance(pitch, LiftedIntervalSet):
        return None
    if len(yaw.components) != 1 or len(pitch.components) != 1:
        return None
    yaw_lower, yaw_upper = yaw.components[0].lower, yaw.components[0].upper
    pitch_lower, pitch_upper = pitch.components[0].lower, pitch.components[0].upper
    if max(abs(v) for v in (yaw_lower, yaw_upper, pitch_lower, pitch_upper)) > math.tau:
        return None
    minimum, maximum, minimum_q, maximum_q = _five_stop_distance_range(
        lengths, point, yaw_lower, yaw_upper, pitch_lower, pitch_upper
    )
    scale = max(*lengths, float(np.linalg.norm(point)), 1.0)
    guard = 1e-9 * scale
    terminal = lengths[2]
    exact_parent = terminal > 0.0 and all(
        _is_exact_degree_interval(joint, bounds)
        for joint, bounds in zip(profile.joints, _FIVE_LIMITS, strict=True)
    )
    if minimum > terminal + guard or maximum < terminal - guard:
        if exact_parent:
            # Floating-point extrema are only the screen in this path.
            # Even a large gap needs an independent enclosing certificate.
            return _bounded_exclusion(lengths, point, profile)
        return PositionResult(
            "NO",
            "guarded proximal wrist-center distance exclusion",
            True,
            profile.digest,
            "PROVED",
            "NOT_USED",
        )
    witness = _five_stop_crossing_witness(
        lengths, point, profile, minimum_q, maximum_q, "extrema"
    )
    elbow_lower, elbow_upper = (math.radians(value) for value in (15.0, 145.0))
    if witness is None:
        anchors = (
            (yaw, pitch, elbow)
            for yaw in (yaw_lower, min(yaw_upper, max(yaw_lower, 0.0)), yaw_upper)
            for pitch in (pitch_lower, min(pitch_upper, max(pitch_lower, 0.0)), pitch_upper)
            for elbow in (elbow_lower, (elbow_lower + elbow_upper) / 2.0, elbow_upper)
        )
        for index, anchor in enumerate(anchors):
            witness = _five_stop_crossing_witness(
                lengths, point, profile, minimum_q, anchor, f"anchor-{index}"
            )
            if witness is not None:
                break
    if witness is None:
        if terminal > 0.0 and all(
            _literal_subset(joint, bounds)
            for joint, bounds in zip(profile.joints, _FIVE_LIMITS, strict=True)
        ):
            return _bounded_exclusion(lengths, point, profile)
        return None
    return PositionResult(
        "YES",
        "reviewed proximal distance crossing with dual FK verification",
        False,
        profile.digest,
        "PROVED",
        "NOT_USED",
        witness,
    )


def position(
    lengths: Lengths,
    target: ArrayLike,
    profile: LimitProfile,
    *,
    direction_count: int | None = None,
) -> PositionResult:
    """Decide position reach without using any sampled tool directions."""

    del direction_count
    geometry = _validate_lengths(lengths)
    point = _validate_target(target)
    _profile(profile)
    source_domains = tuple(joint.source_domain() for joint in profile.joints)
    if all(isinstance(domain, LockedAngle) for domain in source_domains):
        locked_angles = tuple(
            domain.value for domain in source_domains if isinstance(domain, LockedAngle)
        )
        assert len(locked_angles) == 5
        witness = _verified_witness(
            geometry,
            point,
            profile,
            (
                locked_angles[0],
                locked_angles[1],
                locked_angles[2],
                locked_angles[3],
                locked_angles[4],
            ),
            "literal-all-lock",
        )
        if witness is not None:
            return PositionResult(
                "YES",
                "literal all-lock source state with dual FK verification",
                True,
                profile.digest,
                "PROVED",
                "NOT_USED",
                witness,
            )
        return PositionResult(
            "NO",
            "literal all-lock source state excludes the target",
            True,
            profile.digest,
            "PROVED",
            "NOT_USED",
        )
    radius = float(np.linalg.norm(point))
    total = sum(geometry)
    longest = max(geometry)
    ideal_inner = max(0.0, 2.0 * longest - total)
    if _outside_radial_band(geometry, point, radius, ideal_inner, total, locked=False):
        return PositionResult(
            "NO",
            "ideal-link-length radial exclusion",
            True,
            profile.digest,
            "PROVED",
            "NOT_USED",
        )

    shell = radial_shell(geometry, profile)
    if shell.status == "EXACT" and shell.intervals:
        lower, upper = shell.intervals[0]
        # This fast path is the authored locked-q5 analytical shell.  Its
        # closed endpoints are literal physical contacts; do not widen them by
        # the numerical search tolerance used for candidate reconstruction.
        if _outside_radial_band(geometry, point, radius, lower, upper, locked=True):
            return PositionResult(
                "NO",
                "exact locked-wrist radial exclusion",
                True,
                profile.digest,
                "PROVED",
                "NOT_USED",
            )

    # With a short upper arm, radial extrema can hide inaccessible polar
    # caps. Do not infer occupancy of those caps from the radius alone.
    if len(shell.intervals) == 2:
        cosines = _gap_wrist_cosines(geometry, point)
        last = source_domains[4]
        if not cosines and isinstance(last, LockedAngle) and last.value == 0.0:
            return PositionResult(
                "NO", "locked zero pitch violates lateral reach", True,
                profile.digest, "PROVED", "NOT_USED",
            )
        for cosine in cosines:
            witness = _fixed_wrist_witness(
                geometry, point, profile, math.acos(cosine), 0.0
            )
            if witness is not None:
                return PositionResult(
                    "YES", "locked zero pitch lateral contact witness", False,
                    profile.digest, "PROVED", "NOT_USED", witness,
                )

    reviewed = _reviewed_five_stop_position(geometry, point, profile)
    if reviewed is not None:
        return reviewed

    q4_values = _representatives(
        profile.joints[3], (0.0, math.pi, -math.pi, math.pi / 2.0, -math.pi / 2.0)
    )
    q5_values = _representatives(
        profile.joints[4], (0.0, math.pi, -math.pi, math.pi / 2.0, -math.pi / 2.0)
    )
    for q5 in q5_values:
        for q4 in q4_values:
            witness = _fixed_wrist_witness(geometry, point, profile, q4, q5)
            if witness is not None:
                return PositionResult(
                    "YES",
                    "direct fixed-wrist-pair reduction with dual FK verification",
                    False,
                    profile.digest,
                    "PROVED",
                    "NOT_USED",
                    witness,
                )

    fixed_pair = isinstance(profile.joints[3].domain, LockedAngle) and isinstance(
        profile.joints[4].domain, LockedAngle
    )
    if fixed_pair:
        return PositionResult(
            "NO",
            "exhaustive fixed-wrist-pair exclusion",
            True,
            profile.digest,
            "PROVED",
            "NOT_USED",
        )
    return PositionResult(
        "UNKNOWN",
        "bounded continuous wrist search not yet exhaustive",
        False,
        profile.digest,
        "NOT_PROVED",
        "NOT_USED",
        unresolved_reason=(
            "candidate wrist events produced no verified witness; interval exclusion over every remaining wrist box is required"
        ),
    )
