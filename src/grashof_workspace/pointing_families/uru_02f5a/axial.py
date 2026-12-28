"""Construct a mechanism-dependent positive axial tip under all five stops."""
from __future__ import annotations

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f.request import digest
from .geometry import (LONG_BAND,REVISION,axial_family,cell_input,cosine,divide,
                       packet_u,radius,seal,sine)

PROFILE="uru.02f5a.finite-axial-profile.v1"
CELL="uru.02f5a.finite-axial-cell.v1"
METHOD="finite-positive-axial-construction"


def limits(family,share):
    """Pointwise shell cap increases with ab, whereas the yaw cap decreases."""
    product=lambda x:4*x*(1-x)
    low=min(product(share.lo),product(share.hi))
    high=Q(1) if share.lo<=Q(1,2)<=share.hi else max(product(share.lo),product(share.hi))
    inner=lambda p:radius(family.high,p)
    outer=lambda p:radius(family.low,p)
    shell_at_lo=(outer(low)-inner(low)).scale(Q(1,2))
    shell_at_hi=(outer(high)-inner(high)).scale(Q(1,2))
    s=sine(family.yaw)
    offset=I(s.lo/(1+s.lo),s.hi/(1+s.hi))
    yaw_at_hi=outer(high)*offset
    yaw_at_lo=outer(low)*offset
    return I(low,high),I(shell_at_lo.lo,shell_at_hi.hi),I(yaw_at_hi.lo,yaw_at_lo.hi)


def _guards(family,geometry,finger):
    product,shell,yaw=geometry
    result={"product":product.json(),"radial_cap":shell.json(),"yaw_cap":yaw.json(),
            "shoulder_separation":(sine(150).scale(Q(1,2))-sine(10)).json(),
            "acute_elbow_wrist_separation":(cosine(15).square()-cosine(22)).json(),
            "acute_elbow_offset_separation":(sine(128).scale(Q(1,2))-sine(22)).json()}
    if (family.low,family.high)==LONG_BAND:
        gap=radius(120,product.lo)-radius(160,product.lo)
        radial_ratio=divide(radius(150,product.lo).square(),radius(120,product.lo).square())
        result.update({"long_elbow_clearance":(gap-I.point(2*finger.hi)).json(),
                       "long_elbow_normalized_radius":radial_ratio.json(),
                       "long_elbow_radius_lower":radius(120,product.hi).json(),
                       "long_elbow_wrist_separation":(cosine(15).square()-cosine(30)).json()})
        if gap.lo<=2*finger.hi or radial_ratio.hi>=Q(3,5):
            return None
    for key in ("shoulder_separation","acute_elbow_wrist_separation","acute_elbow_offset_separation"):
        if Q(result[key][0])<=0:
            return None
    return result


def profile(q):
    a,b,c=q.query.exact_lengths
    family=axial_family(q)
    if family is None or min(a,b,c)<=0:
        return None
    total=a+b
    share,finger=I.point(a/total),I.point(2*c/total)
    if not family.valid(share,finger):
        return None
    geometry=limits(family,share)
    _,shell,yaw=geometry
    details=_guards(family,geometry,finger)
    if details is None:
        return None
    if finger.lo>min(shell.hi,yaw.hi):
        status="EMPTY"
    elif finger.hi<=min(shell.lo,yaw.lo):
        status="NONEMPTY"
    else:
        return None
    return seal({"schema":PROFILE,"revision":REVISION,"scope":"profile",
                 "profile_id":q.physical_profile.key,"ordered_lengths":list(map(str,(a,b,c))),
                 "source":packet_u(q,total),"share":share.json(),"finger_total_two":finger.json(),
                 "status":status,"method":METHOD,"complete_domain":False,
                 "symbolic_tip":["D(elbow_lower)-c","0","0"] if status=="NONEMPTY" else None,
                 "proof":details})


def cell(row):
    """Prove one symbolic full-pointing tip for every mechanism in a finite box."""
    q,total,share,c=cell_input(row)
    finger=c.scale(2/total)
    family=axial_family(q)
    if family is None or not family.valid(share,finger):
        return None
    geometry=limits(family,share)
    _,shell,yaw=geometry
    if finger.hi>min(shell.lo,yaw.lo):
        return None
    details=_guards(family,geometry,finger)
    if details is None:
        return None
    identity={"total":str(total),"share":share.json(),"finger":c.json(),"source":packet_u(q,total)}
    return seal({"schema":CELL,"revision":REVISION,"scope":"cell","status":"NONEMPTY",
                 "method":METHOD,"cell_id":digest(identity),"domain":identity,
                 "finger_total_two":finger.json(),"complete_domain":False,
                 "symbolic_tip":["D(elbow_lower)-c","0","0"],"proof":details})
