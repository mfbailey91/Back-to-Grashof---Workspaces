#!/usr/bin/env python3
"""Reproduce the frozen unequal-link cube-cover trials and independent readback."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f3.cover import CoverPolicy, cover, verify_cover
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT/"configs/uru_02f3"


def write(path, data):
    with path.open("x") as out:
        json.dump(data,out,indent=2)
        out.write("\n")


def check(q, proof):
    if not verify_cover(q,proof):
        raise AssertionError("cover did not reopen")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    args.output.mkdir()
    names = ("heldout.json","heldout-positive.json","heldout-positive-second.json")
    frozen = {n:(CONFIG/n).read_bytes() for n in names}
    write(args.output/"physical-freeze.json", {n:hashlib.sha256(blob).hexdigest() for n,blob in frozen.items()})
    for n, blob in frozen.items():
        (args.output/n).write_bytes(blob)
    negative = json.loads(frozen[names[0]])
    positive = {name:json.loads(frozen[name]) for name in names[1:]}
    q = {tag:Request.create(tuple(row["abc"]),tuple(row["p"]),stops=row["stops"])
         for tag,row in {**negative,**positive}.items()}
    budgets = [(24,2),(64,4),(192,5)]
    previous = None
    summary = {"gate":"PASS","method":"rule-off closed cube cover","budgets":[],"trials":[]}
    for cells,depth in budgets:
        before = perf_counter()
        trial = cover(q[names[1]],CoverPolicy(cells,depth),previous=previous)
        solve_elapsed = perf_counter()-before
        check(q[names[1]],trial)
        write(args.output/f"cover-{cells}.json",trial)
        summary["budgets"].append({"cells":cells,"depth":depth,"status":trial["status"],
                                   "visited":trial["visited"],"reused":trial["reused"],
                                   "time_solver_seconds":solve_elapsed,"area":trial["area"]})
        previous = trial

    counter = iter([False]*11+[True])
    interrupted = cover(q[names[1]],CoverPolicy(192,5,mode="map"),interrupted=lambda:next(counter))
    check(q[names[1]],interrupted)
    write(args.output/"interrupted-cover.json",interrupted)
    if interrupted["status"]!="OPEN" or interrupted["cutoff"]!="interrupted":
        raise AssertionError("interruption fabricated a coverage verdict")

    rule_off = FullPolicy(192,5,use_family=False,use_obstructions=False)
    for tag in (*names[1:],"unequal-tight-bearing","unequal-asymmetric"):
        before = perf_counter()
        policy = FullPolicy(512,6,use_family=False,use_obstructions=False) if tag=="unequal-asymmetric" else rule_off
        result = full_pointing(q[tag],policy)
        elapsed = perf_counter()-before
        if not verify_full(q[tag],result):
            raise AssertionError(f"full proof did not reopen for {tag}")
        required = "YES" if tag in names[1:] else "NO"
        if result["status"]!=required:
            raise AssertionError(f"{tag} remains {result['status']}")
        write(args.output/(Path(tag).stem+"-full.json"),result)
        row = {"physical_case":tag,"status":result["status"],"method":result["method"],
               "time_solver_seconds":elapsed,"visited":result["certificate"]["visited"]}
        if required == "NO":
            exact_ray = result["missing_ray"]
            rejected = heading(q[tag],exact_ray)
            admitted = heading(q[tag],(1,0,0))
            if not (rejected["strict_status"]=="NO" and admitted["status"]=="YES" and admitted["witness"]
                    and verify_heading(q[tag],exact_ray,rejected) and verify_heading(q[tag],(1,0,0),admitted)):
                raise AssertionError("negative cover needs an exact missing ray and a legal pose at this tip")
            write(args.output/(tag+"-directions.json"),{"blocked":rejected,"admitted":admitted})
        summary["trials"].append(row)
    if summary["budgets"][-1]["status"]!="YES":
        raise AssertionError("resumed cover did not close the sphere")
    summary["initial_positive_prediction"] = {
        "physical_case":"unequal-asymmetric", "proposal":"YES", "checked":"NO",
        "excluded_exact_ray":["-1","-5/32","-3/32"],
    }
    write(args.output/"summary.json",summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
