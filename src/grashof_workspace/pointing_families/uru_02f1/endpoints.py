"""Directed rational endpoints in genuinely lifted source coordinates."""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from typing import Any

from ..limits import LiftedIntervalSet, LockedAngle
from ..uru_02f.request import digest

_UNIT = ((Q(1), Q(0)), (Q(0), Q(1)), (Q(-1), Q(0)), (Q(0), Q(-1)))
_GRID = 10**30


def _atan_partial(denominator: int, last: int) -> Q:
    return sum((Q((-1)**i, (2*i+1)*denominator**(2*i+1)) for i in range(last+1)), Q(0))


# Alternating arctangent series in Machin's formula, rounded outwards below.
_PI_LO = 16*_atan_partial(5, 29)-4*_atan_partial(239, 10)
_PI_HI = 16*_atan_partial(5, 30)-4*_atan_partial(239, 9)
PI_LO = Q(math.floor(_PI_LO*_GRID), _GRID)
PI_HI = Q(math.ceil(_PI_HI*_GRID), _GRID)


def _series(x: Q, first: int) -> tuple[Q, Q]:
    """Alternating bounds for x in [-π/8,π/8] and sine or cosine."""
    a = abs(x)
    term = a**first
    value = term
    for i in range(1, 15):
        term *= -a*a/((2*i+first)*(2*i+first-1))
        value += term
    following = -term*a*a/((30+first)*(29+first))
    lo, hi = value+following, value
    return (-hi, -lo) if first and x < 0 else (lo, hi)


@lru_cache(maxsize=8192)
def tangent_bracket(value: Q, units: str) -> tuple[int, Q, Q]:
    """Enclose tan((value-anchor*pi/2)/2) and retain the integer anchor."""
    if units not in {"degrees", "radians"}:
        raise ValueError("unknown angle units")
    if units == "degrees":
        anchor = math.floor((value+45)/90)
        lo, hi = sorted((value-anchor*90)*bound/180 for bound in (PI_LO, PI_HI))
    elif value == 0:
        anchor, lo, hi = 0, Q(0), Q(0)
    else:
        anchor = round(2*value/((PI_LO+PI_HI)/2))
        lo, hi = sorted(value-anchor*bound/2 for bound in (PI_LO, PI_HI))
        if not (-PI_LO/4 <= lo <= hi <= PI_LO/4):
            raise ValueError("quarter-turn anchor cannot be proved at the available precision")
    if max(abs(lo), abs(hi)) > PI_HI/4 or abs(anchor) > 30_000:
        raise ValueError("endpoint outside the supported directed arithmetic")
    lo = Q(math.floor(lo*_GRID), 2*_GRID)
    hi = Q(math.ceil(hi*_GRID), 2*_GRID)
    s0, s1 = _series(lo, 1)[0], _series(hi, 1)[1]
    c0, c1 = min(_series(lo, 0)[0], _series(hi, 0)[0]), max(_series(lo, 0)[1], _series(hi, 0)[1])
    if lo <= 0 <= hi:
        c1 = Q(1)
    if c0 <= 0:
        raise ValueError("nonpositive divisor in directed half-angle")
    low, high = min(s0/c0, s0/c1), max(s1/c0, s1/c1)
    return anchor, Q(math.floor(low*_GRID), _GRID), Q(math.ceil(high*_GRID), _GRID)


@dataclass(frozen=True, slots=True)
class LiftedRay:
    """An exact oriented ray and its unwrapped quarter-turn anchor."""

    anchor: int
    t: Q

    def __post_init__(self) -> None:
        if abs(self.t) >= 1 or abs(self.anchor) > 30_000:
            raise ValueError("ray outside the supported quarter-turn chart")

    @property
    def unit(self) -> tuple[Q, Q]:
        denominator = 1+self.t*self.t
        c, s = (1-self.t*self.t)/denominator, 2*self.t/denominator
        a, b = _UNIT[self.anchor % 4]
        return a*c-b*s, b*c+a*s

    @property
    def angle(self) -> float:
        """Binary64 chart transport only. No inclusion proof uses it."""
        return self.anchor*(math.pi/2)+2*math.atan(float(self.t))

    @property
    def turn(self) -> int:
        """Integer revolution relative to the [0, 2π) ray convention."""
        n, quarter = divmod(self.anchor, 4)
        return n-1 if quarter == 0 and self.t < 0 else n

    def compare(self, other: LiftedRay) -> int:
        turn = self.turn-other.turn
        if turn:
            return 1 if turn > 0 else -1
        c0, s0 = self.unit
        c1, s1 = other.unit
        lower0 = s0 < 0 or (s0 == 0 and c0 < 0)
        lower1 = s1 < 0 or (s1 == 0 and c1 < 0)
        if lower0 != lower1:
            return 1 if lower0 else -1
        cross = c0*s1-s0*c1
        return int(cross < 0)-int(cross > 0)

    def full_above(self, low: LiftedRay) -> int:
        return self.compare(LiftedRay(low.anchor+4, low.t))

    def record(self) -> dict[str, Any]:
        return {"anchor": self.anchor, "t": str(self.t), "turn": self.turn, "ray": list(map(str, self.unit))}


