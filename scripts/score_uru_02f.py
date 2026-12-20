#!/usr/bin/env python3
"""Check sealed 02F proof and witness records against their original requests."""
from __future__ import annotations

import argparse
import math
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path
from typing import Any

from run_uru_02f import read, request, write

from grashof_workspace.pointing_families.limited_a_position import position
from grashof_workspace.pointing_families.limits import LiftedIntervalSet, LockedAngle
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.predicates import analytical_rules
from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded


def require(ok: bool,message: str) -> None:
    if not ok:
        raise ValueError(message)


def rotation_product(abc: tuple[float,...],q: tuple[float,...]) -> tuple[tuple[float,...],tuple[float,...]]:
    basis=[[float(i==j) for j in range(3)] for i in range(3)]
    p=[0.]*3
    for i,axis in enumerate((2,1,1,2,1)):
        j,k=(axis+1)%3,(axis+2)%3
        c,s=math.cos(q[i]),math.sin(q[i])
        for row in basis:
            x,y=row[j],row[k]
            row[j],row[k]=c*x+s*y,c*y-s*x
        if i in (1,2,4):
            for row in range(3):
                p[row]+=abc[{1:0,2:1,4:2}[i]]*basis[row][0]
    return tuple(p),tuple(row[0] for row in basis)


def witness(q: Request,w: dict[str,Any]) -> None:
    raw=tuple(w["source"])
    require(len(raw)==5 and all(map(math.isfinite,raw)),"missing physical source angles")
    require(q.profile.admits_literal(raw),"physical stop violation")
    p,d=rotation_product(q.query.lengths,raw)
    f=fk("A",q.query.lengths,raw)
    error=max(math.dist(p,q.query.target),math.dist(f.position,q.query.target))/q.query.scale
    require(error<=1e-10 and max(w["fk_error"],w["independent_error"])<=1e-10,"invalid tip residual")
    require(math.dist(d,w["heading"])<=1e-10,"tool heading belongs to another pose")
    physical=[j.calibration_zero+j.calibration_sign*x for j,x in zip(q.profile.joints,raw,strict=True)]
    require(physical==w["physical"],"physical calibration mismatch")
    angles=[math.atan2(math.sin(x),math.cos(x)) for x in raw]
    for original,principal,turn in zip(raw,w["principal"],w["turns"],strict=True):
        require(type(turn) is int and abs(original-principal-turn*math.tau)<=1e-11,
                "literal whole-turn offset changed")
    require(all(abs(math.remainder(a-b,math.tau))<=1e-11 for a,b in zip(angles,w["principal"],strict=True)),
            "invalid principal angle")
    for p,joint,component in zip(physical,q.profile.joints,w["components"],strict=True):
        if isinstance(joint.domain,LiftedIntervalSet):
            require(type(component) is int and 0<=component<len(joint.domain.components)
                    and joint.domain.components[component].contains(p),"substituted physical component")
        elif isinstance(joint.domain,LockedAngle):
            require(component==0 and p==joint.domain.value,"substituted lock")
        else:
            require(component is None,"free axis has wrong component")
    v=w["principal"][-1]
    a=0 if q.query.lengths[2]==0 or v in (0.,math.pi,-math.pi) else (1 if v>0 else -1)
    b=0 if q.query.lengths[2]==0 or abs(v)==math.pi/2 else (1 if abs(v)<math.pi/2 else -1)
    require(w["assembly"]==a and w["wrist"]==b and w["branch"]==f"V{a:+d}/wrist{b:+d}",
            "substituted signed assembly")
    require(w["witness_id"]==digest((q.identity,raw,w["turns"],w["components"],w["branch"])),
            "substituted witness identity")


def exclusion(q: Request,d: dict[str,Any]) -> None:
    cert=d["certificate"]
    require(isinstance(cert,dict) and bool(cert),"missing exclusion proof")
    if d["method"]=="ideal_shell":
        lengths=q.query.exact_lengths
        p2=sum(x*x for x in q.query.exact_target)
        gap=(p2-sum(lengths)**2 if cert["side"]=="outer" else
             max(Fraction(0),2*max(lengths)-sum(lengths))**2-p2)
        require(cert["side"] in ("inner","outer") and gap>0 and str(gap)==cert["positive_squared_gap"],
                "wrong strict shell direction")
        return
    # Replay analytical leaf/range inventories deterministically from the
    # original request. Source rotations above are independent of this code.
    reconstructed=analytical_rules(q.query,q.profile,
                    degrees=q.physical_profile.source_degrees,names=(d["method"],))
    require(len(reconstructed)==1 and reconstructed[0].decision=="NO"
            and encoded(cert)==encoded(reconstructed[0].certificate),"unproved exclusion or missing event/box")


