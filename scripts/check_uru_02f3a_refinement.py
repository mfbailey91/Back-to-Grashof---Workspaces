#!/usr/bin/env python3
"""Freeze a physical bank, solve without grades, then reopen and score separately."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full

BANKS = Counter({"public":20,"quarter-turn":20,"targeted-grid":16,"independent":8})


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,record):
    with path.open("xb") as stream:
        stream.write(encoded(record))


def roster(path):
    rows = read(path)
    if (Counter(row["bank"] for row in rows) != BANKS or len({row["id"] for row in rows}) != len(rows)
            or any(set(row) != {"id","bank","request"} or "heading" in row["request"] for row in rows)):
        raise ValueError("physical bank inventory invalid")
    return rows


def solve_row(row):
    q = physical_input(row["request"])
    start = perf_counter()
    base = full_pointing(q,FullPolicy(auto_refine=False))
    initial_seconds = perf_counter()-start
    start = perf_counter()
    result = full_pointing(q)
    total_seconds = perf_counter()-start
    cold = None
    if result["certificate"].get("predecessor"):
        cold = full_pointing(q,FullPolicy(cells=384,auto_refine=False))
    return {"id":row["id"],"initial":base,"final":result,"cold_384":cold,
            "timing_seconds":{"initial":initial_seconds,"refined_pipeline":total_seconds}}


def solve(args):
    rows = roster(args.physical)
    if not 1<=args.workers<=16:
        raise ValueError("workers outside expected bound")
    args.output.mkdir()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(solve_row,rows,chunksize=1))
    file = args.output/"candidates.json"
    write(file,results)
    write(args.output/"seal.json",{"physical_sha256":sha(args.physical),"candidate_sha256":sha(file),"rows":len(rows)})


def replay(row, candidate):
    q = physical_input(row["request"])
    initial,final,cold = (candidate[k] for k in ("initial","final","cold_384"))
    if not (verify_full(q,initial) and verify_full(q,final)):
        raise ValueError("pointwise proof did not reopen")
    p = final["certificate"]
    if cold is not None:
        if (not verify_full(q,cold) or cold["status"]!=final["status"]
                or any(cold["certificate"][k]!=p[k] for k in ("leaves","checked","area","visited","missing_ray"))
                or p["predecessor"]!=initial["certificate"]):
            raise ValueError("cold and cumulative partition disagree")
    elif p.get("predecessor") is not None:
        raise ValueError("missing cold 384 comparison")
    stats = {k:p.get(k) for k in ("visited","reused","newly_evaluated","unvisited","unresolved","cutoff")}
    return {"id":candidate["id"],"bank":row["bank"],"initial":initial["status"],"final":final["status"],
            "method":final["method"],"stats":stats,"timing_seconds":candidate["timing_seconds"]}


def score(args):
    physical,grading = roster(args.physical),read(args.expected)
    file = args.candidates/"candidates.json"
    candidates,seal = read(file),read(args.candidates/"seal.json")
    if seal != {"physical_sha256":sha(args.physical),"candidate_sha256":sha(file),"rows":len(physical)}:
        raise ValueError("candidate bytes were not sealed against this input bank")
    if set(grading)!={r["id"] for r in physical}:
        raise ValueError("expected bank IDs differ")
    results, disagreements = [],[]
    for row,candidate in zip(physical,candidates,strict=True):
        if row["id"]!=candidate["id"]:
            raise ValueError("candidate ordering changed")
        start = perf_counter()
        try:
            check = replay(row,candidate)
            check["verify_seconds"] = perf_counter()-start
            check["expected"] = grading[row["id"]]
            if check["final"] != check["expected"]:
                disagreements.append(row["id"])
            results.append(check)
        except (ArithmeticError,KeyError,TypeError,ValueError) as error:
            disagreements.append(row["id"])
            results.append({"id":row["id"],"bank":row["bank"],"error":str(error)})
    counts = {name:{grade:dict(Counter(r.get(grade,"ERROR") for r in results if r["bank"]==name))
                    for grade in ("initial","final")} for name in BANKS}
    packet = {"gate":"HELD" if disagreements else "PASS","counts":counts,"disagreements":disagreements,"rows":results}
    write(args.output,packet)
    print(json.dumps({k:v for k,v in packet.items() if k!="rows"}),flush=True)
    if disagreements:
        raise SystemExit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command",required=True)
    for cmd in ("solve","score"):
        a = sub.add_parser(cmd)
        a.add_argument("--physical",type=Path,required=True)
        a.add_argument("--output",type=Path,required=True)
        if cmd=="solve":
            a.add_argument("--workers",type=int,default=4)
        else:
            a.add_argument("--expected",type=Path,required=True)
            a.add_argument("--candidates",type=Path,required=True)
    args=p.parse_args()
    (solve if args.command=="solve" else score)(args)


if __name__=="__main__":
    main()
