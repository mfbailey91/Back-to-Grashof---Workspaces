#!/usr/bin/env python3
"""Cold automatic exclusions from disk receipts, with independent exact readback."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter, sleep

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5c import missing
from uru_02f5c_disk import (file_hash, open_sealed_shard, paths, physical, policy as disk_policy,
                            read, read_rows, roster, sealed, store_gzip, store_json)


def worker(entry):
    row, evidence = entry
    q = physical(row["request"])
    if q.identity != row["physical_id"] or q.identity != evidence["physical_id"]:
        raise ValueError("disk proposal was moved to another exact physical request")
    began = perf_counter()
    packet = missing.search(q,evidence["packet"])
    return {"physical_id":q.identity,"packet":packet,"seconds":perf_counter()-began}


def replay(entry):
    row, evidence, result = entry
    q = physical(row["request"])
    if (set(result)!={"physical_id","packet","seconds"}
            or result["physical_id"]!=evidence["physical_id"] or result["physical_id"]!=q.identity
            or not 0 <= result["seconds"] < float("inf")
            or not missing.verify(q,evidence["packet"],result["packet"])):
        raise ValueError(f"{q.identity}: independent exclusion readback failed")
    return {"physical_id":q.identity,"grade":result["packet"]["strict_status"],
            "proof":result["packet"]["sha256"],"source":result["packet"]["source"],
            "ray":result["packet"]["ray"],"attempts":result["packet"]["attempts"]}


def seal_chunk(datafile, rows, strategy, i):
    return sealed({"shard":i,"policy":strategy["sha256"],"count":len(rows),"bytes":file_hash(datafile),
                   "queue":digest([row["physical_id"] for row in rows])})


def validate(out, i, jobs, strategy):
    file, receipt = paths(out,i)
    packets = read_rows(file)
    proof = read(receipt)
    if proof!=seal_chunk(file,packets,strategy,i) or [r["physical_id"] for r in packets]!=[
            r["physical_id"] for r in jobs]:
        raise ValueError(f"changed ordered evidence at shard {i}")
    return packets,proof


def run(args):
    disk = args.disk
    while not (disk/"policy.json").is_file():
        if not args.follow:
            raise ValueError("disk policy missing")
        sleep(1)
    settings = read(disk/"policy.json")
    jobs = roster(args.inputs,args.order)
    size = settings["shard_size"]
    if settings!=disk_policy(args.inputs,jobs,args.order,**settings["policy"],size=size):
        raise ValueError("wrong physical disk inputs or run order")
    strategy=sealed({"schema":"uru.02f5c.autonomous-stream.v1","order":args.order,
                     "inputs":file_hash(args.inputs),"disk":settings["sha256"],
                     "source":{p.name:file_hash(p) for p in (Path(__file__),Path(missing.__file__))},
                     "count":len(jobs),"size":size})
    out = args.run if args.action=="verify" else args.out
    if args.resume or args.action=="verify":
        if read(out/"policy.json")!=strategy:
            raise ValueError("autonomous run does not match exact method or roster")
    else:
        out.mkdir()
        store_json(out/"policy.json",strategy)
    counts,sources = Counter(),Counter()
    ledger = []
    reports = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for i,start in enumerate(range(0,len(jobs),size)):
            part=jobs[start:start+size]
            _, source_marker=paths(disk,i)
            while not source_marker.is_file():
                if not args.follow:
                    raise ValueError(f"missing sealed disk shard {i}")
                sleep(1)
            original,_=open_sealed_shard(disk,i,part,settings)
            target, marker = paths(out,i)
            if marker.exists() or args.action=="verify":
                packets, meta = validate(out,i,part,strategy)
            else:
                staging = target.with_suffix(".writing")
                for orphan in (target,staging):
                    if orphan.exists():
                        retained = orphan.with_suffix(".partial")
                        if retained.exists():
                            raise ValueError(f"repeated interrupted packet at {i}")
                        orphan.rename(retained)
                packets = list(pool.map(worker,zip(part,original,strict=True),chunksize=3))
                store_gzip(staging,packets)
                staging.rename(target)
                meta=seal_chunk(target,packets,strategy,i)
                store_json(marker,meta)
            if args.action=="verify":
                reports.extend(pool.map(replay,zip(part,original,packets,strict=True),chunksize=6))
            counts.update(row["packet"]["strict_status"] for row in packets)
            sources.update(row["packet"]["source"] or "-" for row in packets)
            ledger.append(meta["sha256"])
            if i%8==0 or start+len(part)==len(jobs):
                print(args.action,start+len(part),dict(counts),dict(sources),flush=True)
    summary=sealed({"schema":strategy["schema"],"policy":strategy["sha256"],"count":len(jobs),
                    "disk_run":read(disk/"manifest.json")["sha256"],"shards":ledger,
                    "grades":counts,"methods":sources})
    manifest = out/"manifest.json"
    if manifest.is_file() or args.action=="verify":
        if read(manifest)!=summary:
            raise ValueError("autonomous completed packet inventory changed")
    else:
        store_json(manifest,summary)
    if args.action=="verify":
        args.out.mkdir()
        data = args.out/"grades.jsonl.gz"
        store_gzip(data,reports)
        store_json(args.out/"manifest.json",sealed({"run":summary["sha256"],"readback":file_hash(data),
                  "count":len(reports),"order":args.order,"summary":summary}))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("solve","verify"))
    for item in ("inputs","disk","out","run"):
        cli.add_argument("--"+item,type=Path,required=item!="run")
    cli.add_argument("--order",choices=("forward","reverse"),required=True)
    cli.add_argument("--workers",type=int,default=5)
    cli.add_argument("--follow",action="store_true")
    cli.add_argument("--resume",action="store_true")
    args=cli.parse_args()
    if args.workers<1 or (args.action=="verify" and not args.run):
        cli.error("select a positive worker count and the run for readback")
    run(args)


if __name__=="__main__":
    main()
