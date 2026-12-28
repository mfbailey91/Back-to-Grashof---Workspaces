#!/usr/bin/env python3
"""Build the ideal URU 01D evidence from exact cases and independent physical replay."""

from __future__ import annotations

import argparse
import json
import math
import platform
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from probe_uru_01d_pose import audit
from run_uru_01b import CASE_SOURCE, HELPERS, WORKSPACE_SOURCE, encoded, fixture_arms, sha, write
from run_uru_01c import case_record, guide_cases

from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import trace_any
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_sweep import pitch_sweep
from grashof_workspace.pointing_families.uru_ideal_atlas.study_01c import (
    JOINT_ORDER,
    independent_challenge,
    lattice,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.study_01d import (
    challenge_summary,
    classify_challenge,
    integer_inputs,
    physical_receipt,
    pitch_record,
    query_from,
    status_arrays,
    stress_cases,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.yaw_turn import classify_yaw_turn

ROOT=Path(__file__).resolve().parents[1]
UI=ROOT/"docs/paper/interactive/pointing_lab/ideal_joint_atlas_01d"
CONFIG=ROOT/"configs/uru_01d"
MODULE=ROOT/"src/grashof_workspace/pointing_families/uru_ideal_atlas"
METHODS=ROOT/"docs/pointing_program"
CANONICAL=("data.json","atlas-data.js","proof-register.json","verification.json","challenge-ledger.json")
VIEW_SUFFIXES={".html",".js",".css",".cjs",".md",".png"}
ARCHIVE="URU_01D_Offline.zip"


def read(path: Path) -> Any:
    return json.loads(path.read_text())


def output_hashes(out: Path, excluded: set[str] | None = None) -> dict[str,str]:
    excluded = excluded or set()
    return {p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*"))
            if p.is_file() and p.relative_to(out).as_posix() not in excluded}


def source_files() -> dict[str,str]:
    pin=read(CONFIG/"01c_inputs.json")
    paths={ROOT/f for group in ("additional_files","reference_inputs") for f in pin[group]}
    paths.update(MODULE.glob("*.py"))
    paths.update(UI.glob("*"))
    paths.update(CONFIG.glob("*"))
    paths.update(ROOT.glob("scripts/*uru_01d*.py"))
    paths.update(ROOT.glob("tests/test_uru_01d*.py"))
    paths.update(METHODS.glob("01D_*.md"))
    paths.update(HELPERS)
    paths.update((CASE_SOURCE,WORKSPACE_SOURCE))
    return {p.relative_to(ROOT).as_posix():sha(p) for p in sorted(paths) if p.is_file()}


def source_archive(output: Path, files: dict[str,str]) -> None:
    with zipfile.ZipFile(output,"x",zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(ROOT/name,name)
        z.writestr("01D_SOURCE_SHA256SUMS",ledger(files))


def ledger(hashes: dict[str,str]) -> str:
    return "".join(f"{digest}  {name}\n" for name,digest in sorted(hashes.items()))


def archive(directory: Path, name: str) -> None:
    with zipfile.ZipFile(directory/name,"x",zipfile.ZIP_DEFLATED) as z:
        for p in sorted(directory.rglob("*")):
            if p.is_file() and p != directory/name:
                z.write(p,p.relative_to(directory).as_posix())


def exact_control(row: dict[str,Any]) -> dict[str,Any]:
    if "weights" in row:
        a,b,c,r=[str(Fraction(i,16)) for i in row["weights"]]
        return {"id":row["id"],"abc":[a,b,c],"radial":[r,row["elevation"]]}
    return {"id":row["id"],"abc":row["abc"],"p":row["target"]}


def case_inputs() -> list[dict[str,Any]]:
    base=read(CASE_SOURCE)
    cases=fixture_arms(read(WORKSPACE_SOURCE)["cases"])+base["cases"]+base["turns"]+guide_cases()
    seen={case["id"] for case in cases}
    cases.extend(exact_control(row) for row in read(CONFIG/"external_controls.json")["cases"]
                 if row["id"] not in seen)
    leads=("T2","P-BLOCK","P-SEPARATE")
    return sorted(cases,key=lambda item: leads.index(item["id"]) if item["id"] in leads else len(leads))


def attempt(query: Query, joint: int, *, keep_samples: bool = False,
            steps: int = 360, diagonal: float | None = None,
            sweep: bool = False) -> dict[str,Any]:
    try:
        path=pitch_sweep(query) if sweep else trace_any(query,joint)
        return physical_receipt(query,path,joint,steps=steps,keep_samples=keep_samples,diagonal=diagonal)
    except (ArithmeticError,ValueError) as exc:
        return {"joint":joint,"status":"OPEN","reason":str(exc)}


def named_record(case: dict[str,Any]) -> dict[str,Any]:
    record=case_record(case)
    query=query_from(record)
    evidence=pitch_record(query,witnesses=True)
    record["connectivity"]=evidence
    pitch=record["images"][1]["motion"]
    pitch["component"]=pitch["component_full"]=evidence["component_full"]
    pitch["proof"]=evidence["proof"]
    paths=record["paths"]
    witnesses=evidence.get("separator_witnesses",[])
    for choice in record["poses"]:
        if choice["joint"]==2 and witnesses:
            for p in choice["alternatives"]:
                u=p["angles"][0]-(query.theta or 0.)
                h=query.r*math.cos(u)
                sine=math.sin(p["angles"][1]-math.atan2(-query.z,h))
                p["sheet_sign"]=int(sine>0)-int(sine<0)
    if evidence["category"]=="OPEN_SWEEP_ONLY":
        status=attempt(query,2,keep_samples=True,sweep=True)
        if status["status"]=="VERIFIED":
            status["refinements"]=[attempt(query,2,steps=n,sweep=True) for n in (720,1440)]
        paths.append({**status,"route":"S"})
    for image in record["images"]:
        joint=image["joint"]
        motion=image["motion"]
        sweep=motion["monotone_turn"]
        if joint==2 and evidence["category"]=="OPEN_SWEEP_ONLY":
            sweep="YES"
        elif joint==2 and evidence["category"]=="OPEN":
            sweep="UNKNOWN"
        motion.update(monotone_sweep=sweep,regular_turn=motion["regular"],
                      from_selected_pose="UNKNOWN",theorem_domain="Ideal unrestricted pinned URU",
                      separator=evidence.get("separator") if joint==2 else None,
                      branch_id=None,scope="Existence on some assembly. A selected start requires its own witness.")
        for path in paths:
            if path.get("joint")==joint and path["status"]=="VERIFIED":
                path.setdefault("route","reference")
                path.setdefault("id",f"{record['id']}/q{joint}/{path['route']}")
        if motion["monotone_turn"]=="YES" and not any(
            p.get("joint")==joint and p["status"]=="VERIFIED" and p["closed"] for p in paths
        ):
            d=classify_yaw_turn(query).diagonal if joint==1 else None
            status=attempt(query,joint,keep_samples=True,diagonal=d)
            paths.append({**status,"route":"general","id":f"{record['id']}/q{joint}/general"})
        ready=next((p for p in paths if p.get("joint")==joint and p["status"]=="VERIFIED"),None)
        if ready:
            motion.update(replay="VERIFIED",branch_id=ready["id"])
            image["motion_availability"]="Physical replay available"
        elif sweep=="YES":
            motion["replay"]="OPEN"
            image["motion_availability"]=next(
                (p.get("reason","Numerical replay unresolved") for p in paths if p.get("joint")==joint),
                "Existence proof available. Numerical replay unresolved.",
            )
        else:
            image["motion_availability"]="No qualifying path available for this result"
    checks, _ = audit({"cases":[record]})
    for check in checks:
        alternative = record["poses"][check["selection"]]["alternatives"][check["alternative"]]
        alternative["coordinate_identity"] = {
            "pose_id":check["pose_id"],"status":check["selection_identity"],
            **{name:check[name] for name in ("primary","wrist")},
        }
    frame_fields = {"angles","direction","frame","rank","residual","position_min_sigma"}
    for path in paths:
        if path.get("samples"):
            path["samples"]=[{k:v for k,v in pose.items() if k in frame_fields}
                             for pose in path["samples"]]
    primary=next((p for p in paths if p["status"]=="VERIFIED"),None)
    record["path"]={k:primary[k] for k in ("id","joint","status","route")} if primary else None
    return record


def section(reference: dict[str,Any]) -> dict[str,Any]:
    elevation=reference["elevation"]
    points=[]
    different=[]
    for weights, previous in zip(lattice(),reference["points"],strict=True):
        a,b,c,r=(Fraction(i,16) for i in weights)
        query=Query.from_elevation((a,b,c),r,elevation)
        row_id=f"{elevation:+03}/"+"/".join(map(str,weights))
        row={"id":row_id,"query_id":query.identity,"weights":weights,"lengths":query.lengths,
             "target":query.target,"uvw":query.coordinates,"elevation":elevation if r else None,
             **status_arrays(query),"replays":{}}
        if (list(weights)!=previous["weights"] or any(row[k]!=previous[k] for k in ("labels","winding","routes"))):
            different.append({"id":row_id,"before":previous,
                              "after":{k:row[k] for k in ("weights","labels","winding","routes")}})
        for joint in range(1,6):
            if previous["winding"][joint]=="YES":
                diagonal=classify_yaw_turn(query).diagonal if joint==1 else None
                result=attempt(query,joint,diagonal=diagonal)
                row["replays"][f"q{joint}"]=result
                if result.get("regular") and result["status"]=="VERIFIED":
                    row["regular"][joint]="YES"
        if row["pitch"]=="OPEN_SWEEP_ONLY":
            result=attempt(query,2,sweep=True)
            row["replays"]["q2_open"]=result
            row["sweep"][2]="YES"
        points.append(row)
    return {"elevation":elevation,"points":points,
            "counts":dict(Counter(row["pitch"] for row in points)),
            "reference_disagreements":different}


def register() -> dict[str,Any]:
    return {
        "scope":"Ideal ordered Family A URU. Pinned tip. Free direction and roll. Unrestricted physical revolutes.",
        "claims":[
            {"joint":1,"proof":"C-yaw-diagonal","decision":"Full image admits a constant-diagonal yaw loop."},
            {"joint":2,"proof":"01C-PITCH-TURN","decision":"M or T is necessary for winding and sufficient for a closed monotone turn."},
            {"joint":2,"proof":"01D-PITCH-COMPONENT","decision":"After the closed-turn, equatorial and incomplete-image cases, Y and exact Q contact decide full component coverage."},
            {"joint":2,"proof":"01D-PITCH-SWEEP","decision":"The aligned-to-aligned seven-leg lift produces a nondecreasing open pitch sweep in the elevated positive contact domain."},
            {"joint":3,"proof":"M-elbow","decision":"The exact diagonal interval decides the elbow image and supplies a once-around lift on the full interval."},
            {"joint":4,"proof":"M-wrist-pole","decision":"The admissible pole supplies a wrist-yaw turn with a stationary tool axis."},
            {"joint":5,"proof":"M-wrist-rim","decision":"A feasible full wrist-pitch circle lifts through the applicable pole and folded-forearm dwell."},
        ],
        "joint_limits":"Future work. Clip physical lifts and test connectivity, directed traversal and closed offsets separately.",
        "limits":"Regularity requires analytic rank evidence. Numerical replay and samples carry their own status.",
    }


def comparison(rows: list[dict[str,Any]], challenges: dict[str,list[dict[str,Any]]],
               named: list[dict[str,Any]], prior: dict[str,Any]) -> dict[str,Any]:
    counts={f"q{j}":Counter() for j in range(1,6)}
    open_grid=[]
    for section_ in rows:
        for row in section_["points"]:
            for joint, replay in row["replays"].items():
                if joint in counts:
                    counts[joint][replay["status"]]+=1
                    counts[joint]["poses"]+=replay.get("count",0)
                if replay["status"]!="VERIFIED":
                    open_grid.append({"id":row["id"],"joint":joint,"replay":replay})
    old={row["id"]:row for row in prior["cases"]}
    named_positive_inventory=[]
    for case in named:
        if case["id"] not in old:
            continue
        for j,status in enumerate(old[case["id"]]["winding"],1):
            if status=="YES":
                image=case["images"][j-1]
                named_positive_inventory.append({"case":case["id"],"joint":j,
                    "status":image["motion"]["replay"],"reason":image["motion_availability"]})
    external={row["id"]:row for row in read(CONFIG/"external_controls.json")["cases"]}
    misses=[]
    for row in challenges["controls"]:
        observed=row["evidence"]
        expected=external[row["id"]]
        aliases={"SWEEP_CANDIDATE":"OPEN_SWEEP_ONLY"}
        same=observed["category"]==aliases.get(expected["candidate"],expected["candidate"])
        if expected["candidate"]=="NO_COMPONENT" and observed["category"]=="INCOMPLETE":
            same=True
        tests=observed["independent_tests"]
        if not same or any(tests[k]!=expected[k] for k in ("M","T","Y","V")):
            misses.append({"id":row["id"],"observed":observed,"reference":expected})
    reference_integer=read(CONFIG/"integer_challenge.json")["rows"]
    expected_integer={f"I-{a}-{b}-{c}-{r}-{z}":(maximum,label)
                      for a,b,c,r,z,maximum,label in reference_integer}
    disagreements=[row["id"] for row in challenges["integer"] if
        expected_integer.get(row["id"])!=(row["evidence"]["independent_tests"]["max_sign"],
            "SWEEP_CANDIDATE" if row["evidence"]["category"]=="OPEN_SWEEP_ONLY" else row["evidence"]["category"])]
    missing=sorted(set(expected_integer)-{row["id"] for row in challenges["integer"]})
    rational={row["id"]:row for row in challenges["rational"]}
    symmetry=[]
    for i in range(1,25):
        keys=[f"R{i:02}-{j}" for j in (0,3,4,5)]
        values=[rational[key]["evidence"]["category"] for key in keys]
        if len(set(values))!=1:
            symmetry.append({"cases":keys,"decisions":values})
    return {
        "symmetry_disagreements":symmetry,
        "closed_replays":{j:dict(n) for j,n in counts.items()},
        "open_grid":open_grid,"named_positive_inventory":named_positive_inventory,
        "sections":[{"elevation":r["elevation"],"counts":r["counts"],
                     "reference_disagreements":r["reference_disagreements"]} for r in rows],
        "challenges":{k:challenge_summary(v) for k,v in challenges.items()},
        "control_disagreements":misses,"integer_reference_disagreements":disagreements+missing,
    }


def build(output: Path, seed: int, jobs: int) -> None:
    source=source_files()
    output.mkdir(parents=True,exist_ok=False)
    prior=read(CONFIG/"01c_reference.json")
    old_challenge=read(ROOT/"configs/uru_01c/challenge.json")
    groups={
        "controls":[exact_control(row) for row in read(CONFIG/"external_controls.json")["cases"]],
        "integer":integer_inputs(),
        "rational":stress_cases(seed),
        "historical":[{"id":f"C-{row['id']:03}","abc":row["lengths"],"target":row["target"]}
                      for row in old_challenge["cases"]],
    }
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        main=[pool.submit(section,ref) for ref in prior["sections"]]
        independent=pool.submit(independent_challenge,old_challenge)
        named=list(pool.map(named_record,case_inputs(),chunksize=1))
        challenges={k:list(pool.map(classify_challenge,v,chunksize=12)) for k,v in groups.items()}
        rows=[f.result() for f in main]
        inherited_search=independent.result()
    claims=register()
    verification=comparison(rows,challenges,named,prior)
    verification["historical_projected_search"]=inherited_search
    write(output/"verification.json",verification)
    data={"schema":"uru.01d.review.v1","cases":named,"claims":claims,
          "design":{"order":JOINT_ORDER,"sections":rows,
                    "vertices":[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],
                    "boundaries":["u=0","v=0","w=0"],
                    "scope":"Exact ordered designs at five authored elevations."}}
    write(output/"data.json",data)
    (output/"atlas-data.js").write_bytes(b"window.uru01d="+encoded(data).replace(b"<",b"\\u003c")
                            +b";\nwindow.uru01c=window.uru01d;\nwindow.uru01b=window.uru01d;\n")
    write(output/"proof-register.json",claims)
    write(output/"challenge-ledger.json",challenges)
    for file in sorted(UI.iterdir()):
        if file.is_file() and file.suffix in VIEW_SUFFIXES:
            shutil.copy2(file,output/file.name)
    for file in HELPERS:
        shutil.copy2(file,output/file.name)
    for p in METHODS.glob("01D_*.md"):
        shutil.copy2(p,output/p.name)
    shutil.copy2(METHODS/"01C_PITCH_TURN.md",output/"01C_PITCH_TURN.md")
    shutil.copy2(METHODS/"01D_URU_CONNECTIVITY.md",output/"methods.md")
    (output/"comparison-01c.md").write_text(
        "# Verified 01C comparison\n\n"
        "The 01C worktree, 84-entry release ledger and four canonical comparators were verified before changing 01D. "
        "The five exact sections keep the original geometry order and query semantics. "
        "See the [comparison ledger](verification.json) and [01C pitch proof](01C_PITCH_TURN.md).\n",
        encoding="utf-8",
    )
    (output/"comparison-01b.md").write_text(
        "# 01B reference\n\n"
        "The 01D viewer is a separate entry point. It retains the 01B physical conventions and the 01C exact section inputs. "
        "The original 01B offline atlas remains in its published release.\n",encoding="utf-8",
    )
    pin=read(CONFIG/"01c_inputs.json")
    write(output/"manifest.json",{
        "schema":"uru.01d.manifest.v1","base":pin["base"],"seed":seed,"workers":jobs,
        "verified_01c_data_sha256":prior["data_sha256"],"source_files":source,
        "canonical_data":{name:sha(output/name) for name in CANONICAL},
        "files":output_hashes(output),
        "environment":{"python":sys.version,"numpy":np.__version__,"platform":platform.platform(),
                       "node":subprocess.check_output(["node","--version"],text=True).strip()},
    })
    if source_files()!=source:
        raise ValueError("Source changed during the run. Rebuild in a fresh directory.")
    (output/"VIEWER_SHA256SUMS").write_text(ledger(output_hashes(output)))
    archive(output,ARCHIVE)
    print(output/"index.html",flush=True)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite",choices=["review"],default="review")
    parser.add_argument("--seed",type=int,default=1201801)
    parser.add_argument("--jobs",type=int,default=1)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.jobs<1:
        parser.error("--jobs must be positive")
    build(args.output.resolve(),args.seed,args.jobs)


if __name__=="__main__":
    main()
