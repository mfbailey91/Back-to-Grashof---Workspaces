"""Recompute narrow-pitch radial certificate bounds."""
from __future__ import annotations

from fractions import Fraction as Q
from typing import Any

from ..uru_02f._predicate_math import PI_LO, projection, sqrt_bounds
from ..uru_02f.request import Request, encoded
from .strict_math import ExactStops


def _min_quadratic(quad: Q, linear: Q, free: Q, lo: Q, hi: Q) -> Q:
    if quad > 0:
        nearest = max(lo, min(hi, -linear/(2*quad)))
        return (quad*nearest + linear)*nearest + free
    return min((quad*x + linear)*x + free for x in (lo, hi))


def symmetric_pitch_certificate(request: Request) -> dict[str, Any] | None:
    """Derive a narrow-pitch certificate without invoking the original rule.

    With C=(rho²−a²−b²−c²)/2 the two-link planar triangle requires
    (C−bX)² ≤ a²[(b+X)²+V²]. Because J lies in the horizontal component
    of the target, X² ≥ c²−Vmax²−r². Cover both signs of X and use the
    tighter of Vmax² and c²−X². The directed split overlaps and retains
    its endpoints, including equality. Every minimum must be positive.
    """
    stop = ExactStops.read(request)
    pitch = stop.source[4]
    if pitch is None or any(part is not None for part in stop.source[:4]):
        return None
    angle = max(abs(v) for component in pitch for v in component)
    if angle >= (90 if stop.angle_degrees else PI_LO/2):
        return None
    scale = sum(request.query.exact_lengths)
    a,b,c = (q/scale for q in request.query.exact_lengths)
    x,y,z = (q/scale for q in request.query.exact_target)
    radial_squared = x*x+y*y
    center = (radial_squared+z*z-a*a-b*b-c*c)/2
    pitch_sine = projection(Q(0),Q(1),(-angle,angle),stop.angle_degrees)
    vertical_squared = c*c*pitch_sine.square().hi
    split_squared = max(Q(0),c*c-vertical_squared)
    split = sqrt_bounds(split_squared)
    infimum = sqrt_bounds(max(Q(0),split_squared-radial_squared)).lo
    branches = (
        (infimum,min(c,split.hi),b*b-a*a,center*center-a*a*(b*b+vertical_squared)),
        (max(infimum,split.lo),c,b*b,center*center-a*a*(b*b+c*c)),
    )
    minima = []
    for sign in (-1,1):
        linear = -2*b*sign*(center+a*a)
        for lo,hi,quad,free in branches:
            if lo <= hi:
                minima.append(_min_quadratic(quad,linear,free,lo,hi))
    if not minima or min(minima) <= 0:
        return None
    return {"V2_upper":str(vertical_squared),"gaps":list(map(str,minima))}


def verify_symmetric_pitch(request: Request, stored: dict[str, Any]) -> bool:
    exact = symmetric_pitch_certificate(request)
    return exact is not None and encoded(exact) == encoded(stored)

