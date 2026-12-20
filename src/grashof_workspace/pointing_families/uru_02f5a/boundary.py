"""Directed roots of the competing central-profile existence constraints."""
from __future__ import annotations

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f.request import digest
from ..uru_02f3.rays import sqrt_interval
from .geometry import CENTRAL_BANDS,REVISION,axial_family,cell_input,cosine,divide,packet_u,seal,sine

SCHEMA="uru.02f5a.central-share-cut.v1"
_GRID=2**45


def roots(family,c):
    """Solve the normalized radial polynomial and decreasing yaw constraint."""
    A=I.point(1)-cosine(family.low)
    B=I.point(1)-cosine(family.high)
    z=sine(family.yaw)
    q=(B-A).square()
    b=(A+B).scale(4*c*c)
    d=I.point(4*c*c*(c*c-4))
    # Rationalized positive quadratic root avoids subtracting close terms.
    radial=divide(d.scale(-2),b+sqrt_interval(b.square()-(q*d).scale(4)))
    k=divide(I.point(c)*(I.point(1)+z),z)
    yaw=divide(I.point(4)-k.square(),A.scale(2))
    # Add a grid cell for strict endpoint tests even at a rational grid contact.
    return tuple(I(Q(value.lo*_GRID//1-1,_GRID),Q(-((-value.hi*_GRID)//1)+1,_GRID))
                 for value in (radial,yaw))


def _shares(low,high,box,included):
    a,b=max(Q(0),low),min(Q(1),high)
    if a>b:
        return []
    s,t=(sqrt_interval(I.point(1-x)) for x in (a,b))
    branches=(((I.point(1)-s).scale(Q(1,2)),(I.point(1)-t).scale(Q(1,2))),
              ((I.point(1)+t).scale(Q(1,2)),(I.point(1)+s).scale(Q(1,2))))
    joined=[]
    for x,y in branches:
        left=max(box.lo,x.hi if included else x.lo)
        right=min(box.hi,y.lo if included else y.hi)
        if left>right:
            continue
        if joined and left<=joined[-1][1]:
            joined[-1]=(joined[-1][0],max(right,joined[-1][1]))
        else:
            joined.append((left,right))
    return [[str(x),str(y)] for x,y in joined]


def cut(row,finger):
    """Certify full-pointing profile existence as a function of ordered share."""
    q,total,share,c=cell_input(row)
    if type(finger) not in (int,str):
        raise ValueError("the cut needs a literal finger length")
    dimensional=Q(finger)
    if dimensional not in c:
        raise ValueError("the finger cut is outside its declared box")
    family=axial_family(q)
    normalized=2*dimensional/total
    if (family is None or (family.low,family.high) not in CENTRAL_BANDS or
            not family.valid(share,I.point(normalized)) or normalized>=2):
        return None
    radial,yaw=roots(family,normalized)
    inside=_shares(radial.hi,yaw.lo,share,True)
    possible=_shares(radial.lo,yaw.hi,share,False)
    domain={"total":str(total),"share":share.json(),"finger":c.json(),"source":packet_u(q,total)}
    return seal({"schema":SCHEMA,"revision":REVISION,"scope":"fixed-finger-profile-existence",
                 "method":"finite-axial-central-product-intersection","cell_id":digest(domain),"domain":domain,
                 "finger":str(dimensional),"normalized_finger":str(normalized),
                 "radial_min_product":radial.json(),"yaw_max_product":yaw.json(),
                 "included_closed_share":inside,"possible_closed_share":possible,
                 "status":"NONEMPTY" if inside else "OPEN" if possible else "EMPTY",
                 "contacts":"closed inequalities; undirected root overlap remains OPEN"})
