#!/usr/bin/env python3
"""Separate the historical mixed bank into unlabeled input, replay and scoring."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import resource
import statistics
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02e.chart import ChartQuery
from grashof_workspace.pointing_families.uru_02e.lifts import independent_position
from grashof_workspace.pointing_families.uru_02e.periodic_bounds import supports_integer_bound
from grashof_workspace.pointing_families.uru_02e.region import find_position

DECISIONS={"YES","NO","UNKNOWN"}


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def write(path: Path,obj: Any) -> None:
    with path.open("x") as fp:
        json.dump(obj,fp,sort_keys=True,separators=(",",":"),allow_nan=False)
        fp.write("\n")


def sha(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh,"sha256").hexdigest()


def archive_rows(archive: dict[str,Any]) -> list[dict[str,Any]]:
    rows: list[dict[str,Any]]=archive["mixed"]["records"]
    if len(rows)!=archive["mixed"]["rows"] or len({r["key"] for r in rows})!=archive["mixed"]["distinct"]:
        raise ValueError("archived row count or distinct request count disagrees")
    if any(r["index"]!=i for i,r in enumerate(rows)) or any(r["position"] not in DECISIONS for r in rows):
        raise ValueError("unrecognized archived positional ledger")
    return rows


def extract(args: argparse.Namespace) -> None:
    rows=archive_rows(read(args.archive))
    write(args.output,{"schema":"uru.02e.mixed-unlabeled.v1","archive_sha256":sha(args.archive),
                       "rows":[{"index":r["index"],"key":r["key"]} for r in rows]})


def geometry(key: str) -> tuple[tuple[float,float,float],tuple[float,float,float],LimitProfile]:
    lengths,stops,target=json.loads(key)
    a,b,c=map(float,lengths)
    x,y,z=map(float,target)
    profile=LimitProfile.from_degrees(name="archived 02D2 mixed request",family="A",intervals=stops)
    return (a,b,c),(x,y,z),profile


def solve_one(args: tuple[str,int,int]) -> tuple[dict[str,Any],dict[str,Any]]:
    key,yaw_budget,bound_budget=args
    lengths,target,profile=geometry(key)
    query=ChartQuery(lengths,target)
    t0=time.perf_counter()
    chart=find_position(query,profile,yaw_budget=yaw_budget)
    t1=time.perf_counter()
    bounded=(find_position(query,profile,yaw_budget=yaw_budget,use_bounds=True,bound_budget=bound_budget)
             if chart.status=="UNKNOWN" and supports_integer_bound(profile) else chart)
    t2=time.perf_counter()
    result={"key":key,"chart":chart.as_dict(),"chart_plus_bound":bounded.as_dict()}
    return result,{"chart_seconds":t1-t0,"incremental_bound_seconds":t2-t1,
                   "worker_peak_rss_bytes_macos":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def solve(args: argparse.Namespace) -> None:
    bank=read(args.inputs)
    if bank["schema"]!="uru.02e.mixed-unlabeled.v1" or any(
        set(row)!={"index","key"} or row["index"]!=i for i,row in enumerate(bank["rows"])
    ):
        raise ValueError("expected an unlabeled indexed request bank")
    keys=list(dict.fromkeys(r["key"] for r in bank["rows"]))
    policy=read(args.policy)
    yaw_budget,bound_budget=policy["yaw_budget"],policy["bound_budget"]
    requests=[(key,yaw_budget,bound_budget) for key in keys]
    args.output.mkdir(parents=True,exist_ok=False)
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results=list(pool.map(solve_one,requests,chunksize=16))
    out=args.output/"candidates.json"
    write(out,{"schema":"uru.02e.mixed-candidates.v1","archive_sha256":bank["archive_sha256"],
               "inputs_sha256":sha(args.inputs),"policy_sha256":sha(args.policy),
               "budget":{"yaw":yaw_budget,"inherited_boxes":bound_budget},
               "unique":[d for d,_ in results]})
    write(args.output/"timing.json",{"workers":args.jobs,"rows":[m for _,m in results],
        "scope":"Distinct requests only. Repeated historical rows reuse their matching solved request."})
    write(args.output/"seal.json",{"rows":len(bank["rows"]),"distinct":len(keys),"candidate_sha256":sha(out)})


def historical_summary(rows: list[dict[str,Any]]) -> dict[str,dict[str,int]]:
    return {k:dict(Counter(r[k] for r in rows)) for k in ("old","default","withEvidence")}


def candidate_check(result: dict[str,Any],key: str) -> dict[str,Any]:
    lengths,target,profile=geometry(key)
    choice=result["chart_plus_bound"]
    check={"status":choice["status"],"reason":choice["reason"],"verified":None}
    if choice["status"]=="YES":
        witness=choice["witness"]
        q=tuple(witness["source"])
        pose=fk("A",lengths,q)
        errors=(math.dist(pose.position,target)/sum(lengths),
                math.dist(independent_position(lengths,q),target)/sum(lengths))
        valid=profile.admits_literal(q) and max(errors)<=1e-10
        check.update(verified=valid,errors=errors)
    return check


def audit_coverage_aid(row: dict[str,Any],replays: dict[int,dict[str,Any]]) -> dict[str,Any] | None:
    aid_index=row["missingFixtureIndex"]
    if aid_index is None:
        return None
    replay=replays[aid_index]
    if replay["identity"]!=row["key"] or not replay["verified"]:
        raise ValueError("stored heading aid has stale identity or missing verification")
    lengths,target,profile=geometry(row["key"])
    checked=direction(lengths,target,replay["heading"],profile)
    return {"index":aid_index,"heading":replay["heading"],"archived_verified":True,
            "fresh_direction":checked.decision}


def time_summary(timing: list[dict[str,Any]]) -> dict[str,Any]:
    summary={}
    for key in ("chart_seconds","incremental_bound_seconds"):
        values=sorted(r[key] for r in timing)
        summary[key]={"sum":sum(values),"p50":statistics.median(values),
                      "p95":values[math.ceil(.95*len(values))-1]}
    summary["peak_rss_bytes_macos"]=max(r["worker_peak_rss_bytes_macos"] for r in timing)
    return summary


def score(args: argparse.Namespace) -> None:
    archive=read(args.archive)
    old=archive_rows(archive)
    data_file=args.candidates/"candidates.json"
    seal=read(args.candidates/"seal.json")
    data=read(data_file)
    if seal["candidate_sha256"]!=sha(data_file) or data["archive_sha256"]!=sha(args.archive):
        raise ValueError("candidate seal or archived identity changed")
    unique=data["unique"]
    candidates={r["key"]:r for r in unique}
    if len(unique)!=len(candidates) or len(candidates)!=seal["distinct"] or set(candidates)!={r["key"] for r in old}:
        raise ValueError("solved request identities incomplete")
    if historical_summary(old)!=archive["mixed"]["byRow"]:
        raise ValueError("archived pointing summary disagreements")
    replays={r["index"]:r for r in archive["replays"]}
    checks={key:candidate_check(row,key) for key,row in candidates.items()}
    aided={}
    records=[]
    for row in old:
        key=row["key"]
        check=checks[key]
        if row["missingFixtureIndex"] is not None and key not in aided:
            aided[key]=audit_coverage_aid(row,replays)
        aid=aided.get(key)
        position=check["status"]
        conflict=check["verified"] is False or (
            position in {"YES","NO"} and row["position"] in {"YES","NO"} and position!=row["position"])
        # A verified forbidden heading can refine the pointing statement only.
        # The primary position run never receives any heading from the archive.
        coverage_default="NONE" if position=="NO" else "UNKNOWN"
        coverage_aided=("PARTIAL" if position=="YES" and aid and aid["fresh_direction"]=="NO"
                        else coverage_default)
        records.append({"index":row["index"],"key":key,"family":row["family"],
            "historical_position":row["position"],"historical_position_reason":row["reason"],
            "chart_position":candidates[key]["chart"]["status"],"with_bound_position":position,
            "position_check":check,"position_conflict":conflict,
            "historical_pointing_default":row["default"],"historical_pointing_aided":row["withEvidence"],
            "research_pointing_default":coverage_default,"research_pointing_aided":coverage_aided,
            "heading_aid":aid})
    movement=lambda r: f"{r['historical_position']} to {r['with_bound_position']}"
    write(args.output,{"schema":"uru.02e.mixed-comparison.v1","archive_sha256":sha(args.archive),
        "solved_sha256":seal["candidate_sha256"],"rows":len(records),"distinct":len(candidates),
        "historical_position_mode":{"script":"audit_mixed.cjs","seed":"0x2c202612",
            "target_provenance":"computed-challenge","section":True,"heading_evidence":False,
            "max_boxes":"omitted in audit, 8192 default for the applicable old five-stop bound"},
        "new_budget":data["budget"],
        "historical_pointing_by_row":archive["mixed"]["byRow"],
        "historical_pointing_by_unique":archive["mixed"]["byUnique"],
        "historical_pointing_movements":dict(Counter(f"{r['default']} to {r['withEvidence']}"
            for r in old if r["default"]!=r["withEvidence"])),
        "positional_movement_by_row":dict(Counter(map(movement,records))),
        "positional_movement_by_unique":dict(Counter(map(movement,{r["key"]:r for r in records}.values()))),
        "position_conflicts":[r for r in records if r["position_conflict"]],
        "chart_only_position":dict(Counter(r["chart_position"] for r in records)),
        "chart_plus_bound_position":dict(Counter(r["with_bound_position"] for r in records)),
        "research_coverage_after_sealing":{"scope":"Forbidden-heading aid can support PARTIAL after a verified positive position",
            "rechecked_heading_aids":dict(Counter(e["fresh_direction"] for e in aided.values() if e)),
            "movements":dict(Counter(f"{r['research_pointing_default']} to {r['research_pointing_aided']}"
                    for r in records if r["research_pointing_default"]!=r["research_pointing_aided"]))},
        "timing_distinct":time_summary(read(args.candidates/"timing.json")["rows"]),
        "records":records})


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    extractor=sub.add_parser("extract")
    replay=sub.add_parser("solve")
    scorer=sub.add_parser("score")
    for p in (extractor,scorer):
        p.add_argument("--archive",type=Path,required=True)
    for p in (extractor,replay,scorer):
        p.add_argument("--output",type=Path,required=True)
    replay.add_argument("--inputs",type=Path,required=True)
    replay.add_argument("--policy",type=Path,required=True)
    replay.add_argument("--jobs",type=int,default=4)
    scorer.add_argument("--candidates",type=Path,required=True)
    args=parser.parse_args()
    {"extract":extract,"solve":solve,"score":score}[args.mode](args)


if __name__=="__main__":
    main()
