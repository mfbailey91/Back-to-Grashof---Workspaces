"""Ordered, closed Typical90 cut packets from physical primitive events."""

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02g2 import records, triangles as V
from . import patches, partition

SCHEMA = "uru.02g5.analytic-cut.v1"
P = I.point


def bind_segment(physical,start,finish):
    profile = patches.bind(physical)
    start,finish = map(V.vector,(start,finish))
    if len(start)!=3 or len(finish)!=3 or start==finish:
        raise ValueError("expected a nondegenerate exact XYZ segment")
    return profile,start,finish


def rear_scope(profile,p,q):
    if p[2]*q[2]<0:
        return None
    C,S = patches.rear_angles()
    if any((S.scale(x)+C.scale(abs(y))).hi>=0 for x,y,_ in (p,q)):
        return None
    v = V.subtract(q,p)
    t = min(Q(1),max(Q(0),-V.dot(p,v)/V.dot(v,v)))
    nearest = V.segment_point(p,q,t)
    if V.dot(nearest,nearest)<profile.inner.square().hi or max(V.dot(p,p),V.dot(q,q))>profile.outer**2:
        return None
    return -1 if min(p[2],q[2])<0 else 1


def bound_payload(method,profile,start,finish,rows,contacts,unresolved,work):
    wire = lambda q:list(map(str,q))
    return records.sealed({
        "schema": SCHEMA, "physical_id": profile.identity, "start":wire(start),"finish":wire(finish),
        "task":patches.TASK,"frame":patches.FRAME,"units":patches.UNITS,"method":method,
        "status":"PARTIAL" if unresolved else "ACCEPT","work":work,
        "intervals":[{"start":wire(s),"finish":wire(f),"start_features":e,"finish_features":l,
                      "closed":True,"dimension":1} for s,f,e,l in rows],
        "contacts":[{"parameter":wire(t),"features":features,"closed":True,"dimension":0}
                    for t,features in contacts],
        "unresolved":unresolved,
    })


def rear_clip(center,spread2):
    intervals,contacts,unresolved = [],[],[]
    if spread2<0:
        return intervals,contacts,unresolved
    feature = ["rear-cap"]
    if spread2==0:
        if 0<=center<=1:
            contacts.append(((center,center),feature))
        return intervals,contacts,unresolved
    span = patches.clipped_sqrt(P(spread2))
    a,b = P(center)-span,P(center)+span
    if b.hi<0 or a.lo>1:
        return intervals,contacts,unresolved
    if b==P(0) or a==P(1):
        t = Q(0) if b==P(0) else Q(1)
        contacts.append(((t,t),["rear-cap","segment-end"]))
        return intervals,contacts,unresolved
    if a.lo<=0<=a.hi and a!=P(0) or b.lo<=1<=b.hi and b!=P(1):
        # For an irrational root extraordinarily close to an exact request
        # bound, the physical polynomial at the bound determines its side.
        if a.lo<=0<=a.hi and a!=P(0):
            sign = center*center-spread2
            if center>0 and sign<0:
                a=P(0)
            elif center>0 and sign>0:
                a=I(Q(0),a.hi)
        if b.lo<=1<=b.hi and b!=P(1):
            sign = (1-center)**2-spread2
            if center<1 and sign<0:
                b=P(1)
            elif center<1 and sign>0:
                b=I(b.lo,Q(1))
    if a.lo<0 and a.hi<=0:
        a=P(0)
    if b.hi>1 and b.lo>=1:
        b=P(1)
    if not 0<=a.lo<=a.hi<b.lo<=b.hi<=1:
        unresolved.append({"range":["0","1"],"reason":"unseparated clipped rear roots"})
        return intervals,contacts,unresolved
    intervals.append(((a.lo,a.hi),(b.lo,b.hi),
                      ["segment-end"] if a==P(0) else feature,
                      ["segment-end"] if b==P(1) else feature))
    return intervals,contacts,unresolved


def cut(physical,start,finish):
    profile,p,q = bind_segment(physical,start,finish)
    if profile.shell=="EMPTY":
        return bound_payload("empty-shell",profile,p,q,[],[],[],0)
    sign = rear_scope(profile,p,q)
    if sign is not None:
        t = V.subtract(q,p)
        anchor = V.subtract(p,(0,0,sign*profile.a))
        qa,qb = V.dot(t,t),V.dot(anchor,t)
        qc = V.dot(anchor,anchor)-(profile.b-profile.c)**2
        rows = rear_clip(-qb/qa,(qb*qb-qa*qc)/(qa*qa))
        return bound_payload("rear-quadratic",profile,p,q,*rows,1)
    return bound_payload("clipped-primitives",profile,p,q,*partition.closed_intervals(profile,p,q,reader=False))


def describe(physical):
    return patches.describe(physical)
