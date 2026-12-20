#!/usr/bin/env python3
"""Verify central and noncentral edited sections against independent point calls."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from run_uru_02f2_grids import read, rows_in, save

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, compact

REQUIRED = ("09-edited-27", "10-edited-27", "W-edited-27", "W-edited-41")
ENGINE = Engine()


def indices(n, axis, slice_index):
    """Independent flattening i+n(j+nk) with the other axes increasing first."""
    if axis == "x":
        return [slice_index+n*(j+n*k) for k in range(n) for j in range(n)]
    if axis == "y":
        return [i+n*(slice_index+n*k) for k in range(n) for i in range(n)]
    if axis == "z":
        return [i+n*(j+n*slice_index) for j in range(n) for i in range(n)]
    raise ValueError("unknown section axis")


def solve_plane(task):
    name, spec, axis, slice_index = task
    volume = Grid.create(spec)
    offset = volume.values[slice_index]
    plane = Grid.create({**spec, "axis": axis, "offset": offset})
    coords = indices(volume.n, axis, slice_index)
    if len(coords) != len(set(coords)) or len(coords) != plane.total:
        raise ValueError("section point inventory changed")
    rows = []
    for plane_index, volume_index in enumerate(coords):
        physical = plane.point(plane_index)
        if encoded(physical["p"]) != encoded(volume.point(volume_index)["p"]):
            raise ValueError(f"cross-axis location differs at {name}/{axis}/{volume_index}")
        rows.append(compact(volume_index, ENGINE.point(physical)))
    return name, axis, slice_index, {"offset": offset, "n": volume.n, "grid": plane.metadata(),
                                    "rows": rows, "sha256": digest(rows)}


def solve(args):
    specifications = read(args.registration)["specs"]
    if not all(name in specifications for name in REQUIRED):
        raise ValueError("missing edited volume profile")
    tasks = []
    for name in REQUIRED:
        g = Grid.create(specifications[name])
        mid = g.n//2
        tasks.extend((name, specifications[name], axis, i) for axis in "xyz"
                     for i in (mid-g.n//4, mid, mid+g.n//4))
    args.output.mkdir()
    inventory = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for name, axis, i, result in pool.map(solve_plane, tasks):
            file = f"{name}-{axis}-{i}.json"
            save(args.output / file, result)
            inventory.append({"file": file, "volume": name, "axis": axis, "slice_index": i,
                              "rows": len(result["rows"]), "sha256": result["sha256"]})
    save(args.output / "seal.json", {"schema": "uru.02f2.direct-planes.v1", "planes": inventory,
                                    "registration": digest(specifications), "total": sum(p["rows"] for p in inventory)})
    print(json.dumps({"planes": len(inventory), "rows": sum(p["rows"] for p in inventory)}), flush=True)


def score(args):
    registration = read(args.volumes / "registration.json")
    volume_seal = read(args.volumes / "seal.json")
    direct = read(args.planes / "seal.json")
    if (direct["schema"] != "uru.02f2.direct-planes.v1" or len(direct["planes"]) != 36
            or direct["registration"] != volume_seal["registry"]
            or direct["registration"] != digest(registration["specs"])):
        raise ValueError("section registration or inventory changed")
    if len({p["file"] for p in direct["planes"]}) != 36:
        raise ValueError("duplicate plane files")
    result = []
    mismatches = []
    for name in REQUIRED:
        grid = Grid.create(registration["specs"][name])
        lookup = list(rows_in(args.volumes, name))
        if len(lookup) != grid.total:
            raise ValueError("volume inventory incomplete")
        slice_ids = {grid.n//2-grid.n//4, grid.n//2, grid.n//2+grid.n//4}
        planes = [row for row in direct["planes"] if row["volume"] == name]
        if len(planes) != 9 or {(p["axis"], p["slice_index"]) for p in planes} != {
            (axis, i) for axis in "xyz" for i in slice_ids
        }:
            raise ValueError("incorrect central or noncentral plane inventory")
        for p in planes:
            point = read(args.planes / p["file"])
            rows = point["rows"]
            expected = indices(grid.n, p["axis"], p["slice_index"])
            if not (len(rows)==p["rows"]==grid.n**2 and digest(rows)==point["sha256"]==p["sha256"]
                    and point["offset"]==grid.values[p["slice_index"]]
                    and [row["index"] for row in rows]==expected):
                raise ValueError("unsealed plane records")
            failed = []
            for index, actual in zip(expected, rows, strict=True):
                reference = lookup[index]
                if encoded(actual) != encoded(reference):
                    diffs = {k: [reference.get(k), actual.get(k)] for k in reference.keys() | actual.keys()
                             if encoded(reference.get(k)) != encoded(actual.get(k))}
                    failed.append({"index": index, "p": reference["p"], "differences": diffs})
            mismatches.extend({"file": p["file"], **fail} for fail in failed)
            result.append({**p, "mismatches": len(failed), "offset": point["offset"]})
    summary = {"gate": "HELD" if mismatches else "PASS", "planes": result, "rows": direct["total"],
               "mismatches": mismatches}
    save(args.output, summary)
    print(json.dumps({"gate": summary["gate"], "planes": len(result), "rows": direct["total"],
                      "mismatches": len(mismatches)}), flush=True)
    if mismatches:
        raise SystemExit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    actions = p.add_subparsers(dest="action", required=True)
    gen = actions.add_parser("solve")
    gen.add_argument("--registration", type=Path, required=True)
    gen.add_argument("--output", type=Path, required=True)
    gen.add_argument("--workers", type=int, default=6)
    check = actions.add_parser("score")
    for name in ("planes", "volumes", "output"):
        check.add_argument("--"+name, type=Path, required=True)
    args = p.parse_args()
    (solve if args.action == "solve" else score)(args)


if __name__ == "__main__":
    main()

