#!/usr/bin/env python3
"""Re-open the archived 5C automatic policy independently of ray truth."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f5c import missing
from grashof_workspace.pointing_families.uru_02f5d.verify_discovery import verify_discovery, verify_exclusion
from uru_02f5b_spatial import checked_seal, read_json, seal, write
from uru_02f5c_disk import file_hash, open_sealed_shard, physical, policy, roster
from uru_02f5c_missing import validate


def check(entry):
    row,disk_record,missing_record=entry
    q=physical(row["request"])
    d,m=disk_record["packet"],missing_record["packet"]
    if q.identity!=row["physical_id"]:
        raise ValueError("physical roster changed while reopening discovery")
    if d["strict_status"]=="YES":
        if m!=missing.search(q,d):
            raise ValueError(f"{q.identity}: purported automatic work after positive disk")
        return "covered before automatic search"
    if not verify_discovery(q,d,m):
        valid=m["ray"] is not None and verify_exclusion(q,m["ray"],m["proof"])
        raise ValueError(f"{q.identity}: automatic provenance failed, standalone exclusion valid={valid}")
    return m["source"] or "no accepted proposal"


def verify(inputs,disk,missing_run,order,workers):
    jobs=roster(inputs,order)
    disk_policy=read_json(disk/"policy.json")
    m_policy=read_json(missing_run/"policy.json")
    disk_run=read_json(disk/"manifest.json")
    m_run=read_json(missing_run/"manifest.json")
    size=disk_policy["shard_size"]
    if (disk_policy!=policy(inputs,jobs,order,**disk_policy["policy"],size=size)
            or not all(checked_seal(record) for record in (m_policy,disk_run,m_run))
            or m_policy["order"]!=order or m_policy["disk"]!=disk_policy["sha256"]
            or m_policy["size"]!=size or m_policy["inputs"]!=file_hash(inputs)
            or disk_run["policy"]!=disk_policy["sha256"] or m_run["policy"]!=m_policy["sha256"]
            or m_run["disk_run"]!=disk_run["sha256"]
            or any(v["count"]!=len(jobs) for v in (m_policy,disk_run,m_run))):
        raise ValueError("wrong frozen physical receipt inventory")
    ds,ms=[],[]
    counts=Counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,offset in enumerate(range(0,len(jobs),size)):
            part=jobs[offset:offset+size]
            direct,tag=open_sealed_shard(disk,i,part,disk_policy)
            rays,other_tag=validate(missing_run,i,part,m_policy)
            ds.append(tag)
            ms.append(other_tag["sha256"])
            counts.update(pool.map(check,zip(part,direct,rays,strict=True),chunksize=6))
            if i%8==0 or offset+size>=len(jobs):
                print(order,offset+len(part),dict(counts),flush=True)
    if ds!=disk_run["shards"] or ms!=m_run["shards"]:
        raise ValueError("orphaned or duplicate frozen proposal shard")
    return seal({"schema":"uru.02f5d.discovery-replay.v1","order":order,"count":len(jobs),
                 "inputs":file_hash(inputs),"disk_run":disk_run["sha256"],"missing_run":m_run["sha256"],
                 "policy":m_policy["sha256"],"checked":counts,"gate":"PASS"})


def main():
    p=ArgumentParser(description=__doc__)
    for name in ("inputs","disk","missing","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--order",choices=("forward","reverse"),required=True)
    p.add_argument("--workers",type=int,default=4)
    args=p.parse_args()
    write(args.out,verify(args.inputs,args.disk,args.missing,args.order,args.workers))


if __name__=="__main__":
    main()
