"""Compose the legal proximal axis for one static tip/heading request."""

from fractions import Fraction as Q
from math import acos, atan2, cos, degrees, hypot, sin, tau

import numpy as np

from ..uru_02f._predicate_math import Interval
from .grounded import (
    _WRIST_COSINE,
    FLOOR_SQUARED,
    A,
    B,
    divide,
    dot,
    heading,
    midpoint,
    rational_vector,
    square_root,
)
from .lifts import lifts
from .model import STOPS_DEG

ZERO = Interval.point(0)
Z = (ZERO, ZERO, Interval.point(1))


def vector_scale(vector, number):
    return tuple(value*number for value in vector)


def vector_add(left, right):
    return tuple(a+b for a,b in zip(left,right,strict=True))


def cross(left, right):
    return tuple(left[i]*right[j]-left[j]*right[i] for i,j in ((1,2),(2,0),(0,1)))


def norm_squared(vector):
    return sum((v.square() for v in vector), start=ZERO)


def normalize(vector, norm):
    return tuple(divide(value, norm) for value in vector)


def plane_projection(axis, wrist, spatial_sq):
    # The cross product recognizes an aligned axis even when division in the
    # direct projection would introduce interval dependency.
    wedge = cross(wrist,axis)
    if all(value.lo == value.hi == 0 for value in wedge):
        return (ZERO,)*3, ZERO
    vector = tuple(divide(value,spatial_sq) for value in cross(wedge,wrist))
    norm = square_root(divide(norm_squared(wedge),spatial_sq))
    return vector,norm


def _arc(ax, ay, threshold):
    """Closed real intervals of the circle for ax*cos(t)+ay*sin(t)>=threshold."""
    radius = hypot(ax,ay)
    if threshold <= -radius:
        return [(0.,tau)]
    if threshold > radius or radius == 0:
        return []
    width = acos(max(-1.,min(1.,threshold/radius)))
    center = atan2(ay,ax)%tau
    lo,hi = center-width,center+width
    if lo <= 0:
        return [(0.,hi),(lo+tau,tau)]
    if hi >= tau:
        return [(0.,hi-tau),(lo,tau)]
    return [(lo,hi)]


def clip_arcs(first, second):
    """Intersect two closed arc lists whose seam endpoints use both copies."""
    return sorted({(max(a,c),min(b,d)) for a,b in first for c,d in second if max(a,c)<=min(b,d)})


def _circle_samples(center, wrist, radius, unit, threshold):
    """Numerical arc coordinates for inspecting the same two restrictions."""
    w = np.array(tuple(map(midpoint,wrist)))
    n = w/np.linalg.norm(w)
    plane = np.cross(n, np.eye(3)[np.argmin(np.abs(n))])
    plane /= np.linalg.norm(plane)
    second = np.cross(n,plane)
    at = np.array(tuple(map(midpoint,center)))
    d = np.array(tuple(map(midpoint,unit)))
    r = midpoint(radius)
    shoulder = _arc(r*plane[2], r*second[2], -A/2-at[2])
    wrist_arc = _arc(r*(plane@(-d)), r*(second@(-d)), midpoint(threshold)+at@d)
    groups = clip_arcs(shoulder,wrist_arc)
    points = [at+r*(plane*cos(t)+second*sin(t)) for lo,hi in groups for t in [(lo+hi)/2]]
    return [list(x) for x in groups], points


def _sample(name, point, unit, threshold, *, shoulder_contact=False):
    shoulder = ZERO if shoulder_contact else point[2]+Interval.point(Q(A,2))
    wrist_margin = -dot(point,unit)-threshold
    if shoulder.hi < 0 or wrist_margin.hi < 0:
        grade = "NO"
    elif shoulder.lo >= 0 and wrist_margin.lo >= 0:
        grade = "YES"
    else:
        grade = "OPEN"
    return {"name":name, "point_mm":[midpoint(value) for value in point], "grade":grade,
            "shoulder_mm":shoulder.json(), "wrist_mm":wrist_margin.json(),
            "shoulder_contact":shoulder_contact or shoulder.lo==shoulder.hi==0}