def verify(q: Request,row: dict[str,Any]) -> None:
    require(row["request_id"]==q.identity and row["profile_id"]==q.physical_profile.key,
            "request key has changed")
    require(row["requested_heading"]==q.as_dict()["requested_heading"],"unrelated heading changed")
    for lane in ("analytic","combined"):
        d=row[lane]
        require(d["status"] in {"YES","NO","OPEN","CONFLICT"},"invalid record enum")
        if d["status"]=="YES":
            witness(q,d["witness"])
        elif d["status"]=="NO":
            exclusion(q,d)
        elif d["status"]=="OPEN":
            require(bool(d["unresolved"]) and d["witness"] is None and d["certificate"] is None,
                    "invalid open record")
    if row["analytic"]["status"]!="OPEN":
        require(row["analytic"]==row["combined"],"decisive analytical result was replaced")


def score_row(arg: tuple[dict[str,Any],dict[str,Any],dict[str,Any]]) -> dict[str,Any]:
    source,actual,expected=arg
    if "invalid" in actual:
        return {"id":source["id"],"analytic":"INVALID","status":"INVALID","check":"INVALID",
                "bank":expected["bank"],"block":expected.get("block",0),"known":expected.get("known")}
    q=request(source)
    try:
        verify(q,actual)
        checked="VERIFIED"
    except (ValueError,TypeError,ArithmeticError,KeyError,IndexError) as error:
        checked=str(error)
    rec=actual["combined"]
    try:
        legacy=position(q.query.lengths,q.query.target,q.profile).decision
    except (ValueError,ArithmeticError):
        legacy="UNAVAILABLE"
    return {"id":source["id"],"key":q.identity,"analytic":actual["analytic"]["status"],
            "status":rec["status"],"method":rec["method"],"lane":rec["lane"],"check":checked,
            "bank":expected["bank"],"block":expected.get("block",0),"known":expected.get("known"),
            "02E":expected.get("02E"),"02C":legacy}


def score(input_path: Path,candidates: Path,expected_path: Path,output: Path,jobs: int,blind: bool) -> None:
    source,actual,expect=(read(input_path),read(candidates/"candidates.json"),read(expected_path))
    seal=read(candidates/"seal.json")
    require(digest(source)==seal["inputs_sha256"] and digest(actual)==seal["candidates_sha256"],"sealed bytes differ")
    require(source and len(source)==len(actual)==len(expect)==seal["rows"],"incomplete request inventory")
    require(len({row["id"] for row in source})==len(source),"duplicate input ID")
    require(all(a["id"]==b["id"]==c["id"] for a,b,c in zip(source,actual,expect,strict=True)),
            "mismatched ordered candidate IDs")
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        scored=list(pool.map(score_row,zip(source,actual,expect,strict=True),chunksize=12))
    if blind:
        require(len({r.get("key",r["id"]) for r in scored})==len(source),"heldout keys are not distinct")
    result={}
    short=[]
    for bank in sorted({r["bank"] for r in scored}):
        group=[r for r in scored if r["bank"]==bank]
        blocks={}
        for j in sorted({r["block"] for r in group}):
            rows=[r for r in group if r["block"]==j]
            blocks[j]={"total":len(rows),"decisive_verified":sum(r["status"] in {"YES","NO"} and r["check"]=="VERIFIED" for r in rows),
                "correct":sum(r["status"]==r["known"] and r["check"]=="VERIFIED" for r in rows)}
        result[bank]={"rows":len(group),"distinct":len({r.get("key",r["id"]) for r in group}),
                      "analytic":dict(Counter(r["analytic"] for r in group)),
                      "combined":dict(Counter(r["status"] for r in group)),
                      "02C":dict(Counter(r.get("02C","NOT_RUN") for r in group)),
                      "methods":dict(Counter(r.get("method","NOT_RUN") for r in group)),
                      "blocks":blocks,"known_wrong":[r["id"] for r in group if r["known"] and
                                r["status"] in {"YES","NO"} and r["known"]!=r["status"]],
                      "checked":dict(Counter(r["check"] for r in group)),
                      "02E_to_02F":dict(Counter(f"{r.get('02E')}→{r['status']}" for r in group))}
        if bank in {"known_yes","known_no"} and (
            sum(x["correct"] for x in blocks.values())<1014 or min(x["correct"] for x in blocks.values())<244
        ):
            short.append(bank)
        if bank=="unlabelled" and (
            sum(x["decisive_verified"] for x in blocks.values())<4056 or min(x["decisive_verified"] for x in blocks.values())<502
        ):
            short.append(bank)
    failures=[r for r in scored if r["check"]!="VERIFIED" or r["status"] in {"INVALID","CONFLICT"}
              or r["known"] and r["status"] in {"YES","NO"} and r["known"]!=r["status"]]
    write(output,{"schema":"uru.02f.score.v1","seal":seal,"status":"HELD" if failures or short else "PASS",
        "failed_thresholds":short,"invalid_or_wrong":failures,"groups":result,"rows":scored})
    print(output,flush=True)


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","candidates","expected","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--jobs",type=int,default=4)
    p.add_argument("--blind",action="store_true")
    a=p.parse_args()
    score(a.inputs,a.candidates,a.expected,a.output,a.jobs,a.blind)


if __name__=="__main__":
    main()
