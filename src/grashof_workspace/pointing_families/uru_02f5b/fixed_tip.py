"""Coupled shoulder and wrist certificates for centred five-stop URU profiles.

This producer uses the triangle inequality at a fixed tip. The verifier uses
chord comparisons and the original endpoint forearm dot products instead.
"""
from __future__ import annotations

from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, trig
from ..uru_02f3.rays import sqrt_value, sqrt_interval
from ..uru_02f5a.geometry import seal
from .fixed_tip_wire import domain_body, point_body


@lru_cache(maxsize=32)
def _constants(a, b, band):
    lo, hi = band
    theta = trig(Q(13), True)
    cap = trig(Q(15), True)[0].square()
    limit = trig(Q(170), True)
    c_lo = I.point(-Q(1, 2)) if lo == 120 else trig(Q(lo), True)[0]
    c_hi = trig(Q(hi), True)[0]
    low = sqrt_interval(I.point(a*a+b*b)+c_hi.scale(2*a*b))
    high = sqrt_interval(I.point(a*a+b*b)+c_lo.scale(2*a*b))
    return (*theta, cap, *limit, low, high)


@lru_cache(maxsize=1024)
def _band(source, units, signs, offsets):
    if units != "degrees" or signs != (1,)*5 or any(offsets):
        return None
    yaw, shoulder, elbow, wrist_yaw, wrist_pitch = source
    if (yaw, shoulder, wrist_yaw, wrist_pitch) != (((-13,13),),((-170,170),),((-165,165),),((-165,165),)):
        return None
    for lo, hi in ((120,175),(100,140)):
        if elbow==((-hi,-lo),(lo,hi)):
            return lo,hi
    return None


def _model(q):
    record=q.physical_profile.record
    source=tuple(None if rows is None else tuple(tuple(Q(i["value"]) for i in row) for row in rows)
                 for rows in record["domains"])
    band=_band(source,record["units"],tuple(record["signs"]),tuple(Q(i["value"]) for i in record["offsets"]))
    lengths=q.query.exact_lengths
    if band is None or min(lengths)<=0:
        return None
    total=(lengths[0]+lengths[1])/2
    scaled=tuple(value/total for value in lengths)
    return scaled,band,total


def _check(q):
    model=_model(q)
    if model is None:
        return None
    (a,b,c),band,scale=model
    x,y,z=(value/scale for value in q.query.exact_target)
    r2=x*x+y*y+z*z
    h2=x*x+y*y
    r,h=sqrt_value(r2),sqrt_value(h2)
    co,si,cap,cos_s,sin_s,m,M=_constants(a,b,band)
    side=1 if x>0 else -1
    T=(h*cos_s+I.point(abs(z))*sin_s).scale(2*a)
    difference=b*b-a*a
    s_near,s_far=r-I.point(c),r+I.point(c)
    if side==1:
        guard=r+I.point(a-b-c)
        shoulder=I.point(r2+a*a-(b+c)**2)-T
    else:
        # This enclosure of |r-a| covers a crossing of its centre as well.
        radius=r-I.point(a)
        guard=I.point(abs(b-c))-I.point(max(abs(radius.lo),abs(radius.hi)))
        shoulder=I.point((b-c)**2-r2-a*a)-T
    margins={
        "yaw":si.scale(abs(x))-co.scale(abs(y))-I.point(c),
        "inner":r-m-I.point(c),
        "outer":M-r-I.point(c),
        "radial_positive":s_near,
        "horizontal_positive":h-I.point(c),
        "shoulder_guards":guard,
        "shoulder":shoulder,
        "wrist_near":(s_near*cap).scale(2*b)+s_near.square()+I.point(difference),
        "wrist_far":(s_far*cap).scale(2*b)-s_far.square()-I.point(difference),
    }
    return model,side,r2,h2,margins


def diagnostics(q):
    """Return the producer's outward enclosures, with no point grade."""
    data=_check(q)
    return None if data is None else {key:val.json() for key,val in data[-1].items()}


def evaluate(q):
    data=_check(q)
    if data is None:
        return None
    (lengths,band,scale),side,r2,h2,margins=data
    strict={"radial_positive","horizontal_positive","shoulder_guards"}
    if any(v.lo<0 or k in strict and v.lo==0 for k,v in margins.items()):
        return None
    return seal(point_body(q,lengths,band,scale,side,r2,h2))


def _global(q):
    model=_model(q)
    if model is None:
        return None
    (a,b,c),band,_=model
    co,si,cap,cos_s,sin_s,m,M=_constants(a,b,band)
    if si.lo<=0 or cos_s.hi>=0 or sin_s.lo<=0 or b<=c:
        return None
    h0=I(c/si.hi,c/si.lo)
    H=M-I.point(c)
    nonempty=H-h0
    if nonempty.lo<=0:
        return None
    Z=sqrt_interval(H.square()-h0.square())
    near_low,far_lo,far_hi=h0-I.point(c),h0+I.point(c),H+I.point(c)
    diff=b*b-a*a
    margins={
        "horizontal_range":nonempty,
        "inner_slack":h0-m-I.point(c),
        "positive_guard":h0+I.point(a-b-c),
        "negative_r_above_a":h0-I.point(a),
        "negative_guard":I.point(b-c+a)-H,
        "positive_shoulder":(h0-cos_s.scale(a)).square()-I.point((b+c)**2),
        "negative_shoulder":I.point((b-c)**2-a*a)-H.square()-(h0*cos_s+Z*sin_s).scale(2*a),
        "near_minimum":(near_low*cap).scale(2*b)+near_low.square()+I.point(diff),
        "far_at_smallest_radius":(far_lo*cap).scale(2*b)-far_lo.square()-I.point(diff),
        "far_at_largest_radius":(far_hi*cap).scale(2*b)-far_hi.square()-I.point(diff),
    }
    return model,margins


def domain_diagnostics(q):
    data=_global(q)
    return None if data is None else {key:val.json() for key,val in data[-1].items()}


def domain(q):
    """Certify the entire closed domain for a verified physical profile.

    Radius and yaw equality are symbolic. The point route never rounds a
    coordinate onto one of these contacts.
    """
    data=_global(q)
    if data is None or not all(v.lo>0 for v in data[-1].values()):
        return None
    (lengths,band,scale),_=data
    return seal(domain_body(q,lengths,band,scale))

