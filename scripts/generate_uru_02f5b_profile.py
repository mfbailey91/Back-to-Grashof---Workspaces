#!/usr/bin/env python3
"""Generate a separate verified 02F.5B detail lattice for a physical profile."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil

from build_uru_02f5a_atlas import javascript_bytes, loss, registered
from grashof_workspace.pointing_families.uru_02f.request import digest
from project_uru_02f5b_spatial import read_phase
from uru_02f5b_spatial import (METHOD_CODES, WINDOW_FIELDS, checked_seal, read_json, readback,
                               seal, solve, stage, stage_read, write)


def project(out, manifest, grids, jobs):
    if len(grids) != 1:
        raise ValueError("An additional profile requires one physical detail lattice.")
    old = grids[0]
    _, b4 = read_phase([out / "b4-readback/readback.json"], "b4", manifest, jobs)
    _, b5 = read_phase([out / "b5-readback/readback.json"], "b5", manifest, jobs)
    fields = dict(old["fields"])
    fields["finite_5a"] = fields["finite"]
    base = list(fields["finite"])
    effective = base.copy()
    reason = list(fields["reason"])
    refs = {}
    for job in jobs:
        physical_id = job["physical_id"]
        first, second = b4.get(physical_id), b5[physical_id]
        first_grade = first["grade"][0] if first else job["baseline"]
        coupled = second["grade"] == "YES"
        if coupled and first_grade == "N":
            raise ValueError(f"Independent proofs contradict at {physical_id}")
        current = "Y" if coupled else first_grade
        chosen = second if current != first_grade else first
        for _, index in job["destinations"]:
            base[index], effective[index] = first_grade, current
            if chosen and chosen["method"] in METHOD_CODES:
                reason[index] = METHOD_CODES[chosen["method"]]
            if first or coupled:
                refs[str(index)] = {"physical_id": physical_id, "b4": first, "b5": second if coupled else None}
    fields["finite_b4"] = "".join(base)
    fields["finite"] = "".join(effective)
    fields["reason"] = "".join(reason)
    fields["position_implied"] = "".join("Y" if grade == "Y" else "U" for grade in effective)
    for reference in ("ideal", "free"):
        fields[reference + "_loss"] = "".join(loss(r, g) for r, g in zip(fields[reference], effective, strict=True))
    reg = old["registration"]
    stats = {**old["statistics"], "count": {name: Counter(column) for name, column in fields.items()}}
    scope = {**old["scope"], "position_implied": "full YES entails some legal configuration"}
    grid = {**reg, "grid_id": digest(reg), "policy": "02F.5B verified extension at registered centers",
            "fields": fields, "inspections": {}, "proof_scope": scope, "proof_refs": refs, "stats": stats}
    return {**grid, "proof": digest(grid)}


def install(grid, atlas, dest):
    manifest = read_json(atlas / "manifest.json")
    if manifest.get("schema") != "uru.02f5b.atlas-view.v1" or not checked_seal(manifest):
        raise ValueError("Select a sealed 02F.5B atlas.")
    profile = next((row for row in manifest["profiles"] if row["id"] == grid["profile"]), None)
    if not profile or any(profile[k] != grid[k] for k in ("abc", "stops")) or grid["window"] in profile["grids"]:
        raise ValueError("The fresh window must match an existing profile with no registered detail window.")
    name = grid["id"]
    entry = {"id": name, "json": "data/" + name + ".json", "script": "data/" + name + ".js",
             "proof": grid["proof"], "grid_id": grid["grid_id"], "stats": grid["stats"]}
    profile["grids"][grid["window"]] = entry
    shutil.copytree(atlas, dest, ignore=shutil.ignore_patterns("atlas-data.js", "manifest.json"))
    write(dest / entry["json"], grid)
    expression = f"window.uru5bAtlasGrids??={{}}; window.uru5bAtlasGrids[{json.dumps(name)}]=".encode()
    (dest / entry["script"]).write_bytes(javascript_bytes(expression, grid))
    extension = seal({**{k: v for k, v in manifest.items() if k != "sha256"},
                      "separate_additional_window": {"parent": manifest["sha256"], "entry": entry}})
    write(dest / "manifest.json", extension)
    (dest / "atlas-data.js").write_bytes(javascript_bytes(b"window.uru5bAtlasIndex=", extension))


def launch(args):
    physical = next(p for p in read_json(args.profiles) if p["id"] == args.profile)
    reg = registered(physical, "detail")
    reg["id"] = physical["id"] + "-detail"
    args.out.mkdir()
    roster_file = args.out / "physical-window.json"
    write(roster_file, [{name: reg[name] for name in WINDOW_FIELDS}])
    staging = args.out / "stage"
    stage(roster_file, staging, args.workers)
    for phase in ("b4", "b5"):
        solved = args.out / phase
        solve(staging, solved, phase, False, args.workers, 32, False)
        readback(staging, solved, args.out / (phase + "-readback"), phase, False, args.workers)
    manifest, grids, jobs = stage_read(staging, recompute=True, workers=args.workers)
    grid = project(args.out, manifest, grids, jobs)
    write(args.out / (grid["id"] + ".json"), grid)
    if args.lab:
        original = args.lab / "uru_02f5b/atlas"
        fresh = args.out / "lab"
        shutil.copytree(args.lab, fresh, ignore=lambda p, _names: {"atlas"} if Path(p) == original.parent else set())
        install(grid, original, fresh / "uru_02f5b/atlas")
        print((fresh / "uru_02f5b/atlas/index.html").resolve().as_uri()+"?profile="+args.profile, flush=True)
    print(grid["id"], grid["stats"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, required=True, help="The original physical profiles.json")
    parser.add_argument("--profile", default="P060")
    parser.add_argument("--lab", type=Path, help="Optional current 02F.5B Lab to copy and extend")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    launch(parser.parse_args())


if __name__ == "__main__":
    main()
