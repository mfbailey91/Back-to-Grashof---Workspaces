"""Proof packet identity and exact excluded-ray witnesses."""
from __future__ import annotations

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f.request import digest
from ..uru_02f3.rays import SCHEMA as RAY_SCHEMA, parse_ray
from .bounds import constants

SCHEMA="uru.02f5.ordered-point.v1"
PROFILE_SCHEMA="uru.02f5.ordered-profile.v1"
LABELS={
    "unsupported-profile":("OPEN","Outside the recognized symmetric yaw and calibrated stop domain."),
    "profile-shell-empty":("NO","The inward and outward radial conditions are incompatible."),
    "profile-yaw-empty":("NO","The largest admissible radius cannot contain the yaw disk."),
    "yaw-wedge-excluded":("NO","The projected wrist disk cannot fit either closed yaw wedge."),
    "inner-shell-excluded":("NO","The near radial extreme lies below the admitted elbow band."),
    "outer-shell-excluded":("NO","The far radial extreme lies above the admitted elbow band."),
    "free-axes-containment":("YES","The spherical wrist surface satisfies the elbow shell and a signed yaw wedge."),
    "finite-two-elbow-containment":("YES","Both shoulders and complementary capped wrists cover the spherical wrist surface."),
    "directed-bound-open":("OPEN","The shell or yaw comparisons cannot decide a closed contact."),
    "finite-guard-open":("OPEN","The finite shoulder or wrist sufficient guard is inconclusive."),
}


def seal(body):
    return {**body,"sha256":digest(body)}


def body_of(packet,fields,schema):
    body={k:v for k,v in packet.items() if k!="sha256"}
    if set(body)!=fields or body["schema"]!=schema or packet["sha256"]!=digest(body):
        raise ValueError("invalid ordered-link certificate")
    return body


def _yaw_excluded(domain,target,ray):
    x,y,_=target
    c=domain.ordered[2]
    cst=constants(domain)
    _,enclosed,_=parse_ray(ray)
    wx=I.point(x)-enclosed[0].scale(c)
    wy=I.point(y)-enclosed[1].scale(c)
    for sign in (-1,1):
        a=wx.scale(sign)*cst.sine
        b=wy*cst.cosine
        if min((a+b).hi,(a-b).hi)>=0:
            return False
    return True


def missing(domain,target,method):
    """Generate only a ray that proves exclusion over both signed yaw sheets."""
    if method in {"inner-shell-excluded","outer-shell-excluded"}:
        sign=1 if method=="inner-shell-excluded" else -1
        ray,_,visible=parse_ray([str(sign*v) for v in target])
        return ray,list(visible)
    if method=="yaw-wedge-excluded":
        x,y,_=target
        c=domain.ordered[2]
        cst=constants(domain)
        # For the nearest sheet keep the displaced x on that sheet's half-plane.
        # Move the other horizontal coordinate outwards, taking the full finger
        # displacement. Canonical signed squares encode the exact unit normal
        # of this rounded choice, not a rounded floating-point unit vector.
        u=min(abs(x)/c,cst.sine.lo)
        signs=(1 if x>=0 else -1,-1 if y>=0 else 1)
        ray,_,visible=parse_ray({
            "schema":RAY_SCHEMA,"squares":[str(signs[0]*u*u),str(signs[1]*(1-u*u)),"0"],
        })
        if _yaw_excluded(domain,target,ray):
            return ray,list(visible)
    return None,None


def point_packet(q,method,proof,ray,visible):
    status,reason=LABELS[method]
    return seal({"schema":SCHEMA,"physical_id":q.identity,"profile_id":q.physical_profile.key,
                 "length_scale":str(sum(q.query.exact_lengths[:2])),
                 "status":status,"strict_status":status,"method":method,"reason":reason,
                 "missing_ray":ray,"missing_direction":visible,"proof":proof})


def profile_packet(q,status,complete,proof,witness=None):
    contacts=[]
    if status=="NONEMPTY":
        contacts=[name for name in ("radial_gap","profile_yaw_margin") if proof[name]==["0","0"]]
    return seal({"schema":PROFILE_SCHEMA,"profile_id":q.physical_profile.key,
                 "lengths":q.coordinates["lengths"],"status":status,"complete_domain":complete,
                 "length_scale":str(sum(q.query.exact_lengths[:2])),
                 "proof":proof,"contact":contacts,
                 "axial_witness":witness,
                 "symbolic_axial_witness":["H",0,0] if status=="NONEMPTY" and complete else None})
