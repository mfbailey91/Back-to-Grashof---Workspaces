#!/usr/bin/env python3
"""Seal the blind 5B inspections before checking selected rays and controls."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from fractions import Fraction as Q
import json
from pathlib import Path
import random

from check_uru_02f5a_inspections import direction_replay, payload
from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from grashof_workspace.pointing_families.uru_02f5b.transverse import proposals,verify as verify_tangent
from uru_02f5b_spatial import checked_seal,file_hash,read_json,seal,write,CODE,CODE_INPUTS

SCHEMA="uru.02f5b.blind-inspections.v1"
CONTROL=FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)
SEED=5020520


def physical_rows(rows):
    if not isinstance(rows,list) or not rows or len({r["id"] for r in rows})!=len(rows) or any(
            set(r)!={"id","abc","p","stops"} for r in rows):
        raise ValueError("expected unique cases without headings, grades or answer fields")
    for row in rows:
        Pointwise.problem(payload(row),False)
    return rows


def code_hash():
    paths=(*CODE_INPUTS,"scripts/check_uru_02f5b_directions.py",*tuple(
        p.relative_to(CODE).as_posix() for p in sorted((CODE/"src/grashof_workspace/pointing_families/uru_02f5b").glob("*.py"))))
    return digest({path:file_hash(CODE/path) for path in paths})


def blind(row,coupled):
    raw=payload(row)
    result,_=Pointwise(coupled=coupled).point(raw,False)
    return {"id":row["id"],"input":raw,"point":reopen_point(raw,result,binary64=False)}


def get_blind(path,rows):
    document=read_json(path)
    if (not checked_seal(document) or document["schema"]!=SCHEMA
            or document["physics"]!=digest(rows) or len(document["packets"])!=len(rows)):
        raise ValueError("altered automatic data or physical roster")
    for row,packet in zip(rows,document["packets"],strict=True):
        q=Pointwise.problem(payload(row),False)[1]
        result=reopen_point(payload(row),packet["point"],binary64=False)
        if (row["id"]!=packet["id"] or packet["input"]!=payload(row) or result["request_id"]!=q.identity
                or result["heading"] is not None or any(c["kind"]=="selected" for c in result["effective_full"]["claims"])):
            raise ValueError("manual contribution, altered or misplaced automatic receipt")
    return document


def run(rows,output,coupled,workers):
    rows=physical_rows(rows)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        saved=list(pool.map(blind,rows,[coupled]*len(rows)))
    report=seal({"schema":SCHEMA,"physics":digest(rows),"implementation":code_hash(),
                 "coupled":coupled,"packets":saved,
                 "counts":Counter(r["point"]["effective_full"]["strict_status"] for r in saved)})
    write(output,report)
    print(json.dumps(report["counts"],sort_keys=True))


def directed(args):
    rows=physical_rows(read_json(args.physical))
    data=get_blind(args.automatic,rows)
    rays=read_json(args.rays)
    reference=read_json(args.reference)
    if not [r["id"] for r in rows]==[r["id"] for r in rays]==[r["id"] for r in reference]:
        raise ValueError("separate selected-ray or grader roster changed")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        checks=list(pool.map(direction_replay,rows,data["packets"],rays,reference))
    actual=Counter(r["clean_grade"] for r in checks)
    effective=Counter(r["post_ray_grade"] for r in checks)
    total=sum(len(r["checks"]) for r in checks)
    if total!=148:
        raise ValueError("incorrect explicit heading roster")
    write(args.out,seal({"gate":"PASS","automatic":actual,"after_rays":effective,"explicit_headings":total,
                         "source":data["sha256"],"results":checks}))
    print(actual,effective,total)


def inspect_worker(row,packet,cover):
    request=payload(row)
    _,q=Pointwise.problem(request,False)
    full=packet["point"]["effective_full"]
    shown=full["base"]
    tangent=shown["certificate"] if shown["method"]=="transverse-ray-exclusion" else None
    if tangent is not None and not verify_tangent(q,tangent):
        raise ValueError("transverse proof failed independent reconstruction")
    checks=[]
    for name,ray in [("+X",[1,0,0]),*((f"tangent-{i}",ray) for i,ray in enumerate(proposals(q)))]:
        found=heading(q,ray)
        if not verify_heading(q,ray,found):
            raise ValueError("selected pose FK or exclusion did not reopen")
        checks.append({"name":name,"ray":ray,"proof":found})
    independent=full_pointing(q,CONTROL) if cover else None
    if independent is not None and not verify_full(q,independent):
        raise ValueError("independent shortcuts-disabled cover did not reopen")
    votes={full["strict_status"]}
    if independent is not None:
        votes.add(independent["strict_status"])
    if any(check["proof"]["strict_status"]=="NO" for check in checks):
        votes.add("NO")
    if {"YES","NO"}<=votes:
        state="CONFLICT"
    elif independent is None:
        state="VERIFIED_PROBE_READBACK"
    elif independent["strict_status"]=="OPEN" and full["strict_status"]=="NO":
        ray=full["missing_ray"]
        confirming=heading(q,ray) if ray is not None else None
        if confirming is not None and verify_heading(q,ray,confirming) and confirming["strict_status"]=="NO":
            checks.append({"name":"automatic-ray-independent-confirmation","ray":ray,"proof":confirming})
            state="AGREES"
        else:
            state="INCONCLUSIVE_REFERENCE"
    elif independent["strict_status"]!="OPEN" and independent["strict_status"]==full["strict_status"]:
        state="AGREES"
    else:
        state="OPEN" if full["strict_status"]=="OPEN" else "INCONCLUSIVE_REFERENCE"
    return {"id":row["id"],"physical_id":q.identity,"classification":full["strict_status"],
            "method":shown["method"],"scope":state,"observed_position":packet["point"]["position_evidence"],
            "separate_headings":checks,"independent_cover":independent,
            "input":request,"automatic":shown["sha256"]}


def inspect(args):
    rows=physical_rows(read_json(args.physical))
    data=get_blind(args.automatic,rows)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        checked=list(pool.map(inspect_worker,rows,data["packets"],[args.control]*len(rows)))
    conflicts=[row["id"] for row in checked if row["scope"]=="CONFLICT"]
    report=seal({"schema":"uru.02f5b.inspection-readback.v1","automatic":data["sha256"],
                 "gate":"HOLD" if conflicts else "PASS","controls":asdict(CONTROL) if args.control else None,
                 "grades":Counter(r["classification"] for r in checked),"comparison":Counter(r["scope"] for r in checked),
                 "conflicts":conflicts,"results":checked})
    write(args.out,report)
    print(report["grades"],report["comparison"],flush=True)
    if conflicts:
        raise SystemExit(1)


def freeze(args):
    inputs=physical_rows(read_json(args.physical))
    rng=random.Random(SEED)
    rows=[]
    for i in range(48):
        raw=inputs[(i*7)%len(inputs)]
        a,b,c=map(Q,raw["abc"])
        x,y,z=map(Q,raw["p"])
        t=Q(rng.choice((-11,-7,-3,0,4,8,13)),1000)
        u,v=(1-t*t)/(1+t*t),2*t/(1+t*t)
        scale=rng.choice((Q(1,10),Q(5,9),Q(1),Q(11,7),Q(10)))
        direction=1 if i%2 else -1
        shift=1+Q(rng.choice((-3,-1,0,1,3)),1000000)
        lengths=(b,a,c) if i%5==0 else (a,b,c)
        target=(direction*shift*(u*x-v*y),shift*(v*x+u*y),z*direction)
        if i%13==0:
            target=Q(0),Q(0),z+Q(1,50)
        stops=list(raw["stops"])
        if i%11==0:
            stops[3]=[-90,100]
        rows.append({"id":f"F{i+1:02d}","abc":[str(scale*length) for length in lengths],
                     "p":[str(scale*value) for value in target],"stops":stops})
    physical_rows(rows)
    args.out.mkdir()
    write(args.out/"physical.json",rows)
    write(args.out/"manifest.json",seal({"seed":SEED,"input":digest(rows),"code":code_hash(),
          "source":file_hash(args.physical),"operations":"exact reflection, radius shifts, bearing rotation, poles, rescaling, swaps and asymmetric wrist"}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for command in ("automatic","directed","inspect","freeze"):
        cmd=sub.add_parser(command)
        cmd.add_argument("--physical",type=Path,required=True)
        cmd.add_argument("--out",type=Path,required=True)
        if command!="freeze":
            cmd.add_argument("--workers",type=int,default=5)
        if command in ("inspect","directed"):
            cmd.add_argument("--automatic",type=Path,required=True)
        if command=="automatic":
            cmd.add_argument("--coupled",action="store_true")
        elif command=="inspect":
            cmd.add_argument("--control",action="store_true")
        elif command=="directed":
            cmd.add_argument("--rays",type=Path,required=True)
            cmd.add_argument("--reference",type=Path,required=True)
    args=parser.parse_args()
    if args.command=="automatic":
        run(read_json(args.physical),args.out,args.coupled,args.workers)
    else:
        globals()[args.command](args)


if __name__=="__main__":
    main()
