"""Replayable integer-box certificates with independent wrist stop hypotheses."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from fractions import Fraction as Q
from typing import Any

from ..limited_a_bounds import (
    _PITCH_MAX,
    _PITCH_MIN,
    _UNIT,
    _projection_max,
    _quadratic_sign,
)
from ..uru_02e.periodic_bounds import padding_proved
from ._predicate_math import PI_HI, PI_LO, Bound, SourceDegrees, trig

PAD = Q(1,10**14)


@dataclass(frozen=True, slots=True)
class BoxProof:
    status: str
    visited: int
    dyadic_unit: int
    wrist_thresholds: tuple[int,int] | None
    root: tuple[int,int,int,int]
    leaves: tuple[tuple[str,str],...]

    def as_dict(self) -> dict[str,Any]:
        return asdict(self)


def _contained(components: tuple[Bound,...] | None,lo: int,hi: int,degrees: bool) -> bool:
    if components is None:
        return False
    for a,b in components:
        if degrees:
            turns=round((a+b)/720)
            if a-360*turns<lo or b-360*turns>hi:
                return False
        else:
            turns=round((a+b)/(2*(PI_LO+PI_HI)))
            k0,k1=sorted((2*turns*PI_LO,2*turns*PI_HI))
            lower=max(lo*pi/180 for pi in (PI_LO,PI_HI))-PAD
            upper=min(hi*pi/180 for pi in (PI_LO,PI_HI))+PAD
            if a-k1<lower or b-k0>upper:
                return False
    return True


def _thresholds(domains: SourceDegrees,degrees: bool) -> tuple[int,int] | None:
    # For X < 0, the positive w sheet is outside q4 near the negative
    # forearm ray. The negative w sheet is then independently tested at q5.
    yaw_gap=next((k for k in (15,14) if _contained(domains[3],k-180,180-k,degrees)),None)
    if yaw_gap is None or not _contained(domains[4],-165,165,degrees):
        return None
    co,si=trig(yaw_gap*PI_LO/180-PAD,False)
    pitch,_=trig(PI_LO/12-PAD,False)
    assert co.lo>0 and si.lo>0
    tan2=int(_UNIT*(si.lo/co.hi)**2)
    cos2=math.ceil(_UNIT*pitch.hi*pitch.hi)
    return tan2,cos2


def finite_box_rule(
    lengths: tuple[Q,Q,Q],
    target: tuple[Q,Q,Q],
    domains: SourceDegrees,
    degrees: bool,
    *,
    max_boxes: int,
    use_wrist: bool = True,
) -> BoxProof | None:
    """Prove a strict rejection per path in a binary partition of (H,tan(s/2))."""
    if lengths[2]<=0 or max_boxes<=0 or not padding_proved():
        return None
    for comp,(a,b) in zip(domains[:3],((-60,60),(-135,120),(15,145)),strict=True):
        if not _contained(comp,a,b,degrees):
            return None
    # The integer calculation works for any rational length unit, including
    # exact decimal pin inputs. No conversion through binary64 is needed.
    numbers=(*lengths,*target)
    scale=math.lcm(1<<52,*(q.denominator for q in numbers))
    # A small common denominator alone can make one integer H unit a
    # substantial physical distance on authored rational voxel grids.
    geometry_units=max(1,int(max(lengths)*scale))
    scale*=max(1,((1<<52)+geometry_units-1)//geometry_units)
    a,b,c,x,y,z=[q.numerator*(scale//q.denominator) for q in numbers]
    r2=x*x+y*y
    rho2=r2+z*z
    pad=(abs(x)+abs(y)+_UNIT-1)//_UNIT
    root=(-_projection_max(-x,y)-pad,_projection_max(x,y)+pad,_PITCH_MIN,_PITCH_MAX)
    limits=_thresholds(domains,degrees) if use_wrist else None
    stack=[("",*root)]
    leaves=[]
    visited=0
    while stack and visited<max_boxes:
        path,h0,h1,t0,t1=stack.pop()
        visited+=1
        j2lo=max(0,r2-max(h0*h0,h1*h1))
        j2hi=r2-(0 if h0<=0<=h1 else min(h0*h0,h1*h1))
        if j2lo>c*c:
            leaves.append((path,"lateral-distance"))
            continue
        plus=minus=True
        wrist=limits is not None
        for l,r in ((t0,t0),(t0,t1),(t1,t1)):
            # Three quadratic Bernstein numerators after multiplying by the
            # strictly positive half-angle denominators. Each is affine in H.
            d=_UNIT*_UNIT+l*r
            co=_UNIT*_UNIT-l*r
            si=_UNIT*(l+r)
            for h in (h0,h1):
                p,t=co*h-si*z,-si*h-co*z
                base=(rho2+a*a+b*b-c*c)*d-2*a*p
                delta=2*b*(a*d-p)
                s=_quadratic_sign(base-delta,-2*b*t,base+delta)
                plus&=s>0
                minus&=s<0
                if wrist and limits:
                    tan2,cos2=limits
                    num=(b*b+c*c-rho2-a*a)*d+2*a*p
                    den=2*b*d
                    wrist=(
                        num>0 and den>0
                        and j2hi*den*den*_UNIT < num*num*tan2
                        and (j2lo*den*den+num*num)*_UNIT > c*c*den*den*cos2
                    )
        if plus or minus or wrist:
            leaves.append((path,"distance-positive" if plus else "distance-negative" if minus else "wrist-sheets"))
            continue
        if t1-t0<=1 and h1-h0<=1:
            return BoxProof("OPEN",visited,scale,limits,root,tuple(leaves))
        if h1-h0>1 and (t1-t0<=1 or (h1-h0)*_UNIT>(t1-t0)*a):
            m=(h0+h1)//2
            stack.extend(((path+"0",h0,m,t0,t1),(path+"1",m,h1,t0,t1)))
        else:
            m=(t0+t1)//2
            stack.extend(((path+"0",h0,h1,t0,m),(path+"1",h0,h1,m,t1)))
    return BoxProof("OPEN" if stack else "NO",visited,scale,limits,root,tuple(leaves))
