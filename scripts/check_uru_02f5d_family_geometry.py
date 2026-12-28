#!/usr/bin/env python3
"""Independent integer-grid and directed-FK D3 replay.

This reader uses neither the proposed family dispatcher nor prior grades when
computing the analytical fields. Comparison is a separate command.
"""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction as Q
from itertools import product
from math import asin, cos, degrees, radians, sin, sqrt
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I, trig
from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5c import disk, verify_disk
from uru_02f5b_spatial import checked_seal, indexed_point, read_json, seal, write


def cosine(x):
    return trig(Q(x),True)[0]


def sine(x):
    return trig(Q(x),True)[1]


W=(Q(1), Q(1), Q(1,4))
WRIST=[[-165,165],[-165,165]]
BAND=[[-140,-100],[100,140]]


def w_bounds():
    c=W[2]
    R=cosine(50).scale(2)-I.point(c)
    m=cosine(70).scale(2)
    h_min=I(c/sine(15).hi,c/sine(15).lo)
    radial=h_min-I.point(c)-m
    # Prove the 25° elevation via a fixed positive ratio without evaluating atan.
    elevation=h_min-R*cosine(25)
    # Planar azimuth of direction reversed against a forearm is narrower
    # than 20° if both nominal wrist branches fail.
    wrist=sine(20)*cosine(15).square()-cosine(20)*sine(15)
    headroom={"strict_inner_shell":radial, "tip_elevation_less_than_25_degrees":elevation,
              "wrist_failure_planar_angle_less_than_20_degrees":wrist}
    if not all(v.lo>0 for v in headroom.values()):
        raise ValueError("independent W5 directed constants do not support the uniform argument")
    return R,{k:v.json() for k,v in headroom.items()}


def w_evidence(R):
    critical=degrees(asin(float(W[2]/((R.lo+R.hi)/2))))
    low=Q(str(critical-1e-6))
    high=Q(str(critical+1e-6))
    c=I.point(W[2])
    # Sign of the sine condition, avoiding division and sqrt.
    for angle, positive in ((Q(13),False),(Q(14),True),(Q(15),True),(low,False),(high,True)):
        margin=R*sine(angle)-c
        if not (margin.lo>0 if positive else margin.hi<0):
            raise ValueError("critical yaw bracket failed directed sign")
    return {"critical_degrees":[str(low),str(high)],
            "contact":"At alpha=asin(c/(2 cos(50 degrees)-c)), the full set is exactly {(R,0,0),(-R,0,0)}.",
            "at_contact":"Both contacts admitted by closed yaw, radial, shoulder and wrist conditions."},low,high


def w_grid(window,R,yaw):
    """Threshold exact integer z² and exact rational planes on fixed x/y."""
    denominator=window["denominator"]
    xs,ys,zs=(window["axes"][axis] for axis in "xyz")
    s,t=sine(yaw),cosine(yaw)
    c=W[2]*denominator
    xy={}
    for x,y in product(xs,ys):
        lower=abs(x)*s.lo-abs(y)*t.hi
        upper=abs(x)*s.hi-abs(y)*t.lo
        xy[x,y]=(lower>=c,upper<c)
    inner=(R.lo*denominator)**2
    outer=(R.hi*denominator)**2
    inner_max=inner.numerator//inner.denominator
    outer_max=outer.numerator//outer.denominator
    values=[]
    for z,y,x in product(zs,ys,xs):
        inside,outside=xy[x,y]
        radius=x*x+y*y+z*z
        values.append("N" if outside or radius>outer_max else "Y" if inside and radius<=inner_max else "O")
    return "".join(values)


def full_witness(q):
    covering=disk.produce(q)
    if covering["strict_status"]!="YES" or not verify_disk.verify(q,covering):
        raise ValueError(f"W5 inside disk did not independently reopen {q.identity}")
    return covering


