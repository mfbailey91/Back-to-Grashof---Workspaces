#!/usr/bin/env python3
"""Run the centered disk pass from exact physical-only requests, then reopen it."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f.request import Profile, Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f5c import disk, disk_geometry, verify_disk


SCHEMA = "uru.02f5c.disk-stream.v1"
MODULES = (disk, disk_geometry, verify_disk)
ROOT = Path(__file__).resolve().parents[1]
ROW_KEYS = {"physical_id", "request", "destinations"}


def without_duplicates(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate key in evidence")
    return result


def parse(data):
    return json.loads(data, object_pairs_hook=without_duplicates,
                      parse_constant=lambda token: invalid(f"nonfinite JSON token {token}"))


def invalid(detail):
    raise ValueError(detail)


def read(path):
    return parse(path.read_bytes())


def read_rows(path):
    with gzip.open(path, "rt") as stream:
        return [parse(line) for line in stream]


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def sealed(info):
    return {**info, "sha256": digest(info)}


def store_json(path, info):
    with path.open("xb") as stream:
        stream.write(encoded(info))


def store_gzip(path, rows):
    with path.open("xb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as stream:
        for row in rows:
            stream.write(encoded(row))


@lru_cache(maxsize=256)
def physical_profile(record):
    return Profile.create(json.loads(record))


def physical(raw):
    if not isinstance(raw,dict) or set(raw) != {"abc","p","stops"}:
        raise ValueError("disk queue may contain only lengths, tip and physical stops")
    if not isinstance(raw["abc"],list) or not isinstance(raw["p"],list) or any(
            not isinstance(v,str) for v in raw["abc"]+raw["p"]):
        raise ValueError("use exact model length and tip fractions")
    return Request.from_profile(tuple(map(Fraction,raw["abc"])),tuple(map(Fraction,raw["p"])),
                                physical_profile(encoded(raw["stops"])))


def roster(path, order):
    rows = read_rows(path)
    identities, destinations = set(), set()
    for row in rows:
        if set(row) != ROW_KEYS:
            raise ValueError("missing physical request, source join or destination inventory")
        ident = row["physical_id"]
        if ident in identities or len(ident) != 64:
            raise ValueError(f"duplicated or malformed physical identity {ident}")
        identities.add(ident)
        if not row["destinations"]:
            raise ValueError(f"{ident}: no destination was retained")
        for grid, index in row["destinations"]:
            if not isinstance(grid,str) or type(index) is not int or index < 0 or (grid,index) in destinations:
                raise ValueError(f"{ident}: malformed or repeated destination")
            destinations.add((grid,index))
    if not rows or order not in ("forward","reverse"):
        raise ValueError("empty or unknown physical order")
    return rows if order == "forward" else rows[::-1]


def paths(out, i):
    return out/f"packets-{i:05d}.jsonl.gz", out/f"packets-{i:05d}.seal.json"


def policy(inputs, rows, order, budget, depth, size):
    code = (Path(__file__).resolve(), *(Path(module.__file__).resolve() for module in MODULES))
    return sealed({"schema": SCHEMA, "inputs": file_hash(inputs), "order": order,
                   "queue": digest([row["physical_id"] for row in rows]), "count":len(rows),
                   "method": "simultaneous-direction-disk", "policy":{"budget":budget,"depth":depth},
                   "source": {str(path.relative_to(ROOT)): file_hash(path) for path in code},
                   "shard_size":size})


def summarize(path, receipts, strategy, i):
    return sealed({"schema": SCHEMA, "shard": i, "policy_id": strategy["sha256"],
                   "bytes": file_hash(path), "queue": digest([r["physical_id"] for r in receipts]),
                   "count": len(receipts), "outcomes": Counter(x["packet"]["outcome"] for x in receipts)})


def open_sealed_shard(directory, i, jobs, strategy):
    path, marker = paths(directory, i)
    records = read_rows(path)
    if (read(marker) != summarize(path, records, strategy, i)
            or [r["physical_id"] for r in records] != [r["physical_id"] for r in jobs]):
        raise ValueError(f"changed packet bytes, sealed policy or physical order in shard {i}")
    return records, read(marker)["sha256"]


def compute(work):
    row, config = work
    q = physical(row["request"])
    if row["physical_id"] != q.identity:
        raise ValueError("physical identity does not reopen from solve input")
    start = perf_counter()
    packet = disk.produce(q, **config)
    return {"physical_id":q.identity, "packet":packet, "seconds":perf_counter()-start}


def verify_row(work):
    (source, row), settings = work
    q = physical(source["request"])
    packet = row["packet"]
    if (set(row) != {"physical_id","packet","seconds"} or
            not row["physical_id"] == source["physical_id"] == q.identity
            or type(row["seconds"]) not in (float,int) or row["seconds"] < 0
            or packet["policy"] != settings or not verify_disk.verify(q,packet)):
        raise ValueError(f"{q.identity}: direction disk evidence failed independent readback")
    return {"physical_id":q.identity,"grade":packet["strict_status"],"proof":packet["sha256"],
            "outcome":packet["outcome"],"visited":packet["visited"],
            "maximum_depth":packet["maximum_depth"]}


def solve(args):
    rows = roster(args.inputs, args.order)
    size = args.shard_size
    strategy = policy(args.inputs,rows,args.order,args.budget,args.depth,size)
    out = args.out
    if args.resume:
        if strategy != read(out/"policy.json"):
            raise ValueError("cached disk run has different inputs, order, methods or precision policy")
    else:
        out.mkdir()
        store_json(out/"policy.json", strategy)
    outcomes, seals = Counter(), []
    visits = 0
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for shard, start in enumerate(range(0,len(rows),size)):
            jobs = rows[start:start+size]
            path, marker = paths(out,shard)
            if marker.exists():
                packets, marker_id = open_sealed_shard(out,shard,jobs,strategy)
            else:
                staging = path.with_suffix(".writing")
                for candidate in (path,staging):
                    if candidate.exists():
                        abandoned = candidate.with_suffix(".partial")
                        if abandoned.exists():
                            raise ValueError(f"multiple interrupted files for shard {shard}")
                        candidate.rename(abandoned)
                packets = list(executor.map(compute,((job,strategy["policy"]) for job in jobs),chunksize=8))
                store_gzip(staging,packets)
                staging.rename(path)
                record = summarize(path,packets,strategy,shard)
                store_json(marker,record)
                marker_id = record["sha256"]
            outcomes.update(p["packet"]["outcome"] for p in packets)
            visits += sum(p["packet"]["visited"] for p in packets)
            seals.append(marker_id)
            if shard % 8 == 0 or start+size >= len(rows):
                print("solved",start+len(packets),dict(outcomes),flush=True)
    manifest = sealed({"schema":SCHEMA,"policy":strategy["sha256"],"shards":seals,
                       "count": len(rows), "outcomes":outcomes,"visits":visits})
    finished = out/"manifest.json"
    if finished.exists():
        if read(finished) != manifest:
            raise ValueError("completed disk result did not reopen")
    else:
        store_json(finished,manifest)


def verify(args):
    run = args.run
    strategy = read(run/"policy.json")
    rows = roster(args.inputs,args.order)
    size = strategy["shard_size"]
    if strategy != policy(args.inputs,rows,args.order,**strategy["policy"],size=size):
        raise ValueError("policy, source tree or exact physical roster differs")
    admitted = []
    outcomes, seals = Counter(), []
    visits = 0
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for shard, start in enumerate(range(0,len(rows),size)):
            jobs = rows[start:start+size]
            packets, marker_id = open_sealed_shard(run,shard,jobs,strategy)
            reports=executor.map(verify_row,((entry,strategy["policy"])
                                 for entry in zip(jobs,packets,strict=True)),chunksize=6)
            for item in reports:
                admitted.append(item)
                outcomes[item["outcome"]] += 1
                visits += item["visited"]
            seals.append(marker_id)
            if shard % 8 == 0 or start+size >= len(rows):
                print("reopened",len(admitted),dict(outcomes),flush=True)
    manifest = sealed({"schema":SCHEMA,"policy":strategy["sha256"],"shards":seals,
                       "count":len(rows),"outcomes":outcomes,"visits":visits})
    if read(run/"manifest.json") != manifest:
        raise ValueError("raw completed ordered stream differs")
    out = args.out
    out.mkdir()
    grade_stream = out/"grades.jsonl.gz"
    store_gzip(grade_stream,admitted)
    store_json(out/"manifest.json", sealed({"schema":SCHEMA,"run":manifest["sha256"],
               "policy":strategy["sha256"],"order":args.order,"readback":file_hash(grade_stream),
               "outcomes":outcomes,"count":len(rows),"visits":visits,
               "grades":Counter(item["grade"] for item in admitted)}))


def main():
    parser = ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    for name in ("solve","verify"):
        command = modes.add_parser(name)
        for field in ("inputs","out"):
            command.add_argument("--"+field,type=Path,required=True)
        command.add_argument("--workers",type=int,default=5)
        command.add_argument("--order",choices=("forward","reverse"),required=True)
        if name == "solve":
            command.add_argument("--budget",type=int,default=disk.DEFAULT_BUDGET)
            command.add_argument("--depth",type=int,default=disk.DEFAULT_DEPTH)
            command.add_argument("--shard-size",type=int,default=384)
            command.add_argument("--resume",action="store_true")
        else:
            command.add_argument("--run",type=Path,required=True)
    args = parser.parse_args()
    if args.workers < 1 or (args.mode == "solve" and args.shard_size < 1):
        parser.error("workers and shard size must be positive")
    (solve if args.mode == "solve" else verify)(args)


if __name__ == "__main__":
    main()
