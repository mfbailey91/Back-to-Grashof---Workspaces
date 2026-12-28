"""Immutable physical joint-limit semantics for the pointing program.

The values stored in a domain are *lifted physical actuator angles*.  A seam
crossing is therefore written, for example, as ``[350 deg, 370 deg]`` rather
than as a wrapped pair with the lower endpoint above the upper endpoint.
Geometric source angles remain periodic when selecting an initial witness,
but an already lifted state is always tested literally.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TypeAlias

PROFILE_SCHEMA = "pointing_physical_limit_profile_v1"


def _finite(value: float, *, field: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{field} must be finite")
    return result


def _tolerance(value: float) -> float:
    result = _finite(value, field="tolerance")
    if result < 0.0:
        raise ValueError("tolerance must be nonnegative")
    return result


def _roundoff_slack(*values: float) -> float:
    """A few binary64 ulps for arithmetic that reconstructs a periodic lift."""

    return 8.0 * max(math.ulp(value) for value in (*values, math.tau))


@dataclass(frozen=True, slots=True)
class Unrestricted:
    """A physical revolute coordinate with no actuator stop."""

    def to_json_dict(self) -> dict[str, str]:
        return {"kind": "unrestricted"}


@dataclass(frozen=True, slots=True)
class LockedAngle:
    """A zero-width physical actuator domain represented without ambiguity."""

    value: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "value", _finite(self.value, field="locked angle"))

    def to_json_dict(self) -> dict[str, object]:
        return {"kind": "locked", "value": self.value, "inclusive": True}


@dataclass(frozen=True, slots=True, order=True)
class LiftedInterval:
    """One nonzero-width closed interval in unwrapped physical radians."""

    lower: float
    upper: float

    def __post_init__(self) -> None:
        lower = _finite(self.lower, field="interval lower endpoint")
        upper = _finite(self.upper, field="interval upper endpoint")
        if lower >= upper:
            raise ValueError(
                "lifted interval must have lower < upper; express a lock with "
                "LockedAngle and a seam crossing with increasing unwrapped endpoints"
            )
        object.__setattr__(self, "lower", lower)
        object.__setattr__(self, "upper", upper)

    def contains(self, value: float, *, tolerance: float = 0.0) -> bool:
        candidate = _finite(value, field="physical angle")
        slack = _tolerance(tolerance)
        return self.lower - slack <= candidate <= self.upper + slack

    def to_json_dict(self) -> dict[str, object]:
        return {
            "lower": self.lower,
            "upper": self.upper,
            "lower_inclusive": True,
            "upper_inclusive": True,
        }


@dataclass(frozen=True, slots=True)
class LiftedIntervalSet:
    """A canonical union of closed lifted intervals.

    Overlapping or touching components are the same closed set and are merged.
    Gaps are retained; modulo wrapping is never inferred.
    """

    components: tuple[LiftedInterval, ...]

    def __post_init__(self) -> None:
        components = tuple(self.components)
        if not components:
            raise ValueError("a lifted interval set must contain at least one component")
        if not all(isinstance(component, LiftedInterval) for component in components):
            raise TypeError("lifted interval set components must be LiftedInterval values")
        ordered = sorted(components)
        merged: list[LiftedInterval] = []
        for component in ordered:
            if merged and component.lower <= merged[-1].upper:
                previous = merged[-1]
                merged[-1] = LiftedInterval(previous.lower, max(previous.upper, component.upper))
            else:
                merged.append(component)
        object.__setattr__(self, "components", tuple(merged))

    @classmethod
    def one(cls, lower: float, upper: float) -> LiftedIntervalSet:
        return cls((LiftedInterval(lower, upper),))

    def contains(self, value: float, *, tolerance: float = 0.0) -> bool:
        return any(
            component.contains(value, tolerance=tolerance) for component in self.components
        )

    def to_json_dict(self) -> dict[str, object]:
        return {
            "kind": "closed_lifted_interval_union",
            "components": [component.to_json_dict() for component in self.components],
        }


AngleDomain: TypeAlias = Unrestricted | LockedAngle | LiftedIntervalSet


@dataclass(frozen=True, slots=True)
class IntegerLiftRange:
    """Complete source-turn range admitted by one physical-domain component."""

    component_index: int | None
    first_turn: int | None
    last_turn: int | None

    def __post_init__(self) -> None:
        if self.component_index is not None and self.component_index < 0:
            raise ValueError("component index must be nonnegative")
        if (self.first_turn is None) != (self.last_turn is None):
            raise ValueError("a lift range must be either bounded at both ends or unbounded")
        if (
            self.first_turn is not None
            and self.last_turn is not None
            and self.first_turn > self.last_turn
        ):
            raise ValueError("lift range must have first_turn <= last_turn")

    @property
    def unrestricted(self) -> bool:
        return self.first_turn is None


@dataclass(frozen=True, slots=True)
class AdmissibleLift:
    """One deterministic physical representative of a geometric source angle."""

    source_angle: float
    physical_angle: float
    turns: int
    component_index: int | None
    active_lower: bool
    active_upper: bool


@dataclass(frozen=True, slots=True)
class PhysicalJointLimit:
    """One physical coordinate and its source-to-actuator calibration.

    Calibration uses ``physical = calibration_zero + calibration_sign * source``.
    The sign must be exactly ``-1`` or ``+1`` and both angles are radians.
    """

    name: str
    order: int
    domain: AngleDomain
    calibration_sign: int = 1
    calibration_zero: float = 0.0
    unit: str = "rad"

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("joint name must be nonempty")
        if isinstance(self.order, bool) or not isinstance(self.order, int) or self.order < 1:
            raise ValueError("joint order must be a positive integer")
        if isinstance(self.calibration_sign, bool) or self.calibration_sign not in (-1, 1):
            raise ValueError("calibration sign must be -1 or +1")
        object.__setattr__(
            self,
            "calibration_zero",
            _finite(self.calibration_zero, field="calibration zero"),
        )
        if self.unit != "rad":
            raise ValueError("physical joint-limit angles must use unit 'rad'")
        if not isinstance(self.domain, (Unrestricted, LockedAngle, LiftedIntervalSet)):
            raise TypeError("joint domain must be Unrestricted, LockedAngle or LiftedIntervalSet")

    def physical_value(self, source_angle: float) -> float:
        source = _finite(source_angle, field="source angle")
        return self.calibration_zero + self.calibration_sign * source

    def source_value(self, physical_angle: float) -> float:
        physical = _finite(physical_angle, field="physical angle")
        return self.calibration_sign * (physical - self.calibration_zero)

    def source_domain(self) -> AngleDomain:
        """Return the same literal set expressed in source-coordinate radians."""

        if isinstance(self.domain, Unrestricted):
            return self.domain
        if isinstance(self.domain, LockedAngle):
            return LockedAngle(self.source_value(self.domain.value))
        components = []
        for component in self.domain.components:
            endpoints = (
                self.source_value(component.lower),
                self.source_value(component.upper),
            )
            components.append(LiftedInterval(min(endpoints), max(endpoints)))
        return LiftedIntervalSet(tuple(components))

    def admits_literal(self, source_angle: float, *, tolerance: float = 0.0) -> bool:
        """Test the supplied unwrapped source state without changing its turn."""

        physical = self.physical_value(source_angle)
        slack = _tolerance(tolerance)
        if isinstance(self.domain, Unrestricted):
            return True
        if isinstance(self.domain, LockedAngle):
            return abs(physical - self.domain.value) <= slack
        return self.domain.contains(physical, tolerance=slack)

    def lift_ranges(
        self,
        source_angle: float,
        *,
        tolerance: float = 0.0,
    ) -> tuple[IntegerLiftRange, ...]:
        """Return every integer ``k`` for which ``source_angle + 2*pi*k`` is admitted."""

        source = _finite(source_angle, field="source angle")
        slack = _tolerance(tolerance)
        if isinstance(self.domain, Unrestricted):
            return (IntegerLiftRange(None, None, None),)
        source_domain = self.source_domain()
        if isinstance(source_domain, LockedAngle):
            ratio = (source_domain.value - source) / math.tau
            turn = round(ratio)
            candidate = source + turn * math.tau
            if abs(candidate - source_domain.value) <= max(
                slack,
                _roundoff_slack(candidate, source_domain.value),
            ):
                return (IntegerLiftRange(0, turn, turn),)
            return ()
        assert isinstance(source_domain, LiftedIntervalSet)
        assert isinstance(self.domain, LiftedIntervalSet)
        ranges: list[IntegerLiftRange] = []
        # A negative calibration reverses the order of components in source
        # coordinates.  Iterate the physical components directly so the
        # reported index continues to identify the physical stop component.
        for index, physical_component in enumerate(self.domain.components):
            endpoints = (
                self.source_value(physical_component.lower),
                self.source_value(physical_component.upper),
            )
            component = LiftedInterval(min(endpoints), max(endpoints))
            first = math.ceil((component.lower - slack - source) / math.tau)
            last = math.floor((component.upper + slack - source) / math.tau)
            if first <= last:
                ranges.append(IntegerLiftRange(index, first, last))
        return tuple(ranges)

    def select_lift(
        self,
        source_angle: float,
        *,
        tolerance: float = 0.0,
    ) -> AdmissibleLift | None:
        """Choose a reproducible witness lift, preserving an admitted literal state."""

        source = _finite(source_angle, field="source angle")
        slack = _tolerance(tolerance)
        if self.admits_literal(source, tolerance=slack):
            turn = 0
            component_index = self._component_index(self.physical_value(source), slack)
        else:
            bounded = [item for item in self.lift_ranges(source, tolerance=slack) if not item.unrestricted]
            candidates: list[tuple[int, int, int]] = []
            for item in bounded:
                assert item.first_turn is not None and item.last_turn is not None
                turn = max(item.first_turn, min(0, item.last_turn))
                assert item.component_index is not None
                candidates.append((abs(turn), turn, item.component_index))
            if not candidates:
                return None
            _, turn, component_index = min(candidates)
        source_domain = self.source_domain()
        lifted_source = (
            source_domain.value
            if isinstance(source_domain, LockedAngle)
            else source + turn * math.tau
        )
        physical = self.physical_value(lifted_source)
        lower, upper = self._component_bounds(component_index)
        return AdmissibleLift(
            source_angle=lifted_source,
            physical_angle=physical,
            turns=turn,
            component_index=component_index,
            active_lower=lower is not None and abs(physical - lower) <= slack,
            active_upper=upper is not None and abs(physical - upper) <= slack,
        )

    def _component_index(self, physical: float, tolerance: float) -> int | None:
        if isinstance(self.domain, LiftedIntervalSet):
            for index, component in enumerate(self.domain.components):
                if component.contains(physical, tolerance=tolerance):
                    return index
        return None

    def _component_bounds(self, index: int | None) -> tuple[float | None, float | None]:
        if isinstance(self.domain, LockedAngle):
            return self.domain.value, self.domain.value
        if isinstance(self.domain, LiftedIntervalSet) and index is not None:
            component = self.domain.components[index]
            return component.lower, component.upper
        return None, None

    def to_json_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "order": self.order,
            "calibration_sign": self.calibration_sign,
            "calibration_zero": self.calibration_zero,
            "unit": self.unit,
            "domain": self.domain.to_json_dict(),
        }


@dataclass(frozen=True, slots=True)
class LimitProfile:
    """Ordered, immutable physical joint limits bound by a canonical SHA-256."""

    name: str
    family: str
    joints: tuple[PhysicalJointLimit, ...]
    model_revision: str = "pointing_families_source_v1"
    schema: str = PROFILE_SCHEMA

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("profile name must be nonempty")
        if not isinstance(self.family, str) or not self.family.strip():
            raise ValueError("profile family must be nonempty")
        joints = tuple(self.joints)
        if not joints:
            raise ValueError("limit profile must contain at least one joint")
        if not all(isinstance(joint, PhysicalJointLimit) for joint in joints):
            raise TypeError("limit profile joints must be PhysicalJointLimit values")
        orders = tuple(joint.order for joint in joints)
        if orders != tuple(range(1, len(joints) + 1)):
            raise ValueError("joint orders must be unique and contiguous from one")
        names = tuple(joint.name for joint in joints)
        if len(set(names)) != len(names):
            raise ValueError("joint names must be unique")
        if not isinstance(self.model_revision, str) or not self.model_revision.strip():
            raise ValueError("model revision must be nonempty")
        if self.schema != PROFILE_SCHEMA:
            raise ValueError(f"profile schema must be {PROFILE_SCHEMA!r}")
        object.__setattr__(self, "joints", joints)

    @classmethod
    def unrestricted_family_a(cls, *, name: str = "family-a-free") -> LimitProfile:
        return cls(
            name=name,
            family="A",
            joints=tuple(
                PhysicalJointLimit(f"q{order}", order, Unrestricted())
                for order in range(1, 6)
            ),
        )

    @classmethod
    def from_degrees(
        cls,
        *,
        name: str,
        family: str,
        intervals: Sequence[Sequence[float] | None],
    ) -> LimitProfile:
        """Build a literal lifted profile from human-facing degree controls.

        ``None`` means unrestricted.  Equal endpoints are an explicit lock;
        increasing endpoints form one closed lifted interval.  A seam crossing
        must therefore be authored with increasing unwrapped values, for
        example ``(350, 370)`` rather than ``(350, 10)``.
        """

        if len(intervals) != 5:
            raise ValueError("a URU profile must contain five ordered joint domains")
        names = (
            "q1_shoulder_yaw",
            "q2_shoulder_pitch",
            "q3_elbow",
            "q4_wrist_yaw",
            "q5_wrist_pitch",
        )
        joints: list[PhysicalJointLimit] = []
        for order, (joint_name, authored) in enumerate(
            zip(names, intervals, strict=True), start=1
        ):
            if authored is None:
                domain: AngleDomain = Unrestricted()
            else:
                pair = tuple(float(value) for value in authored)
                if len(pair) != 2:
                    raise ValueError("each degree domain must have two endpoints")
                lower, upper = (math.radians(value) for value in pair)
                if lower == upper:
                    domain = LockedAngle(lower)
                else:
                    domain = LiftedIntervalSet.one(lower, upper)
            joints.append(PhysicalJointLimit(joint_name, order, domain))
        return cls(name=name, family=family, joints=tuple(joints))

    @property
    def digest(self) -> str:
        encoded = json.dumps(
            self.to_json_dict(),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def admits_literal(
        self,
        source_angles: tuple[float, ...] | list[float],
        *,
        tolerance: float = 0.0,
    ) -> bool:
        values = tuple(source_angles)
        if len(values) != len(self.joints):
            return False
        return all(
            joint.admits_literal(value, tolerance=tolerance)
            for joint, value in zip(self.joints, values, strict=True)
        )

    def select_lifts(
        self,
        source_angles: tuple[float, ...] | list[float],
        *,
        tolerance: float = 0.0,
    ) -> tuple[AdmissibleLift, ...] | None:
        values = tuple(source_angles)
        if len(values) != len(self.joints):
            return None
        selected = tuple(
            joint.select_lift(value, tolerance=tolerance)
            for joint, value in zip(self.joints, values, strict=True)
        )
        if any(item is None for item in selected):
            return None
        return tuple(item for item in selected if item is not None)

    def to_json_dict(self) -> dict[str, object]:
        return {
            "schema": self.schema,
            "name": self.name,
            "family": self.family,
            "model_revision": self.model_revision,
            "joints": [joint.to_json_dict() for joint in self.joints],
        }
