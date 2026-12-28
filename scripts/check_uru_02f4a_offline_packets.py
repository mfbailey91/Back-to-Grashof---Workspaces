#!/usr/bin/env python3
"""Independently reopen the physical requests in actual offline Lab downloads."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from grashof_workspace.pointing_families.uru_02f3.transfers import COMPACT_STUDY, check_direction, check_study, same_display

AZIMUTHS=(0,90,180,270)


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_bytes(encoded(value))


def with_circle(packet):
    altered=deepcopy(packet)
    section=json.loads(altered["checked"]["circle_json"])
    section["trace_status"]="OPEN" if section["trace_status"]!="OPEN" else "PARTIAL"
    section["sha256"]=digest({k:v for k,v in section.items() if k!="sha256"})
    canonical=encoded(section).decode()
    altered["circle"]={**section,"record_json":canonical}
    altered["checked"]["circle_json"]=canonical
    return altered


def with_branch(packet):
    altered=deepcopy(packet)
    signed=json.loads(altered["checked"]["map_json"])
    signed["branch"]="positive" if signed["branch"]=="union" else "union"
    canonical=encoded(signed).decode()
    altered["map"]={**signed,"record_json":canonical}
    altered["checked"]["map_json"]=canonical
    return altered


def mutations(root, study, direction, grids):
    cases=[]
    changed=deepcopy(study)
    evidence=changed["evidence"]
    if changed["schema"]==COMPACT_STUDY:
        capsule=json.loads(evidence["point_json"])
        record=capsule["sphere"]["position"]["record"]
        position=json.loads(record["receipt_json"])
        position["method"]="calibration-mutated-after-download"
        record["receipt_json"]=encoded(position).decode()
        evidence["point_json"]=encoded(capsule).decode()
    else:
        position=json.loads(evidence["receipt_json"])
        position["method"]="calibration-mutated-after-download"
        evidence["receipt_json"]=encoded(position).decode()
    cases.append(("position-receipt",changed,lambda value:check_study(value,grids=grids)))

    changed=deepcopy(study)
    changed["identities"]["selected_heading_id"]=digest("unrelated heading identity")
    cases.append(("study-identity",changed,lambda value:check_study(value,grids=grids)))

    changed=deepcopy(direction)
    ray,_bounds,_display=parse_ray(changed["selected"])
    changed["selected"]={**ray,"squares":[str(-Fraction(value)) for value in ray["squares"]]}
    cases.append(("selected-ray-sign",changed,check_direction))

    changed=deepcopy(direction)
    changed["physical"]["p"][0]=str(Fraction(changed["physical"]["p"][0]) + Fraction(1,10**6))
    cases.append(("parent-tip",changed,check_direction))

    changed=deepcopy(direction)
    changed["effective_id"]=digest("unrelated effective sphere")
    cases.append(("effective-sphere-id",changed,check_direction))

    changed=deepcopy(direction)
    changed["azimuth"]="45"
    cases.append(("exact-azimuth",changed,check_direction))
    cases.append(("resealed-circle",with_circle(direction),check_direction))

    changed=deepcopy(direction)
    changed["checked"]={}
    cases.append(("empty-checked-envelope",changed,check_direction))

    for file in sorted(root.glob("heading-*/download.study.json")):
        associated=read(file)
        if "atlas" in associated:
            check_study(associated,grids=grids)
            associated["atlas"]["dataset_id"]=digest("different atlas model")
            cases.append(("atlas-binding",associated,lambda value:check_study(value,grids=grids)))
            break
    mapped=root/"mapped-direction.json"
    if mapped.exists():
        original=read(mapped)
        check_direction(original)
        cases.append(("canonical-map-branch",with_branch(original),check_direction))
    return cases


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","downloads","grids","output"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    rows=read(a.inputs)
    if (len(rows) not in {37,42} or len({r["id"] for r in rows}) != len(rows)
            or sum(r["id"].startswith("heading-") for r in rows) != 37):
        raise ValueError("unexpected independent physical heading roster")
    a.output.mkdir()
    observations={}
    failures=[]
    for row in rows:
        key=row["id"]
        folder=a.downloads/key
        raw=row["request"]
        _,q=Pointwise.problem(raw,True)
        expected=parse_ray(raw["heading"])[0]
        try:
            study=read(folder/"download.study.json")
            result=check_study(study,detached=(folder/"checked-point.json").read_bytes(),grids=a.grids)
            point=result["point"]
            _,actual=Pointwise.problem(result["physical"],True)
            if q.identity!=actual.identity or parse_ray(result["physical"]["heading"])[0]!=expected:
                raise ValueError("study moved to a different physical tip, profile or exact ray")
            grade=point["heading"]["strict_status"]
            report={"physical_id":q.identity,"requested":expected,"study":grade,
                    "effective_id":result["sphere"]["calculation_id"],"directions":{},
                    "atlas_scope":result["atlas_scope"]}
            observations[key]=report
            for angle in AZIMUTHS:
                try:
                    direction=read(folder/f"direction-{angle}.json")
                    evidence=check_direction(direction)
                    physical={**direction["physical"],"heading":direction["selected"]}
                    _,actual=Pointwise.problem(physical,True)
                    if (actual.identity!=q.identity or parse_ray(physical["heading"])[0]!=expected
                            or str(angle)!=str(direction["azimuth"])
                            or direction["effective_id"]!=report["effective_id"]
                            or not same_display(direction["heading"],point["heading"])
                            or "section" not in evidence):
                        raise ValueError("direction export differs from its same-tip study")
                    report["directions"][str(angle)]={"gate":"PASS",**evidence}
                except (ArithmeticError, OSError, KeyError, TypeError, ValueError) as problem:
                    failures.append({"id":key,"azimuth":angle,"failure":str(problem)})
        except (ArithmeticError, OSError, KeyError, TypeError, ValueError) as problem:
            failures.append({"id":key,"failure":str(problem)})
    cleared=None
    try:
        candidate=check_study(read(a.downloads/"cleared"/"cleared.study.json"),grids=a.grids)
        if candidate["physical"].get("heading") is not None or candidate["sphere"]["strict_status"]!="NO":
            raise ValueError("cleared study did not keep the attached whole-sphere exclusion")
        cleared={"status":"NO","effective_id":candidate["sphere"]["calculation_id"],
                 "source_claims":[claim["kind"] for claim in candidate["sphere"]["claims"]]}
    except (ArithmeticError, OSError, KeyError, TypeError, ValueError) as problem:
        failures.append({"id":"cleared","failure":str(problem)})

    changed={}
    if observations:
        selected=next((key for key,row in observations.items() if row["study"]=="NO" and "0" in row["directions"]),None)
        if selected:
            folder=a.downloads/selected
            for name,packet,check in mutations(a.downloads,read(folder/"download.study.json"),
                                               read(folder/"direction-0.json"),a.grids):
                write(a.output/f"mutated-{name}.json",packet)
                try:
                    check(packet)
                except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError) as problem:
                    changed[name]={"gate":"PASS","rejected":str(problem)}
                else:
                    changed[name]={"gate":"HOLD","rejected":None}
                    failures.append({"id":name,"failure":"invalid packet was accepted"})

    directions=sum(len(case["directions"]) for case in observations.values())
    grades=dict(Counter(case["study"] for case in observations.values()))
    report={"studies":len(observations),"directions":directions,"grades":grades,
            "cleared":cleared,"mutations":changed,"rows":observations,"failures":failures}
    write(a.output/"independent-readback.json",report)
    print(f"{len(observations)}/{len(rows)} studies, {directions}/{4*len(rows)} direction bundles, {grades}, "
          f"{len(changed)} semantic mutation checks, {len(failures)} failures")
    original={k:v for k,v in observations.items() if k.startswith("heading-")}
    original_grades=dict(Counter(x["study"] for x in original.values()))
    return int(bool(failures) or len(observations)!=len(rows) or directions!=4*len(rows)
               or original_grades!={"YES":27,"NO":10})


if __name__=="__main__":
    raise SystemExit(main())
