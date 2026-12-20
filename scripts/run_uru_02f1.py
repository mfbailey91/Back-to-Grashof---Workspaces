#!/usr/bin/env python3
"""Run sealed 02F1 positions or route a registered experiment."""
from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.cache import MechanismCache
from grashof_workspace.pointing_families.uru_02f1.request import Policy, physical_input
from grashof_workspace.pointing_families.uru_02f1.solver import decide

CACHE = MechanismCache()
ATLAS = {}


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("xb") as out:
        out.write(encoded(value))


def solve_one(row, options):
    try:
        request = physical_input(row)
    except (ValueError, TypeError, KeyError, ArithmeticError) as error:
        return {"id": row.get("id"), "status": "INVALID", "reason": str(error)}
    try:
        result = decide(request, policy=options, authored=row, cache=CACHE, atlas_cache=ATLAS)
    except (ValueError, ArithmeticError) as error:
        return {"id": row["id"], "status": "ERROR", "reason": str(error)}
    return {"id": row["id"], "receipt": result}


def solve_shard(item, *, options):
    index, rows = item
    return index, [solve_one(row, options) for row in rows]


def position_run(inputs, output, options, workers, *, resume=False, reverse=False, shard_size=32):
    rows = read(inputs)
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("empty or duplicate request inventory")
    groups = [(i, rows[start:start+shard_size])
              for i, start in enumerate(range(0, len(rows), shard_size))]
    registration = {"schema": "uru.02f1.run.v1", "rows": len(rows), "inputs_sha256": digest(rows),
                    "shard_size": shard_size, "policy": options.record(physical_input(rows[0]))["policy"]}
    if not resume:
        output.mkdir()
        save(output / "registration.json", registration)
        (output / "shards").mkdir()
    elif read(output / "registration.json") != registration:
        raise ValueError("resume inventory or policy differs")
    queued = []
    for i, group in groups:
        path = output / "shards" / f"{i:06d}.json"
        if not path.exists():
            queued.append((i, group))
            continue
        receipt = read(path)
        if (receipt["input_sha256"] != digest(group)
                or receipt["sha256"] != digest(receipt["records"])
                or [x["id"] for x in receipt["records"]] != [x["id"] for x in group]):
            raise ValueError(f"changed completed shard {i}")
    if reverse:
        queued.reverse()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, records in pool.map(partial(solve_shard, options=options), queued):
            path = output / "shards" / f"{i:06d}.json"
            partial_path = path.with_suffix(f".{os.getpid()}.partial")
            save(partial_path, {"input_sha256": digest(groups[i][1]), "sha256": digest(records), "records": records})
            os.replace(partial_path, path)
    candidates = [r for i, _ in groups for r in read(output / "shards" / f"{i:06d}.json")["records"]]
    seal = {**registration, "candidates_sha256": digest(candidates),
            "shards": {f"{i:06d}.json": read(output / "shards" / f"{i:06d}.json")["sha256"] for i, _ in groups}}
    for name, value in (("candidates.json", candidates), ("seal.json", seal)):
        path = output / name
        if path.exists():
            if read(path) != value:
                raise ValueError(f"sealed output differs: {name}")
        else:
            save(path, value)
    print(output / "seal.json", len(candidates), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    for cmd in ("regress", "pilot", "viewer", "freeze", "challenge"):
        sub = commands.add_parser(cmd)
        sub.add_argument("--output", type=Path, required=True)
        if cmd in {"regress", "pilot", "viewer", "challenge"}:
            sub.add_argument("--workers", type=int, default=6)
        if cmd == "regress":
            sub.add_argument("--inputs", type=Path, required=True)
            sub.add_argument("--force-atlas", action="store_true")
            sub.add_argument("--all-rules", action="store_true")
            sub.add_argument("--no-assistance", action="store_true")
            sub.add_argument("--resume", action="store_true")
            sub.add_argument("--reverse", action="store_true")
            sub.add_argument("--shard-size", type=int, default=32)
        if cmd in {"pilot", "viewer"}:
            sub.add_argument("--parent", type=Path, required=True)
            sub.add_argument("--resume", action="store_true")
        if cmd == "freeze":
            sub.add_argument("--contract", type=Path, required=True)
        if cmd == "challenge":
            sub.add_argument("--freeze", type=Path, required=True)
            sub.add_argument("--previous", type=Path, nargs="+", required=True)
    args = p.parse_args()
    if args.command == "regress":
        position_run(args.inputs, args.output,
                     Policy(not args.no_assistance, args.force_atlas, args.all_rules), args.workers,
                     resume=args.resume, reverse=args.reverse, shard_size=args.shard_size)
    elif args.command in {"pilot", "viewer"}:
        from sample_uru_02f1 import sample

        sample(args.parent, args.output, args.workers, pilot_only=args.command == "pilot", resume=args.resume)
    elif args.command == "freeze":
        from challenge_uru_02f1 import freeze

        freeze(args.contract, args.output)
    else:
        from challenge_uru_02f1 import challenge

        challenge(args.freeze, args.output, args.previous, args.workers)


if __name__ == "__main__":
    main()
