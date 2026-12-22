"""Exact authored stops and directed arithmetic shared by strict URU receipts."""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction as Q
from typing import Any

from ..uru_02e.lifts import Angles, Branch, Witness, branch_lift
from ..uru_02f._predicate_math import PI_HI, PI_LO, Bound, Components, Interval, trig
from ..uru_02f.request import Request

Vector = tuple[Interval, Interval]
_QUARTER = ((1, 0), (0, 1), (-1, 0), (0, -1))


@dataclass(frozen=True, slots=True)
class ExactStops:
    """The physical compilation is retained for numerical display only."""

    angle_degrees: bool
    source: tuple[Components, ...]

    @classmethod
    def read(cls, request: Request) -> ExactStops:
        profile = request.physical_profile.record
        source = []
        for rows, sign, offset in zip(profile["domains"], profile["signs"], profile["offsets"], strict=True):
            zero = Q(offset["value"])
            mapped = []
            for raw in rows or ():
                lo, hi = (Q(scalar["value"]) for scalar in raw)
                if lo > hi or sign not in (-1, 1):
                    raise ValueError("unordered or uncalibrated source component")
                mapped.append((lo - zero, hi - zero) if sign == 1 else (zero - hi, zero - lo))
            source.append(tuple(mapped) if rows is not None else None)
        return cls(profile["units"] == "degrees", tuple(source))


@dataclass(frozen=True, slots=True)
class Proof:
    method: str
    status: str
    certificate: dict[str, Any]
    witness: Witness | None = None


def named_bounds(degrees: Q) -> Interval:
    lo, hi = sorted((degrees * PI_LO / 180, degrees * PI_HI / 180))
    return Interval(lo, hi)


def named_member(degrees: Q | int, domain: Components, degrees_input: bool) -> bool | None:
    """Check exact lifted membership of a named ray, with both seam lifts."""
    if domain is None:
        return True
    degree = Q(degrees)
    uncertain = False
    for lo, hi in domain:
        if degrees_input:
            if degree + 360 * math.ceil((lo - degree) / 360) <= hi:
                return True
            continue
        if hi - lo >= 2 * PI_HI:
            return True
        min_turn = math.ceil((min(lo * 180 / PI_LO, lo * 180 / PI_HI) - degree) / 360)
        max_turn = math.floor((max(hi * 180 / PI_LO, hi * 180 / PI_HI) - degree) / 360)
        if max_turn - min_turn > 8:
            uncertain = True
            continue
        for turn in range(min_turn, max_turn + 1):
            ray = named_bounds(degree + 360 * turn)
            if lo <= ray.lo and ray.hi <= hi:
                return True
            uncertain |= ray.lo <= hi and lo <= ray.hi
    return None if uncertain else False


def quarter_lock(domain: Components, degrees_input: bool) -> int | None:
    """Return the exact quarter-turn count of an authored lock when available."""
    if domain is None or len(domain) != 1 or domain[0][0] != domain[0][1]:
        return None
    angle = domain[0][0]
    if not angle:
        return 0
    return int(angle / 90) if degrees_input and angle % 90 == 0 else None


def quarter_pair(index: int) -> tuple[int, int]:
    return _QUARTER[index % 4]


def cardinal_direction(vector: Vector) -> int | None:
    co, si = vector
    if si.lo == si.hi == 0:
        if co.lo > 0:
            return 0
        if co.hi < 0:
            return 180
    if co.lo == co.hi == 0:
        if si.lo > 0:
            return 90
        if si.hi < 0:
            return -90
    return None


def direction_member(vector: Vector, domain: Components, degrees_input: bool) -> bool | None:
    """Check membership by oriented rays. Uncertain signs retain both possibilities."""
    if domain is None:
        return True
    cardinal = cardinal_direction(vector)
    if cardinal is not None:
        return named_member(cardinal, domain, degrees_input)

    def one(component: Bound) -> bool | None:
        lo, hi = component
        width = hi - lo
        if width >= (360 if degrees_input else 2 * PI_HI):
            return True
        if width > (180 if degrees_input else PI_LO):
            result = (one((lo, (lo + hi) / 2)), one(((lo + hi) / 2, hi)))
            return True if True in result else False if result == (False, False) else None
        c0, s0 = trig(lo, degrees_input)
        c1, s1 = trig(hi, degrees_input)
        u, v = vector
        left, right = c0 * v - s0 * u, s1 * u - c1 * v
        if left.hi < 0 or right.hi < 0:
            return False
        if width == 0:
            # For a lock both cross tests can vanish at the opposite ray.
            forward = c0 * u + s0 * v
            if forward.hi <= 0:
                return False
            if forward.lo <= 0:
                return None
        return True if min(left.lo, right.lo) >= 0 else None

    result = tuple(one(row) for row in domain)
    return True if True in result else None if None in result else False


def exact_quarter_position(lengths: tuple[Q, Q, Q], counts: tuple[int, ...]) -> tuple[Q, Q, Q]:
    """Independent integer rotation tables for cardinal configurations."""
    a, b, c = lengths
    cu, su = quarter_pair(counts[0])
    cs, ss = quarter_pair(counts[1])
    ce, se = quarter_pair(counts[1] + counts[2])
    ch, sh = quarter_pair(counts[3])
    cv, sv = quarter_pair(counts[4])
    forward = b + c * ch * cv
    side = c * sh * cv
    vertical = c * sv
    local = a * cs + forward * ce - vertical * se
    return cu * local - su * side, su * local + cu * side, -a * ss - forward * se - vertical * ce


def cardinal_admitted(stops: ExactStops, counts: tuple[int, ...]) -> bool:
    return all(named_member(k * 90, row, stops.angle_degrees) is True
               for k, row in zip(counts, stops.source, strict=True))


def pose(request: Request, angles: Angles, *, assembly: int, wrist: int,
         contact: str | None = None, free: tuple[int, ...] = ()) -> Witness | None:
    candidate = Branch(angles, assembly, wrist, free, contact)
    return min(branch_lift(request.query, request.profile, candidate), key=lambda w: w.witness_id, default=None)


def cardinal_pose(request: Request, counts: tuple[int, ...]) -> Witness | None:
    u, s, e, h, v = (k * (math.pi / 2) for k in counts)
    only_proximal = request.query.exact_lengths[2] == 0
    cv, sv = quarter_pair(counts[4])
    return pose(request, (u, s, e, h, v), assembly=0 if only_proximal else sv,
                wrist=0 if only_proximal else cv, free=(4, 5) if only_proximal else ())

_COS30 = ((2, 0), (0, 1), (1, 0), (0, 0), (-1, 0), (0, -1),
          (-2, 0), (0, -1), (-1, 0), (0, 0), (1, 0), (0, 1))


def endpoint_projection(a: Q, b: Q, angle: Q, degrees: bool) -> Interval:
    """Directed projection with exact rational values at representable contacts."""
    if degrees and angle % 30 == 0:
        i = int(angle / 30)
        c0, c3 = _COS30[i % 12]
        s0, s3 = _COS30[(3 - i) % 12]
        if a*c3 + b*s3 == 0:
            return Interval.point((a*c0 + b*s0)/2)
    co, si = trig(angle, degrees)
    return co.scale(a) + si.scale(b)


def lateral_endpoint_kind(value: Interval, length: Q) -> tuple[int, int] | None:
    """Return a sign and equality flag only when the directed comparison closes."""
    if value.lo > length:
        return 1, 0
    if value.hi < -length:
        return -1, 0
    if value.lo == value.hi and abs(value.lo) == length:
        return (1 if value.lo > 0 else -1), 1
    return None
