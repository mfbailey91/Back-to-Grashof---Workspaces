#!/usr/bin/env python3
"""Build and independently reopen the fixed-J1 scientific request roster."""

import argparse
import os
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
from random import Random
from tempfile import mkdtemp
from time import perf_counter

from grashof_workspace.pointing_families.lwr06k import grounded, model
from grashof_workspace.pointing_families.uru_02g2 import records

STAGE = "06K.1"
SCHEMA = "pointing.06k1.grounded.v1"
SEED = 604611
PARENT = "9f0611b3ae8114eeb62c36350535c822761ae913"


def parent_identity(path):
    body = records.read(path)
    if (body["stage"], body["head_commit"], body["decision"]) != ("06K.0", PARENT, "PARTIAL"):
        raise ValueError("fixed J1 requires the admitted KUKA source checkpoint")
    for member in body["evidence"]:
        if records.sha(records.member(path.parent, member["path"])) != member["sha256"]:
            raise ValueError("changed source admission evidence")
    source = records.unseal(records.read(path.parent/"models/kuka-source.json"))
    if source["physical_id"] != model.physical_id():
        raise ValueError("source admission physical identity differs")
    return records.sha(path)


def request(tip, ray, prefix, tool):
    normalized, _ = grounded.heading(ray)
    return {"tip_mm":[str(Q(v)) for v in tip], "direction":[str(v) for v in normalized],
            "q1_deg":str(Q(prefix)), "tool_mm":str(Q(tool))}


def roster():
    rows = []
    for prefix in (-170, 0, 37, 170):
        for tip, ray, tool in (
            ((0,0,908), (0,0,1), 118),
            ((0,0,Q("908.000000000001")), (0,0,1), 118),
            ((0,450,0), (0,0,1), 0),
            ((0,118,0), (0,1,0), 118),
            ((390,60,20), (1,0,0), 0),
            ((390,60,20), (0,0,1), 0),
            ((-390,60,20), (-1,0,0), 0),
            ((0,0,520), (0,0,-1), 0),
            ((0,0,500), (0,0,-1), 0),
            ((0,0,500), (0,0,1), 0),
            ((0,0,Q("4232517352395720607/8192000000000000")), (0,0,-1), 0),
        ):
            rows.append(request(tip, ray, prefix, tool))
    random = Random(SEED)
    for _ in range(128):
        tip = tuple(random.randrange(low, hi) for low, hi in ((-700,701),(-350,351),(-750,751)))
        ray = (random.randrange(-60,61), random.randrange(-60,61), random.randrange(1,61))
        rows.append(request(tip, ray, random.choice((-170,0,37,170)), random.choice(model.TOOL_OFFSETS_MM)))
    return rows


def request_id(value):
    return records.digest({"physical_id": model.physical_id(), "frame":"prefix-local", "request":value})


def solve(request):
    return grounded.solve(
        request["tip_mm"], request["direction"],
        q1_deg=request["q1_deg"], tool_mm=request["tool_mm"],
    )


def produce(staging, parent_sha):
    requests = roster()
    rows = [{"request":r, "request_id":request_id(r), "result":solve(r)} for r in requests]
    counts = dict(Counter(row["result"]["grade"] for row in rows))
    packet = records.sealed({"schema":SCHEMA,"stage":STAGE,"physical_id":model.physical_id(),
                             "parent_sha256":parent_sha,"rows":rows,"counts":counts})
    records.write(staging/"grounded.json", packet)
    return counts


def verify(directory, parent_sha):
    from pointing_06k1_readback import check_rows

    body = records.unseal(records.read(directory/"grounded.json"))
    if (body.keys() != {"schema","stage","physical_id","parent_sha256","rows","counts"}
            or (body["schema"],body["stage"],body["physical_id"],body["parent_sha256"]) != (
                SCHEMA,STAGE,model.physical_id(),parent_sha)):
        raise ValueError("grounded evidence identity mismatch")
    expected = roster()
    if [(r["request_id"],r["request"]) for r in body["rows"]] != [(request_id(r),r) for r in expected]:
        raise ValueError("grounded request roster changed")
    if body["counts"] != dict(Counter(row["result"]["grade"] for row in body["rows"])):
        raise ValueError("grounded evidence counts changed")
    return check_rows(body["rows"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build","verify","resume"))
    parser.add_argument("--stage", choices=(STAGE,), required=True)
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    parent_sha = parent_identity(args.parent_receipt)
    output = args.output
    if args.operation == "verify" or (args.operation == "resume" and output.is_dir()):
        print(records.encoded(verify(output,parent_sha)).decode().strip())
        return
    output.parent.mkdir(parents=True,exist_ok=True)
    attempts = output.parent/"attempts"
    attempts.mkdir(exist_ok=True)
    started = perf_counter()
    with records.exclusive_run(output.parent):
        if output.exists():
            raise ValueError("grounded output already exists")
        staging = Path(mkdtemp(prefix="grounded-",dir=attempts))
        counts = produce(staging,parent_sha)
        os.rename(staging,output)
    print(records.encoded({"counts":counts,"elapsed_s":perf_counter()-started}).decode().strip())


if __name__ == "__main__":
    main()
