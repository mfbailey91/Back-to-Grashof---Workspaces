"""Short first links force an illegal wrist product on the antipodal ray."""
from __future__ import annotations

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f1.strict_math import ExactStops
from ..uru_02f3.rays import parse_ray
from .geometry import REVISION,centered,packet_u,seal,sine

SCHEMA="uru.02f5a.reversal.v1"
METHOD="short-first-link-wrist-obstruction"


def profile(q):
    a,b,c=q.query.exact_lengths
    stops=ExactStops.read(q)
    u,v=map(centered,stops.source[3:])
    if min(a,b,c)<=0 or not stops.angle_degrees or u is None or v is None or min(u,v)<90:
        return None
    ratio=a/b
    margin=sine(180-max(u,v))-I.point(ratio)
    if margin.lo<=0:
        return None
    return seal({"schema":SCHEMA,"revision":REVISION,"scope":"profile",
                 "profile_id":q.physical_profile.key,"ordered_lengths":list(map(str,(a,b,c))),
                 "status":"EMPTY","method":METHOD,"source":packet_u(q,a+b),
                 "proof":{"wrist_radii":[str(u),str(v)],"a_over_b":str(ratio),
                          "sine_margin":margin.json()}})


def point(q):
    global_proof=profile(q)
    if global_proof is None:
        return None
    tip=q.query.exact_target
    ray,_,display=parse_ray([str(-x) for x in tip] if any(tip) else (0,0,1))
    return seal({"schema":SCHEMA,"revision":REVISION,"scope":"point","profile_id":q.physical_profile.key,
                 "physical_id":q.identity,"tip":list(map(str,tip)),"status":"NO","strict_status":"NO",
                 "method":METHOD,"reason":"At this tip the inward tool ray would require a wrist product below the legal minimum.",
                 "missing_ray":ray,"missing_direction":list(display),"proof":global_proof})
