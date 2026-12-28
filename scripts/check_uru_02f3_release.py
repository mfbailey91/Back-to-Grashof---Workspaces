#!/usr/bin/env python3
"""Seal pointwise candidates, then independently score the frozen physical study."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.full import full_pointing, verify_full


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("xb") as f:
        f.write(encoded(value))


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def inputs(path):
    rows = read(path)
    if not isinstance(rows,list) or len(rows)<30 or len({r["id"] for r in rows})!=len(rows):
        raise ValueError("release physical inventory incomplete or contains duplicate IDs")
    for r in rows:
        if not set(r)<={"id","request","azimuth","kind"} or r["kind"] not in {"point","clean-full","circle"}:
            raise ValueError("candidate input contains grading or unknown fields")
    return rows


def solve(args):
    out = args.output
    out.mkdir()
    pointwise = Pointwise()
    results, timing = [], []
    for row in inputs(args.inputs):
        started = time.perf_counter()
        request, kind = row["request"],row["kind"]
        if kind=="point":
            answer,_ = pointwise.point(request,False)
        elif kind=="clean-full":
            answer = full_pointing(physical_input(request))
        else:
            problem = physical_input(request)
            full = pointwise.full_record(problem)
            answer = {"full":full,"circle":circle(problem,row["azimuth"],full)}
        results.append({"id":row["id"],"record":answer})
        timing.append({"id":row["id"],"seconds":time.perf_counter()-started})
    write(out/"candidates.json",results)
    write(out/"timing.json",timing)
    write(out/"seal.json",{"input_sha256":sha(args.inputs),"candidate_sha256":sha(out/"candidates.json"),
                           "rows":len(results)})


def checked(row, record):
    req, kind = row["request"],row["kind"]
    if kind=="point":
        proof = reopen_point(req,record)
        dir = proof["heading"]
        return {"position":proof["position_evidence"]["status"],
                "heading":dir["strict_status"] if dir else None,"full":proof["full_pointing"]["status"],
                "realized":bool(dir and dir.get("witness"))}
    q = physical_input(req)
    if kind=="clean-full":
        if not verify_full(q,record):
            raise ValueError("clean full proof rejected")
        return {"full":record["status"]}
    if not verify_full(q,record["full"]):
        raise ValueError("attached full-pointing proof rejected")
    if not verify_circle(q,row["azimuth"],record["circle"],record["full"]):
        raise ValueError("checked circle proof rejected")
    return {"circle":record["circle"]["trace_status"],"contacts":len(record["circle"]["contacts"])}


def score(args):
    source = inputs(args.inputs)
    refs = read(args.expected)
    candidates = read(args.candidates/"candidates.json")
    seal = read(args.candidates/"seal.json")
    if not (sha(args.inputs)==seal["input_sha256"]==refs["physical_sha256"]
            and sha(args.candidates/"candidates.json")==seal["candidate_sha256"]
            and len(candidates)==len(refs["grades"])==seal["rows"]==len(source)):
        raise ValueError("release evidence differs from its sealed population")
    results,failures = [],[]
    for item,candidate in zip(source,candidates,strict=True):
        name = item["id"]
        if name!=candidate["id"] or name not in refs["grades"]:
            raise ValueError("release evidence has a changed case join")
        try:
            actual = checked(item,candidate["record"])
            wanted = refs["grades"][name]
            if any(actual.get(key)!=value for key,value in wanted.items()):
                failures.append(name)
            results.append({"id":name,"kind":item["kind"],"checked":actual,"expected":wanted})
        except (ArithmeticError, KeyError, TypeError, ValueError) as error:
            failures.append(name)
            results.append({"id":name,"error":str(error)})
    result = {"gate":"PASS" if not failures else "HELD","rows":len(results),"failures":failures,
              "point":sum(x["kind"]=="point" for x in source),"clean_full":sum(x["kind"]=="clean-full" for x in source),
              "circle":sum(x["kind"]=="circle" for x in source),"results":results}
    write(args.output,result)
    print(json.dumps({k:v for k,v in result.items() if k!="results"}))
    if failures:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="operation",required=True)
    for name,fields in (("solve",("inputs","output")),("score",("inputs","expected","candidates","output"))):
        command = actions.add_parser(name)
        for field in fields:
            command.add_argument("--"+field,type=Path,required=True)
    args = parser.parse_args()
    (solve if args.operation=="solve" else score)(args)


if __name__=="__main__":
    main()
