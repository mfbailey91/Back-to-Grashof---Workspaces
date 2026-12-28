#!/usr/bin/env python3
"""Compare point receipts with separately reopened 02G meridians and ray boxes."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_comparison(release, source):
    checked = 0
    for line in (release/"SHA256SUMS").read_text().splitlines():
        sha, path = line.split("  ", 1)
        candidate = (release/path).resolve()
        if not candidate.is_relative_to(release.resolve()) or digest(candidate) != sha:
            raise ValueError(f"02G release member differs: {path}")
        checked += 1
    if checked != 336:
        raise ValueError("02G review inventory differs")
    archive = release/"evidence/URU_02G_Source.zip"
    with zipfile.ZipFile(archive) as saved:
        manifest = json.loads(saved.read("manifest.json"))
        for name, spec in manifest["files"].items():
            file = (source/name).resolve()
            if (not file.is_relative_to(source.resolve()) or digest(file) != spec["sha256"]
                    or hashlib.sha256(saved.read("overlay/"+name)).hexdigest() != spec["sha256"]):
                raise ValueError(f"02G live/extracted readback dependency differs: {name}")
    return {"release_files": checked, "source_overlay": len(manifest["files"]), "source_sha256": digest(archive)}


def normalized_radius(bearing, target):
    x, y, _ = target
    u, v = map(Q, bearing)
    if x*v != y*u or x*u+y*v <= 0:
        raise ValueError("position does not lie on the declared positive bearing")
    return x*x+y*y


def radial_target(bearing, radius, z):
    u, v = map(Q, bearing)
    r2 = u*u+v*v
    numerator = math.isqrt(r2.numerator)
    denominator = math.isqrt(r2.denominator)
    if Q(numerator,denominator)**2 == r2:
        norm = Q(numerator,denominator)
    else:
        one = 1 << 100
        norm = Q(math.isqrt(r2.numerator*one*one//r2.denominator), one)
    return radius*u/norm, radius*v/norm, z


def ticket(view, file, scope, leaf, state, rect, target, *, exact, distance=None):
    r2 = normalized_radius(view.bearing,target)
    a,b,c,d = rect
    if not a>=0 or not a*a <= r2 <= c*c or not b <= target[2] <= d:
        raise ValueError(f"position outside certified leaf {file}:{leaf}")
    return {"file": file, "selection": scope, "leaf": leaf, "leaf_state": state, "source_sha256": view.sha256,
            "exact_mapping": exact, "support": "whole leaf rectangle",
            "xyz": list(map(str,target)), "shell_lengths": [str(Q(x)) for x in view.lengths],
            "rect": list(map(str,rect)), "r_squared": str(r2), "distance": None if distance is None else str(distance)}


def controls(path, score):
    from grashof_workspace.pointing_families.uru_02g.readback import RayReadback, SectionReadback

    ray_mode = path.parent.name == "rays"
    view = (RayReadback if ray_mode else SectionReadback).open(path)
    rows = []
    if ray_mode:
        def get_ticket(key, label, distance):
            lo, hi = view.intervals[key]
            r,z = view.dr*distance, view.dz*distance
            a,c = lo*view.dr,hi*view.dr
            b,d = sorted((lo*view.dz,hi*view.dz))
            p = radial_target(view.bearing, r, z)
            exact = normalized_radius(view.bearing,p) == r*r
            return ticket(view,path.name,label,key,view.rows[key]["state"],(a,b,c,d),p,
                          exact=exact,distance=distance)

        for state in ("IN","OUT"):
            keys = sorted((k for k,r in view.rows.items() if r["state"] == state),
                          key=lambda k:view.intervals[k])
            for q in (1, 2, 3):
                key = keys[len(keys)*q//4]
                rows.append(get_ticket(key,f"ray{q}-{state}",sum(view.intervals[key])/2))
        for i,cross in enumerate(score.get("transitions", []),1):
            lo,hi = map(Q,cross["band"]["interval"])
            for side, height, state in zip((1,0),(lo,hi),cross["sense"],strict=True):
                key = next(k for k,v in view.intervals.items() if v[side] == height and view.rows[k]["state"] == state)
                rows.append(get_ticket(key,f"crossing-{i}-side-{side}",sum(view.intervals[key])/2))
    else:
        def for_cell(cell, label, target=None):
            a,b,c,d = view.physical(cell)
            if target is None:
                target = radial_target(view.bearing,(a+c)/2,(b+d)/2)
            return ticket(view,path.name,label,cell.id,cell.state,(a,b,c,d),target,exact=True)

        for state in ("IN","OUT"):
            selected = [c for c in view.cells if c.state == state]
            for q in (1,2,3):
                rows.append(for_cell(selected[len(selected)*q//4], f"section{q}-{state}"))
        if view.arm == "09":
            a,b,c,d = map(Q, score["gap_meridian_area"]["rect"])
            x = (a+c)/2
            z = (b+d)/2
            target = radial_target(view.bearing,x,z)
            cells = set(view.cell_ids(x,z))
            cell = next(c for c in view.cells if c.id in cells and c.state == "OUT")
            rows.append(for_cell(cell,"arm09-gap-area",target))
        if view.arm == "10":
            point = tuple(map(Q,score["probes"][0]["literal_xyz"]))
            r2 = normalized_radius(view.bearing,point)
            z = point[2]
            for cell in view.cells:
                if cell.state != "IN":
                    continue
                a,b,c,d = view.physical(cell)
                if b <= z <= d and a*a <= r2 <= c*c:
                    rows.append(for_cell(cell,"arm10-exact-pocket",point))
                    break
            else:
                raise ValueError("exact Arm 10 literal was not in the IN cover")
    return {"archive": path.name,"sha256":view.sha256,"rows":rows}


def extract(release, output):
    evidence = release/"evidence"
    scores = load(evidence/"score.json")
    references = sorted((row["file"], name, row) for name in ("sections","rays") for row in scores[name])
    paths = [evidence/"production"/kind/file for file,kind,_ in references]
    if len(paths) != 9:
        raise ValueError("expected all nine reopened geometric inputs")
    with ProcessPoolExecutor(max_workers=int(os.environ.get("URU_02F1_COMPARISON_WORKERS","3"))) as pool:
        data = list(pool.map(controls,paths,[row for _,_,row in references]))
    for row,(_,_,required) in zip(data,references,strict=True):
        if row["sha256"] != required["sha256"]:
            raise ValueError("02G readback did not match score receipt")
    write(output, {"geometries": data, "selection": "state quartiles plus registered gap, pocket and crossings"})


def write(path, data):
    with path.open("x") as stream:
        json.dump(data,stream,sort_keys=True,allow_nan=False,separators=(",",":"))
        stream.write("\n")


def compare(release, source, opened, output):
    from grashof_workspace.pointing_families.uru_02f.request import Request, encoded
    from grashof_workspace.pointing_families.uru_02f1.solver import decide
    from grashof_workspace.pointing_families.uru_02f1.verify import reopen

    inventory = verify_comparison(release,source)
    if not opened.exists():
        env = {**os.environ,"PYTHONPATH":str(source/"src"),"PYTHONDONTWRITEBYTECODE":"1"}
        subprocess.run((sys.executable,str(Path(__file__).resolve()),str(release),str(source),
                        "--opened",str(opened),"--extract"), env=env, check=True)
    data = load(opened)
    scores = load(release/"evidence/score.json")
    declared = {r["file"]:r["sha256"] for section in ("sections","rays") for r in scores[section]}
    if {geo["archive"]:geo["sha256"] for geo in data["geometries"]} != declared:
        raise ValueError("missing or changed 02G reopened cohort")
    rows = []
    for geo in data["geometries"]:
        for control in geo["rows"]:
            req = Request.create(tuple(control["shell_lengths"]),tuple(control["xyz"]))
            raw = decide(req)
            receipt = json.loads(encoded(raw))
            reopen(receipt)
            point = receipt["lanes"]["combined"]
            wanted = {"IN":"YES","OUT":"NO"}[control["leaf_state"]]
            contradicts = point["strict_status"] in {"YES","NO"} and point["strict_status"] != wanted
            unexpected_pose = point["status"] == "YES" and wanted == "NO"
            rows.append({**control, "point_status":point["status"], "strict_status":point["strict_status"],
                         "point_method":point["method"], "point_receipt":receipt,"matches":point["status"]==wanted,
                         "contradiction":contradicts, "unexpected_numeric_pose":unexpected_pose})
    exact_rows = [r for r in rows if r["exact_mapping"]]
    diagnostic_rows = [r for r in rows if not r["exact_mapping"]]
    bounds_conflicts = sum(r["contradiction"] for r in rows)
    exact_unresolved = sum(not r["matches"] for r in exact_rows)
    report = {"schema":"uru.02f1.02g-comparison.v1","inventory":inventory,"selection":data["selection"],
              "shared_dependencies":["Family A physical FK and common 02F outward trig arithmetic"],
              "scope":"exact meridian points and separately scoped ray diagnostics",
              "counts":{"exact_meridian":len(exact_rows),"exact_agrees":len(exact_rows)-exact_unresolved,
                        "ray_diagnostics":len(diagnostic_rows),"ray_diagnostic_agrees":sum(r["matches"] for r in diagnostic_rows),
                        "contradicting_box_decisions":bounds_conflicts,
                        "numerical_pose_in_out_box":sum(r["unexpected_numeric_pose"] for r in rows)},
              "gate":"FAIL" if bounds_conflicts else "HELD" if exact_unresolved or any(
                  r["unexpected_numeric_pose"] for r in rows) else "PASS",
              "rows":rows}
    write(output, report)
    print(json.dumps({**report["counts"],"gate":report["gate"]},sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release",type=Path)
    parser.add_argument("source",type=Path)
    parser.add_argument("--opened",type=Path,required=True)
    parser.add_argument("--output",type=Path)
    parser.add_argument("--extract",action="store_true",help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.extract:
        extract(args.release,args.opened)
    elif args.output:
        compare(args.release,args.source,args.opened,args.output)
    else:
        parser.error("--output required")
