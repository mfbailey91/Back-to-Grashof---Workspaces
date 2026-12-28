"""Conservative spatial certificates for the canonical five-stop URU profile.

The section uses physical cylindrical radius and height, in common length
units. The signed horizontal/wrist projection is retained throughout.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from ..limited_a_bounds import _projection_max, _quadratic_sign

_UNIT = 10**12
_TANGENT_MIN = -2_414_213_562_374
_TANGENT_MAX = 1_732_050_807_569
_TAN2_LO = 71_796_769_724
_COS2_HI = 933_012_701_893
_SPACE = 1 << 48


def down(x: float) -> float:
    return math.nextafter(x, -math.inf)


def up(x: float) -> float:
    return math.nextafter(x, math.inf)


@dataclass(frozen=True, slots=True)
class Interval:
    lo: float
    hi: float

    def __add__(self, y: Interval) -> Interval:
        return Interval(down(self.lo+y.lo), up(self.hi+y.hi))

    def __neg__(self) -> Interval:
        return Interval(-self.hi, -self.lo)

    def __sub__(self, y: Interval) -> Interval:
        return self + -y

    def __mul__(self, y: Interval) -> Interval:
        bounds = (self.lo*y.lo, self.lo*y.hi, self.hi*y.lo, self.hi*y.hi)
        return Interval(down(min(bounds)), up(max(bounds)))

    def div(self, y: Interval) -> Interval:
        if y.lo <= 0:
            raise ArithmeticError("positive denominator required")
        return self * Interval(down(1/y.hi), up(1/y.lo))

    def sq(self) -> Interval:
        hi = max(self.lo*self.lo, self.hi*self.hi)
        lo = 0. if self.lo <= 0 <= self.hi else min(self.lo*self.lo, self.hi*self.hi)
        return Interval(max(0., down(lo)), up(hi))

    def sqrt(self) -> Interval:
        if self.lo < 0:
            raise ArithmeticError("negative radicand")
        return Interval(max(0.,down(math.sqrt(self.lo))), up(math.sqrt(self.hi)))


def const(x: float) -> Interval:
    return Interval(x, x)


def rational_interval(x: Fraction) -> Interval:
    mid = float(x)
    return Interval(down(mid), up(mid))


def axis(direction: tuple[float, float]) -> tuple[Interval, Interval]:
    x,y=map(const,direction)
    length=(x.sq()+y.sq()).sqrt()
    return x.div(length), y.div(length)


def half_trig(t: float) -> tuple[Interval, Interval]:
    """Cos and sin of the real angle 2 atan(t), exact binary64 tangent."""
    tangent=const(t)
    square=tangent.sq()
    denominator=const(1.)+square
    return (const(1.)-square).div(denominator),(const(2.)*tangent).div(denominator)


# Rational endpoint enclosures (alternating Taylor at pi/12 and 7pi/36).
_COS15=Interval(0.96592582628906,0.96592582628908)
_SIN15=Interval(0.25881904510251,0.25881904510254)
_COS145=Interval(-0.81915204428901,-0.81915204428897)
_SIN145=Interval(0.57357643635102,0.57357643635107)
_TAN2_15=Interval(0.07179676972448,0.07179676972451)
_SIN2_15=Interval(0.06698729810777,0.06698729810780)


@dataclass(frozen=True, slots=True)
class Inner:
    yaw_tangent: float
    pitch_tangent: float
    assembly: int
    wrist: int


@dataclass(frozen=True, slots=True)
class Exclusion:
    kind: str
    visits: int
    shoulder_leaves: int
    wrist_leaves: int
    depth: int


@dataclass(frozen=True, slots=True)
class Frame:
    lengths: tuple[float,float,float]
    bearing: tuple[float,float]
    direction: tuple[Interval,Interval]
    h_unit: tuple[int,int]
    a: int
    b: int
    c: int
    scale: int

    @classmethod
    def make(cls, lengths: tuple[float,float,float], bearing: tuple[float,float]) -> Frame:
        xy=axis(bearing)
        x0,x1=math.floor(xy[0].lo*_SPACE),math.ceil(xy[0].hi*_SPACE)
        y0,y1=math.floor(xy[1].lo*_SPACE),math.ceil(xy[1].hi*_SPACE)
        # +/-60 degrees is the exact sector, widened to cover the binary64
        # endpoints. Extremize projection over the entire bearing enclosure.
        yaw_pad=2+math.ceil(max(abs(x0),abs(x1))/1e12+max(abs(y0),abs(y1))/1e12)
        hh=[_projection_max(x,y) for x in (x0,x1) for y in (y0,y1)]
        ll=[-_projection_max(-x,y) for x in (x0,x1) for y in (y0,y1)]
        ratios=[f.as_integer_ratio() for f in lengths]
        scale=max(_SPACE,*(den for _,den in ratios))
        a,b,c=(num*(scale//den) for num,den in ratios)
        return cls(lengths,bearing,xy,(min(ll)-yaw_pad,max(hh)+yaw_pad),a,b,c,scale)


def inside(frame: Frame, spatial: tuple[Interval, Interval], proof: Inner) -> bool:
    """Prove one fixed-yaw/pitch signed lift for every point in a tile."""
    tu,ts=proof.yaw_tangent,proof.pitch_tangent
    if not (-0.57735026918962 < tu < 0.57735026918962
            and -2.41421356237308 < ts < 1.73205080756886):
        return False
    if proof.assembly not in (-1,1) or proof.wrist not in (-1,1):
        return False
    a,b,c=map(const,frame.lengths)
    if min(frame.lengths)<=0.:
        return False
    r,z=spatial
    cu,su=half_trig(tu)
    cs,ss=half_trig(ts)
    dx,dy=frame.direction
    horizontal=dx*cu+dy*su
    h=r*horizontal
    j=r*(-dx*su+dy*cu)
    p=h*cs-z*ss
    t=-h*ss-z*cs
    # Complete squares before taking intervals. This preserves the
    # cancellation between radius squared and the signed shoulder projection.
    ar,az=a*horizontal*cs,a*ss
    terminal=(r-ar).sq()+(z+az).sq()+a.sq()-b.sq()-c.sq()-ar.sq()-az.sq()
    x=terminal.div(const(2.)*b)
    f=c.sq()-j.sq()-x.sq()
    if f.lo<=0.:
        return False
    v=f.sqrt()*const(float(proof.assembly))
    aa,bb=b+x,p-a
    u,w=bb*aa+t*v,t*aa-bb*v
    if (w*_COS15-u*_SIN15).lo <= 0. or (u*_SIN145-w*_COS145).lo <= 0.:
        return False
    if (x*const(float(proof.wrist))).lo<=0. and (j.sq()-x.sq()*_TAN2_15).lo<=0.:
        return False
    return proof.wrist==1 or (f-c.sq()*_SIN2_15).lo>0.


def squares(lo: int, hi: int) -> tuple[int,int]:
    return (0 if lo<=0<=hi else min(lo*lo,hi*hi),max(lo*lo,hi*hi))


def exclusion(frame: Frame, spatial: tuple[Fraction,Fraction,Fraction,Fraction], cap: int) -> Exclusion | None:
    """Reject every configuration over the physical tile with exact integers.

    Enclose the signed H projection and keep its linear appearance in a
    polynomial in tan(q2/2), tan(q3/2). Every leaf uses a strict distance
    sign, lateral bound, or exclusion of both wrist representations.
    """
    scale=frame.scale
    a,b,c=frame.a,frame.b,frame.c
    if min(a,b)<=0 or c<0 or cap<1:
        return None
    r0,z0,r1,z1=spatial
    rr0,rr1=math.floor(r0*scale),math.ceil(r1*scale)
    zz0,zz1=math.floor(z0*scale),math.ceil(z1*scale)
    rlo,rhi=squares(rr0,rr1)
    zlo,zhi=squares(zz0,zz1)
    rho_lo,rho_hi=rlo+zlo,rhi+zhi
    length=a+b+c
    inner=max(0,2*max(a,b,c)-length)
    if rho_lo>length*length or rho_hi<inner*inner:
        return Exclusion("ideal-shell",0,0,0,0)
    hv=[r*h for r in (rr0,rr1) for h in frame.h_unit]
    hlo=min(hv)//_SPACE
    hhi=-(-max(hv)//_SPACE)
    visits=dist=wrist=depth=0
    stack=[(hlo,hhi,_TANGENT_MIN,_TANGENT_MAX,0)]
    while stack and visits<cap:
        h0,h1,t0,t1,level=stack.pop()
        visits+=1
        depth=max(depth,level)
        h2a,h2b=squares(h0,h1)
        j2_lo=max(0,rlo-h2b)
        j2_hi=rhi-h2a
        if j2_lo>c*c:
            dist+=1
            continue
        positive=negative=forbidden=True
        for l,r in ((t0,t0),(t0,t1),(t1,t1)):
            d=_UNIT*_UNIT+l*r
            co=_UNIT*_UNIT-l*r
            si=_UNIT*(l+r)
            for h in (h0,h1):
                for z in (zz0,zz1):
                    g,t=co*h-si*z,-si*h-co*z
                    shift=2*b*(a*d-g)
                    base=(rho_lo+a*a+b*b-c*c)*d-2*a*g
                    if positive:
                        positive=_quadratic_sign(base-shift,-2*b*t,base+shift)>0
                    if negative:
                        base_hi=(rho_hi+a*a+b*b-c*c)*d-2*a*g
                        negative=_quadratic_sign(base_hi-shift,-2*b*t,base_hi+shift)<0
                    if forbidden:
                        den=2*b*d
                        num=(b*b+c*c-rho_hi-a*a)*d+2*a*g
                        forbidden=(num>0 and den>0
                                   and j2_hi*den*den*_UNIT<num*num*_TAN2_LO
                                   and (j2_lo*den*den+num*num)*_UNIT>c*c*den*den*_COS2_HI)
                if not (positive or negative or forbidden):
                    break
            if not (positive or negative or forbidden):
                break
        if positive or negative:
            dist+=1
        elif forbidden:
            wrist+=1
        elif h1-h0<=1 and t1-t0<=1:
            return None
        elif h1-h0>1 and (t1-t0<=1 or (h1-h0)*_UNIT>(t1-t0)*a):
            mid=(h0+h1)//2
            stack.extend(((h0,mid,t0,t1,level+1),(mid,h1,t0,t1,level+1)))
        else:
            mid=(t0+t1)//2
            stack.extend(((h0,h1,t0,mid,level+1),(h0,h1,mid,t1,level+1)))
    return None if stack else Exclusion("five-stop-boxes",visits,dist,wrist,depth)
