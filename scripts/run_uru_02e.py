#!/usr/bin/env python3
"""Generate sealed 02E sections or candidate point ledgers."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import resource
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.uru_02e.chart import ChartQuery
from grashof_workspace.pointing_families.uru_02e.region import find_position
from grashof_workspace.pointing_families.uru_02e.section import (
    STOP_DEGREES,
    SectionSpec,
    build_section,
    canonical,
    seal,
)

BASE = "7224bb72973600aa3d7a95a44724583a48551c7e"
ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "configs/uru_02e/policy.json"
ARM_GEOMETRY = {
    "09": ((1.5, .75, .75), (-3., -4.)),
    "10": ((1.55, 1.4, .05), (1.3764856629687632, -2.399637607348719)),
    "W": ((1., 1., .25), (math.cos(math.radians(110)), math.sin(math.radians(110)))),
}
PROFILES = {
    "five": STOP_DEGREES,
    "shifted": tuple((lo+360,hi+360) for lo,hi in STOP_DEGREES),
    "narrow": (*STOP_DEGREES[:3],(-164.,164.),STOP_DEGREES[4]),
    "wide": (*STOP_DEGREES[:3],(-166.,166.),STOP_DEGREES[4]),
}


def read(path: Path) -> Any:
    return json.loads(path.read_bytes())


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: Any) -> None:
    with path.open("xb") as out:
        out.write(canonical(value))


def build_one(arg: tuple[SectionSpec, Path]) -> tuple[str,dict[str,Any]]:
    spec,output=arg
    start=time.perf_counter()
    record=seal(build_section(spec))
    name=f"{spec.name}-n{spec.n}-shift{spec.shift}-seam{int(spec.seam!=-math.pi)}.json"
    write(output/name,record)
    return name,{"seconds":time.perf_counter()-start,"peak_rss":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                 "source":asdict(spec),"metrics":record["metrics"]}


def generate(arms: list[str],output: Path,jobs: int) -> None:
    output.mkdir(parents=True,exist_ok=False)
    policy=read(POLICY)
    specs=[]
    for arm in arms:
        l,bearing=ARM_GEOMETRY[arm]
        for n,shift,k in product((52,76),(0,1),(0,1)):
            specs.append((SectionSpec(arm,l,bearing,n,shift,-math.pi+k*math.pi/n,
                depth=policy["depth"], angular=policy["angular"],max_nodes=policy["max_nodes"][str(n)]),output))
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        timings=dict(pool.map(build_one,specs))
    files={name:sha(output/name) for name in sorted(timings)}
    write(output/"sections-manifest.json",{"schema":"uru.02e.section-manifest.v1","base":BASE,
        "policy":policy,"policy_sha256":sha(POLICY),"files":files})
    write(output/"section-timings.json",{"jobs":jobs,"peak_rss_scope":"Per worker process high-water mark",
        "phases":timings})
    print(output/"sections-manifest.json")


def fresh_queries(seed_source: str) -> tuple[dict[str,int],list[dict[str,Any]]]:
    seeds={}
    rows=[]
    for arm,(lengths,bearing) in ARM_GEOMETRY.items():
        seed=int.from_bytes(hashlib.sha256(f"{seed_source}/{arm}".encode()).digest()[:8],"big")
        seeds[arm]=seed
        randomizer=random.Random(seed)
        L=sum(lengths)
        inner=max(0.,2*max(lengths)-L)
        norm=math.hypot(*bearing)
        order=list(range(256))
        randomizer.shuffle(order)
        for i,j in enumerate(order):
            rho=math.sqrt(inner**2+(L**2-inner**2)*(i+randomizer.random())/256)
            phi=math.pi*((j+randomizer.random())/256-.5)
            r,z=rho*math.cos(phi),rho*math.sin(phi)
            rows.append({"id":f"{arm}-{i:03}","arm":arm,"abc":lengths,
                "p":[r*bearing[0]/norm,r*bearing[1]/norm,z]})
    return seeds,rows


def candidate(arg: tuple[dict[str,Any],str,int,int]) -> tuple[dict[str,Any],dict[str,Any]]:
    row,profile_name,yaw_budget,bound_budget=arg
    profile=LimitProfile.from_degrees(name=profile_name,family="A",intervals=PROFILES[profile_name])
    q=ChartQuery(tuple(row["abc"]),tuple(row["p"]))
    start=time.perf_counter()
    result=find_position(q,profile,yaw_budget=yaw_budget)
    middle=time.perf_counter()
    bounded=(find_position(q,profile,yaw_budget=yaw_budget,use_bounds=True,bound_budget=bound_budget)
             if result.status=="UNKNOWN" else result)
    timing={"id":row["id"],"profile":profile_name,"chart_seconds":middle-start,
            "plus_bound_seconds":time.perf_counter()-middle}
    return {"id":row["id"],"geometry":row,"profile":profile_name,"stops_deg":PROFILES[profile_name],
            "chart":result.as_dict(),"with_bounds":bounded.as_dict()},timing


def point_output(args: argparse.Namespace) -> None:
    args.output.mkdir(parents=True,exist_ok=False)
    policy=read(POLICY)
    if args.inputs:
        raw=read(args.inputs)
        rows=[]
        for row in raw["rows"]:
            if set(row)!={"id","abc","p"}:
                raise ValueError("point generator accepts unlabeled bank inputs")
            rows.append(row)
        if raw["stops_deg"]!=[list(x) for x in STOP_DEGREES]:
            raise ValueError("unrecognized bank profile")
        seed_source=sha(args.inputs)
        seeds={}
        profiles=["five"]
    else:
        seed_source=sha(args.seed_manifest)
        seeds,rows=fresh_queries(seed_source)
        profiles=list(PROFILES)
    jobs=[(row,key,policy["yaw_budget"],policy["bound_budget"]) for row in rows for key in profiles]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results=list(pool.map(candidate,jobs,chunksize=16))
    write(args.output/"points.json",{"schema":"uru.02e.candidates.v1","seed_source":seed_source,
        "seeds":seeds,"policy_sha256":sha(POLICY),"rows":[x for x,_ in results]})
    write(args.output/"point-timings.json",{"workers":args.jobs,
        "rows":[x for _,x in results],"peak_rss_parent":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
    write(args.output/"points-manifest.json",{"points_sha256":sha(args.output/"points.json"),
        "timings_sha256":sha(args.output/"point-timings.json"),"count":len(results)})
    print(args.output/"points-manifest.json")


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="mode",required=True)
    sections=commands.add_parser("sections")
    sections.add_argument("--arms",nargs="+",choices=ARM_GEOMETRY,required=True)
    points=commands.add_parser("points")
    source=points.add_mutually_exclusive_group(required=True)
    source.add_argument("--inputs",type=Path)
    source.add_argument("--seed-manifest",type=Path)
    for command in (sections,points):
        command.add_argument("--jobs",type=int,default=4)
        command.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.mode=="sections":
        generate(args.arms,args.output,args.jobs)
    else:
        point_output(args)


if __name__=="__main__":
    main()
