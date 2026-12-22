#!/usr/bin/env python3
"""Independently audit fixed-radius lower bounds over the original two-dimensional disk."""
from argparse import ArgumentParser
from fractions import Fraction as Q
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f3.directions import verify_heading
from grashof_workspace.pointing_families.uru_02f5c.verify_disk import verify as reopen_disk
from grashof_workspace.pointing_families.uru_02f5c.verify_reach import Bound, ONE, trig_bounds
from uru_02f5b_spatial import read_json, write

LENGTHS = (Q(4,3),Q(2,3),Q(1,5))
STOPS = ((-13,13),(-170,170),((-175,-120),(120,175)),(-165,165),(-165,165))
P = Bound.rational
A, B, C = tuple(map(P,LENGTHS))
K = P(LENGTHS[0]**2-LENGTHS[1]**2)
ANGLE_15, SINE_15 = trig_bounds(Q(15))
ANGLE_10, SINE_10 = trig_bounds(Q(10))
TWO = P(Q(2))


def clip_unit(q):
    return Bound(np.maximum(0,q.lo),np.minimum(1,q.hi))


def expressions(a,b,r2):
    a2 = a.square()
    # Reject only when even the independent enclosure misses the physical disk
    # or the wrist inequalities force one of its two forms to remain admitted.
    c2 = ONE - a2 - b.square()
    D = (r2 - C.square() + a2*C.square()).sqrt_nonnegative()
    s = D - C*a
    q = clip_unit((K-s.square()).divide(TWO*B*s))
    t = (ONE-q.square()).sqrt_nonnegative()
    pc = q*a+t*b
    u = t*a-q*b
    yaw = pc.square()*SINE_15.square() - c2*ANGLE_15.square()
    co = clip_unit((s + K.divide(s)).divide(TWO*A))
    si = (ONE-co.square()).sqrt_nonnegative()
    threshold = D*(si*ANGLE_10 - co*SINE_10) + (C*b)*(co*ANGLE_10 + si*SINE_10)
    return c2, pc, u, yaw, threshold


def assess(boxes,r2,need):
    a = Bound(boxes[:,0],boxes[:,1])
    b = Bound(boxes[:,2],boxes[:,3])
    c2, pc, u, yaw, threshold = expressions(a,b,r2)
    possible = ((c2.hi >= 0) & (pc.hi > ANGLE_15.square().lo) & (u.hi > -SINE_15.hi)
                & (u.lo < SINE_15.hi) & (yaw.hi > 0))
    return possible & (threshold.lo < need.hi)


def strict_upper(record):
    a,b=map(Q,record["strict_upper_witness"])
    radial=Q(record["radius"])
    if a*a+b*b>1:
        raise ValueError("upper witness is outside the attainable disk")
    c2, pc, u, yaw, threshold=expressions(P(a),P(b),P(radial*radial))
    if not (pc.lo>0 and -SINE_15.lo<u.lo<=u.hi<SINE_15.lo and yaw.lo>0):
        raise ValueError("upper witness lacks strict simultaneous wrist failure")
    upper = Q(record["upper"]) + Q(1,10**12)
    widened = upper-Q(record["lower"])
    if not float(threshold.hi)<=P(upper).lo or widened>Q(1,100000):
        raise ValueError("independent endpoint could not preserve the target bracket width")
    return {"widening":"1/1000000000000","width":float(widened),
            "circumference_slack":float(c2.lo),
            "wrist_yaw_slack":float(yaw.lo),
            "wrist_pitch_slack":float(min(u.lo+SINE_15.lo,SINE_15.lo-u.hi))}


def open_disk(r,required,work):
    boxes = np.array([[-1.,1.,0.,1.]])
    counts = []
    r2, need = P(r*r),P(required)
    remaining = 0
    for depth in range(52):
        counts.append(len(boxes))
        total = sum(counts)
        if total>work:
            break
        active = boxes[assess(boxes,r2,need)]
        if not len(active):
            return {"gate":"PASS","depth":depth,"boxes":total,"unresolved":0}
        remaining=len(active)
        left=active.copy()
        right=active.copy()
        split = 0 if depth%2==0 else 2
        mid=(active[:,split]+active[:,split+1])*0.5
        left[:,split+1]=mid
        right[:,split]=mid
        boxes=np.concatenate((left,right))
    return {"gate":"OPEN","depth":len(counts)-1,"boxes":sum(counts),"unresolved":remaining}


def checked_section(path,budget):
    record=read_json(path)
    if record["status"]!="VERIFIED":
        return {"file":path.name,"gate":"OPEN","reason":"formal section was not certified"}
    from grashof_workspace.pointing_families.uru_02f5d.boundary_checks import certify_section

    record=certify_section(record)
    result=open_disk(Q(record["radius"]),Q(record["lower"]),budget)
    upper=strict_upper(record)
    for label in ("inside","outside"):
        specimen=record[label]
        if not specimen:
            continue
        p=tuple(map(Q,specimen["tip"]))
        q=Request.create(LENGTHS,p,stops=STOPS,units="degrees")
        if sum(v*v for v in p)!=Q(record["radius"])**2:
            raise ValueError("sample is on a different radius")
        if label=="inside":
            proof=specimen["disk"]
            if not reopen_disk(q,proof) or proof["strict_status"]!="YES":
                raise ValueError("inside full-disk classification failed independently")
        else:
            if not verify_heading(q,specimen["ray"],specimen["verification"]) or specimen["verification"]["strict_status"]!="NO":
                raise ValueError("outside directed inverse did not independently reopen")
    return {"file":path.name,"radius":record["radius"],"threshold_lower":record["lower"],
            **result,"strict_upper":upper,"inside_reopened":bool(record["inside"]),"outside_reopened":bool(record["outside"])}


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--sections",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--boxes",type=int,default=5_000_000)
    a=p.parse_args()
    rows=[]
    for file in sorted(a.sections.glob("r-*.json")):
        row=checked_section(file,a.boxes)
        rows.append(row)
        print(row,flush=True)
    write(a.out,rows)


if __name__=="__main__":
    main()
