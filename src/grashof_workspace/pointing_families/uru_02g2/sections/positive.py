"""Analytical positive-X sections for the independently admitted Narrow models."""
from dataclasses import dataclass
from fractions import Fraction as Q
from math import atan2, cos, radians, sin, sqrt

from ...uru_02f._predicate_math import Interval as I, trig
from ...uru_02f5f import domain
from ...uru_02f5g.scope import BASE, admits
from .events import clipped_root

P = I.point
SINE = trig(Q(13),True)[1]
COSINE = trig(Q(13),True)[0]


@dataclass(frozen=True, slots=True)
class Positive:
    physical_id: str
    lengths: tuple
    lower: I
    upper: I
    yaw_apex: I
    guards: tuple


def admit(physical):
    model = admits(physical)
    if model.half_ranges!=BASE:
        raise ValueError("positive section is outside the calibrated signed Narrow stops")
    geometry = domain.geometry(model.lengths)
    inner = geometry.radial_lower
    if geometry.corrected_lower is not None:
        corrected = geometry.corrected_lower
        if corrected.lo<=inner.hi:
            raise ArithmeticError("wrist correction order is unresolved")
        inner = corrected
    return Positive(model.identity,model.lengths,inner,geometry.radial_upper,
                    geometry.yaw_lower,geometry.proof)


def x_interval(chart, y, z):
    y,z = Q(y),Q(z)
    height2 = y*y+z*z
    upper2 = chart.upper.square()-P(height2)
    if upper2.hi<0:
        return {"status":"EMPTY","reason":"outer-radicand-negative","features":["outer"]}
    if upper2.lo<0:
        return {"status":"OPEN","reason":"outer-contact-not-separated","features":["outer"]}
    right = clipped_root(upper2)
    yaw = domain.divide(P(chart.lengths[2])+COSINE.scale(abs(y)),SINE)
    inner2 = chart.lower.square()-P(height2)
    inner = clipped_root(I(max(0,inner2.lo),max(0,inner2.hi)))
    left = I(max(yaw.lo,inner.lo),max(yaw.hi,inner.hi))
    choices = (["yaw"] if yaw.lo>inner.hi else ["inner"] if inner.lo>yaw.hi
               else ["yaw","inner"])
    interval = {"lower":left.json(),"upper":right.json(),"included":[True,True],"features":choices+["outer"]}
    if left.lo>right.hi:
        return {"status":"EMPTY","reason":"reversed-interval",**interval}
    if left==right and left.lo==left.hi:
        return {"status":"POINT",**interval}
    if left.hi>=right.lo:
        return {"status":"OPEN","reason":"endpoint-order-unresolved",**interval}
    return {"status":"INTERVAL",**interval}


def contacts(chart):
    """Symbolic apexes are retained even when no rational z equals the apex."""
    h2 = chart.yaw_apex.square()
    for name, bound in (("outer",chart.upper),("inner",chart.lower)):
        delta = bound.square()-h2
        if delta.lo>0:
            height=clipped_root(delta)
            for sign in (-1,1):
                yield {"feature":name+"-yaw-contact","sheet":"positive","sign":sign,"closed":True,
                       "x":chart.yaw_apex.json(),"y":"0","z":height.scale(sign).json(),
                       "definition":"(c/sin(13 degrees), 0, sign * sqrt(radius^2 - (c/sin(13 degrees))^2))"}


def midpoint(bounds):
    return float((bounds.lo+bounds.hi)/2)


def numerical_bounds(chart):
    return midpoint(chart.lower),midpoint(chart.upper),midpoint(chart.yaw_apex),float(chart.lengths[2])


def limit_y(r, z, c):
    """Stable positive cap endpoint. Inputs are numerical visualization values."""
    s,k = sin(radians(13)),cos(radians(13))
    h0 = c/s
    h2 = (r-z)*(r+z)
    diff = h2-h0*h0
    if diff<=0:
        return 0.
    return s*s*diff/(s*sqrt(h2-c*c)+k*c)


def numerical_area(chart,z):
    """Clipped-disk area difference, solely for measured cut comparisons."""
    lower,upper,h0,c = numerical_bounds(chart)
    cot = cos(radians(13))/sin(radians(13))
    def disk(radius):
        y = limit_y(radius,z,c)
        if y==0:
            return 0.
        x = h0+cot*y
        phi = atan2(y,x)
        if phi<1e-3:
            term = phi**3*(2/3+phi**2*(-2/15+phi**2*4/315))
        else:
            term = phi-sin(phi)*cos(phi)
        return y*y*cot+(radius-z)*(radius+z)*term
    return max(0.,disk(upper)-disk(lower))
