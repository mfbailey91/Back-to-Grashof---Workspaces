#!/usr/bin/env python3
"""Blind physical-only challenge runs, independent cardinal controls and sealed cold parity."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from time import perf_counter
import re
import subprocess

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from grashof_workspace.pointing_families.uru_02f5c import disk, missing, verify_disk

from uru_02f5c_disk import file_hash, read, read_rows, sealed, store_gzip, store_json


SCHEMA = "uru.02f5c.challenge.v1"
ROOT = Path(__file__).resolve().parents[1]
REFERENCE = FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,
                       use_probes=False,auto_refine=False)
DIRECTIONS = ((1,0,0),(-1,0,0),(0,0,1),(0,0,-1))
PHYSICAL = {"abc","p","stops"}
MODE_COUNT = {"retrospective":48,"fresh":96}


def run_source():
    base = ROOT/"src/grashof_workspace/pointing_families"
    # Bind the computational dependency graph independently of packaging, view
    # code, and later evidence. Radian angles and branch verification depend
    # on the older family modules as well as on the 5C producer.
    paths = [Path(__file__).resolve(),ROOT/"scripts/uru_02f5c_disk.py",
             *(p for p in base.rglob("*.py")
               if p.parent==base or p.parent.name.startswith("uru_02")
               and (p.parent.name!="uru_02f5c" or p.name in {
                   "disk.py","disk_geometry.py","verify_disk.py","missing.py","geometry.py"}))]
    return {p.relative_to(ROOT).as_posix():file_hash(p) for p in sorted(paths)}


def inputs(path, study):
    rows = read(path)
    if not isinstance(rows,list) or len(rows) != MODE_COUNT[study]:
        raise ValueError("physical input count or cohort changed")
    allowed = (PHYSICAL,PHYSICAL|{"angles"})
    if any(not isinstance(row,dict) or set(row) not in allowed for row in rows):
        raise ValueError("solver input includes a label, heading, grade or other unsupported field")
    keys = [query(row).identity for row in rows]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate physical challenge identity")
    return rows, keys


def query(row):
    return Pointwise.problem(row,False)[1]


def valid_seal(body):
    return isinstance(body,dict) and body.get("sha256") == digest({k:v for k,v in body.items() if k!="sha256"})


def frozen_policy():
    return {"disk":{"budget":disk.DEFAULT_BUDGET,"depth":disk.DEFAULT_DEPTH,"precision":disk.PRECISION},
            "missing":{"precisions":list(missing.PRECISIONS),"direction_limit":missing.MAX_EXACT,
                       "disk_refinement":missing.DISK_REFINEMENT,"grid":list(missing.GENERAL_GRID),
                       "retained_seeds":missing.GENERAL_SEEDS},
            "reference":asdict(REFERENCE),"headings":[list(x) for x in DIRECTIONS],
            "orders":["forward","reverse"],
            "grade_contract":"Only independently verified whole-direction covers or exact all-branch exclusions assign grades",
            "seed_policy":"Use the kit generator once, then audit physical overlap before any scoring"}


def freeze(args):
    current = subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    tree = subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD^{tree}"],text=True).strip()
    file_hashes = {key:file_hash(getattr(args,key)) for key in ("generator","acceptance","mutations")}
    store_json(args.out,sealed({"schema":SCHEMA,"type":"method-freeze","time_utc":datetime.now(timezone.utc).isoformat(),
        "git_checkpoint":current,"git_tree_at_freeze":tree,
        "source":run_source(),"design_files":file_hashes,"input_grammar":"exact p/abc/stops, optional literal angles",
        "policy":frozen_policy()}))


def checked_freeze(path):
    if path is None:
        raise ValueError("fresh challenge requires the pre-draw solver freeze")
    entry = read(path)
    if (not valid_seal(entry) or entry["type"] != "method-freeze" or
            entry["schema"] != SCHEMA or entry["source"] != run_source()
            or entry["policy"] != frozen_policy()):
        raise ValueError("method source changed after freeze")
    return file_hash(path)


def retrospective(args):
    roster = read(args.prior)
    if len(roster) != MODE_COUNT["retrospective"] or len({row["id"] for row in roster})!=len(roster):
        raise ValueError("retrospective roster changed")
    args.out.mkdir()
    physical = [{key:value for key,value in row.items() if key!="id"} for row in roster]
    store_json(args.out/"physical.json",physical)
    _,keys = inputs(args.out/"physical.json","retrospective")
    store_json(args.out/"identities.json",sealed({"schema":SCHEMA,"type":"retrospective-map",
                                               "original":file_hash(args.prior),
                                               "ids":dict(zip(keys,(row["id"] for row in roster),strict=True))}))


def _known_files(value):
    if isinstance(value,dict):
        if PHYSICAL <= value.keys():
            yield {key:value[key] for key in (*PHYSICAL,"angles") if key in value}
        for child in value.values():
            yield from _known_files(child)
    elif isinstance(value,list):
        for child in value:
            yield from _known_files(child)


def _geometry(q):
    return (tuple(q.query.exact_lengths),q.physical_profile.key)


def audit(args):
    freeze_id = checked_freeze(args.freeze)
    if read(args.freeze)["design_files"]["generator"] != file_hash(args.generator):
        raise ValueError("challenge generator differs from the frozen design")
    rows,ids = inputs(args.inputs,"fresh")
    labelling = read(args.draw_audit)
    if not (labelling.get("mode")=="post-freeze draw" and labelling["inputs_sha256"]==file_hash(args.inputs)
            and labelling["manifest_sha256"]==freeze_id and re.fullmatch(r"[a-f0-9]{32}",labelling["seed"])
            and len(labelling["strata"])==len(ids)
            and sorted(Counter(labelling["strata"]).values())==[16]*6):
        raise ValueError("draw seed, method freeze, audit or stratification differs")
    grids={}
    sources={}
    for window in read(args.windows):
        handle = _geometry(query({"abc":window["abc"],"p":["0","0","0"],"stops":window["stops"]}))
        grids.setdefault(handle,[]).append((window["id"],window["denominator"],
                                            tuple(set(window["axes"][axis]) for axis in "xyz")))
    for path in args.known:
        for known in _known_files(read(path)):
            # A malformed corpus cannot quietly reduce the overlap audit.
            ident=query(known).identity
            sources.setdefault(ident,set()).add(path.name)
    collisions=[]
    for i, raw in enumerate(rows):
        q=query(raw)
        contained=[name for name, denominator, axes in grids.get(_geometry(q),[])
                   if all(value*denominator in allowed
                          for value,allowed in zip(q.query.exact_target,axes,strict=True))]
        duplicates=sorted(sources.get(q.identity,()))
        if contained or duplicates:
            collisions.append({"physical_id":q.identity,"grids":contained,"controls":duplicates,
                               "stratum":labelling["strata"][i]})
    checked={"schema":SCHEMA,"type":"pre-score-overlap","freeze":freeze_id,"draw":file_hash(args.draw_audit),
             "physics":file_hash(args.inputs),"grid_file":file_hash(args.windows),
             "known":{str(path):file_hash(path) for path in args.known},
             "physical_identities":len(ids),"grid_windows":sum(map(len,grids.values())),
             "known_control_identities":len(sources),"strata":Counter(labelling["strata"]),
             "collisions":collisions,"admitted":not collisions}
    store_json(args.out,sealed(checked))
    print(len(ids),"fresh physical identities from",len(checked["strata"]),"strata, overlap",len(collisions),flush=True)
    if collisions:
        raise SystemExit(1)


def solve_candidate(raw):
    q=query(raw)
    start=perf_counter()
    positive=disk.produce(q)
    blocker=None if positive["strict_status"]=="YES" else missing.search(q,positive)
    grade=positive["strict_status"] if blocker is None else blocker["strict_status"]
    return {"physical_id":q.identity,"disk":positive,"missing":blocker,"grade":grade,"seconds":perf_counter()-start}


def solve_reference(raw):
    q=query(raw)
    start=perf_counter()
    packet=full_pointing(q,REFERENCE)
    controls=[{"ray":list(d),"proof":heading(q,d)} for d in DIRECTIONS]
    return {"physical_id":q.identity,"full":packet,"directions":controls,"seconds":perf_counter()-start}


def strategy(args):
    cohort = args.cohort
    if cohort=="retrospective":
        return None,None
    freeze_id=checked_freeze(args.freeze)
    if args.overlap is None:
        raise ValueError("fresh run requires nonoverlap audit from before scoring")
    admitted=read(args.overlap)
    if (not valid_seal(admitted) or admitted["schema"]!=SCHEMA or admitted["type"]!="pre-score-overlap"
            or admitted["freeze"]!=freeze_id or admitted["physics"]!=file_hash(args.inputs)
            or admitted["admitted"] is not True or admitted["collisions"] or admitted["physical_identities"]!=96):
        raise ValueError("fresh run must cite the original uncontaminated draw and its overlap audit")
    return freeze_id,file_hash(args.overlap)


def produce(args):
    # The worker gets only the physical input dictionary. It cannot read the
    # draw audit, strata, overlap copy, retrospective names, or score returns.
    rows,keys=inputs(args.inputs,args.cohort)
    freeze_id,overlap_id=strategy(args)
    if args.order=="reverse":
        rows,keys=rows[::-1],keys[::-1]
    worker=solve_reference if args.command=="reference" else solve_candidate
    settings={name:getattr(args,name) for name in ("command","cohort","order")}
    start=perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        packets=list(executor.map(worker,rows,chunksize=2))
    args.out.mkdir()
    stream=args.out/"packets.jsonl.gz"
    store_gzip(stream,packets)
    grades=Counter(packet["grade"] if args.command=="automatic" else packet["full"]["strict_status"]
                   for packet in packets)
    store_json(args.out/"manifest.json",sealed({"schema":SCHEMA,**settings,"physics":file_hash(args.inputs),
        "freeze":freeze_id,"overlap":overlap_id,"source":run_source(),"workers":args.workers,"rows":len(rows),
        "elapsed":perf_counter()-start,"sum_worker_seconds":sum(p["seconds"] for p in packets),
        "ids":digest(keys),"packets":file_hash(stream),"outcomes":grades}))
    print(args.command,args.order,dict(grades),flush=True)


def admitted(path,mode,order,keys,source,args, freeze_id,overlap_id):
    manifest=read(path/"manifest.json")
    stream=path/"packets.jsonl.gz"
    if (not valid_seal(manifest) or (manifest["schema"],manifest["command"],manifest["order"])!=(SCHEMA,mode,order)
            or manifest["cohort"]!=args.cohort or manifest["physics"]!=file_hash(args.inputs)
            or manifest["source"]!=source or manifest["ids"]!=digest(keys)
            or manifest["freeze"]!=freeze_id or manifest["overlap"]!=overlap_id
            or manifest["rows"]!=len(keys) or manifest["packets"]!=file_hash(stream)
            or manifest["workers"]<1):
        raise ValueError("challenge stream, source or cold order does not bind")
    rows=read_rows(stream)
    if ([entry["physical_id"] for entry in rows]!=keys
            or any(type(entry["seconds"]) not in (int,float) or entry["seconds"]<0 for entry in rows)):
        raise ValueError("challenge roster or runtime cost malformed")
    outcomes=Counter(entry["grade"] if mode=="automatic" else entry["full"]["strict_status"] for entry in rows)
    if outcomes!=manifest["outcomes"]:
        raise ValueError("challenge outcome count differs")
    return manifest,rows


def replay(work):
    raw,forward,reverse,external=work
    q=query(raw)
    both=[]
    for packet in (forward,reverse):
        positive,blocker=packet["disk"],packet["missing"]
        if (set(packet)!={"physical_id","disk","missing","grade","seconds"}
                or packet["physical_id"]!=q.identity or not verify_disk.verify(q,positive)):
            raise ValueError(f"{q.identity}: candidate disk failed independent re-opening")
        if blocker is None and positive["strict_status"]!="YES":
            raise ValueError(f"{q.identity}: absence of search is only valid for a closed disk")
        if blocker is not None and not missing.verify(q,positive,blocker):
            raise ValueError(f"{q.identity}: candidate automatic blocker failed independent re-opening")
        grade=positive["strict_status"] if blocker is None else blocker["strict_status"]
        if packet["grade"]!=grade:
            raise ValueError(f"{q.identity}: claimed automatic grade differs")
        both.append(grade)
    science=lambda packet:{k:v for k,v in packet.items() if k!="seconds"}
    if both[0]!=both[1] or science(forward)!=science(reverse):
        raise ValueError(f"{q.identity}: opposite cold order changed scientific evidence")
    if (set(external)!={"physical_id","full","directions","seconds"} or external["physical_id"]!=q.identity
            or not verify_full(q,external["full"]) or external["full"]["policy"]!=asdict(REFERENCE)):
        raise ValueError(f"{q.identity}: separate shortcuts-disabled control did not reopen")
    controls=external["directions"]
    if Counter(tuple(c["ray"]) for c in controls) != Counter(DIRECTIONS) or any(
            set(c)!={"ray","proof"} or not verify_heading(q,c["ray"],c["proof"]) for c in controls):
        raise ValueError(f"{q.identity}: signed cardinal roster or independent heading changed")
    excluded = any(item["proof"]["strict_status"]=="NO" for item in controls)
    admitted_position = any(item["proof"]["strict_status"]=="YES" for item in controls)
    other_grade=external["full"]["strict_status"]
    candidate=both[0]
    reproduced=None
    if candidate=="NO" and forward["missing"]["ray"] is not None:
        ray=forward["missing"]["ray"]
        reproduced=heading(q,ray)
        if reproduced["strict_status"]!="NO" or not verify_heading(q,ray,reproduced):
            raise ValueError(f"{q.identity}: independent redispatch failed the candidate blocked ray")
    conflict=(other_grade=="YES" and (excluded or candidate=="NO")
              or candidate=="YES" and (excluded or other_grade=="NO"))
    if conflict:
        comparison="CONFLICT"
    elif candidate=="OPEN":
        comparison="AUTOMATIC_OPEN"
    elif candidate==other_grade:
        comparison="AGREES_WITH_REFERENCE_COVER"
    elif candidate=="NO" and excluded:
        comparison="AGREES_WITH_SIGNED_CARDINAL_EXCLUSION"
    elif candidate=="NO" and reproduced is not None:
        comparison="REOPENED_AUTOMATIC_RAY_REFERENCE_OPEN"
    else:
        comparison="REOPENED_AUTOMATIC_PROOF_REFERENCE_OPEN"
    return {"physical_id":q.identity,"input":raw,"automatic":candidate,"reference_cover":other_grade,
            "reference_cardinal":{"no":excluded,"position_yes":admitted_position},
            "independent_direction_controls":len(controls),"comparison":comparison,
            "disk":forward["disk"]["sha256"],"disk_outcome":forward["disk"]["outcome"],
            "missing":None if forward["missing"] is None else forward["missing"]["sha256"],
            "missing_source":None if forward["missing"] is None else forward["missing"]["source"],
            "ray_independently_redispatched":None if reproduced is None else digest(reproduced),
            "reference_proof":external["full"]["sha256"],
            "reference_visited":external["full"]["certificate"]["visited"]}


def verify(args):
    rows,keys=inputs(args.inputs,args.cohort)
    freeze_id,overlap_id=strategy(args)
    source=run_source()
    forward,f=admitted(args.forward,"automatic","forward",keys,source,args,freeze_id,overlap_id)
    reverse,r=admitted(args.reverse,"automatic","reverse",keys[::-1],source,args,freeze_id,overlap_id)
    reference,s=admitted(args.reference,"reference","forward",keys,source,args,freeze_id,overlap_id)
    if forward["sha256"]==reverse["sha256"] or forward["ids"]==reverse["ids"]:
        raise ValueError("cold opposite traversal was not independently retained")
    start=perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        results=list(executor.map(replay,zip(rows,f,r[::-1],s,strict=True),chunksize=2))
    comparisons=Counter(row["comparison"] for row in results)
    report={"schema":SCHEMA,"type":"independent-replay","gate":"HOLD" if comparisons["CONFLICT"] else "PASS",
            "cohort":args.cohort,"physics":file_hash(args.inputs),"freeze":freeze_id,"overlap":overlap_id,
            "runs":[p["sha256"] for p in (forward,reverse,reference)],"rows":results,
            "automatic":Counter(row["automatic"] for row in results),
            "reference":Counter(row["reference_cover"] for row in results),
            "comparison":comparisons,"directions":sum(r["independent_direction_controls"] for r in results),
            "reference_visited":sum(r["reference_visited"] for r in results),"verify_elapsed":perf_counter()-start,
            "sums_of_worker_seconds":[p["sum_worker_seconds"] for p in (forward,reverse,reference)]}
    store_json(args.out,sealed(report))
    print(report["gate"],dict(report["automatic"]),dict(comparisons),report["directions"],flush=True)
    if report["gate"]=="HOLD":
        raise SystemExit(1)


def main():
    parser=ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="command",required=True)
    for name in ("freeze","retrospective","audit","automatic","reference","verify"):
        p=modes.add_parser(name)
        p.add_argument("--out",type=Path,required=True)
        if name=="freeze":
            for key in ("generator","acceptance","mutations"):
                p.add_argument("--"+key,type=Path,required=True)
        elif name=="retrospective":
            p.add_argument("--prior",type=Path,required=True)
        else:
            p.add_argument("--inputs",type=Path,required=True)
            p.add_argument("--freeze",type=Path)
            if name=="audit":
                p.add_argument("--draw-audit",type=Path,required=True)
                p.add_argument("--generator",type=Path,required=True)
                p.add_argument("--windows",type=Path,required=True)
                p.add_argument("--known",type=Path,nargs="+",required=True)
            else:
                p.add_argument("--overlap",type=Path)
                p.add_argument("--cohort",choices=MODE_COUNT,required=True)
                p.add_argument("--workers",type=int,default=6)
                if name=="verify":
                    for key in ("forward","reverse","reference"):
                        p.add_argument("--"+key,type=Path,required=True)
                else:
                    p.add_argument("--order",choices=("forward","reverse"),required=True)
    args=parser.parse_args()
    {"freeze":freeze,"retrospective":retrospective,"audit":audit,"automatic":produce,
     "reference":produce,"verify":verify}[args.command](args)


if __name__=="__main__":
    main()
