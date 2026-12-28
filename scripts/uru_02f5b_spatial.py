#!/usr/bin/env python3
"""Regenerate and certify the 02F.5B fixed spatial roster before projection."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
from time import perf_counter

from build_uru_02f5a_atlas import grid_fields, loss, rational_point, registered
from grashof_workspace.pointing_families.uru_02f.request import Request,digest,encoded
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,verify_full
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise

SCHEMA="uru.02f5b.spatial.v1"
CODE=Path(__file__).resolve().parents[1]
METHOD_CODES={"transverse-ray-exclusion":"T","contact-ray-exclusion":"C","reversal-obstruction":"R",
              "missing-ray":"B","cube-exclusion":"B","cube-cover":"S","elbow-union":"S",
              "coupled-shoulder-wrist":"H","inherited-free-axes":"S","nominal-obstruction":"B"}
WINDOW_FIELDS={"id","profile","window","abc","units","stops","denominator","axes","order"}
CODE_INPUTS=("scripts/uru_02f5b_spatial.py","scripts/build_uru_02f5a_atlas.py",
             "src/grashof_workspace/pointing_families/uru_02f5a/contact.py",
             "src/grashof_workspace/pointing_families/uru_02f5b/dispatch.py",
             "src/grashof_workspace/pointing_families/uru_02f5b/transverse.py",
             "src/grashof_workspace/pointing_families/uru_02f3/full.py",
             "src/grashof_workspace/pointing_families/uru_02f3/cover.py",
             "src/grashof_workspace/pointing_families/uru_02f3/directions.py")
ENGINE=None
CACHE={}


def reject_duplicates(pairs):
    parsed={}
    for key,value in pairs:
        if key in parsed:
            raise ValueError(f"repeated JSON key {key}")
        parsed[key]=value
    return parsed


def read_json(path):
    return json.loads(path.read_bytes(),object_pairs_hook=reject_duplicates)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def seal(record):
    return {**record,"sha256":digest(record)}


def checked_seal(record):
    return isinstance(record,dict) and seal({k:v for k,v in record.items() if k!="sha256"})==record


def write(path,record):
    with path.open("xb") as out:
        out.write(encoded(record))


def physical(raw):
    # All original registered windows use literal model lengths and degree stops.
    key=encoded({k:raw[k] for k in ("abc","stops")})
    if key not in CACHE:
        lengths=tuple(map(Fraction,raw["abc"]))
        CACHE[key]=Request.create(lengths,(0,0,0),stops=raw["stops"],units="degrees").physical_profile
    return Request.from_profile(tuple(map(Fraction,raw["abc"])),tuple(map(Fraction,raw["p"])),CACHE[key])


def indexed_point(reg,index):
    p=[]
    for axis in reg["order"]:
        index,element=divmod(index,len(reg["axes"][axis]))
        p.append(reg["axes"][axis][element])
    if index:
        raise ValueError("flat index lies outside its registration")
    return [str(Fraction(v,reg["denominator"])) for v in p]


def physical_windows(path):
    rows=read_json(path)
    if not isinstance(rows,list) or not rows:
        raise ValueError("spatial windows must be a nonempty list")
    known=set()
    for reg in rows:
        if not isinstance(reg,dict) or set(reg)!=WINDOW_FIELDS or reg["id"] in known or (
                reg["id"]!=reg["profile"]+"-"+reg["window"]):
            raise ValueError("unrecognized or repeated spatial registration")
        baseline=registered({"id":reg["profile"],"abc":reg["abc"],"stops":reg["stops"]},reg["window"])
        if any(reg[key]!=baseline[key] for key in ("units","denominator","axes","order")):
            raise ValueError(f"{reg['id']}: lattice parameters differ from the registered formulas")
        known.add(reg["id"])
        physical({"abc":reg["abc"],"stops":reg["stops"],"p":[0,0,0]})
    return rows


def raw_window(reg):
    profile={"id":reg["profile"],"abc":reg["abc"],"stops":reg["stops"]}
    fields,_,stats,scope=grid_fields(profile,reg,[])
    return seal({"registration":reg,"fields":fields,"statistics":stats,"scope":scope})


def roster(windows):
    cohort={}
    stats=Counter()
    for grid in windows:
        reg=grid["registration"]
        for index,(free,finite) in enumerate(zip(grid["fields"]["free"],grid["fields"]["finite"],strict=True)):
            stats["registrations"]+=1
            if free!="Y":
                if free!="N" or finite!="N":
                    raise ValueError(f"{reg['id']}/{index}: unclear matched reference")
                stats["reference_excluded"]+=1
                continue
            stats["reference_positive"]+=1
            p=indexed_point(reg,index)
            raw={"abc":reg["abc"],"p":p,"stops":reg["stops"]}
            q=physical(raw)
            match=cohort.setdefault(q.identity,{"physical_id":q.identity,"request":raw,"baseline":finite,"destinations":[]})
            if match["request"]!=raw or match["baseline"]!=finite:
                raise ValueError(f"{reg['id']}/{index}: identical physical rows disagree")
            match["destinations"].append([reg["id"],index])
    stats["distinct_reference_positive"]=len(cohort)
    stats["unresolved_distinct"]=sum(row["baseline"]=="O" for row in cohort.values())
    stats["unresolved_registrations"]=sum(len(row["destinations"]) for row in cohort.values() if row["baseline"]=="O")
    return list(cohort.values()),stats


def stage(physical_file,out,workers):
    regs=physical_windows(physical_file)
    out.mkdir()
    write(out/"physical-windows.json",regs)
    (out/"regenerated").mkdir()
    windows=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(raw_window,regs):
            windows.append(result)
            name=result["registration"]["id"]
            write(out/"regenerated"/(name+".json"),result)
            print(name,result["statistics"]["centers"],flush=True)
    jobs,stats=roster(windows)
    write(out/"physical-roster.json",jobs)
    manifest=seal({"schema":SCHEMA,"physical_windows":file_hash(out/"physical-windows.json"),
                   "source_physical_bytes":file_hash(physical_file),"roster":file_hash(out/"physical-roster.json"),
                   "windows":{grid["registration"]["id"]:grid["sha256"] for grid in windows},
                   "statistics":stats,"format":"exact physical inputs and X-fastest destinations"})
    write(out/"manifest.json",manifest)
    print(stats,flush=True)


def stage_read(directory,recompute=False,workers=4):
    manifest=read_json(directory/"manifest.json")
    if not checked_seal(manifest) or manifest["schema"]!=SCHEMA:
        raise ValueError("wrong spatial stage seal")
    physical_file=directory/"physical-windows.json"
    roster_file=directory/"physical-roster.json"
    if file_hash(physical_file)!=manifest["physical_windows"] or file_hash(roster_file)!=manifest["roster"]:
        raise ValueError("spatial stage input or queue changed")
    regs=physical_windows(physical_file)
    grids=[]
    for reg in regs:
        grid=read_json(directory/"regenerated"/(reg["id"]+".json"))
        if (not checked_seal(grid) or grid["registration"]!=reg
                or grid["sha256"]!=manifest["windows"][reg["id"]]):
            raise ValueError(f"{reg['id']}: directed source fields changed")
        grids.append(grid)
    if len(grids)!=len(manifest["windows"]):
        raise ValueError("extra spatial registration")
    if recompute:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for given,replayed in zip(grids,pool.map(raw_window,regs),strict=True):
                if given!=replayed:
                    raise ValueError(f"{given['registration']['id']}: independently replayed shared proofs differ")
    jobs,stats=roster(grids)
    if jobs!=read_json(roster_file) or stats!=manifest["statistics"]:
        raise ValueError("destinations or distinct physical queue changed")
    return manifest,grids,jobs


def init_b4():
    global ENGINE
    ENGINE=Pointwise(coupled=False)


def packet4(job):
    start=perf_counter()
    q=physical(job["request"])
    packet=ENGINE.calculate_full(q)
    return {"physical_id":q.identity,"packet":packet,"seconds":perf_counter()-start}


def packet5(job):
    from grashof_workspace.pointing_families.uru_02f5b.fixed_tip import evaluate

    start=perf_counter()
    q=physical(job["request"])
    packet=evaluate(q)
    return {"physical_id":q.identity,"packet":packet,"seconds":perf_counter()-start}


def bundle_policy(root,stage,scope,reverse,jobs,size):
    bindings=list(CODE_INPUTS)
    if scope=="b5":
        bindings.extend("src/grashof_workspace/pointing_families/uru_02f5b/"+name
                        for name in ("fixed_tip.py","verify_fixed_tip.py"))
    return seal({"schema":SCHEMA,"stage":stage["sha256"],"scope":scope,"reverse":reverse,
                 "roster":digest([job["physical_id"] for job in jobs]),"count":len(jobs),"shard_size":size,
                 "fallback":asdict(FullPolicy()),"source":{name:file_hash(CODE/name) for name in bindings}})


def read_chunk(path):
    with gzip.open(path,"rt") as stream:
        return [json.loads(line,object_pairs_hook=reject_duplicates) for line in stream if line.strip()]


def shard_paths(out,index):
    name=f"{index:05d}"
    return out/(name+".jsonl.gz"),out/(name+".seal.json")


def validate_chunk(out,index,jobs,policy):
    packet,ledger=shard_paths(out,index)
    metadata=read_json(ledger)
    want={"policy":policy["sha256"],"index":index,"count":len(jobs),"compressed_sha256":file_hash(packet),
          "identities":digest([j["physical_id"] for j in jobs])}
    if metadata!=seal(want):
        raise ValueError(f"shard {index}: policy, proof bytes or destination roster changed")
    entries=read_chunk(packet)
    if [e["physical_id"] for e in entries]!=[j["physical_id"] for j in jobs]:
        raise ValueError(f"shard {index}: duplicate, missing or misordered request")
    return entries,metadata


def solve(stage_path,out,scope,reverse,workers,shard_size,resume):
    stage,_,jobs=stage_read(stage_path)
    jobs=([job for job in jobs if job["baseline"]=="O"] if scope=="b4" else jobs)
    if reverse:
        jobs.reverse()
    policy=bundle_policy(out,stage,scope,reverse,jobs,shard_size)
    header=out/"policy.json"
    if resume:
        if read_json(header)!=policy:
            raise ValueError("restart uses a different roster, policy or implementation")
    else:
        out.mkdir()
        write(header,policy)
    manifests=[]
    counts=Counter()
    tested=0
    fn=packet4 if scope=="b4" else packet5
    with ProcessPoolExecutor(max_workers=workers,initializer=init_b4 if scope=="b4" else None) as pool:
        for index,start in enumerate(range(0,len(jobs),shard_size)):
            pending=jobs[start:start+shard_size]
            target,marker=shard_paths(out,index)
            if marker.exists():
                results,metadata=validate_chunk(out,index,pending,policy)
            else:
                if target.exists():
                    # An interrupted write is retained for inspection and is never admitted.
                    recovery=target.with_suffix(".partial")
                    if recovery.exists():
                        raise ValueError(f"multiple incomplete copies of shard {index}")
                    target.rename(recovery)
                results=list(pool.map(fn,pending,chunksize=2))
                temp=target.with_suffix(".writing")
                if temp.exists():
                    abandoned=temp.with_suffix(".abandoned")
                    if abandoned.exists():
                        raise ValueError(f"multiple interrupted writes at shard {index}")
                    temp.rename(abandoned)
                with temp.open("xb") as file, gzip.GzipFile(filename="",fileobj=file,mode="wb",mtime=0) as stream:
                    for record in results:
                        stream.write(encoded(record))
                temp.rename(target)
                metadata=seal({"policy":policy["sha256"],"index":index,"count":len(pending),
                               "compressed_sha256":file_hash(target),"identities":digest([j["physical_id"] for j in pending])})
                write(marker,metadata)
            manifests.append(metadata["sha256"])
            counts.update(row["packet"]["strict_status"] if row["packet"] is not None else "ABSTAIN" for row in results)
            tested+=len(results)
            if index%5==0 or tested==len(jobs):
                print(scope,tested,len(jobs),counts,flush=True)
    finished=seal({"policy":policy["sha256"],"scope":scope,"shards":manifests,"count":tested,"outcomes":counts})
    done=out/"manifest.json"
    if done.exists():
        if read_json(done)!=finished:
            raise ValueError("completed solve inventory changed")
    else:
        write(done,finished)


def read_worker(task):
    out,idx,part,policy=task
    rows,manifest=validate_chunk(out,idx,part,policy)
    scope=policy["scope"]
    if scope=="b5":
        from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify
    facts=[]
    for job,row in zip(part,rows,strict=True):
        if set(row)!={"physical_id","packet","seconds"} or type(row["seconds"]) not in (float,int) or row["seconds"]<0:
            raise ValueError(f"{job['physical_id']}: malformed runtime evidence")
        q=physical(job["request"])
        packet=row["packet"]
        if q.identity!=job["physical_id"]:
            raise ValueError("independently reconstructed physical ID differs")
        if scope=="b4":
            if (not verify_full(q,packet) or packet["policy"]!=policy["fallback"]
                    or packet["method"]=="coupled-shoulder-wrist"):
                raise ValueError(f"{q.identity}: B4 point proof, phase or budget did not reopen")
        elif packet is not None and not verify(q,packet):
            raise ValueError(f"{q.identity}: coupled analytical proof did not reopen")
        proof=packet["certificate"] if scope=="b4" else None
        facts.append({"physical_id":q.identity,"grade":packet["strict_status"] if packet is not None else "ABSTAIN",
                      "method":packet["method"] if packet else None,"proof":packet["sha256"] if packet else None,
                      "reason":packet["reason"] if scope=="b4" else None,
                      "visited":(proof["visited"] if scope=="b4" and isinstance(proof,dict) and "visited" in proof else 0),
                      "seconds":row["seconds"],"shard":idx})
    return facts,manifest["sha256"]


def readback(stage_path,finished,out,scope,reverse,workers):
    stage,_,jobs=stage_read(stage_path)
    jobs=([job for job in jobs if job["baseline"]=="O"] if scope=="b4" else jobs)
    if reverse:
        jobs.reverse()
    metadata=read_json(finished/"policy.json")
    if metadata!=bundle_policy(finished,stage,scope,reverse,jobs,metadata["shard_size"]):
        raise ValueError("run policy, source or exact roster was changed")
    size=metadata["shard_size"]
    dockets=[(finished,idx,jobs[start:start+size],metadata) for idx,start in enumerate(range(0,len(jobs),size))]
    rows=[]
    manifests=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for facts,ident in pool.map(read_worker,dockets):
            rows.extend(facts)
            manifests.append(ident)
    ok=read_json(finished/"manifest.json")
    counts=Counter(row["grade"] for row in rows)
    if ok!=seal({"policy":metadata["sha256"],"scope":scope,"shards":manifests,"count":len(jobs),"outcomes":counts}):
        raise ValueError("missing or altered final proof inventory")
    record=seal({"schema":SCHEMA,"scope":scope,"run":ok["sha256"],"stage":stage["sha256"],
                 "count":len(rows),"rows":rows,"verified":True,"outcomes":counts})
    out.mkdir()
    write(out/"readback.json",record)
    print(scope,len(rows),counts,flush=True)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest="command",required=True)
    p=sub.add_parser("stage")
    p.add_argument("--windows",type=Path,required=True)
    for command in ("solve","verify"):
        p=sub.add_parser(command)
        p.add_argument("--stage",type=Path,required=True)
        p.add_argument("--scope",choices=("b4","b5"),required=True)
        p.add_argument("--reverse",action="store_true")
        if command=="solve":
            p.add_argument("--resume",action="store_true")
            p.add_argument("--shard-size",type=int,default=96)
        else:
            p.add_argument("--run",type=Path,required=True)
    for p in sub.choices.values():
        p.add_argument("--out",type=Path,required=True)
        p.add_argument("--workers",type=int,default=8)
    args=cli.parse_args()
    if args.workers<1:
        cli.error("worker count must be positive")
    if args.command=="stage":
        stage(args.windows,args.out,args.workers)
    elif args.command=="solve":
        if args.shard_size<1:
            cli.error("shard size must be positive")
        solve(args.stage,args.out,args.scope,args.reverse,args.workers,args.shard_size,args.resume)
    else:
        readback(args.stage,args.run,args.out,args.scope,args.reverse,args.workers)


if __name__=="__main__":
    main()
