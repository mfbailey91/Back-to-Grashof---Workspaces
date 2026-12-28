#!/usr/bin/env python3
"""Reopen generated 02E bytes and independently score section and point evidence."""
from __future__ import annotations

import argparse
import math
import statistics
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from run_uru_02e import PROFILES, read, sha, write

from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limited_a_position import position
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02e.readback import SectionReadback
from grashof_workspace.pointing_families.uru_02e.section import STOP_DEGREES
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query, independent_position
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_connectivity import (
    classify_pitch_connectivity,
)


def validate_witness(row: dict[str,Any], profile: LimitProfile) -> dict[str,Any]:
    witness=row["with_bounds"]["witness"]
    l,p=tuple(row["geometry"]["abc"]),tuple(row["geometry"]["p"])
    q=tuple(witness["source"])
    pose=fk("A",l,q)
    residuals=[math.dist(p,pose.position)/sum(l),math.dist(p,independent_position(l,q))/sum(l)]
    joints=[joint.admits_literal(q[i]) for i,joint in enumerate(profile.joints)]
    requested=direction(l,p,tuple(pose.direction),profile)
    agree=math.dist(pose.direction,witness["heading"])<=1e-10
    return {"literal":joints,"normalized_fk":residuals,"heading_identity":agree,
            "requested_heading":requested.decision,
            "valid":max(residuals)<=1e-10 and all(joints) and agree}


def score_point(row: dict[str,Any]) -> dict[str,Any]:
    l,p=(tuple(row["geometry"][k]) for k in ("abc","p"))
    profile=LimitProfile.from_degrees(name=row["profile"],family="A",intervals=row["stops_deg"])
    start=time.perf_counter()
    ref=position(l,p,profile)
    elapsed=time.perf_counter()-start
    hit=validate_witness(row,profile) if row["with_bounds"]["status"]=="YES" else None
    s=row["with_bounds"]["status"]
    conflict=(s in {"YES","NO"} and ref.decision in {"YES","NO"} and s!=ref.decision
              or hit is not None and (not hit["valid"] or hit["requested_heading"]=="NO"))
    kind=None
    if row["id"].startswith("I-"):
        classification=classify_pitch_connectivity(Query(l,p))
        if classification.category=="sweep-only":
            kind="SELECTED_SWEEP_EXCLUDED_BY_YAW"
        elif classification.category=="separated":
            kind="NO_RECORDED_SWEEP"
    return {"id":row["id"],"profile":row["profile"],"chart":row["chart"]["status"],"bound":s,
        "reference":ref.decision,"reference_reason":ref.unresolved_reason or ref.method,"reference_seconds":elapsed,
        "combined_evaluations":row["with_bounds"]["yaw_evaluations"]+row["with_bounds"]["pitch_evaluations"],
        "bound_reason":row["with_bounds"]["reason"],"witness_check":hit,"conflict":conflict,
        "selected_path_baseline":kind}


def time_summary(values: list[float]) -> dict[str,float]:
    if not values:
        return {}
    values=sorted(values)
    return {"total_seconds":sum(values),"p50_seconds":statistics.median(values),
        "p95_seconds":values[math.ceil(.95*len(values))-1]}


