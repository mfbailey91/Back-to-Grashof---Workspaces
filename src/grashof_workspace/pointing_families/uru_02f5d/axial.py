"""Exact primitive radial rays before whole-sphere work."""
from functools import reduce
from math import cos,gcd,hypot,lcm,radians

from ..uru_02f3.directions import heading,verify_heading
from ..uru_02f5c.disk_geometry import geometry,margins


def rays(q):
    p=q.query.exact_target
    if not any(p):
        return ()
    denominator=lcm(*(coord.denominator for coord in p))
    lifts=[int(v*denominator) for v in p]
    common=reduce(gcd,lifts)
    primitive=[v//common for v in lifts]
    return ([-v for v in primitive],primitive)


def proposed(q):
    tested=rays(q)
    model=geometry(q)
    if not tested or model is None:
        return tested
    a,b,c=map(float,model.lengths)
    r=hypot(*map(float,model.tip))
    lo,hi=map(float,model.band)
    m2=a*a+b*b+2*a*b*cos(radians(hi))
    M2=a*a+b*b+2*a*b*cos(radians(lo))
    selected=[]
    for alignment,ray in zip((-1,1),tested,strict=True):
        s=abs(r-alignment*c)
        if not m2 <= s*s <= M2:
            selected.append(ray)
            continue
        intrinsic=alignment if r>=alignment*c else -alignment
        scores=margins(model,intrinsic,0.)
        if scores is not None and max(min(row) for row in scores.values())<1e-12:
            selected.append(ray)
    return tuple(selected)


def exclude(q):
    for count,ray in enumerate(proposed(q),1):
        receipt=heading(q,ray)
        if receipt["strict_status"]=="NO":
            return {"kind":"ray","grade":"NO","method":"axial","physical_id":q.identity,
                    "ray":ray,"proof":receipt,"proposals":count}
    return None


def verify(q,item):
    proposals=proposed(q)
    index=item["proposals"]
    return (item["grade"]=="NO" and item["physical_id"]==q.identity and type(index) is int
            and 1<=index<=len(proposals) and proposals[index-1]==item["ray"]
            and item["proof"]["strict_status"]=="NO" and verify_heading(q,item["ray"],item["proof"]))
