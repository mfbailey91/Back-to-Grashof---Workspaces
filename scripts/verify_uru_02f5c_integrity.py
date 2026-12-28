#!/usr/bin/env python3
"""Rebuild inherited publication records from literal, ordered packet shards."""
import argparse
from collections import Counter
from fractions import Fraction
from pathlib import Path

from check_uru_02f5b_holdouts import inputs as legacy_inputs, payload, verify as legacy_replay
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import verify_heading
from uru_02f5b_spatial import (bundle_policy, checked_seal, read_json, seal, stage_read, validate_chunk, write)

CARDINAL = {(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)}


def cardinal(q, directions):
    if (not isinstance(directions, list) or len(directions) != len(CARDINAL) or
            any(set(row) != {"ray", "proof"} or type(row["ray"]) is not list or len(row["ray"]) != 3
                or any(type(n) is not int for n in row["ray"]) for row in directions)):
        raise ValueError("exactly four signed direction controls are required")
    if {tuple(row["ray"]) for row in directions} != CARDINAL:
        raise ValueError("signed direction roster changed")
    if not all(verify_heading(q, row["ray"], row["proof"]) for row in directions):
        raise ValueError("signed direction proof does not match the requested tip and ray")


def verify_legacy(folder, automatic, reference, out):
    rows, _ = legacy_inputs(folder)
    data = read_json(reference)
    if not checked_seal(data) or len(data["cases"]) != len(rows):
        raise ValueError("invalid legacy reference manifest or roster")
    for source, case in zip(rows, data["cases"], strict=True):
        q = physical_input(payload(source))
        if (source["id"], q.identity) != (case["id"], case["physical_id"]):
            raise ValueError("legacy signed control was moved to another tip")
        cardinal(q, case["directions"])
    legacy_replay(folder, automatic, reference, out)
    print(f"Reopened {len(rows) * 4} signed heading controls.")


def reconstruct_row(packet_row, phase, index):
    packet = packet_row["packet"]
    body = {
        "physical_id": packet_row["physical_id"],
        "grade": "ABSTAIN" if packet is None else packet["strict_status"],
        "method": None if packet is None else packet["method"],
        "proof": None if packet is None else packet["sha256"],
        "seconds": packet_row["seconds"], "shard": index,
        "reason": packet["reason"] if phase == "b4" else None,
        "visited": 0,
    }
    if type(body["seconds"]) not in (float, int) or not 0 <= body["seconds"] < float("inf"):
        raise ValueError("changed measured cost")
    if packet is not None:
        if not checked_seal(packet) or packet["physical_id"] != body["physical_id"]:
            raise ValueError("raw packet is invalid or bound to another physical ID")
        if phase == "b4" and isinstance(packet["certificate"], dict):
            body["visited"] = packet["certificate"].get("visited", 0)
    return body


def ordered(phase, reverse, queue, stage, run_path, summary_path):
    qlist = list(reversed(queue)) if reverse else queue
    policy = read_json(run_path / "policy.json")
    size = policy["shard_size"]
    if policy != bundle_policy(run_path, stage, phase, reverse, qlist, size):
        raise ValueError("source, phase, policy, or actual run order changed")
    supplied = read_json(summary_path)
    reconstructed = []
    shards = []
    for i, offset in enumerate(range(0, len(qlist), size)):
        packets, meta = validate_chunk(run_path, i, qlist[offset:offset + size], policy)
        shards.append(meta["sha256"])
        reconstructed.extend(reconstruct_row(row, phase, i) for row in packets)
    counts = Counter(row["grade"] for row in reconstructed)
    run = seal({"policy": policy["sha256"], "scope": phase, "shards": shards, "count": len(qlist),
                "outcomes": counts})
    if run != read_json(run_path / "manifest.json"):
        raise ValueError("run manifest does not bind all raw shards")
    expected = seal({"schema": stage["schema"], "scope": phase, "run": run["sha256"],
                     "stage": stage["sha256"], "count": len(qlist), "rows": reconstructed,
                     "verified": True, "outcomes": counts})
    if expected != supplied:
        ids = [row["physical_id"] for row, given in zip(reconstructed, supplied.get("rows", []))
               if row != given]
        raise ValueError(f"readback differs from raw ordered {phase} packets at {ids[:3]}")
    return run["sha256"], {row["physical_id"]: {k: v for k, v in row.items() if k not in {"seconds", "shard"}}
                          for row in reconstructed}


def packet_chain(spatial_root, cold, out):
    stage, _, jobs = stage_read(spatial_root / "stage")
    result = {}
    for phase in ("b4", "b5"):
        queue = [job for job in jobs if job["baseline"] == "O"] if phase == "b4" else jobs
        ids = []
        facts = []
        for suffix in ("", "-reverse"):
            summary = spatial_root / f"readback-{phase}{suffix}" / "readback.json"
            run, rows = ordered(phase, bool(suffix), queue, stage,
                                spatial_root / f"packets-{phase}{suffix}", summary)
            ids.append(run)
            facts.append(rows)
            if not suffix and read_json(cold / f"parent-reopened-{phase}" / "readback.json") != read_json(summary):
                raise ValueError(f"{phase}: fresh geometric readback differs from archived forward")
        if ids[0] == ids[1] or facts[0] != facts[1]:
            raise ValueError(f"{phase}: cold opposite orders changed scientific evidence")
        result[phase] = {"independently_reopened_forward": ids[0],
                         "opposite_order_identical_packets": ids[1], "count": len(queue)}
    write(out, seal({"schema": "uru.02f5c.inherited-packet-chain.v1", "stage": stage["sha256"],
                     "runs": result}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="operation", required=True)
    for operation, names in (("holdouts", ("folder", "automatic", "reference", "out")),
                             ("chain", ("spatial_root", "cold", "out"))):
        command = sub.add_parser(operation)
        for name in names:
            command.add_argument("--" + name.replace("_", "-"), type=Path, required=True)
    args = vars(p.parse_args())
    command = args.pop("operation")
    (verify_legacy if command == "holdouts" else packet_chain)(**args)


if __name__ == "__main__":
    main()
