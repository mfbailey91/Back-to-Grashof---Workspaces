#!/usr/bin/env python3
"""Run the ideal URU study and build an offline, reproducible review."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import zipfile
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import (
    analyze,
    image_record,
    lift,
    tool_label,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import (
    Path as MotionPath,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import (
    axis_path,
    elbow_path,
    fixture_path,
    pose_data,
    replay,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.verification import (
    load_controls,
    run_checks,
    xyz,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import wrist_lifts

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT/"docs/paper/interactive/pointing_lab"
UI = LAB/"ideal_joint_atlas"
HELPERS = (LAB/"pointing_math.js",LAB/"articulated_robot.js",LAB/"workspace_atlas/mesh_view.js")
CASE_SOURCE = ROOT/"configs/uru_01b/controls.json"
WORKSPACE_SOURCE = LAB/"workspace_cases.json"
BASE = "7224bb72973600aa3d7a95a44724583a48551c7e"
SOURCE_BLOB = "870d4d8948383beb52ee18a4d3a599aaeae5a798"
MODEL_SOURCE = ROOT/"src/grashof_workspace/pointing_families/source.py"
CANONICAL_FILES = ("data.json","atlas-data.js","verification.json","proof-register.json")
DISPLAY = {
    "A01":"W horizontal · full pointing, two elbow arcs",
    "A02":"W axial · same reach radius, full yaw",
    "A03":"Shoulder pitch exclusion",
    "A04":"Off-plane shoulder pitch witness",
    "A05":"Full pitch on disconnected yaw strips",
    "A06":"Axial W-like elevation control · pole spin",
    "A07":"Horizontal elevation control · full wrist pitch",
    "A08":"Maximum reach · isolated coupled wrist pairs",
    "A09":"Outside maximum reach",
    "A10":"Zero offset and folded elbow at the origin",
    "A11":"Origin · finite elbow and wrist images",
    "A12":"Elbow full · partial tool pointing",
    "A13":"Equal diagonal intervals · elbow fold dwell",
    "A14":"Inner equality with outer pointing violation",
    "A15":"Inaccessible inner origin",
    "A16":"Zero-offset plane with two yaw angles",
    "T1":"Shoulder yaw · stationary wrist center",
    "T2":"Shoulder pitch · continuous turn",
    "T3":"Elbow · continuous turn",
    "T4":"Wrist yaw · nonpolar turn",
    "T5":"Wrist pitch · continuous turn",
    "W":"W · ordered lengths (1, 1, 0.25)",
}


def encoded(data: Any) -> bytes:
    return (json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def sha(file: Path) -> str:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()


def write(path: Path,data: Any) -> None:
    path.write_bytes(encoded(data))


def fixture_arms(arms: list[dict[str,Any]]) -> list[dict[str,Any]]:
    selected = []
    for arm in arms:
        candidates = [x for x in arm["full_pointing_intervals"] if x[0] < x[1]]
        if candidates:
            lo,hi = max(candidates,key=lambda row:row[1]-row[0])
            radius = (Fraction(str(lo))+Fraction(str(hi)))/2
        else:
            radius = Fraction(str(arm["reachable_intervals"][-1][-1]))*Fraction(11,20)
        selected.append({"id":arm["id"],"abc":arm["lengths_decimal"],"p":[str(radius),"0","0"],
                         "label":arm["name"]})
    return [{"id":"W","abc":["1","1",".25"],"p":["1.5","0","0"]},*selected]


def path_for(case: dict[str,Any], query: Query) -> list[MotionPath]:
    tag = case["id"]
    if tag.startswith("T"):
        return [fixture_path(tag,query)]
    if tag == "A13":
        path = elbow_path(query)
        return [path] if path else []
    if tag == "A06":
        options=wrist_lifts(query,0.,math.pi/2)
        return [axis_path(query,options[0],4,pole=True)] if options else []
    if tag == "A07":
        try:
            from grashof_workspace.pointing_families.uru_ideal_atlas.wrist_motion import (
                wrist_pitch_path,
            )
        except ModuleNotFoundError:
            return []
        path=wrist_pitch_path(query)
        return [path] if path else []
    return []


def case_record(case: dict[str,Any]) -> dict[str,Any]:
    tag = case["id"]
    lengths,target = xyz(case["abc"]),xyz(case["p"])
    query = Query(lengths,target)
    data = analyze(lengths,target)
    data.update(id=tag,label=case.get("label",DISPLAY.get(tag,tag)),
                group="arm" if len(tag)<3 else "turn" if tag.startswith("T") else "control")
    if tag=="T1":
        data["symbolic_input"]={"c_squared":"1.04",
                                "scope":"analytic path parameter, binary64 coordinates used for FK"}
    data["images"] = [image_record(query,i) for i in range(1,6)]
    poses=[]
    for image in data["images"]:
        joint=image["joint"]
        arcs=image["arcs"]
        angles={x%math.tau for p in arcs for x in (*p,sum(p)/2)}
        for angle in (0.,math.pi/2,math.pi,1.5*math.pi):
            if any(a<=angle<=b for a,b in arcs):
                angles.add(angle)
        for angle in sorted(angles):
            options=lift(query,joint,angle)
            poses.append({"joint":joint,"angle":angle,
                          "alternatives":[pose_data(query,item) for item in options],
                          "status":"VERIFIED" if options else "OPEN"})
    data["poses"]=poses
    paths=path_for(case,query)
    data["paths"]=[]
    for path in paths:
        trace=replay(query,path,360,keep_samples=True)
        trace["refinements"]=[replay(query,path,n) for n in (720,1440)]
        data["paths"].append(trace)
        for i,w in enumerate(path.winding,1):
            if w == 0:
                continue
            motion=data["images"][i-1]["motion"]
            motion.update(component="YES",closed_winding="YES",one_turn="YES",proof=path.proof)
            motion["reason"]="Explicit continuous lift with the recorded torus winding"
            if i==path.joint:
                motion.update(monotone="YES",regular="YES" if path.regular else "UNKNOWN")
    if data["paths"]:
        data["path"]=data["paths"][0]
    return data


def design_sections() -> dict[str,Any]:
    """Finite elevation displays. Their geometric points do not fill gaps between samples."""
    sections=[]
    for epsilon in (-90,-45,0,45,90):
        points=[]
        for a in range(1,9):
            for b in range(1,9):
                for c in range(9):
                    radius=16-a-b-c
                    if not 0<=radius<=8:
                        continue
                    lengths=Fraction(a,16),Fraction(b,16),Fraction(c,16)
                    ground=Fraction(radius,16)
                    if epsilon==0:
                        p=ground,0,0
                    elif abs(epsilon)==90:
                        p=0,0,(1 if epsilon>0 else -1)*ground
                    else:
                        u=float(ground)/math.sqrt(2)
                        p=u,0,math.copysign(u,epsilon)
                    q=Query(lengths,p)
                    labels=[image_record(q,i) for i in range(1,6)]
                    points.append({
                        "uvw":q.coordinates,"lengths":q.lengths,"target":q.target,
                        "labels":[tool_label(q),*[r["kind"] for r in labels]],
                        "motion":["NOT_APPLICABLE",*[r["motion"]["one_turn"] for r in labels]],
                    })
        sections.append({"elevation":epsilon,"points":points,"evidence":"finite section samples"})
    return {
        "vertices":[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],
        "sections":sections,"order":["tool","q1","q2","q3","q4","q5"],
        "boundaries":["u=0","v=0","w=0"],"scope":"ordered (a,b,c,rho) with fixed signed elevation",
    }


def proof_register() -> dict[str,Any]:
    return {
        "scope":"ideal URU with pinned p, unrestricted joints and free tool direction",
        "claims":[
            {"joint":1,"image":"projected distance interval, closed translated cones",
             "motion":"T1, and arbitrary axial rotation by global yaw equivariance",
             "open":"general off-axis full-yaw components"},
            {"joint":2,"image":"finite aligned-distance events and exact full-coverage criterion",
             "motion":"T2. A05 is an analytic no-turn separation",
             "open":"classification of remaining full-pitch components"},
            {"joint":3,"image":"reverse diagonal containment for full coverage",
             "motion":"meridian loop; equal-link zero-diagonal passage may use a dwell",
             "open":"regular-only loop at collinear changes and equal-link fold"},
            {"joint":4,"image":"signed diameter projection of the common wrist region",
             "motion":"a pole spin whenever full; T4 supplies a nonpolar turn",
             "open":"nonpolar topology outside the small-disk construction"},
            {"joint":5,"image":"radial projection of the common convex wrist region",
             "motion":"full image gives a rim-segment turn with pole dwells; T5 is a regular dwell-free control",
             "open":"regular-only turns and whether a dwell is required for a given branch"},
        ],
        "counterexamples":[
            {"case":"A05","discarded":"Full joint angle image implies a continuous revolution",
             "obstruction":"The two yaw strips are separated and respectively miss pitch pi and 0."},
            {"case":"compact-pitch","lengths":[1,2,.5],"target":[1.8,0,0],
             "discarded":"The common-side pitch coverage inequality suffices",
             "obstruction":"At pitch zero the aligned distances are 0.8 and 2.8, straddling [1.5,2.5]."},
            {"case":"A08","discarded":"Both wrist coordinates can be independently combined",
             "obstruction":"Only (0,0) and (pi,pi) are admissible despite both marginal images."},
        ],
        "regularity":"Position rank is separate from inverse chart singularities and direction response.",
        "continuation":"A complete torus cover including physical singular strata is needed for general negative winding claims.",
    }


def source_manifest() -> dict[str,Any]:
    if git("rev-parse","HEAD")!=BASE or git("hash-object",str(MODEL_SOURCE))!=SOURCE_BLOB:
        raise ValueError("01B requires the reviewed Family A reference")
    names=[*sorted(MODEL_SOURCE.parent.joinpath("uru_ideal_atlas").glob("*.py")),
           *sorted(ROOT.joinpath("tests").glob("test_uru_01b_*.py")),
           *sorted(UI.glob("*")),*sorted((ROOT/"scripts").glob("*uru_01b.py")),MODEL_SOURCE,
           CASE_SOURCE,WORKSPACE_SOURCE,*HELPERS]
    return {"git_base":BASE,"source_blob":SOURCE_BLOB,"python":sys.version,"numpy":np.__version__,
            "platform":platform.platform(),"node":subprocess.check_output(["node","--version"],text=True).strip(),
            "files":{file.relative_to(ROOT).as_posix():sha(file) for file in names if file.is_file()},
            "dirty_status_sha256":hashlib.sha256(git("status","--porcelain").encode()).hexdigest()}


def build(output:Path,seed:int,baseline:Path | None) -> None:
    identity=source_manifest()
    output.mkdir(parents=True,exist_ok=False)
    controls=load_controls(CASE_SOURCE)
    arms=json.loads(WORKSPACE_SOURCE.read_text())["cases"]
    verification=run_checks(controls,arms,seed)
    cases=[case_record(row) for row in fixture_arms(arms)+controls["cases"]+controls["turns"]]
    missing_poses=[{"case":row["id"],"joint":p["joint"],"angle":p["angle"]}
                   for row in cases for p in row["poses"] if p["status"]=="OPEN"]
    verification["stored_angle_witnesses"]={
        "checked":sum(len(row["poses"]) for row in cases),"open":missing_poses}
    claims=proof_register()
    data={"schema":"uru.01b.review.v1","cases":cases,"design":design_sections(),"claims":claims}
    write(output/"data.json",data)
    (output/"atlas-data.js").write_bytes(b"window.uru01b="+encoded(data).replace(b"<",b"\\u003c")+b";\n")
    write(output/"verification.json",verification)
    write(output/"proof-register.json",claims)
    if baseline:
        receipt=output/"reference-receipts"
        receipt.mkdir()
        for file in sorted(baseline.glob("baseline-*")):
            if file.is_file() and file.suffix in {".txt",".log",".json"}:
                shutil.copy2(file,receipt/file.name)
    for file in sorted(UI.iterdir()):
        if file.is_file() and file.suffix in {".html",".js",".css",".cjs"}:
            shutil.copy2(file,output/file.name)
    for file in HELPERS:
        shutil.copy2(file,output/file.name)
    docs=ROOT/"docs/pointing_program/01B_URU_JOINT_ROTATABILITY.md"
    if docs.is_file():
        shutil.copy2(docs,output/"methods.md")
    (output/"replay.sh").write_text(
        "#!/bin/sh\nset -eu\ncd \"$REPOSITORY\"\nexport PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1\n"
        f"\"${{PYTHON:-python3}}\" -B scripts/run_uru_01b.py --suite review --seed {seed} --output \"$OUTPUT\"\n"
        "node docs/paper/interactive/pointing_lab/ideal_joint_atlas/check_atlas.cjs \"$OUTPUT/index.html\"\n"
    )
    write(output/"manifest.json",{
        "schema":"uru.01b.release.v1","source":identity,
        "canonical_data":{name:sha(output/name) for name in CANONICAL_FILES},
        "initial_gates":{
            "G0":"PASS" if identity["source_blob"]==SOURCE_BLOB else "HELD",
            "G1":"PASS" if not verification["random"]["conflicts"] and not [p for p in missing_poses if p["joint"]<=3] else "HELD",
            "G2":"PASS" if not verification["random"]["conflicts"] and not [p for p in missing_poses if p["joint"]>3] else "HELD",
            "G3":"PASS" if len(verification["paths"])==5 else "HELD",
            "G4":"PENDING_BROWSER","G5":"PROVEN_SCOPE_CLOSED",
        },
        "seed":seed,"points":"static ideal geometry; five-joint turns only where established",
        "independent_fixture_sha256":sha(ROOT/"configs/uru_01b/fixture_replay.json"),
    })
    names=sorted(p for p in output.rglob("*") if p.is_file())
    (output/"SHA256SUMS").write_text("".join(f"{sha(f)}  {f.relative_to(output)}\n" for f in names))
    with zipfile.ZipFile(output/"URU_01B_Offline.zip","x",zipfile.ZIP_DEFLATED,compresslevel=6) as bundle:
        for file in [*names,output/"SHA256SUMS"]:
            info=zipfile.ZipInfo(file.relative_to(output).as_posix(),date_time=(1980,1,1,0,0,0))
            bundle.writestr(info,file.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)
    print(output/"index.html")


def main() -> None:
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--suite",choices=("review",),default="review")
    cli.add_argument("--seed",type=int,default=1201801)
    cli.add_argument("--output",type=Path,required=True)
    cli.add_argument("--baseline",type=Path,help="attach independently recorded baseline logs")
    args=cli.parse_args()
    build(args.output.resolve(),args.seed,args.baseline)


if __name__=="__main__":
    main()
