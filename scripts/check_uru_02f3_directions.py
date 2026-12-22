#!/usr/bin/env python3
"""Seeded forward-kinematic falsification and exact direction proof export."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
import random
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f1.verify import rotation_product
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import SCHEMA


def forward_rows(seed, count):
    rng = random.Random(seed)
    for i in range(count):
        lengths = tuple(rng.uniform(lo,hi) for lo,hi in ((.45,2.25),(.6,1.8),(.1,.65)))
        angles_deg = [rng.uniform(-140,140),rng.uniform(-140,140),
                      rng.uniform(25,140)*rng.choice((-1,1)),
                      rng.uniform(-160,160),rng.uniform(-75,75)]
        source = tuple(math.radians(a) for a in angles_deg)
        p, ray = rotation_product(lengths,source)
        signs = tuple(rng.choice((-1,1)) for _ in source)
        offsets = tuple(rng.randint(-2,2)*360+rng.randint(-20,20) for _ in source)
        authored = [offset+sign*value for value,sign,offset in zip(angles_deg,signs,offsets,strict=True)]
        stops = [(center-3.,center+3.) for center in authored]
        if i % 3 == 0:
            stops[2] = tuple(sorted((stops[2],(authored[2]+75,authored[2]+85))))
        yield {"id":i,"lengths":lengths,"tip":p,"stops":stops,
               "signs":signs,"offsets":offsets,"ray":ray}


def controls():
    rays = ((1,0,0), {"schema":SCHEMA,"squares":["-9/64","0","55/64"]},
            {"schema":SCHEMA,"squares":["-9/64","0","-55/64"]}, ("9/41","-40/41",0))
    for alpha, sign, expected in ((15,1,("YES","NO","YES","YES")),
                                  (15,-1,("YES","YES","NO","YES")),
                                  (15,0,("YES","YES","YES","YES")),
                                  (14,0,("YES","YES","YES","NO"))):
        elbow = {1:((100,140),),-1:((-140,-100),),0:((-140,-100),(100,140))}[sign]
        for idx, (ray, want) in enumerate(zip(rays,expected,strict=True)):
            yield {"id":f"W5-{alpha}-{sign:+d}-{idx}","lengths":(1,1,"1/4"),"tip":(1,0,0),
                   "stops":((-alpha,alpha),(-170,170),elbow,(-165,165),(-165,165)),
                   "signs":(1,)*5,"offsets":(0,)*5,"ray":ray}, want


def evaluate(row):
    q = Request.create(tuple(row["lengths"]),tuple(row["tip"]),stops=row["stops"],
                       signs=tuple(row["signs"]),offsets=tuple(row["offsets"]))
    result = heading(q,row["ray"],probe_excluded=True)
    if not verify_heading(q,row["ray"],result):
        raise AssertionError(f"direction readback failed for {row['id']}")
    return result


def write(path, obj):
    with path.open("x") as stream:
        json.dump(obj,stream,indent=2)
        stream.write("\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--seed",type=int,default=26021903)
    p.add_argument("--rows",type=int,default=128)
    args = p.parse_args()
    if args.rows < 1:
        raise ValueError("forward bank must be nonempty")
    args.output.mkdir()
    bound = list(controls())
    forward = list(forward_rows(args.seed,args.rows))
    write(args.output/"physical.json",{"controls":[row for row,_ in bound],"seed":args.seed,"forward":forward})
    result = []
    for row, expected in bound:
        answer = evaluate(row)
        if answer["status"] != expected or answer["strict_status"] != expected:
            raise AssertionError(f"{row['id']} decided {answer['strict_status']} instead of {expected}")
        result.append({"id":row["id"],"confirmed":expected,"record":answer})
    write(args.output/"exact-proofs.json",result)
    readback = []
    for row in forward:
        answer = evaluate(row)
        if answer["status"] != "YES" or answer["witness"] is None:
            raise AssertionError(f"{row['id']} lacks forward realization: {answer['status']}")
        readback.append({"id":row["id"],"strict":answer["strict_status"],"witness":answer["witness"]})
    write(args.output/"forward-readback.json",readback)
    summary = {"gate":"PASS","exact_cases":len(result),"seed":args.seed,
               "forward_only_diagnostic":len(forward),"forward_grade_counts":dict(Counter(r["strict"] for r in readback))}
    write(args.output/"summary.json",summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