def point_score(args: argparse.Namespace) -> None:
    source=args.candidates
    identity=read(source/"points-manifest.json")
    if identity["points_sha256"]!=sha(source/"points.json"):
        raise ValueError("candidate ledger differs from its seal")
    raw=read(source/"points.json")
    rows=raw["rows"]
    keys={(r["id"],r["profile"]) for r in rows}
    if len(keys)!=identity["count"] or len(rows)!=len(keys):
        raise ValueError("point IDs missing or duplicated")
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        scored=list(pool.map(score_point,rows,chunksize=16))
    timing=read(source/"point-timings.json")["rows"]
    conflicts=[r for r in scored if r["conflict"]]
    constrained={}
    for r in scored:
        constrained.setdefault(r["id"],{})[r["profile"]]=r
    changes=[]
    for case,forms in constrained.items():
        if set(forms)!=set(PROFILES):
            continue
        one,shift,narrow,wide=[forms[k]["bound"] for k in PROFILES]
        if (one!=shift or one=="NO" and narrow=="YES" or one=="YES" and wide=="NO"):
            changes.append({"id":case,"base":one,"shifted":shift,"narrow":narrow,"wide":wide})
    profiles={}
    for name in sorted({r["profile"] for r in scored}):
        group=[r for r in scored if r["profile"]==name]
        profiles[name]={k:dict(Counter(r[k] for r in group)) for k in ("chart","bound","reference")}
        profiles[name]["unresolved_by_cause"]=dict(Counter(r["bound_reason"] for r in group if r["bound"]=="UNKNOWN"))
    write(args.output,{"input_sha256":identity["points_sha256"],"seeds":raw["seeds"],
        "profiles":profiles,"conflicts":conflicts,"profile_decision_differences":changes,
        "heading_rechecks":dict(Counter(r["witness_check"]["requested_heading"] for r in scored if r["witness_check"])),
        "selected_path":dict(Counter(r["selected_path_baseline"] for r in scored if r["selected_path_baseline"])),
        "timing":{"chart":time_summary([t["chart_seconds"] for t in timing]),
          "bound_after_chart":time_summary([t["plus_bound_seconds"] for t in timing]),
          "02c":time_summary([t["reference_seconds"] for t in scored])},"rows":scored})
    print(args.output)


def covered(bounds: list[float], intervals: list[list[float]]) -> bool:
    return any(lo<=bounds[0]+1e-12 and hi>=bounds[1]-1e-12 for lo,hi in intervals)


def line_in_physical(view: SectionReadback, start: tuple[float,float], end: tuple[float,float],
                     a: float,b: float) -> dict[str,list[list[float]]]:
    return {k:[[a+(b-a)*lo,a+(b-a)*hi] for lo,hi in v]
            for k,v in view.line_intervals(start,end).items()}


