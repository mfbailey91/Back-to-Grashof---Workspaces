#!/usr/bin/env python3
"""Seal 02F candidate decisions from unlabeled physical requests."""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.uru_02f.request import (
    FIVE_STOP_DEGREES,
    FamilyCache,
    Profile,
    Request,
    digest,
    encoded,
)
from grashof_workspace.pointing_families.uru_02f.solver import decide
from grashof_workspace.pointing_families.uru_02f.solver import enumerate as atlas_record


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def write(path: Path,data: Any) -> None:
    with path.open("xb") as f:
        f.write(encoded(data))


@lru_cache(maxsize=1024)
def decode_profile(stops: str, options: str) -> Profile:
    return Profile.create(json.loads(stops),**json.loads(options))


def request(row: dict[str,Any]) -> Request:
    if set(row)-{"id","abc","p","stops","angles","heading"}:
        raise ValueError("solver only accepts unlabeled physical requests")
    profile=decode_profile(encoded(row.get("stops",FIVE_STOP_DEGREES)).decode(),
                           encoded(row.get("angles",{})).decode())
    h=row.get("heading")
    return Request.from_profile(tuple(row["abc"]),tuple(row["p"]),profile,
                                heading=tuple(h) if h else None)


def solve(row: dict[str,Any]) -> dict[str,Any]:
    try:
        q=request(row)
    except (ValueError,TypeError,ArithmeticError) as error:
        return {"id":row["id"],"invalid":str(error)}
    return {"id":row["id"],"request_id":q.identity,**decide(q)}


def candidates(source: Path,output: Path,jobs: int) -> None:
    rows=read(source)
    if not rows or len({row["id"] for row in rows})!=len(rows):
        raise ValueError("empty or duplicate candidate source inventory")
    output.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter()
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        result=list(pool.map(solve,rows,chunksize=12))
    write(output/"candidates.json",result)
    write(output/"seal.json",{"schema":"uru.02f.sealed-candidates.v1",
          "inputs_sha256":digest(rows),"candidates_sha256":digest(result),"rows":len(rows)})
    write(output/"timing.json",{"workers":jobs,"wall_seconds":time.perf_counter()-start})
    print(output/"seal.json",flush=True)


def development(parent: Path,kit: Path,output: Path) -> None:
    from run_uru_02e import PROFILES, fresh_queries

    ev=parent/"evidence"
    make=[]
    refs=[]
    def add(row: dict[str,Any],bank: str,baseline: str | None=None,grade: str | None=None) -> None:
        make.append(row)
        refs.append({"id":row["id"],"bank":bank,"02E":baseline,"known":grade})
    for name in ("rotated","fresh-candidates"):
        for r in read(ev/name/"points.json")["rows"]:
            row=r["geometry"]
            add({"id":f"{name}/{row['id']}/{r['profile']}","abc":row["abc"],"p":row["p"],"stops":r["stops_deg"]},
                name,r["with_bounds"]["status"])
    old_mixed=read(ev/"mixed-bank/mixed-comparison.json")["records"]
    for r in old_mixed:
        a,s,p=json.loads(r["key"])
        add({"id":f"mixed/{r['index']}","abc":a,"p":p,"stops":s},"mixed",r["with_bound_position"])
    for row in read(kit/"contracts/known_cases.json")["cases"]:
        add({k:row[k] for k in ("id","abc","p","stops")},"known",grade=row["expected"])
    for row in read(kit/"contracts/additional_pins.json"):
        add({"id":f"extra/{row['id']}","abc":row["abc"],"p":row["p"],"stops":row["stops_deg"]},"extra")
    import hashlib
    import math
    import random

    from grashof_workspace.pointing_families.source import fk
    group_keys=sorted({json.dumps(json.loads(r["key"])[:2]) for r in old_mixed
                       if r["with_bound_position"]=="UNKNOWN"})
    sampler=random.Random(2026121802)
    for j,key in enumerate(group_keys):
        l,s=json.loads(key)
        for i in range(32):
            source=tuple(math.radians(sampler.uniform(*(stop or (-180,180)))) for stop in s)
            p=fk("A",tuple(l),source).position.tolist()
            add({"id":f"generated/{j}:{i}","abc":l,"p":p,"stops":s},"historical_generated",grade="YES")
    oldseed=hashlib.sha256(b"URU 02E review | new sample | 2026-12-18 | 1").hexdigest()
    _,rows=fresh_queries(oldseed)
    for r in rows:
        for key,stops in PROFILES.items():
            add({"id":f"second/{r['id']}/{key}","abc":r["abc"],"p":r["p"],"stops":stops},"second")
    output.mkdir(parents=True,exist_ok=False)
    write(output/"requests.json",make)
    write(output/"scorer-inputs.json",refs)


def inspect(source: Path,output: Path) -> None:
    authored=read(source)
    rows=[]
    for row in authored:
        q=request(row)
        d=atlas_record(q,collect=True)
        rows.append({"id":row["id"],"request":q.as_dict(),"forced_chart":d})
    write(output,rows)


def cache_check(source: Path,output: Path) -> None:
    raw=read(source)
    if not raw:
        raise ValueError("empty cache bank")
    rows=raw[:8]+raw[len(raw)//2:len(raw)//2+8]+raw[-8:]
    cache={}
    canonical={}
    for row in rows:
        p=request(row)
        c=FamilyCache.from_request(p)
        cache[c.key]=c.as_dict()
        canonical[row["id"]]=decide(p)
    for row in reversed(rows):
        p=request(row)
        c=FamilyCache.reopen(cache[FamilyCache.from_request(p).key])
        warm=decide(p,cache=c)
        if canonical[row["id"]]!=warm:
            raise ValueError("canonical cached outcome differs")
    write(output,{"status":"PASS","reloaded_mechanisms":len(cache),"queries":len(rows),
                  "canonical_cases":{k:digest(v) for k,v in canonical.items()},"cached_records":cache,
                  "a_priori_reuse":"calibrations, constant link terms and endpoint templates",
                  "per_pin":"target-dependent coefficients, event ordering and proof coverage"})


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_subparsers(dest="mode",required=True)
    run=modes.add_parser("solve")
    run.add_argument("--jobs",type=int,default=5)
    for mode in (run,modes.add_parser("inspect"),modes.add_parser("cache")):
        mode.add_argument("--inputs",type=Path,required=True)
        mode.add_argument("--output",type=Path,required=True)
    dev=modes.add_parser("development")
    for field in ("parent","kit","output"):
        dev.add_argument("--"+field,type=Path,required=True)
    a=p.parse_args()
    if a.mode=="solve":
        candidates(a.inputs,a.output,a.jobs)
    elif a.mode=="inspect":
        inspect(a.inputs,a.output)
    elif a.mode=="cache":
        cache_check(a.inputs,a.output)
    else:
        development(a.parent,a.kit,a.output)


if __name__=="__main__":
    main()