@dataclass(frozen=True, slots=True)
class SourceEndpoint:
    axis: int
    component: int
    side: str
    authored_side: str
    scalar: Q
    physical: Q
    calibration_sign: int
    calibration_offset: Q
    units: str

    def record(self) -> dict[str, Any]:
        return {"axis": self.axis, "component": self.component, "side": self.side,
                "authored_side": self.authored_side, "source": str(self.scalar),
                "physical": str(self.physical), "sign": self.calibration_sign,
                "offset": str(self.calibration_offset), "units": self.units}


def indexed_components(profile: dict[str, Any]) -> tuple[Any, ...]:
    """Preserve authored component keys, after ordered affine reflection."""
    units = profile["units"]
    result = []
    for axis, (domain, sign, offset) in enumerate(zip(
        profile["domains"], profile["signs"], profile["offsets"], strict=True,
    ), 1):
        if sign not in (-1, 1) or isinstance(sign, bool):
            raise ValueError("invalid calibration sign")
        zero = Q(offset["value"])
        if domain is None:
            result.append(None)
            continue
        if not domain:
            raise ValueError("empty original domain")
        components = []
        for i, ends in enumerate(domain):
            a, b = (Q(x["value"]) for x in ends)
            if a > b:
                raise ValueError("reversed authored endpoint")
            mapping = ((a, "lower"), (b, "upper")) if sign == 1 else ((b, "upper"), (a, "lower"))
            components.append(tuple(
                SourceEndpoint(axis, i, side, authored_side, sign*(value-zero), value, sign, zero, units)
                for (value, authored_side), side in zip(mapping, ("lower", "upper"), strict=True)
            ))
        result.append(tuple(sorted(components, key=lambda pair: pair[0].scalar)))
    return tuple(result)


@dataclass(frozen=True, slots=True)
class PreparedAtlas:
    """Used immutable per-profile source endpoint directions and build scope."""

    key: str
    rows: tuple[tuple[int, float, Q, Q], ...]
    cardinal_slots: int

    def as_dict(self) -> dict[str, Any]:
        core = {"schema": "uru.02f1.prepared-endpoints.v1", "key": self.key,
                "cardinal_slots": self.cardinal_slots,
                "cut_vectors": [[i, t.hex(), str(c), str(s)] for i, t, c, s in self.rows]}
        return {**core, "id": digest(core)}


def reopen_prepared(request: Any, row: dict[str, Any]) -> PreparedAtlas:
    """Verify a serialized immutable cache before using its cut vectors."""
    built = prepare_atlas(request)
    if built.as_dict() != row:
        raise ValueError("stale or substituted prepared endpoint chart")
    return PreparedAtlas(row["key"], tuple(
        (i, float.fromhex(t), Q(c), Q(s)) for i, t, c, s in row["cut_vectors"]
    ), row["cardinal_slots"])


def prepared_key(request: Any) -> str:
    payload = request.payload()
    return digest((payload["geometry"]["lengths"], payload["profile"], payload["axes"],
                   payload["frame"], payload["tool"], payload["length_unit"], request.profile.digest))


def prepare_atlas(request: Any) -> PreparedAtlas:
    """Store approximate cut templates, with exact cardinals where supported."""
    source = indexed_components(request.physical_profile.record)
    result = []
    cardinal_slots = 0
    for joint, pairs in zip(request.profile.joints, source, strict=True):
        if pairs is None:
            continue
        domain = joint.source_domain()
        literal = ((domain.value, domain.value),) if isinstance(domain, LockedAngle) else tuple(
            (row.lower, row.upper) for row in domain.components
        ) if isinstance(domain, LiftedIntervalSet) else ()
        if len(literal) != len(pairs):
            raise ValueError("compiled endpoint count differs from original component count")
        seen: set[float] = set()
        for pair, (lo, hi) in zip(pairs, literal, strict=True):
            for endpoint, angle in zip(pair, (lo, hi), strict=True):
                if angle in seen:
                    if lo != hi or pair[0].scalar != pair[1].scalar:
                        raise ValueError("binary64 aliases distinct lifted endpoints")
                    continue
                seen.add(angle)
                value = endpoint.scalar
                if (endpoint.units == "degrees" and value % 90 == 0) or value == 0:
                    co, si = _UNIT[int(value/90) % 4] if endpoint.units == "degrees" else _UNIT[0]
                    cardinal_slots += 1
                else:
                    co, si = Q(math.cos(angle)), Q(math.sin(angle))
                result.append((joint.order, angle, co, si))
    return PreparedAtlas(prepared_key(request), tuple(result), cardinal_slots)