def phase_score(arg: tuple[Path,dict[str,Any],dict[str,Any]]) -> dict[str,Any]:
    path,controls,ray=arg
    view=SectionReadback.open(path)
    d=read(path)
    arm=d["spec"]["name"]
    lengths=tuple(d["spec"]["lengths"])
    direction_xy=d["spec"]["bearing_xy"]
    norm=math.hypot(*direction_xy)
    xy=tuple(x/norm for x in direction_xy)
    L=sum(lengths)
    profile=LimitProfile.from_degrees(name="readback scorer",family="A",intervals=STOP_DEGREES)
    probes=[]
    for row in controls[arm]["probes"]:
        x,y,z=row["p"]
        r=x*xy[0]+y*xy[1]
        observed=view.classify(r,z)
        fs=[{"r":r+dr,"z":z+dz,"cell":view.classify(r+dr,z+dz)}
            for dr,dz in ((0,0),(1e-6*L,0),(-1e-6*L,0),(0,1e-6*L),(0,-1e-6*L))]
        probes.append({"id":row["name"],"xyz":row["p"],"r":r,"z":z,"expected":row["expected"],
          "projection_error":math.dist([x,y],[r*xy[0],r*xy[1]]),"serialized":observed,"in_plane_stencil":fs,
          "point_reference":position(lengths,row["p"],profile).decision})
    result={"file":path.name,"file_sha256":sha(path),"seal":d["sha256"],"arm":arm,
            "probes":probes,"statistics":view.statistics(),"counts":dict(Counter(c["state"] for c in d["cells"])),
            "probe_readback_pass":all(all(s["cell"]==r["expected"] for s in r["in_plane_stencil"])
                for r in probes)}
    result["criteria_pass"]=result["probe_readback_pass"]
    if arm=="09":
        r=probes[0]["r"]
        intervals=line_in_physical(view,(r,-L),(r,L),-L,L)
        boxes={"lower":covered([.11941,.11944],intervals["IN"]),
            "gap":covered([.175,.215],intervals["OUT"]),
            "upper":covered([.23883,.23886],intervals["IN"])}
        crossings=[]
        for lo,hi in intervals["OPEN"]:
            if .07<hi and lo<.32:
                crossings.append([lo,hi,hi-lo])
        # The gap is an independent rectangular XYZ control. Check any
        # projected inner leaf that intersects it in the full section.
        gg=[(-.359,-.358,xy[0]),(-.478,-.477,xy[1])]
        r_bounds=[sorted((a/d,b/d)) for a,b,d in gg]
        left=max(p[0] for p in r_bounds)
        right=min(p[1] for p in r_bounds)
        factor=L/d["grid"]["unit"]
        overlap=[c["id"] for c in d["cells"] if c["state"]=="IN" and
                 max(left,c["rect"][0]*factor)<=min(right,c["rect"][2]*factor) and
                 max(.175,c["rect"][1]*factor)<=min(.215,c["rect"][3]*factor)]
        result.update(line_intervals=intervals,box_coverage=boxes,
                      unresolved_neighbor_bands=crossings,inner_overlap_with_gap=overlap,
                      criteria_pass=result["criteria_pass"] and all(boxes.values()) and not overlap)
    if arm=="W":
        unit=controls["W"]["unit"]
        rt=math.hypot(*unit[:2])
        ray_limit=min(L/rt,L/unit[2])
        intervals=line_in_physical(view,(0.,0.),(rt*ray_limit,unit[2]*ray_limit),0.,ray_limit)
        brackets=[]
        for row,reference in zip(controls["W"]["brackets"],ray["crossings"],strict=True):
            lo,hi,before,after=row
            left_state,right_state=("IN" if s=="YES" else "OUT" for s in (before,after))
            a,b=reference["independent"]
            center=(a+b)/2
            left=max((y for x,y in intervals[left_state] if y<=center),default=None)
            right=min((x for x,y in intervals[right_state] if x>=center),default=None)
            endpoints=[position(lengths,[x*t for x in unit],profile).decision for t in (lo,hi)]
            width=right-left if right is not None and left is not None else None
            passed=bool(width is not None and left<=a and b<=right and width<=L/1000 and endpoints==[before,after])
            brackets.append({"sense":f"{left_state} to {right_state}","independent_reference":[a,b],
                "reference_endpoint_decisions":endpoints,"requested_bracket":[lo,hi],"serialized_band":[left,right],
                "width":width,"threshold":L/1000,"pass":passed})
        result.update(line_intervals=intervals,transition_brackets=brackets,
                      criteria_pass=result["criteria_pass"] and all(r["pass"] for r in brackets))
    return result


def section_score(args: argparse.Namespace) -> None:
    manifest=read(args.sections/"sections-manifest.json")
    members=[]
    for name,digest in manifest["files"].items():
        p=args.sections/name
        if sha(p)!=digest:
            raise ValueError(f"Section bytes differ from generation seal: {name}")
        members.append((p,read(args.controls),read(args.ray)))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows=list(pool.map(phase_score,members))
    write(args.output,{"input_sha256":sha(args.sections/"sections-manifest.json"),"phases":rows,
        "criteria_pass":all(r["criteria_pass"] for r in rows)})
    print(args.output)


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    points=sub.add_parser("points")
    points.add_argument("--candidates",type=Path,required=True)
    sections=sub.add_parser("sections")
    for flag in ("sections","controls","ray"):
        sections.add_argument("--"+flag,type=Path,required=True)
    for parser in (points,sections):
        parser.add_argument("--jobs",type=int,default=4)
        parser.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    (point_score if args.mode=="points" else section_score)(args)


if __name__=="__main__":
    main()
