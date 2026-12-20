"""Exact scope and numerical preview for the two equal-link shoulder studies.

The interval reader in balanced_verify.py decides registered centers. These
floating margins support preview geometry and are not decision receipts.
"""
from fractions import Fraction
from math import cos, isqrt, radians, sin, sqrt

import numpy as np

from ..uru_02f._predicate_math import Interval, root, trig


Q = Fraction
AXES = ("Z", "Y", "Y", "Z", "Y", "X")
SLOTS = (0, 0, 1, 2, 2, 3)
COAXIAL = "coaxial with local +X at the tip, no lateral offset"
TASK = "tip + unit tool axis, roll free"


def five_axis(profile):
    """Reduce an explicit sixth-axis flange spin with zero local offset."""
    if (tuple(profile["axes"]) != AXES or tuple(profile["slots"]) != SLOTS
            or profile["task"] != TASK or profile["flange"] != COAXIAL
            or profile["family"] != "A" or len(profile["stops_deg"]) != 6
            or set(profile) - {"axes", "slots", "task", "flange", "family", "stops_deg", "abc"}):
        raise ValueError("unsupported 6-axis task geometry or calibration")
    roll_lo, roll_hi = map(Q, profile["stops_deg"][5])
    if not roll_lo <= 0 <= roll_hi:
        raise ValueError("the admitted coaxial reference requires legal zero roll")
    return {"abc": [str(Q(v)) for v in profile["abc"]], "stops": profile["stops_deg"][:5]}


def describe(stops, abc):
    """Return the proven endpoint model, or abstain from unproved limits."""
    try:
        limits = tuple(tuple(Q(v) for v in bound) for bound in stops)
        a, b, c = map(Q, abc)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if len(limits) != 5 or any(len(domain) != 2 or domain[0] != -domain[1] for domain in limits):
        return None
    yaw, shoulder, elbow, swivel, bend = (span[1] for span in limits)
    if (min(a,b) <= 0 or c < 0 or not 90 <= yaw <= 180 or not 0 <= elbow <= 180
            or swivel != 180 or not 90 <= bend <= 180):
        return None
    if shoulder == 180:
        return {"kind":"radial", "a":a, "b":b, "c":c, "yaw":yaw, "elbow":elbow}
    if a == b and shoulder == 90 and yaw == 170 and elbow == 135 and 0 < c/a <= Q(1,5):
        return {"kind":"rear-polar", "a":a, "b":b, "c":c, "yaw":yaw, "elbow":elbow}
    return None


def cosine(angle):
    exact = {0:Q(1), 60:Q(1,2), 90:Q(0), 120:Q(-1,2), 180:Q(-1)}
    return Interval.point(exact[angle]) if angle in exact else trig(angle, True)[0]


def endpoint(value, expression=None):
    if isinstance(value, Interval):
        midpoint = (value.lo + value.hi)/2
        return {"value":float(midpoint), "rational":str(value.lo) if value.lo == value.hi else None,
                "expression":expression,"bounds":value.json()}
    v=Q(value)
    return {"value":float(v),"rational":str(v),"expression":expression or str(v),"bounds":[str(v),str(v)]}


def q_bounds(value):
    return tuple(map(Q,value["bounds"]))


def radial_interval(lo, hi):
    l0,l1=q_bounds(lo)
    h0,h1=q_bounds(hi)
    if l0 > h1:
        return None
    if l1 > h0:
        raise ValueError("radial endpoint order remains unresolved")
    kind="point" if lo["rational"]==hi["rational"]=="0" else "sphere" if l0==l1==h0==h1 else "solid"
    return {"lo":lo,"hi":hi,"kind":kind}


