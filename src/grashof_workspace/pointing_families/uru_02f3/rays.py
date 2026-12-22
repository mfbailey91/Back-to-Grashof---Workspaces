"""Exact unit-ray transport with signed rational squared components."""
from __future__ import annotations

import math
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import sqrt_bounds

SCHEMA = "uru.02f3.signed-squares.v1"
QUADRATIC = "uru.02f3.quadratic-ray.v1"


def sqrt_value(q: Q) -> I:
    """Retain rational endpoint identities even off the enclosing dyadic grid."""
    if q < 0:
        raise ValueError("negative square-root argument")
    numerator = math.isqrt(q.numerator)
    denominator = math.isqrt(q.denominator)
    if numerator * numerator == q.numerator and denominator * denominator == q.denominator:
        return I.point(Q(numerator, denominator))
    return sqrt_bounds(q)


def sqrt_interval(interval: I) -> I:
    return I(sqrt_value(max(Q(0), interval.lo)).lo, sqrt_value(interval.hi).hi)


def _scalars(raw):
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        raise ValueError("a ray must have three components")
    if any(type(x) not in (int, float, str) for x in raw):
        raise ValueError("ray components must be finite rational scalars")
    if any(type(x) is float and not math.isfinite(x) for x in raw):
        raise ValueError("ray components must be finite rational scalars")
    return tuple(Q(x) for x in raw)


def _single_scalar(value):
    return _scalars((value,0,0))[0]


def _quadratic(requested):
    if requested.keys() != {"schema", "rational", "radical", "radicand"}:
        raise ValueError("incomplete quadratic ray")
    a = _scalars(requested["rational"])
    b = _scalars(requested["radical"])
    r = _single_scalar(requested["radicand"])
    root = sqrt_value(r)
    if root.lo == root.hi:
        v = tuple(x+y*root.lo for x,y in zip(a,b,strict=True))
        if sum(x*x for x in v) != 1:
            raise ValueError("quadratic components must describe a unit direction exactly")
        return parse_ray(tuple(map(str,v)))
    if (sum(x*x+r*y*y for x,y in zip(a,b,strict=True)) != 1
            or sum(x*y for x,y in zip(a,b,strict=True)) != 0):
        raise ValueError("quadratic components must describe a unit direction exactly")
    if all(x == 0 or y == 0 for x,y in zip(a,b,strict=True)):
        signed = [x*abs(x)+r*y*abs(y) for x,y in zip(a,b,strict=True)]
        return parse_ray({"schema":SCHEMA,"squares":list(map(str,signed))})
    spec = {"schema":QUADRATIC,"rational":list(map(str,a)),"radical":list(map(str,b)),"radicand":str(r)}
    # Normalization bounds the individual rational and radical terms.
    # Enclose each radical term directly so a large coefficient never
    # magnifies the absolute enclosing grid of a tiny square root.
    bounds = [I.point(x)+sqrt_value(r*y*y).scale(-1 if y<0 else 1) for x,y in zip(a,b,strict=True)]
    visible = tuple(float((item.lo+item.hi)/2) for item in bounds)
    return spec,tuple(I(max(Q(-1),item.lo),min(Q(1),item.hi)) for item in bounds),visible


def parse_ray(requested):
    """Return the canonical exact record, its outward box and its display vector.

    Lists denote arbitrary nonzero rational component ratios. A signed square
    contributes sign(s)*sqrt(abs(s)) and all absolute squares must sum to one.
    """
    if isinstance(requested, dict):
        if requested.get("schema") == QUADRATIC:
            return _quadratic(requested)
        if requested.keys() != {"schema", "squares"} or requested["schema"] != SCHEMA:
            raise ValueError("unknown exact ray schema")
        signed = _scalars(requested["squares"])
        if sum(map(abs, signed)) != 1:
            raise ValueError("signed squares must describe a unit direction exactly")
    else:
        raw = _scalars(requested)
        norm = sum(v*v for v in raw)
        if not norm:
            raise ValueError("a ray must be nonzero")
        signed = tuple(v*abs(v)/norm for v in raw)
    spec = {"schema": SCHEMA, "squares": [str(v) for v in signed]}
    bounds = tuple(sqrt_value(abs(v)).scale(-1 if v<0 else 1) for v in signed)
    visible = tuple(math.copysign(math.sqrt(float(abs(v))), -1 if v<0 else 1) for v in signed)
    return spec, bounds, visible
