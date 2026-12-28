#!/usr/bin/env python3
"""Seal the 02F.5B fixed-tip investigation and reopen it independently."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded, digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate as reference_spatial
from grashof_workspace.pointing_families.uru_02f5.verify import verify as verify_spatial
from grashof_workspace.pointing_families.uru_02f5a import contact
from grashof_workspace.pointing_families.uru_02f5a.geometry import seal, reopened
from grashof_workspace.pointing_families.uru_02f5b import verify_fixed_tip

CONTROL=FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)


def physical_rows(path):
    rows=json.loads(path.read_bytes())
    if not all(isinstance(row,dict) and set(row)=={"id","abc","stops","p"} for row in rows):
        raise ValueError("physical-only exact input schema required")
    if len({row["id"] for row in rows})!=len(rows):
        raise ValueError("duplicate physical case ID")
    return rows


def model(row,free=False):
    physical={k:v for k,v in row.items() if k!="id"}
    if free:
        stops=physical["stops"]
        physical["stops"]=[stops[0],None,stops[2],None,None]
    return physical_input(physical)


def route(row):
    from grashof_workspace.pointing_families.uru_02f5b import fixed_tip

    q,qfree=model(row),model(row,True)
    point,domain=fixed_tip.evaluate(q),fixed_tip.domain(q)
    return {"name":row["id"],"physical_id":q.identity,"profile_id":q.physical_profile.key,
            "point":point,"profile":domain,"free":reference_spatial(qfree),
            "scalar_enclosures_for_inspection":fixed_tip.diagnostics(q),
            "domain_enclosures_for_inspection":fixed_tip.domain_diagnostics(q)}


def seal_candidates(path,out):
    rows=physical_rows(path)
    out.write_bytes(encoded(seal({"schema":"uru.02f5b.fixed-tip-experiment.v1","physical_roster":digest(rows),
                                  "cases":[route(row) for row in rows]})))


def challenge(row):
    q=model(row)
    old=full_pointing(q,CONTROL)
    if not verify_full(q,old):
        raise ValueError("independent whole-sphere control did not reopen")
    result={"physical_id":q.identity,"control":old,"meridian_blocker":None,"selected_fk":[]}
    if old["status"]!="NO":
        result["meridian_blocker"]=contact.find(q)
        if result["meridian_blocker"] and not contact.verify(q,result["meridian_blocker"]):
            raise ValueError("all-branch control did not reopen")
    for ray in ((1,0,0),(-1,0,0),(1,2,3)):
        selected=heading(q,ray)
        if not verify_heading(q,ray,selected):
            raise ValueError("branch FK check did not reopen")
        result["selected_fk"].append({"literal_direction":ray,"proof":selected})
    return result


def reopen_experiment(path,candidates,out):
    rows=physical_rows(path)
    archive=json.loads(candidates.read_bytes())
    if not reopened(archive) or archive["physical_roster"]!=digest(rows):
        raise ValueError("physical inventory and seal do not agree")
    cases=archive["cases"]
    with ProcessPoolExecutor(max_workers=6) as pool:
        for row,claim,other in zip(rows,cases,pool.map(challenge,rows),strict=True):
            q,qfree=model(row),model(row,True)
            if claim["name"]!=row["id"] or claim["physical_id"]!=q.identity or other["physical_id"]!=q.identity:
                raise ValueError("result lost the exact Cartesian or stop identity")
            if not verify_spatial(qfree,claim["free"]):
                raise ValueError("matched free reference did not reopen")
            point,domain=claim["point"],claim["profile"]
            if point and not verify_fixed_tip.verify(q,point):
                raise ValueError("coupled point proof did not reopen")
            if domain and not verify_fixed_tip.verify_domain(q,domain):
                raise ValueError("continuous profile certificate did not reopen")
            if point and (claim["free"]["status"]=="NO" or other["control"]["status"]=="NO"
                          or other["meridian_blocker"] is not None
                          or any(s["proof"]["strict_status"]=="NO" for s in other["selected_fk"])):
                raise ValueError("decisive evidence conflicts with the coupled point proof")
            out.write(encoded({"id":row["id"],"claimed":claim,"independent":other}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    choices=parser.add_subparsers(dest="command",required=True)
    solve=choices.add_parser("solve")
    verify=choices.add_parser("verify")
    for cmd in (solve,verify):
        cmd.add_argument("--inputs",type=Path,required=True)
        cmd.add_argument("--out",type=Path,required=True)
    verify.add_argument("--candidates",type=Path,required=True)
    args=parser.parse_args()
    if args.command=="solve":
        if args.out.exists():
            raise ValueError("choose a new candidate output")
        seal_candidates(args.inputs,args.out)
    else:
        with args.out.open("xb") as output:
            reopen_experiment(args.inputs,args.candidates,output)


if __name__=="__main__":
    main()

