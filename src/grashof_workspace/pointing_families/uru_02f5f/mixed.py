"""Algebraic producer for continuous mixed shoulder and wrist edge heights."""
from fractions import Fraction as Q
from functools import lru_cache

from .edge_math import (
    C10,C15,D,Jet,ONE,S10,S15,ZERO,codomain,fixed,guard,model,radius_terms,
)


def _constant(value):
    return Jet.constant(value)


def physical_edges(name,left,right):
    """Parametrize each complete physical contact edge by [0,1]."""
    parameter=Jet(codomain(left,right),ONE)
    sine,cosine=map(_constant,(S15,C15))
    if name in ("planar","swivel"):
        t=sine*(fixed(2)*parameter-fixed(1))
        amplitude=(fixed(1)-t.square()).root()
        return amplitude if name=="planar" else cosine*amplitude,t
    if name in ("lower-bend","upper-bend"):
        return cosine.square()+parameter*(cosine-cosine.square()), -sine if name=="lower-bend" else sine
    raise ValueError("unrecognized original wrist edge")


def algebraic_heights(lengths,radii,name,left,right):
    """Enclose both heights and their parameter derivatives on a leaf."""
    radius,_,_,_=model(lengths,radii)
    a,b,c,_,H,span,_,_,_,_,_=guard(lengths)
    a,b,c,H,span,r=map(_constant,(a,b,c,H,span,radius))
    P,t=physical_edges(name,left,right)
    k=b-c*P
    h=c*t
    A=(r-H-c.square()+fixed(2)*b*c*P)/(fixed(2)*a)
    R=k.square()+h.square()
    J=(R-A.square()).root()
    # J fixes the positive k sin(e) - h cos(e) branch. The explicit
    # inverse satisfies k cos(e)+h sin(e)=A by the rotation identity.
    ce=(k*A-h*J)/R
    se=(h*A+k*J)/R
    s=(H+span*ce).root()
    cb,sb=(b+a*ce)/s,a*se/s
    cg,sg=(a+b*ce)/s,b*se/s
    u=-P*cb+t*sb
    v=P*sb+t*cb
    C,S=map(_constant,(C10,S10))
    center,offset=s+c*u,c*v
    return (
        center*(sg*C-cg*S)+offset*(cg*C+sg*S),
        center*(sg*C+cg*S)+offset*(cg*C-sg*S),
    )


@lru_cache(maxsize=16384)
def sample(lengths,radii,name,value):
    return tuple(q.v for q in algebraic_heights(lengths,radii,name,value,value))


def values(lengths,r2,name,parameter):
    """Single feasible edge point, evaluated with the algebraic inverse."""
    return sample(tuple(map(Q,lengths)),radius_terms(r2),name,Q(parameter))


def leaf(lengths,radii,name,left,right):
    """Use interval derivatives to replace monotone ranges by endpoint bounds."""
    low=sample(lengths,radii,name,left)
    high=sample(lengths,radii,name,right)
    center=sample(lengths,radii,name,(left+right)/2)
    q=algebraic_heights(lengths,radii,name,left,right)
    rows=[]
    for n in range(2):
        row=q[n]
        if row.d.lo >= 0:
            bound=D(low[n].lo,high[n].hi)
        elif row.d.hi <= 0:
            bound=D(high[n].lo,low[n].hi)
        else:
            # Mean value enclosure and direct interval expression are both valid.
            variation=Jet(codomain(-(right-left)/2,(right-left)/2),ZERO).v*row.d
            around=center[n]+variation
            bound=D(max(row.v.lo,around.lo),min(row.v.hi,around.hi))
        rows.append(bound)
    return tuple(rows), tuple(min(m.hi for m in v) if n==0 else max(m.lo for m in v)
                              for n,v in enumerate(zip(low,high,center,strict=True)))