def checks_w5(R,low,high):
    cases=[]
    near=Q(str(float(R.lo)-1e-8))
    for sheet,zsign,ysign in product((-1,1),repeat=3):
        q=Request.create(W,(sheet*Q(10341,10000),ysign*Q(1,10000),zsign*Q(1,10000)),
                         stops=[[-14,14],[-170,170],BAND,*WRIST],units="degrees")
        cases.append({"physical":q.as_dict(),"status":"YES","disk":full_witness(q)})
    for side,angle in product((-1,1),(low,high)):
        q=Request.create(W,(side*near,0,0),stops=[[-angle,angle],[-170,170],BAND,*WRIST],
                         units="degrees")
        if angle==high:
            cases.append({"physical":q.as_dict(),"status":"YES","disk":full_witness(q)})
        else:
            heading_rad=radians(float(angle))
            ray=[round(side*sin(heading_rad)*10**12),round(-cos(heading_rad)*10**12),0]
            blocked=heading(q,ray)
            if blocked["strict_status"]!="NO" or not verify_heading(q,ray,blocked):
                raise ValueError("a yaw perturbation below the critical angle did not exclude the normal ray")
            cases.append({"physical":q.as_dict(),"status":"NO","ray":ray,"proof":blocked})
    for scale in (Q(1,1000),Q(1000)):
        q=Request.create(tuple(scale*link for link in W),(scale*Q(10341,10000),0,0),
                         stops=[[-14,14],[-170,170],BAND,*WRIST],units="degrees")
        cases.append({"physical":q.as_dict(),"status":"YES","disk":full_witness(q),
                      "geometry_scale":str(scale)})
    return cases


def cone_controls():
    controls=[]
    for ratio,wrist,expected in ((Q(258818,1000000),165,"NO"),
                                  (Q(258820,1000000),165,"YES"),
                                  (Q(1,8),175,"YES")):
        # Orthogonal-triangle extremal point, using an exact rational nearby
        # clearance specimen. The rounding changes no guard or label.
        target=Q(str(sqrt(float(1-ratio**2))))-Q(1,25)
        q=Request.create((ratio,1,Q(1,25)),(target,0,0),
                         stops=[[-13,13],[-170,170],[[-170,-90],[90,170]],
                                [-wrist,wrist],[-wrist,wrist]],units="degrees")
        ray=[-1,0,0]
        proof=heading(q,ray)
        if proof["strict_status"]!=expected or not verify_heading(q,ray,proof):
            raise ValueError(f"independent cone limit control failed, {ratio=} {wrist=}")
        controls.append({"physical":q.as_dict(),"ray":ray,"proof":proof,"check":"cone aperture"})
    # These poles sit in the ordinary radial shell. The generic inverse
    # conservatively returns OPEN because it does not enumerate the axial-yaw
    # family. The cone theorem is uniform over that entire family.
    stops=[[-13,13],[-170,170],[[-170,-90],[90,170]],*WRIST]
    cases=(((0,0,0),(1,0,0),1,"NO"),((0,0,Q(23,25)),(0,0,-1),Q(1,25),"OPEN"),
           ((0,0,-Q(23,25)),(0,0,1),Q(1,25),"OPEN"),((Q(23,25),0,0),(-1,0,0),Q(1,25),"NO"))
    for point,ray,finger,expected in cases:
        q=Request.create((Q(1,8),1,finger),point,stops=stops,units="degrees")
        proof=heading(q,ray)
        if proof["strict_status"]!=expected or not verify_heading(q,ray,proof):
            raise ValueError("long forearm at an axial or zero-tip contact failed independent readback")
        controls.append({"physical":q.as_dict(),"ray":list(ray),"proof":proof,"check":"signed, zero or polar",
                         "analytic":"NO","directed_reference":expected})
    for scale in (Q(1,1000),Q(1000)):
        q=Request.create((scale*Q(1,8),scale,scale*Q(1,25)),(scale*Q(23,25),0,0),
                         stops=stops,units="degrees")
        ray=[-1,0,0]
        proof=heading(q,ray)
        if proof["strict_status"]!="NO" or not verify_heading(q,ray,proof):
            raise ValueError("centering and bend exclusion changed under positive rescaling")
        controls.append({"physical":q.as_dict(),"ray":ray,"proof":proof,"geometry_scale":str(scale)})
    q=Request.create((Q(16,9),Q(2,9),Q(1,25)),(Q(5,3),0,0),
                     stops=[[-13,13],[-170,170],BAND,*WRIST],units="degrees")
    reverse_disk=full_witness(q)
    r=sine(15)
    return {"critical_ratio":r.json(),"origin_and_margin_controls":controls,
            "equality":{"model":"a=b sin(15 degrees), p=(b cos(15 degrees)-c,0,0), d=(-1,0,0)",
                        "admitted_joint_degrees":[0,-90,105,0,165],
                        "result":"Exact FK attains the planar backward ray at the closed wrist stop, so the strict-empty rule abstains.",
                        "analytic_scope":"Choose b cos(15 degrees)>c>0 and elbow stops containing 105 degrees."},
            "reversed_positive":{"physical":q.as_dict(),"disk":reverse_disk},
            "mutated_profiles":"Non-centered angle calibration, different wrist limits, swapped links and eccentric or different axes require independent gates."}