def _extrema(center,wrist,radius_sq,spatial_sq,unit,threshold):
    """Finite constrained-maximizer certificate for a circle clipped by two planes."""
    radius = square_root(radius_sq)
    u,un = plane_projection(Z,wrist,spatial_sq)
    v,vn = plane_projection(tuple(-x for x in unit),wrist,spatial_sq)
    if (center[2]+radius*un).hi < Q(-A,2):
        return "shoulder-cap", []
    if (-dot(center,unit)+radius*vn-threshold).hi < 0:
        return "wrist-cone", []
    if radius_sq.hi == 0:
        return "tangent", [_sample("outer-tangent",center,unit,threshold)]
    if un.lo <= 0 < un.hi or vn.lo <= 0 < vn.hi:
        return "projection-degeneracy", [{"name":"unresolved-projection","grade":"OPEN"}]
    probes = []
    if vn.hi > 0:
        point = vector_add(center,vector_scale(normalize(v,vn),radius))
        probes.append(_sample("wrist-maximum",point,unit,threshold))
    if un.hi > 0:
        direction = normalize(u,un)
        point = vector_add(center,vector_scale(direction,radius))
        probes.append(_sample("shoulder-maximum",point,unit,threshold))
        shoulder_offset = divide(Interval.point(Q(-A,2))-center[2],un)
        disc = radius_sq-shoulder_offset.square()
        if disc.lo < 0 <= disc.hi:
            probes.append({"name":"unresolved-shoulder-boundary","grade":"OPEN"})
        elif disc.lo >= 0:
            normal = normalize(wrist,square_root(spatial_sq))
            tangent = cross(normal,direction)
            foot = vector_add(center,vector_scale(direction,shoulder_offset))
            span = square_root(disc)
            for sign in ((0,) if disc.hi==0 else (-1,1)):
                point = vector_add(foot,vector_scale(tangent,span.scale(sign)))
                probes.append(_sample(f"shoulder-contact-{sign}",point,unit,threshold,shoulder_contact=True))
    if not probes:
        # For two constant restrictions any circle point suffices.
        normal = normalize(wrist,square_root(spatial_sq))
        index = min(range(3),key=lambda i:abs(midpoint(normal[i])))
        perpendicular = cross(normal,tuple(Interval.point(int(i==index)) for i in range(3)))
        length = square_root(norm_squared(perpendicular))
        point = vector_add(center,vector_scale(normalize(perpendicular,length),radius))
        probes.append(_sample("constant-circle",point,unit,threshold))
    return "same-elbow-extrema",probes


def _prefixes(point):
    x,y,_ = point
    if x == y == 0:
        return (0.,)
    phi = degrees(atan2(y,x))
    representatives = [phi,(phi+360)%360-180]
    lo,hi = STOPS_DEG[0]
    return tuple(q for q in representatives if lo<=q<=hi)


def _witnesses(probes, points, wrist, unit, c, spatial_sq, *, first_only):
    world_wrist = np.array(tuple(map(midpoint,wrist)))
    world_d = np.array(tuple(map(midpoint,unit)))
    certified = []
    if spatial_sq.lo==spatial_sq.hi==FLOOR_SQUARED:
        certified.append("elbow-contact")
    if spatial_sq.lo==spatial_sq.hi==(A+B)**2:
        certified.append("elbow-zero")
    options = [(row["point_mm"],row["shoulder_contact"]) for row in probes if row["grade"]=="YES"]
    options.extend((point,False) for point in points)
    witnesses = []
    for point,touch in options:
        marks = (*certified,"shoulder-contact") if touch else certified
        for q1 in _prefixes(point):
            reply = lifts(q1,point,world_wrist,world_d,tool_mm=float(c),certified=marks)
            if reply["status"]=="YES":
                witnesses.append({"q1_deg":q1,"elbow_mm":list(map(float,point)),"lift":reply})
                if first_only:
                    return witnesses
        if witnesses:
            # Both signed bearings were evaluated for this assembly. Arc
            # geometry, rather than extra floating representatives, records
            # the other possible elbows.
            break
    return witnesses


def solve(tip_mm, direction, *, tool_mm=118, first_only=False):
    """Classify one world-frame heading and return replayable pose witnesses."""
    c = Q(tool_mm)
    if c < 0:
        raise ValueError("negative inline offset")
    ray,length = heading(direction)
    unit = tuple(divide(Interval.point(v),length) for v in ray)
    wrist = tuple(Interval.point(p)-v.scale(c) for p,v in zip(rational_vector(tip_mm),unit,strict=True))
    spatial_sq = norm_squared(wrist)
    result = {"arcs_rad":[],"arc_precision":"numeric circle parameters","candidates":[],"witnesses":[],
              "wrist_squared_mm2":spatial_sq.json()}
    if spatial_sq.hi < FLOOR_SQUARED:
        return dict(result,grade="NO",reason="elbow-floor")
    if spatial_sq.lo > (A+B)**2:
        return dict(result,grade="NO",reason="outer-wrist-radius")
    if spatial_sq.lo < FLOOR_SQUARED or spatial_sq.hi > (A+B)**2:
        return dict(result,grade="OPEN",reason="radial-contact-unresolved")
    k = (spatial_sq+Interval.point(A*A-B*B)).scale(Q(1,2))
    center = vector_scale(wrist,divide(k,spatial_sq))
    radius_sq = Interval.point(A*A)-divide(k.square(),spatial_sq)
    if radius_sq.lo < 0:
        return dict(result,grade="OPEN",reason="circle-contact-unresolved")
    threshold = _WRIST_COSINE.scale(B)-dot(wrist,unit)
    reason,probes = _extrema(center,wrist,radius_sq,spatial_sq,unit,threshold)
    result["candidates"] = probes
    if not probes or all(probe["grade"]=="NO" for probe in probes):
        return dict(result,grade="NO",reason=reason)
    arcs,points = _circle_samples(center,wrist,square_root(radius_sq),unit,threshold)
    result["arcs_rad"] = arcs
    if any(probe["grade"]=="YES" for probe in probes):
        result["witnesses"] = _witnesses(probes,points,wrist,unit,c,spatial_sq,first_only=first_only)
        if result["witnesses"]:
            return dict(result,grade="YES",reason=reason)
    return dict(result,grade="OPEN",reason="circle-clip-or-physical-lift-unresolved")
