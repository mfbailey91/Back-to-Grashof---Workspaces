#!/usr/bin/env python3
"""Build and independently check the 01C ideal rotatability review."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import platform
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from run_uru_01b import (
    CASE_SOURCE,
    DISPLAY,
    HELPERS,
    WORKSPACE_SOURCE,
    encoded,
    fixture_arms,
    git,
    sha,
    write,
)

from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import analyze_query, lift, trace
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import Path as MotionPath
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import (
    fixture_path,
    pose_data,
    replay,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_turn import (
    PitchRoute,
    classify_pitch_turn,
    forbidden_pitch,
    pitch_path,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.study_01c import (
    JOINT_ORDER,
    independent_challenge,
    section,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.verification import (
    load_controls,
    run_checks,
    xyz,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import wrist_lifts, wrist_pair
from grashof_workspace.pointing_families.uru_ideal_atlas.yaw_turn import classify_yaw_turn, yaw_path

ROOT=Path(__file__).resolve().parents[1]
UI=ROOT/"docs/paper/interactive/pointing_lab/ideal_joint_atlas_01c"
CONFIG=ROOT/"configs/uru_01c"
MODULE=ROOT/"src/grashof_workspace/pointing_families/uru_ideal_atlas"
PROOFS=ROOT/"docs/pointing_program/01C_URU_ROTATABILITY.md"
CANONICAL=("data.json","atlas-data.js","verification.json","proof-register.json")


def read(path:Path) -> Any:
    return json.loads(path.read_text())


def verify_reference() -> dict[str,Any]:
    frozen=read(CONFIG/"01b_inputs.json")
    base=frozen["base"]
    if subprocess.run(["git","merge-base","--is-ancestor",base,"HEAD"],cwd=ROOT,
                      check=False).returncode:
        raise ValueError("the implementation is outside the verified 01B base ancestry")
    for name,digest in frozen["base_files"].items():
        if sha(ROOT/name)!=digest:
            raise ValueError(f"frozen 01B base input changed: {name}")
    files=[*MODULE.glob("*.py"),*UI.glob("*"),*CONFIG.glob("*.json"),
           *ROOT.glob("tests/test_uru_01[b-c]_*.py"),*ROOT.glob("scripts/*uru_01[bc].py"),
           *HELPERS,CASE_SOURCE,WORKSPACE_SOURCE,PROOFS,PROOFS.with_name("01C_PITCH_TURN.md"),
           ROOT/"scripts/run_uru_01b.py",ROOT/"scripts/run_uru_01c.py"]
    return {
        "base":base,"implementation":git("rev-parse","HEAD"),"branch":git("branch","--show-current"),
        "base_files":frozen["base_files"],"overlaid_01b_snapshot":frozen["overlay_files"],
        "source_files":{p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(files)) if p.is_file()},
        "runtime":{"python":sys.version,"node":subprocess.check_output(["node","--version"],text=True).strip(),
                   "numpy":np.__version__,"platform":platform.platform()},
    }


def guide_cases() -> list[dict[str,Any]]:
    rows:list[dict[str,Any]]=[
        {"id":"A08-45","label":"A08 at 45° · exact surface contact","abc":[1,1,1],"radial":[3,45]},
        {"id":"P-T01","label":"Pitch transverse only · height 0.1","abc":[1,1,1.5],"p":[1.2,0,.1]},
        {"id":"P-MT","label":"Pitch M and T contacts · height 0.9","abc":[1,1,1.5],"p":[1.2,0,.9]},
        {"id":"P-BLOCK","label":"Full pitch and yaw · turn blocked at height 1","abc":[1,1,1.5],"p":[1.2,0,1]},
        {"id":"P-M","label":"Pitch meridian only","abc":[.25,2,1],"p":[2,0,.5]},
        {"id":"P-FOLD","label":"Pitch free-elbow dwell at zero distal diagonal","abc":[1,1,1],"p":[0,0,1]},
        {"id":"Y-OBLIQUE","label":"Yaw · nonzero height, constant R=1","abc":[1,1,1],"p":[.6,0,1],"diagonal":1},
        {"id":"Y-POLE","label":"Yaw · two wrist-pole dwells","abc":[2,1,1],"p":[1,0,1],"diagonal":1},
        {"id":"Y-EQUATOR","label":"Yaw · stationary wrist center","abc":[1,1,1.5],"p":[.9,0,0],"diagonal":1.2},
        {"id":"Y-FOLD","label":"Yaw · zero proximal diagonal","abc":[1,1,1],"p":[1,0,0],"diagonal":0},
        {"id":"Y-SHORT","label":"Yaw · reachable pin with incomplete image","abc":[1,1,3],"p":[1,0,.5]},
        {"id":"W-NEAR-FOLD","label":"W · stable inverse through a near fold","abc":[1,1,.25],"p":[".25","0","1e-8"]},
    ]
    for id_,weights in (("P-45-T",(4,3,5,4)),("P-45-B1",(3,4,6,3)),
                        ("P-45-B2",(3,6,4,3)),("P-45-B3",(4,5,3,4))):
        rows.append({"id":id_,"label":id_+" · exact 45° design",
                     "abc":[str(Fraction(w,16)) for w in weights[:3]],
                     "radial":[str(Fraction(weights[3],16)),45]})
    return rows


def route_data(query:Query,route:PitchRoute) -> dict[str,Any]:
    a,b,c=query.exact_lengths
    D=abs((query.rho2_exact+a*a-b*b-c*c)/2)
    f=b*b*route.ell2-a*a*route.g2-D*D
    scale=sum(query.exact_lengths)
    return {
        "name":route.name,"passes":route.passes,"contact":route.contact,"clearance":route.clearance,
        "g2":str(route.g2),"ell2":str(route.ell2),"yaw":route.yaw,
        "ground":math.sqrt(float(route.g2/scale**2)),
        "projected_terminal":math.sqrt(float(route.ell2/scale**2)) if route.ell2>=0 else None,
        "D_exact":str(D),"signed_rational":str(f),"squared_margin":str(f*f-4*a*a*D*D*route.g2),
    }


def specifications(tag:str,query:Query,case:dict[str,Any]) -> list[tuple[str,Callable[[],MotionPath | None]]]:
    if tag in {"T1","T2","T3","T4","T5"}:
        return [("reference",lambda:fixture_path(tag,query))]
    if tag.startswith("P-"):
        rated=classify_pitch_turn(query)
        return [(name,lambda name=name:pitch_path(query,name))
                for name,route in (("M",rated.meridian),("T",rated.transverse)) if route.passes]
    if tag.startswith("Y-"):
        return [("Y",lambda:yaw_path(query,case.get("diagonal")))]
    requested={"A06":4,"A07":5,"A13":3,"W-NEAR-FOLD":5}
    if tag in requested:
        return [("reference",lambda:trace(query,requested[tag]))]
    return []


def case_record(case:dict[str,Any]) -> dict[str,Any]:
    tag=case["id"]
    lengths=xyz(case["abc"])
    if "radial" in case:
        radius,elevation=case["radial"]
        query=Query.from_elevation(lengths,radius,elevation)
    else:
        query=Query(lengths,xyz(case["p"]))
    record=analyze_query(query)
    record.update(id=tag,label=case.get("label",DISPLAY.get(tag,tag)),
                  group="arm" if len(tag)<3 else "turn" if tag in {"T1","T2","T3","T4","T5"} else "control")
    rated=classify_pitch_turn(query)
    record["pitch_turn"]={
        "status":rated.status,"component_full":rated.component_full,"obstruction":rated.obstruction,
        "meridian":route_data(query,rated.meridian),"transverse":route_data(query,rated.transverse),
        "forbidden":[[u,forbidden_pitch(query,u)] for u in np.linspace(0,math.tau,181)]
        if rated.status=="NO" else [],
    }
    y=classify_yaw_turn(query,case.get("diagonal"))
    record["yaw_turn"]={"status":y.status,"diagonal":y.diagonal,"interval":y.interval,
                        "diagonal2_exact":str(y.diagonal2_exact),"seam":query.theta or 0.,
                        "reason":y.reason}
    poses=[]
    for image in record["images"]:
        joint=image["joint"]
        arcs=image["arcs"]
        angles={x%math.tau for a,b in arcs for x in (a,(a+b)/2,b)}
        for angle in (0.,math.pi/2,math.pi,1.5*math.pi):
            if any(a<=angle<=b for a,b in arcs):
                angles.add(angle)
        for angle in sorted(angles):
            alternatives=[pose_data(query,item) for item in lift(query,joint,angle)]
            poses.append({"joint":joint,"angle":angle,"alternatives":alternatives,
                          "status":"VERIFIED" if alternatives else "OPEN"})
    record["poses"]=poses
    paths=[]
    for route,constructor in specifications(tag,query,case):
        try:
            path=constructor()
            if path is None:
                continue
            status=replay(query,path,360,keep_samples=True)
            if status["status"]=="VERIFIED":
                status["refinements"]=[replay(query,path,n) for n in (720,1440)]
                motion=record["images"][path.joint-1]["motion"]
                motion.update(replay=status["status"],regular="YES" if path.regular else motion["regular"])
            paths.append({**status,"route":route})
        except (ArithmeticError,ValueError) as exc:
            paths.append({"route":route,"status":"OPEN","reason":str(exc),"samples":[]})
    record["paths"]=paths
    record["path"]=next((p for p in paths if p["status"]=="VERIFIED"),None)
    if tag=="W-NEAR-FOLD":
        record["signed_pair"]={"angles":[math.pi/2,0.],"admitted":wrist_pair(query,math.pi/2,0.),
                              "lifts":[pose_data(query,p) for p in wrist_lifts(query,math.pi/2,0.)]}
    return record


def scientific_claims() -> dict[str,Any]:
    return {
        "scope":"Ideal ordered URU, pinned tip in base XYZ, arbitrary tool direction and roll.",
        "claims":[
            {"joint":1,"image":"exact projected yaw cones","turn":"exact full yaw condition, constant diagonal",
             "reason":"A single worst-yaw diagonal works at every yaw. Explicit pole dwells join the two physical limits.",
             "open":"General regular-only or dwell-free classification."},
            {"joint":2,"image":"analytic event partition of reachable pitch",
             "turn":"M or T exact closed-turn equivalence",
             "reason":"The maximizing pitch has degree zero. A nonzero pitch winding must cross it, forcing a full fixed-yaw slice.",
             "open":"Component-full and open-sweep status in the three elevated blocked strata; general regular-only turns."},
            {"joint":3,"image":"reverse diagonal containment","turn":"full elbow image with meridional lift",
             "reason":"The zero diagonal admits a shared folded family with a compensating wrist pitch.",
             "open":"Regular-only turns at collinear contacts."},
            {"joint":4,"image":"signed diameter in coupled convex wrist region","turn":"pole spin or nonpolar construction",
             "reason":"Pole spin can move the tool frame without changing the tool axis.",
             "open":"Regular nonpolar rotation outside strict-region arguments."},
            {"joint":5,"image":"radial image of the coupled wrist region","turn":"rim-segment construction",
             "reason":"Opposite pole dwells and shared proximal free families preserve closure.",
             "open":"General dwell-free and regular-only scope."},
        ],
        "counterexamples":["A05: full pitch image across disconnected yaw strips, no pitch turn.",
                           "P-BLOCK: full shoulder yaw and pitch at nonzero height, neither pitch turn route can close."],
        "display_limits":"An angular gap below binary64 endpoint separation remains open in the display."
    }


def write_bundle(output:Path) -> None:
    ledger={p.relative_to(output).as_posix():sha(p) for p in sorted(output.rglob("*")) if p.is_file()}
    (output/"SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for name,digest in ledger.items()))
    with zipfile.ZipFile(output/"URU_01C_Offline.zip","x",zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name in sorted([*ledger,"SHA256SUMS"]):
            meta=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            archive.writestr(meta,(output/name).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)


def build(output:Path,seed:int,jobs:int,baseline:Path|None) -> None:
    identity=verify_reference()
    output.mkdir(parents=True,exist_ok=False)
    controls=load_controls(CASE_SOURCE)
    arms=read(WORKSPACE_SOURCE)["cases"]
    reference=read(CONFIG/"grid.json")
    with concurrent.futures.ProcessPoolExecutor(max_workers=jobs) as pool:
        numerical=[pool.submit(section,row["elevation"],row) for row in reference["sections"]]
        old=pool.submit(run_checks,controls,arms,seed)
        challenge=pool.submit(independent_challenge,read(CONFIG/"challenge.json"))
        rows=[future.result() for future in numerical]
        original=old.result()
        independent=challenge.result()
    cases=[case_record(row) for row in fixture_arms(arms)+controls["cases"]+controls["turns"]+guide_cases()]
    poses=[{"id":case["id"],"joint":p["joint"],"angle":p["angle"]}
           for case in cases for p in case["poses"] if p["status"]=="OPEN"]
    witness_failures=[{"id":case["id"],**path} for case in cases for path in case["paths"]
                      if path["status"]!="VERIFIED" or any(k["status"]!="VERIFIED" for k in path.get("refinements",[]))]
    verification={
        "01B":original,"challenge":independent,"sections":[{k:v for k,v in r.items() if k!="points"} for r in rows],
        "stored_pose_open":poses,"named_path_open":witness_failures,
        "scope":"Algebraic classifications and separately measured FK replays.",
    }
    register=scientific_claims()
    data={"schema":"uru.01c.review.v1","cases":cases,"claims":register,
          "design":{"order":JOINT_ORDER,"sections":rows,
                    "vertices":[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]],
                    "boundaries":["u=0","v=0","w=0"],
                    "scope":"Exact authored radii at five elevations. Lattice points are individual queries."}}
    write(output/"data.json",data)
    (output/"atlas-data.js").write_bytes(b"window.uru01c="+encoded(data).replace(b"<",b"\\u003c")
                                          +b";\nwindow.uru01b=window.uru01c;\n")
    write(output/"verification.json",verification)
    write(output/"proof-register.json",register)
    for file in sorted(UI.iterdir()):
        if file.is_file() and file.suffix in {".html",".js",".css",".cjs"}:
            shutil.copy2(file,output/file.name)
    for file in HELPERS:
        shutil.copy2(file,output/file.name)
    if PROOFS.is_file():
        shutil.copy2(PROOFS,output/"methods.md")
        pitch_proof=PROOFS.with_name("01C_PITCH_TURN.md")
        shutil.copy2(pitch_proof,output/"pitch-proof.md")
    (output/"comparison-01b.md").write_text(
        "# Verified 01B comparator\n\n"
        "The original 01B Atlas and its release remain in research/uru-01b-ideal. "
        "Its four canonical outputs were reproduced before changing this checkout.\n\n"
        "The archived failure probes record 168 changed tool or elbow rows and 77 unreachable rows at each "
        "old tilted section, seven stale starting poses, and the T2 stale assembly export. "
        "01C compares analytical decisions from exact radius data and tests the corrected physical path state.\n\n"
        "[Archived numerical probes](baseline/old-probes.json) · [Archived viewer probe](baseline/old-viewer.json)\n",
        encoding="utf-8",
    )
    if baseline:
        receipt=output/"baseline"
        receipt.mkdir()
        for file in sorted(baseline.iterdir()):
            if file.is_file() and file.suffix in {".md",".txt",".log",".json",".tar"}:
                shutil.copy2(file,receipt/file.name)
    write(output/"manifest.json",{
        "schema":"uru.01c.release.v1","source":identity,"seed":seed,
        "canonical_data":{name:sha(output/name) for name in CANONICAL},
        "review_state":"browser and reproduction outcomes are attached by attest_uru_01c.py",
    })
    if verify_reference()["source_files"]!=identity["source_files"]:
        raise ValueError("an executable input changed during the build")
    (output/"replay.sh").write_text(
        '#!/bin/sh\nset -eu\ncd "$REPOSITORY"\n'
        'export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1\n'
        f'"${{PYTHON:-python3}}" -B scripts/run_uru_01c.py --suite review --seed {seed} --output "$OUTPUT"\n'
        'node docs/paper/interactive/pointing_lab/ideal_joint_atlas_01c/check_atlas.cjs "$OUTPUT/index.html"\n'
    )
    write_bundle(output)
    print(output/"index.html")


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite",choices=["review"],default="review")
    parser.add_argument("--seed",type=int,default=1201801)
    parser.add_argument("--jobs",type=int,default=5)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--baseline",type=Path)
    args=parser.parse_args()
    build(args.output.resolve(),args.seed,args.jobs,args.baseline)


if __name__=="__main__":
    main()