def physical_pass(windows,out):
    R,margins=w_bounds()
    yaw,low,high=w_evidence(R)
    out.mkdir()
    fields=out/"fields"
    fields.mkdir()
    counts=Counter()
    for window in read_json(windows):
        if window["order"]!=list("xyz") or window["units"]!="model":
            raise ValueError("malformed physical lattice")
        a,b,c=map(Q,window["abc"])
        yaw_stop,shoulder,elbow,swivel,bend=window["stops"]
        if (a,b,c)==W and shoulder==[-170,170] and elbow==BAND and [swivel,bend]==WRIST:
            y=yaw_stop[1]
            if y>15 or y<=0 or yaw_stop!=[-y,y]:
                continue
            field=w_grid(window,R,y)
            group="W5"
        elif a>0 and b>0 and c>0 and a/b<sine(15).lo and [swivel,bend]==WRIST:
            field="N"*(len(window["axes"]["x"])*len(window["axes"]["y"])*len(window["axes"]["z"]))
            group="long-forearm"
        else:
            continue
        counts[group]+=len(field)
        write(fields/(window["id"]+".json"),seal({"id":window["id"],"physical":digest(window),
                                                 "classification":field,"status":dict(Counter(field))}))
    if dict(counts)!={"long-forearm":242822,"W5":646839}:
        raise ValueError("repeat registration control differs")
    record={"gate":"PASS","counts":dict(counts),"W5":{"outer_radius":R.json(),"margins":margins,
               **yaw,"directed_controls":checks_w5(R,low,high)},"long_forearm":cone_controls()}
    write(out/"scientific.json",seal(record))


def compare(windows,fields,parent,out):
    science=read_json(fields/"scientific.json")
    if not checked_seal(science) or science.get("gate")!="PASS":
        raise ValueError("compare requires a sealed successful physical derivation")
    registry={window["id"]:window for window in read_json(windows)}
    rows=[]
    for path in sorted((fields/"fields").glob("*.json")):
        current=read_json(path)
        if not checked_seal(current) or current["physical"]!=digest(registry[path.stem]):
            raise ValueError("independent field identity differs at post-score")
        old=read_json(parent/"evidence/spatial/final/data"/path.name)
        desired=old["fields"]["finite"]
        studied=current["classification"]
        if desired!=studied:
            first=next(i for i,(x,y) in enumerate(zip(desired,studied,strict=True)) if x!=y)
            raise ValueError(f"{path.stem} disagreement at {indexed_point(old,first)}")
        rows.append({"window":path.stem,"registration_count":len(studied),"grades":dict(Counter(studied))})
    if sum(row["registration_count"] for row in rows)!=889661:
        raise ValueError("post-seal comparison inventory changed")
    write(out,seal({"gate":"PASS","windows":rows,"compared_registrations":889661,"conflicts":0}))


def main():
    p=ArgumentParser(description=__doc__)
    modes=p.add_subparsers(dest="mode",required=True)
    for mode, names in (("derive",("windows","out")),("compare",("windows","fields","parent","out"))):
        action=modes.add_parser(mode)
        for name in names:
            action.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if a.mode=="derive":
        physical_pass(a.windows,a.out)
    else:
        compare(a.windows,a.fields,a.parent,a.out)


if __name__=="__main__":
    main()
