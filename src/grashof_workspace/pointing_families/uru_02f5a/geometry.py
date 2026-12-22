"""Literal domains and directed scalar arithmetic for 02F.5A proofs."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, trig
from ..uru_02f.request import digest
from ..uru_02f1.request import physical_input
from ..uru_02f1.strict_math import ExactStops
from ..uru_02f3.rays import sqrt_interval

REVISION="02F5A.1"
CENTRAL_BANDS={(90,130),(100,140)}
LONG_BAND=(120,175)


def seal(record):
    return {**record,"sha256":digest(record)}


def reopened(record):
    return isinstance(record,dict) and "sha256" in record and digest(
        {key:value for key,value in record.items() if key!="sha256"})==record["sha256"]


def centered(domain):
    """Admit one ordinary calibrated lift whose center is congruent to zero."""
    if domain is None or len(domain)!=1:
        return None
    lo,hi=domain[0]
    radius=(hi-lo)/2
    return radius if 0<=radius<=180 and (lo+hi)%720==0 else None


def band_of(components):
    if not components or len(components)!=2:
        return None
    pairs=[]
    for lo,hi in components:
        offset=((lo+180)//360)*360
        pairs.append((lo-offset,hi-offset))
    negative,positive=sorted(pairs)
    l,h=positive
    return positive if 0<l<h<180 and negative==(-h,-l) else None


def sine(value):
    if value in (30,150):
        return I.point(Q(1,2))
    return trig(Q(value),True)[1]


def cosine(value):
    if value==60:
        return I.point(Q(1,2))
    if value==120:
        return I.point(Q(-1,2))
    return trig(Q(value),True)[0]


def divide(a,b):
    if b.lo<=0<=b.hi:
        raise ValueError("the denominator is not bounded away from zero")
    return a*I(1/b.hi,1/b.lo)


def radius(e,product):
    return sqrt_interval(I.point(4)- (I.point(1)-cosine(e)).scale(2*product))


@dataclass(frozen=True,slots=True)
class Family:
    yaw: Q
    low: Q
    high: Q
    stops: ExactStops

    def valid(self,share,finger):
        return (Q(1,3)<=share.lo<=share.hi<=Q(2,3) and 0<finger.lo<=finger.hi and
                ((self.low,self.high) in CENTRAL_BANDS or
                 (self.low,self.high)==LONG_BAND and finger.hi<=Q(1,5)))


def axial_family(q):
    stops=ExactStops.read(q)
    yaw,shoulder,elbow,wrist_yaw,wrist_pitch=stops.source
    yaw=centered(yaw)
    band=band_of(elbow)
    if (not stops.angle_degrees or yaw not in (13,14,15) or centered(shoulder)!=170
            or centered(wrist_yaw)!=165 or centered(wrist_pitch)!=165
            or band not in CENTRAL_BANDS|{LONG_BAND}):
        return None
    return Family(yaw,*band,stops)


def interval(raw):
    if (not isinstance(raw,(list,tuple)) or len(raw)!=2 or
            any(type(item) not in (int,str) for item in raw)):
        raise ValueError("expected two exact endpoints")
    low,high=map(Q,raw)
    if low>=high:
        raise ValueError("parameter interval is not increasing")
    return I(low,high)


def cell_input(row):
    if set(row)-{"id","share","finger","total","stops","angles"} or type(row["total"]) not in (int,str):
        raise ValueError("unknown or inexact parameter-cell input")
    total=Q(row["total"])
    share=interval(row["share"])
    finger=interval(row["finger"])
    if total<=0 or not 0<share.lo<share.hi<1 or finger.lo<=0:
        raise ValueError("outside positive ordered geometry")
    data={"abc":[str(share.lo*total),str((1-share.lo)*total),str(finger.lo)],
          "p":[0,0,0],"stops":row["stops"]}
    if "angles" in row:
        data["angles"]=row["angles"]
    return physical_input(data),total,share,finger


def packet_u(q,total):
    return {"units":"model","angle_units":q.physical_profile.record["units"],
            "joint_domains":q.physical_profile.record,"scale_to_total_two":str(2/total),
            "arithmetic":"rational directed 2^-64 and exact named angles"}
