#!/usr/bin/env python3
"""Seal the released-J1 scientific roster for independent geometric readback."""

import argparse
import os
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
from random import Random
from tempfile import mkdtemp
from time import perf_counter

from grashof_workspace.pointing_families.lwr06k import free, model, screws
from grashof_workspace.pointing_families.lwr06k.grounded import heading
from grashof_workspace.pointing_families.uru_02g2 import records

STAGE = "06K.2"
SCHEMA = "pointing.06k2.free.v1"
SEED = 606201
PARENT = "f7f373a1b064485d344a2963a021eed326aa12b7"


def parent_identity(path):
    body = records.read(path)
    if (body["stage"], body["head_commit"], body["decision"]) != ("06K.1", PARENT, "PARTIAL"):
        raise ValueError("released J1 requires the verified grounded checkpoint")
    for member in body["evidence"]:
        if records.sha(records.member(path.parent, member["path"])) != member["sha256"]:
            raise ValueError("changed grounded evidence")
    packet = records.unseal(records.read(path.parent/"results/grounded/grounded.json"))
    if packet["physical_id"] != model.physical_id():
        raise ValueError("grounded and composed physical identities differ")
    return records.sha(path)


def request(tip, ray, tool):
    normalized, _ = heading(ray)
    return {"tip_mm":[str(Q(v)) for v in tip], "direction":[str(v) for v in normalized],
            "tool_mm":str(Q(tool))}


def roster():
    rows = []
    axes = ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))
    for c in model.TOOL_OFFSETS_MM:
        rows.extend(request((0,0,450),d,c) for d in axes)
    rows += [
        request((0,0,908),(0,0,1),118),
        request((0,0,Q("908.000000000001")),(0,0,1),118),
        request((0,0,0),(0,1,0),118),
        request((0,0,118),(0,0,1),118),
        request((-148,221,-514),(2,-1,4),40),
        request((148,-221,-514),(-2,1,4),40),
        request((0,0,450),(0,1,0),390),
        request((0,0,Q("4232517352395720607/8192000000000000")),(0,0,-1),0),
        request((Q(18000,401),0,Q(-179550,401)),(-40,0,399),40),
    ]
    random = Random(SEED)
    for _ in range(144):
        tip = [random.randrange(-760,761) for _ in range(3)]
        ray = [random.randrange(-30,31),random.randrange(-30,31),random.randrange(1,31)]
        rows.append(request(tip,ray,random.choice(model.TOOL_OFFSETS_MM)))
    for i in range(48):
        angles = [random.randrange(lo+1,hi) for lo,hi in model.STOPS_DEG]
        offset = model.TOOL_OFFSETS_MM[i%len(model.TOOL_OFFSETS_MM)]
        pose = screws.forward(angles,tool_mm=offset)
        rows.append(request(pose.tip,pose.direction,offset))
    return rows


def request_id(row):
    return records.digest({"physical_id":model.physical_id(),"frame":"world shoulder","request":row})


def build(directory, parent):
    started = perf_counter()
    rows = []
    for r in roster():
        result = free.solve(r["tip_mm"],r["direction"],tool_mm=r["tool_mm"])
        rows.append({"request_id":request_id(r),"request":r,"result":result})
    counts = dict(Counter(row["result"]["grade"] for row in rows))
    records.write(directory/"free.json",records.sealed(
        {"schema":SCHEMA,"stage":STAGE,"physical_id":model.physical_id(),
         "parent_sha256":parent,"rows":rows,"counts":counts},
    ))
    return {"counts":counts,"elapsed_s":perf_counter()-started}


def verify(directory, parent):
    from pointing_06k2_readback import check_rows

    body = records.unseal(records.read(directory/"free.json"))
    if (body.keys() != {"schema","stage","physical_id","parent_sha256","rows","counts"}
            or (body["schema"],body["stage"],body["physical_id"],body["parent_sha256"]) != (
                SCHEMA,STAGE,model.physical_id(),parent)):
        raise ValueError("released J1 evidence identity mismatch")
    expected = roster()
    if [(r["request_id"],r["request"]) for r in body["rows"]] != [(request_id(r),r) for r in expected]:
        raise ValueError("composed request roster changed")
    if body["counts"] != dict(Counter(row["result"]["grade"] for row in body["rows"])):
        raise ValueError("composed evidence counts changed")
    return check_rows(body["rows"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build","verify","resume"))
    parser.add_argument("--stage", choices=(STAGE,), required=True)
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    parent = parent_identity(args.parent_receipt)
    output = args.output
    if args.operation == "verify" or (args.operation == "resume" and output.is_dir()):
        print(records.encoded(verify(output,parent)).decode().strip())
        return
    output.parent.mkdir(parents=True,exist_ok=True)
    attempts = output.parent/"attempts"
    attempts.mkdir(exist_ok=True)
    with records.exclusive_run(output.parent):
        if output.exists():
            raise ValueError("composed output already exists")
        staging = Path(mkdtemp(prefix="free-",dir=attempts))
        summary = build(staging,parent)
        os.rename(staging,output)
    print(records.encoded(summary).decode().strip())


if __name__ == "__main__":
    main()
