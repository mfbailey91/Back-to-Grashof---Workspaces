"""Exact rational enclosures for the independent 02F predicates."""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from itertools import product
from typing import TypeAlias

from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle

PI_LO=Q("3.14159265358979323846264338327950288")
PI_HI=Q("3.14159265358979323846264338327950289")
_TAU=PI_LO+PI_HI
_GRID=2**64
Bound: TypeAlias = tuple[Q,Q]
Components: TypeAlias = tuple[Bound,...] | None
SourceDegrees: TypeAlias = tuple[Components,...]


@dataclass(frozen=True, slots=True)
class Interval:
    lo: Q
    hi: Q

    @classmethod
    def point(cls, v: Q|int) -> Interval:
        return cls(Q(v),Q(v))

    def __add__(self, w: Interval) -> Interval:
        return Interval(self.lo+w.lo,self.hi+w.hi)

    def __neg__(self) -> Interval:
        return Interval(-self.hi,-self.lo)

    def __sub__(self, w: Interval) -> Interval:
        return self+(-w)

    def __mul__(self, w: Interval) -> Interval:
        v=[a*b for a,b in product((self.lo,self.hi),(w.lo,w.hi))]
        return Interval(min(v),max(v))

    def scale(self, q: Q | int) -> Interval:
        return self*Interval.point(q)

    def square(self) -> Interval:
        return Interval(Q(0) if self.lo<=0<=self.hi else min(self.lo*self.lo,self.hi*self.hi),
                        max(self.lo*self.lo,self.hi*self.hi))

    def __contains__(self, q: Q | int) -> bool:
        return self.lo<=q<=self.hi

    def json(self) -> list[str]:
        return [str(self.lo),str(self.hi)]


def hull(items: list[Interval]) -> Interval:
    return Interval(min(v.lo for v in items),max(v.hi for v in items))


def _floor(v: Q) -> Q:
    return Q(v*_GRID//1,_GRID)


def _ceil(v: Q) -> Q:
    return -_floor(-v)


@lru_cache(maxsize=16384)
def sqrt_bounds(q: Q) -> Interval:
    if q<0:
        raise ValueError("negative square-root argument")
    n=math.isqrt(q.numerator*_GRID*_GRID//q.denominator)
    a=Q(n,_GRID)
    return Interval(a,a if a*a==q else Q(n+1,_GRID))


def root(v: Interval) -> Interval:
    return Interval(sqrt_bounds(max(Q(0),v.lo)).lo,sqrt_bounds(v.hi).hi)


@lru_cache(maxsize=8192)
def trig(q: Q, degrees: bool) -> tuple[Interval,Interval]:
    """Enclose cosine and sine without interpreting literal radians as named degrees."""
    if degrees:
        u=(q+180)%360-180
        if u%90==0:
            c,s=((1,0),(0,1),(-1,0),(0,-1))[int(u/90)%4]
            return Interval.point(c),Interval.point(s)
        lo,hi=sorted((u*PI_LO/180,u*PI_HI/180))
    else:
        k=round(q/_TAU)
        lo,hi=sorted((q-2*k*PI_LO,q-2*k*PI_HI))
    if max(abs(lo),abs(hi))>4:
        return Interval(Q(-1),Q(1)),Interval(Q(-1),Q(1))
    x=_floor((lo+hi)/2)
    err=max(x-lo,hi-x)
    bounds=[]
    for power in (0,1):
        term=x**power
        v=term
        for j in range(1,16):
            term *= -x*x/((2*j+power)*(2*j+power-1))
            v += term
        # At the tail subsequent absolute terms decrease, even for |x|=4.
        err1=abs(term*x*x/((32+power)*(31+power))) + err
        bounds.append(Interval(max(Q(-1),_floor(v-err1)),min(Q(1),_ceil(v+err1))))
    return bounds[0],bounds[1]


@lru_cache(maxsize=256)
def source_components(profile: LimitProfile) -> SourceDegrees:
    """Components in literal source radians, transformed with exact binary64 fractions."""
    result: list[Components]=[]
    for j in profile.joints:
        delta=Q(j.calibration_zero)
        if isinstance(j.domain,LockedAngle):
            v=j.calibration_sign*(Q(j.domain.value)-delta)
            result.append(((v,v),))
        elif isinstance(j.domain,LiftedIntervalSet):
            bounds=[]
            for row in j.domain.components:
                a,b=sorted((j.calibration_sign*(Q(row.lower)-delta),
                            j.calibration_sign*(Q(row.upper)-delta)))
                bounds.append((a,b))
            result.append(tuple(bounds))
        else:
            result.append(None)
    return tuple(result)


def numeric_angle(q: Q, degrees: bool) -> float:
    return math.radians(float(q)) if degrees else float(q)


def projection(x: Q,y: Q,domain: Bound | None,degrees: bool) -> Interval:
    """Outer range of x cos(u)+y sin(u) over one connected component."""
    length=sqrt_bounds(x*x+y*y)
    if domain is None:
        return Interval(-length.hi,length.hi)
    low,high=domain
    if high-low >= (360 if degrees else 2*PI_LO):
        return Interval(-length.hi,length.hi)
    if high-low > (180 if degrees else PI_LO):
        mid=(low+high)/2
        return hull([projection(x,y,(low,mid),degrees),projection(x,y,(mid,high),degrees)])
    c0,s0=trig(low,degrees)
    c1,s1=trig(high,degrees)
    samples=[c0.scale(x)+s0.scale(y),c1.scale(x)+s1.scale(y)]
    if low<high:
        # Interior stationary bearings satisfy both oriented half-plane tests.
        for sign in (-1,1):
            if (c0.scale(sign*y)-s0.scale(sign*x)).hi>=0 and (
                    s1.scale(sign*x)-c1.scale(sign*y)).hi>=0:
                samples.append(length.scale(sign))
    return hull(samples)


def interval_projection(x: Interval,y: Interval,domain: Bound | None,degrees: bool) -> Interval:
    """Bilinear extrema include every endpoint of the coefficient box."""
    return hull([projection(a,b,domain,degrees) for a,b in product((x.lo,x.hi),(y.lo,y.hi))])


def overlaps(x: Interval,y: Interval) -> bool:
    return x.lo<=y.hi and y.lo<=x.hi


def component_list(domain: Components) -> tuple[Bound | None,...]:
    return domain if domain is not None else (None,)
