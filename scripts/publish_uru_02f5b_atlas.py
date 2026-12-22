#!/usr/bin/env python3
"""Publish the articulated 02F.5B atlas from independently admitted evidence."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from functools import partial
import json
from pathlib import Path
import shutil

from build_uru_02f5a_atlas import (FEATURED,METHODS,PAIRS,boundary_view,javascript_bytes,
                                    profile_row,proof_view,story_jobs,W_STOPS)
from build_uru_02f5_lab import capture
from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from grashof_workspace.pointing_families.uru_02f5b.fixed_tip import domain
from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify_domain
from grashof_workspace.pointing_families.uru_02f5c.geometry import elbow_band, shell
from uru_02f5b_long_band import verify as replay_long
from uru_02f5b_spatial import CODE,checked_seal,file_hash,physical,read_json,seal,write
from verify_uru_02f5b_inputs import SCHEMA as INPUT_SCHEMA,rows

SCHEMA="uru.02f5b.atlas-view.v1"
UI=CODE/"docs/paper/interactive/pointing_lab/uru_02f5b/atlas"


def points(profiles,physical_root):
    for job in story_jobs(physical_root/"inherited",profiles):
        yield job
    profile={p["id"]:p for p in profiles}
    for ident,owner,p in (("P047-coupled","P047",["-89/100","0","1/25"]),
                          ("P155-reversed","P155",["-89/100","0","1/25"]),
                          ("P047-west-axial","P047",["-19/20","0","0"]),
                          ("P047-east-axial","P047",["19/20","0","0"])):
        row=profile[owner]
        yield ident,{"abc":row["abc"],"stops":row["stops"],"p":p},[[1,0,0],[-1,0,0]]
    for row in read_json(physical_root/"inherited"/"pin_queries.json"):
        if row["id"] in {"C04","C09"}:
            yield row["id"]+"-transverse",{key:row[key] for key in ("abc","stops","p")},[[1,0,0],[0,1,0],[0,-1,0]]
    for row in read_json(physical_root/"spatial_controls.json"):
        if row["id"] in {"V01","V02","V09","V10"}:
            yield row["id"]+"-boundary",{key:row[key] for key in ("abc","stops","p")},[[1,0,0]]


def raw_wire(wire):
    return {k:v for k,v in wire.items() if k not in {"point_record_json","effective_full_json","study_point_json"}}


def checked_view(point,raw,q):
    shown=proof_view(point,raw,q)
    base=point["base_full"]
    if base["method"]=="transverse-ray-exclusion":
        shown["excluded_branches"]=base["certificate"]["heading"]["certificate"]["branches"]
    if base["method"]=="coupled-shoulder-wrist":
        shown["scope_note"]="The coupled shoulder and wrist construction covers every unit direction at this exact point."
    return shown


def inspect(task):
    label,raw,named=task
    engine=Pointwise(coupled=True)
    bare,_=engine.point(raw,True)
    ray=bare["effective_full"]["missing_ray"]
    rays=[ray] if ray else []
    rays.extend(named)
    unique={encoded(value):value for value in rays}
    _,_,packs=capture((label,raw,list(unique.values())),engine_type=Pointwise)
    shown=[]
    for pack in packs:
        request=pack["request"]
        answer=reopen_point(request,raw_wire(pack["record"]),binary64=True)
        q=Pointwise.problem(request,True)[1]
        shown.append(checked_view(answer,request,q))
    chosen=next((row for row in shown if row["input"].get("heading")==[1,0,0]),shown[1] if len(shown)>1 else shown[0])
    return {"id":label,"label":label,**chosen,"choices":shown,"offline":True},packs


def domain_overlay(profile):
    q=physical({"abc":profile["abc"],"stops":profile["stops"],"p":[0,0,0]})
    certificate=domain(q)
    if certificate is None:
        return None
    if not verify_domain(q,certificate):
        raise ValueError("unverified analytic overlay")
    a,b,c=map(Q,profile["abc"])
    _,outer=shell(a,b,elbow_band(q))
    return {"scope":"whole-profile-full-pointing","status":"PROVED","proof":certificate["sha256"],
            "abc":profile["abc"],"stops":profile["stops"],"outer_radius":float((outer.lo+outer.hi)/2)-float(c),
            "yaw_degrees":13,"finger":str(c),"formula":certificate["regions"],"certificate":certificate}


def get_sources(physical_root,accepted,parent_packed,long_pack):
    auth=read_json(accepted/"manifest.json")
    if (not checked_seal(auth) or auth["schema"]!=INPUT_SCHEMA
            or file_hash(parent_packed)!=auth["theorem_packets"]):
        raise ValueError("unauthorized campaign or theorem sources")
    inherited=physical_root/"inherited"
    actual={path.name:file_hash(path) for path in sorted(inherited.glob("*.json"))}
    row_data=rows(accepted/"regrade/reconstructed.json.gz")
    if (actual!=auth["physical"] or digest(row_data)!=auth["campaign_rows"]
            or file_hash(accepted/"regrade/summary.json")!=auth["campaign_summary"]
            or digest(read_json(accepted/"theorems.json"))!=auth["theorem_readback"]):
        raise ValueError("campaign rows, summarized proof counts or physical source differs")
    boundary=boundary_view(parent_packed,inherited)
    _,extra=replay_long(physical_root,read_json(long_pack),read_json(parent_packed))
    written=set()
    for cell in boundary["cells"]:
        claim=extra["cells"].get(cell["id"])
        if claim:
            if cell["cuts"] or cell["status"]!="MIXED":
                raise ValueError("An expanded claim replaced a historical cell or altered MIXED")
            cell["cuts"]=claim
            written.add(cell["id"])
    if written!=extra["cells"].keys():
        raise ValueError("long-band boundary publication omitted a verified cell")
    boundary["traced"]=sum(bool(cell["cuts"]) for cell in boundary["cells"])
    boundary["cuts"]=sum(len(cell["cuts"]) for cell in boundary["cells"])
    return auth,row_data,boundary


def indexed(reg,p):
    index=0
    for axis,value in reversed(tuple(zip(reg["order"],p,strict=True))):
        scaled=Q(value)*reg["denominator"]
        if scaled.denominator!=1 or scaled.numerator not in reg["axes"][axis]:
            return None
        index=index*len(reg["axes"][axis])+reg["axes"][axis].index(scaled.numerator)
    return index


def attach_stories(grid,stories):
    grid={**grid,"inspections":{}}
    fields={**grid["fields"]}
    position=list(fields["position"])
    inspected={}
    for story in stories:
        physical_input=story["input"]
        if any(physical_input[key]!=grid[key] for key in ("abc","stops")):
            continue
        at=indexed(grid,physical_input["p"])
        if at is None:
            continue
        grade=story["full"][0]
        if {fields["finite"][at],grade}=={"Y","N"}:
            raise ValueError(f"{story['id']}: native inspection contradicts the atlas")
        inspected[str(at)]=story
        if story["base_position"] in {"YES","NO"}:
            position[at]=story["base_position"][0]
    fields["position"]="".join(position)
    grid["fields"]=fields
    grid["inspections"]=inspected
    grid["stats"]={**grid["stats"],"count":{**grid["stats"]["count"],"position":Counter(fields["position"])}}
    grid["proof"]=digest({k:v for k,v in grid.items() if k!="proof"})
    return grid


def verify_native(stories,replay):
    wire={encoded(packet["request"]):packet for packet in replay}
    if len(wire)!=len(replay):
        raise ValueError("duplicate browser replay input")
    if len({story["id"] for story in stories})!=len(stories):
        raise ValueError("duplicate native browser story ID")
    expected=set()
    for story in stories:
        label=story["id"]
        candidates=story["choices"]
        if not candidates or len({encoded(item["input"]) for item in candidates})!=len(candidates):
            raise ValueError(f"{label}: missing or repeated choice input")
        default={k:v for k,v in story["input"].items() if k!="heading"}
        for proposed in candidates:
            raw=proposed["input"]
            if {k:v for k,v in raw.items() if k!="heading"}!=default:
                raise ValueError(f"{label}: choices use different mechanisms or tips")
            key=encoded(raw)
            expected.add(key)
            packet=wire.get(key)
            if packet is None:
                raise ValueError(f"{label}: missing browser replay input")
            if set(packet["circles"])!={"0","90","180","270"}:
                raise ValueError(f"{label}: missing or unexpected exact circles")
            try:
                point=reopen_point(raw,raw_wire(packet["record"]),binary64=True)
            except ValueError as failure:
                raise ValueError(f"{label}: invalid native browser proof: {failure}") from failure
            _,q=Pointwise.problem(raw,True)
            if encoded(checked_view(point,raw,q))!=encoded(proposed):
                raise ValueError(f"{label}: displayed story or proof differs from the native packet")
        selected=[item for item in candidates if item["input"]==story["input"]]
        if len(selected)!=1 or any(story[name]!=value for name,value in selected[0].items()):
            raise ValueError(f"{label}: selected point does not match an admitted choice")
    if expected!=set(wire):
        raise ValueError("unreferenced native browser replay input")


def builder(args):
    auth,row_data,boundary=get_sources(args.physical,args.accepted,args.parent_pack,args.long_pack)
    physical_root=args.physical
    profiles=read_json(physical_root/"inherited/profiles.json")
    profiles.extend({"id":"W5-"+str(yaw),"abc":["1","1","1/4"],"stops":[[-yaw,yaw],*W_STOPS]} for yaw in (13,14,15))
    tips={r["id"]:r["p"] for r in read_json(physical_root/"inherited/tips.json")}
    observed={}
    for position in row_data["5a"]:
        if position["condition"]=="finite":
            observed.setdefault(position["profile"],[]).append({**position,"xyz":tips[position["id"]]})
    projection=read_json(args.projected/"manifest.json")
    if not checked_seal(projection) or projection["b5"] is None or len(projection["grids"])!=19:
        raise ValueError("scientific projection must be the complete independently read 19-window candidate")
    args.out.mkdir()
    (args.out/"data").mkdir()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        receipts=list(pool.map(inspect,points(profiles,physical_root)))
    stories=[]
    replay={}
    for story,records in receipts:
        stories.append(story)
        for pack in records:
            key=encoded(pack["request"])
            if key in replay and replay[key]!=pack:
                raise ValueError("one physical replay key has two native answers")
            replay[key]=pack
    proof_bank=list(replay.values())
    verify_native(stories,proof_bank)
    write(args.out/"atlas-replay.json",proof_bank)
    # Compare every archived state, selected heading and canonical circle.
    from build_uru_02f5a_lab import import_atlas_replay

    import_atlas_replay(args.out/"atlas-replay.json",engine_type=Pointwise)
    catalogue={p["id"]:profile_row(p,observed.get(p["id"],[]),stories) for p in profiles}
    for profile in catalogue.values():
        overlay=domain_overlay(profile)
        if overlay is not None:
            profile["spatial_domain"]=overlay
    for name,entry in projection["grids"].items():
        raw=read_json(args.projected/entry["json"])
        if raw["proof"]!=entry["proof"] or digest({k:v for k,v in raw.items() if k!="proof"})!=raw["proof"]:
            raise ValueError(f"{name}: stale scientific grid")
        grid=attach_stories(raw,stories)
        if grid["id"]!=name or grid["profile"] not in catalogue or grid["window"] in catalogue[grid["profile"]]["grids"]:
            raise ValueError(f"{name}: incompatible browser registration")
        write(args.out/entry["json"],grid)
        (args.out/entry["script"]).write_bytes(javascript_bytes(
            ('window.uru5bAtlasGrids??={}; window.uru5bAtlasGrids['+json.dumps(name)+']=').encode(),grid))
        catalogue[grid["profile"]]["grids"][grid["window"]]={**entry,"proof":grid["proof"],"stats":grid["stats"]}
    for source in sorted(UI.iterdir()):
        if source.suffix in {".html",".js",".css"}:
            shutil.copyfile(source,args.out/source.name)
    index=seal({"schema":SCHEMA,"profiles":list(catalogue.values()),"stories":stories,"pairs":PAIRS,
                "reasons":{**METHODS,"T":"Verified excluded horizontal tangent",
                           "H":"Verified coupled shoulder and wrist proof"},
                "boundary":boundary,"verified_campaign":auth["sha256"],"projection":projection["sha256"],
                "replay":file_hash(args.out/"atlas-replay.json"),"registered_profile_count":189,
                "sampled_profiles":len(FEATURED)})
    write(args.out/"manifest.json",index)
    write(args.out/"stories.json",stories)
    (args.out/"atlas-data.js").write_bytes(javascript_bytes(b"window.uru5bAtlasIndex=",index))
    print("Published",len(stories),"exact stories,",len(proof_bank),"independently reopened replay points and",
          boundary["traced"],"boundary cells.",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("physical","accepted","parent-pack","long-pack","projected","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--workers",type=int,default=7)
    builder(parser.parse_args())


if __name__=="__main__":
    main()
