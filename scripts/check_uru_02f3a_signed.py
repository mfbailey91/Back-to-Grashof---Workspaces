#!/usr/bin/env python3
"""Replay signed elbow views from physical requests and save the checked evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f2.engine import position_input
from grashof_workspace.pointing_families.uru_02f3.cover import CoverPolicy, bounds, cover, verify_cover
from grashof_workspace.pointing_families.uru_02f3.directions import heading, patch_conditions, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from grashof_workspace.pointing_families.uru_02f3.signed_view import project_elbow, verify_projection

POLICY = CoverPolicy(768, 7, "map")


def write(path, data):
    with path.open("x") as out:
        json.dump(data, out, indent=2)
        out.write("\n")


def containing_leaves(proof, ray):
    """Report every closed cube leaf containing the rational direction."""
    values = tuple(Fraction(x) for x in ray)
    extent = max(map(abs, values))
    found = []
    for row in proof["leaves"]:
        face = row["face"]
        axis = face // 2
        if values[axis] != (extent if face % 2 == 0 else -extent):
            continue
        coordinates = (x / extent for i, x in enumerate(values) if i != axis)
        if all(span.lo <= value <= span.hi
               for span, value in zip(bounds(row["path"]), coordinates, strict=True)):
            found.append(row)
    return found


def replay(physical, branch):
    q = physical_input(position_input(physical))
    requested = physical["heading"]
    picked = heading(q, requested)
    projection = project_elbow(q, branch, asdict(POLICY))
    signed = cover(q, POLICY, projection=projection) if projection["status"] == "READY" else None
    union = cover(q, POLICY)
    signed_leaves = containing_leaves(signed, requested) if signed else []
    _, unit, _ = parse_ray(requested)
    signed_point = patch_conditions(q, unit, detail=True, elbow_sign=projection["elbow_sign"])
    reopened = {"heading": verify_heading(q, requested, picked),
                "projection": verify_projection(q, projection, branch, asdict(POLICY)),
                "signed": verify_cover(q, signed, projection=projection) if signed else None,
                "union": verify_cover(q, union, projection=None)}
    candidates = [picked["witness"], *picked["alternatives"]]
    witness = next((pose for pose in candidates if pose and pose["elbow_sign"] in
                    (0, projection["elbow_sign"])), None)
    body = {"physical_request": physical, "physical_id": q.identity, "heading": picked,
            "projection": projection, "signed_map": signed, "union_map": union,
            "signed_ray_conditions": signed_point, "signed_ray_leaves": signed_leaves,
            "same_configuration_witness": witness, "reopened": reopened}
    summary = {"physical_id": q.identity, "view": branch, "union_map": union["status"],
               "signed_map": signed["status"] if signed else "UNCOMPUTED",
               "signed_map_area": signed["area"]["parameter_area"] if signed else None,
               "signed_ray": signed_point["kind"],
               "signed_ray_leaf_states": [row["state"] for row in signed_leaves],
               "heading": picked["strict_status"],
               "physical_q3_degrees": math.degrees(witness["physical"][2]) if witness else None,
               "q3_physical_stop_clearance_degrees":
                   math.degrees(witness["stop_clearance"][2])
                   if witness and witness["stop_clearance"][2] is not None else None,
               "reopened": reopened}
    return body, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True, help="physical contracts only")
    parser.add_argument("--output", type=Path, required=True, help="fresh evidence directory")
    args = parser.parse_args()
    frozen = args.inputs.read_bytes()
    rows = [row for row in json.loads(frozen) if row["scenario"] == "branch-inspection"]
    if not rows:
        raise SystemExit("No branch-inspection requests were present")
    args.output.mkdir()
    recorded = []
    for i, row in enumerate(rows, 1):
        result, summary = replay(row["request"], row["branch"])
        name = f"signed-{i:02d}.json"
        write(args.output / name, result)
        recorded.append({"contract": row["id"], "evidence": name, **summary})
    report = {"physical_inputs_sha256": hashlib.sha256(frozen).hexdigest(),
              "cover_policy": asdict(POLICY), "cases": recorded}
    write(args.output / "summary.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