def radial_sets(a, b, c, elbow=Q(180)):
    """Radial R and F under full yaw-plane, shoulder and wrist coverage."""
    a,b,c,elbow=map(Q,(a,b,c,elbow))
    h=a+b
    raw = Interval.point(a*a+b*b)+cosine(elbow).scale(2*a*b)
    if raw.lo < 0:
        raise ValueError("invalid nonnegative wrist radius")
    mid = root(raw)
    if raw.lo == raw.hi:
        num=isqrt(raw.lo.numerator)
        den=isqrt(raw.lo.denominator)
        if Q(num,den)**2==raw.lo:
            mid=Interval.point(Q(num,den))
    if elbow==180:
        mid=Interval.point(abs(a-b))
    elif elbow==0:
        mid=Interval.point(h)
    m_name=f"sqrt({a*a+b*b} + {2*a*b} cos({elbow}°))"
    m_name=str(mid.lo) if mid.lo==mid.hi else m_name
    if mid.hi-c <= max(0,c-h):
        rlo=endpoint(max(0,c-h))
    elif mid.lo-c >= max(0,c-h):
        rlo=endpoint(mid-Interval.point(c),f"{m_name} - {c}")
    else:
        raise ValueError("reach inner endpoint could not be ordered")
    reach=[radial_interval(rlo,endpoint(h+c))]
    full=[]
    if h-c>=0:
        lower=Interval.point(c)-mid
        if lower.lo>=0:
            hi=endpoint(h-c) if lower.lo>=h-c else endpoint(lower,f"{c} - {m_name}")
            full.append(radial_interval(endpoint(0),hi))
        elif lower.hi>=0:
            raise ValueError("small full-pointing interval could not be ordered")
        outer=radial_interval(endpoint(Interval.point(c)+mid,f"{c} + {m_name}"),endpoint(h-c))
        if outer:
            if full and full[0]["hi"]["rational"]==outer["lo"]["rational"] and outer["lo"]["rational"] is not None:
                full=[radial_interval(endpoint(0),outer["hi"])]
            else:
                full.append(outer)
    return reach,full


def margin_fields(x, y, z, c, shoulder):
    """Normalized floating signed margins for the *numerical* reconstruction."""
    if shoulder not in (90,180) or not 0 < float(c) <= .2:
        raise ValueError("unsupported numeric comparison geometry")
    x,y,z=np.broadcast_arrays(x,y,z)
    c=float(c)
    a10=sin(radians(10))
    b10=cos(radians(10))
    m2=2-sqrt(2)
    m=sqrt(m2)
    h2=x*x+y*y
    h=np.sqrt(h2)
    az=np.abs(z)
    r=np.sqrt(h2+z*z)
    reach=np.minimum(r+c-m,2+c-r)
    full=np.minimum(r-c-m,2-c-r)
    if shoulder==180:
        return reach,full
    eta=-x*a10-np.abs(y)*b10
    rear=eta>0
    nearest=np.where(rear,h,np.maximum(0,-x*b10+np.abs(y)*a10))
    gap=np.sqrt(np.maximum(0,h2-nearest*nearest))
    half=np.sqrt(np.maximum(0,c*c-gap*gap))
    height=np.sqrt(nearest*nearest+(az-1)**2)
    full=np.minimum(full,np.where(nearest==0,np.inf,np.maximum(gap-c,1-height-half)))
    edge_r=np.sqrt(np.maximum(0,r*r-eta*eta))
    radial_distance=np.maximum(np.maximum(m-edge_r,edge_r-2),0)
    edge=np.hypot(eta,radial_distance)
    center_distance=np.hypot(h,az-1)
    outer_wr_z=1+np.divide(az-1,center_distance,out=np.zeros_like(az,dtype=float),where=center_distance!=0)
    inner_wr_z=np.divide(m*az,r,out=np.zeros_like(az,dtype=float),where=r!=0)
    source_inside=(center_distance<=1)&(r>=m)
    outside_projection=np.where((2*outer_wr_z>=m2)&(center_distance!=0),np.abs(center_distance-1),np.inf)
    inside_projection=np.where((2*inner_wr_z>=m2)&(r!=0),np.abs(r-m),np.inf)
    jun=np.hypot(h-sqrt(.5),az-m2/2)
    axis=np.hypot(h,np.maximum(np.maximum(m-az,az-2),0))
    cap=np.minimum(np.minimum(np.minimum(outside_projection,inside_projection),jun),axis)
    cap=np.where(source_inside,0,cap)
    reach=np.minimum(reach,np.where(rear,c-np.minimum(edge,cap),np.inf))
    return reach,full


def numeric_masks(x, y, z, c, shoulder):
    reach,full=margin_fields(x,y,z,c,shoulder)
    return reach>=0, full>=0
