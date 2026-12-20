#!/usr/bin/env python3
"""Seal 48 exact holdouts, then separate B5 automatic and reference solves."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from fractions import Fraction as Q
import hashlib
from itertools import product
import json
from pathlib import Path
import random

from grashof_workspace.pointing_families.uru_02f._predicate_math import PI_LO, PI_HI, trig
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f3.rays import sqrt_value
from grashof_workspace.pointing_families.uru_02f5a.geometry import reopened, seal
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise

SEED=50205817
POLICY=FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)
SCHEMA="uru.02f5b.fresh-holdouts.v1"
RECORD="uru.02f5b.holdout-receipts.v1"
PROJECT=Path(__file__).resolve().parents[1]
ABC=(Q(2,3),Q(4,3),Q(1,5))
BASE=[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def solver():
    roots=PROJECT/"src/grashof_workspace/pointing_families"
    modules=[*(roots/"uru_02f3").glob("*.py"),*(roots/"uru_02f5a").glob("*.py"),
             *((roots/"uru_02f5b")/name for name in (
                 "dispatch.py","transverse.py","fixed_tip.py","fixed_tip_wire.py","verify_fixed_tip.py"))]
    return {str(path.relative_to(PROJECT)):sha(path) for path in sorted(modules)}


def write(path,value):
    with path.open("xb") as f:
        f.write(encoded(value))


def read(path):
    return json.loads(path.read_bytes())


def payload(row):
    if set(row)-{"id","abc","p","stops","angles"}:
        raise ValueError("holdout contains an unapproved field or a selected direction")
    return {key:value for key,value in row.items() if key!="id"}


def centre(v):
    return (v.lo+v.hi)/2


def freeze(output):
    randomizer=random.Random(SEED)
    a,b,c=ABC
    alpha_cos,alpha_sin=map(centre,trig(Q(13),True))
    outer=centre(sqrt_value(Q(4,3)))-c
    eps=Q(1,10**7)
    cases=[]
    classes=[]

    def add(kind,abc,p,stops=None,angles=None):
        row={"id":f"F{len(cases)+1:02d}","abc":list(map(str,abc)),"p":list(map(str,p)),
             "stops":BASE if stops is None else stops}
        if angles is not None:
            row["angles"]=angles
        Pointwise.problem(payload(row),False)
        cases.append(row)
        classes.append(kind)

    for swap,side,sign in product((False,True),(-1,1),(-1,1)):
        lengths=(b,a,c) if swap else (a,b,c)
        add("outer-world-boundary",lengths,(side*(outer+sign*eps),0,0))
    for swap,side,sign in product((False,True),(-1,1),(-1,1)):
        abs_y=Q(1,100)+randomizer.choice((Q(0),Q(1,10000)))
        x=(c+abs_y*alpha_cos)/alpha_sin
        add("off-axis-yaw-boundary",(b,a,c) if swap else (a,b,c),
            (side*(x+sign*eps),(-1 if swap else 1)*abs_y,0))
    for swap,side,sign in product((False,True),(-1,1),(-1,1)):
        alpha=13+sign*Q(1,10**6)
        add("angular-stop-perturbation",(b,a,c) if swap else (a,b,c),
            (side*c/alpha_sin,0,0),[[str(-alpha),str(alpha)],*BASE[1:]])
    for swap,side,sign in product((False,True),(-1,1),(-1,1)):
        scales=(Q(1,10),Q(5,9),Q(11,7),Q(10))
        factor=randomizer.choice(scales)
        lengths=(b,a,c) if swap else (a,b,c)
        # These nominate equal-bearing rays without rotating the base stops.
        add("linear-unit-rescaling",tuple(v*factor for v in lengths),
            (side*Q(91,100)*factor,sign*Q(1,2000)*factor,sign*Q(3,100)*factor))
    for swap,side,sign in product((False,True),(-1,1),(-1,1)):
        stops=[*BASE[:3],[-90,165],[-165,155]] if sign==1 else [*BASE[:3],[-165,90],[-155,165]]
        add("asymmetric-wrist", (b,a,c) if swap else (a,b,c),
            (side*Q(9,10),sign*Q(1,1000),sign*Q(1,25)),stops)
    for swap,side in product((False,True),(-1,1)):
        add("zero-horizontal-projection",(b,a,c) if swap else (a,b,c),(0,0,side*Q(91,100)))
    for swap,side in product((False,True),(-1,1)):
        if swap:
            offsets=[0,0,0,360,0]
            stops=[*BASE[:3],[195,525],BASE[4]]
            add("lifted-calibration",(b,a,c),(side*Q(92,100),0,0),stops,
                {"units":"degrees","signs":[1]*5,"offsets":offsets})
        else:
            # This is literal rational radian metadata. It is not treated as
            # an exactly equivalent degree contact: pi is irrational.
            def radians(term):
                return [radians(v) for v in term] if isinstance(term,list) else str(Q(term)*(PI_LO+PI_HI)/360)
            add("literal-radian-controls",(a,b,c),(side*Q(92,100),0,0),radians(BASE),
                {"units":"radians","signs":[1]*5,"offsets":[0]*5})
    if len(cases)!=48:
        raise ValueError("holdout roster changed")
    output.mkdir()
    write(output/"physical.json",cases)
    write(output/"freeze.json",seal({"schema":SCHEMA,"seed":SEED,"code":solver(),
                                    "physical":digest(cases),"classifications_excluded":True,
                                    "fixed_input_groups":classes,"plan_source":sha(Path(__file__))}))


def inputs(folder):
    physical=read(folder/"physical.json")
    meta=read(folder/"freeze.json")
    if (not reopened(meta) or meta["schema"]!=SCHEMA or meta["physical"]!=digest(physical)
            or meta["plan_source"]!=sha(Path(__file__)) or len(physical)!=48
            or len({row["id"] for row in physical})!=48):
        raise ValueError("physical registry or seed manifest did not reopen")
    if meta["code"]!=solver():
        raise ValueError("point solver source changed after the holdout freeze")
    for row in physical:
        Pointwise.problem(payload(row),False)
    return physical,meta


def automatic(row):
    raw=payload(row)
    record,_=Pointwise(coupled=True).point(raw,False)
    checked=reopen_point(raw,record,binary64=False)
    return {"id":row["id"],"physical_id":checked["request_id"],"record":checked}


def independent(row):
    raw=payload(row)
    _,q=Pointwise.problem(raw,False)
    cover=full_pointing(q,POLICY)
    if not verify_full(q,cover):
        raise ValueError("shortcuts-disabled cover did not reopen")
    checks=[]
    for ray in ([1,0,0],[-1,0,0],[0,0,1],[0,0,-1]):
        proof=heading(q,ray)
        if not verify_heading(q,ray,proof):
            raise ValueError("independent heading control did not reopen")
        checks.append({"ray":ray,"proof":proof})
    return {"id":row["id"],"physical_id":q.identity,"record":cover,"directions":checks}


def solve(folder,output,worker,workers):
    rows,meta=inputs(folder)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        packets=list(pool.map(worker,rows))
    write(output,seal({"schema":RECORD,"freeze":meta["sha256"],"mode":worker.__name__,
                       "cases":packets,"policy":asdict(POLICY) if worker is independent else None}))


def verify(folder,auto_path,other_path,out):
    rows,meta=inputs(folder)
    auto,other=read(auto_path),read(other_path)
    for packet,mode in ((auto,"automatic"),(other,"independent")):
        if (not reopened(packet) or packet["schema"]!=RECORD or packet["freeze"]!=meta["sha256"]
                or packet["mode"]!=mode or packet["policy"]!=(asdict(POLICY) if mode=="independent" else None)):
            raise ValueError("holdout receipt data or its work policy changed")
    records=[]
    for row,candidate,reference in zip(rows,auto["cases"],other["cases"],strict=True):
        raw=payload(row)
        _,q=Pointwise.problem(raw,False)
        for entry in (candidate,reference):
            if entry["id"]!=row["id"] or entry["physical_id"]!=q.identity:
                raise ValueError("holdout lost exact request identity or order")
        checked=reopen_point(raw,candidate["record"],binary64=False)
        cover=reference["record"]
        if not verify_full(q,cover) or cover["policy"]!=asdict(POLICY):
            raise ValueError("independent cover failed exact policy readback")
        if checked["heading"] is not None or any(x["kind"]=="selected" for x in checked["effective_full"]["claims"]):
            raise ValueError("selected direction contaminated automatic run")
        if any(not verify_heading(q,item["ray"],item["proof"]) for item in reference["directions"]):
            raise ValueError("held heading control failed")
        whole=checked["effective_full"]
        grade=whole["strict_status"]
        independent_grade=cover["strict_status"]
        corroboration=None
        if grade=="NO" and whole["missing_ray"] is not None:
            candidate_ray=heading(q,whole["missing_ray"])
            if not verify_heading(q,whole["missing_ray"],candidate_ray):
                raise ValueError("automatic blocker failed separate all-branch readback")
            corroboration=candidate_ray
        votes={grade,independent_grade}
        contradictory_direction=any(item["proof"]["strict_status"]=="NO" for item in reference["directions"])
        if "CONFLICT" in votes or {"YES","NO"}<=votes or grade=="YES" and contradictory_direction:
            state="CONFLICT"
        elif grade=="OPEN":
            state="AUTOMATIC_OPEN"
        elif independent_grade==grade:
            state="AGREES_WITH_REFERENCE_COVER"
        elif corroboration is not None and corroboration["strict_status"]=="NO":
            state="AGREES_WITH_ALL_BRANCH_RAY"
        else:
            state="REOPENED_AUTOMATIC_PROOF_REFERENCE_OPEN"
        records.append({"id":row["id"],"physical_id":q.identity,"input":raw,
                        "automatic":grade,"method":whole["base"]["method"],
                        "independent":independent_grade,"comparison":state,
                        "independent_visited":cover["certificate"]["visited"],
                        "strict_position":checked["position_evidence"]["strict_status"],
                        "matching_automatic_ray":corroboration})
    summary=Counter(record["automatic"] for record in records)
    comparison=Counter(record["comparison"] for record in records)
    report=seal({"schema":"uru.02f5b.holdout-readback.v1","freeze":meta["sha256"],
                 "gate":"HOLD" if comparison["CONFLICT"] else "PASS","automatic":summary,"comparison":comparison,
                 "strict_position":Counter(record["strict_position"] for record in records),
                 "independent_visited":sum(record["independent_visited"] for record in records),"records":records})
    write(out,report)
    print(json.dumps({"automatic":summary,"comparison":comparison,"independent_visited":report["independent_visited"]}))
    if report["gate"]=="HOLD":
        raise SystemExit(1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="mode",required=True)
    for name in ("freeze","reference","automatic","verify"):
        sub=commands.add_parser(name)
        sub.add_argument("--out",type=Path,required=True)
        if name!="freeze":
            sub.add_argument("--inputs",type=Path,required=True)
        if name in ("reference","automatic"):
            sub.add_argument("--workers",type=int,default=6)
        if name=="verify":
            sub.add_argument("--automatic",type=Path,required=True)
            sub.add_argument("--reference",type=Path,required=True)
    args=parser.parse_args()
    if args.mode=="freeze":
        freeze(args.out)
    elif args.mode=="verify":
        verify(args.inputs,args.automatic,args.reference,args.out)
    else:
        solve(args.inputs,args.out,independent if args.mode=="reference" else automatic,args.workers)


if __name__=="__main__":
    main()

