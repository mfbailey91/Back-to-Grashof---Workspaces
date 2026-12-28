#!/usr/bin/env python3
"""Produce nominal independent pose, selected rays, and global-scope inspection pins."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.verify import verify_pose
from grashof_workspace.pointing_families.uru_02f3.directions import (
    heading,
    verify_heading,
)
from grashof_workspace.pointing_families.uru_02f3.inner_alignment import (
    BoundaryEngine,
    reopen_position,
)
from grashof_workspace.pointing_families.uru_02f3.nominal import (
    nominal_exclusion,
    nominal_profile,
    verify_nominal,
)
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice


def inspection(request, ray, engine):
    q = physical_input(request)
    position = engine.point(request)
    if encoded(reopen_position(request, json.loads(encoded(position)))) != encoded(
        position
    ):
        raise ValueError("physical position failed JSON readback")
    full = nominal_exclusion(q)
    if full is None or not verify_nominal(q, full):
        raise ValueError("nominal obstruction did not reopen")
    permitted = heading(q, ray)
    blocked = (
        heading(q, full["missing_ray"]) if full["missing_ray"] is not None else None
    )
    if (
        not verify_heading(q, ray, permitted)
        or blocked is not None
        and not verify_heading(q, full["missing_ray"], blocked)
    ):
        raise ValueError("selected ray did not reopen")
    if position.get("witness") is not None:
        verify_pose(q, position["witness"])
    if permitted.get("witness") is not None:
        verify_pose(q, permitted["witness"])
    return {
        "input": request,
        "position": position,
        "nominal_full_proof": full,
        "candidate_heading": permitted,
        "missing_heading": blocked,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    specs = json.loads(args.registration.read_bytes())
    engine = BoundaryEngine()
    controls = {}
    for name, spec in specs.items():
        if not name.startswith(("09-", "10-", "W-")) or not name.endswith("-27"):
            continue
        lattice = Lattice.create(spec)
        a, b, c = map(Fraction, lattice.input["abc"])
        # Q1=Q2=Q4=Q5=0 and Q3=90 degrees gives the cardinal −Z tool ray.
        request = {**lattice.input, "p": [str(a), "0", str(-b - c)]}
        controls[name] = inspection(request, [0, 0, -1], engine)
        if controls[name]["candidate_heading"]["strict_status"] != "YES":
            raise ValueError(
                "cardinal physical inspection pin lost its independently checked ray"
            )
    for cap in (90, 89):
        name = f"w-q4-{cap}-section"
        lattice = Lattice.create(specs[name])
        index = lattice.volume_index([0.0, 0.5, 1.0])
        if index is None:
            raise ValueError("matched W section lost its literal inspection pin")
        directed = {
            "schema": "uru.02f3.signed-squares.v1",
            "squares": ["-3/4", "1/4", "0"],
        }
        controls[name] = inspection(lattice.physical(index), directed, engine)
    scope = {}
    for name in ("w5-15-27", "wfree-15-27"):
        q = Lattice.create(specs[name]).template
        scope[name] = {
            "physical_id": q.identity,
            "nominal_theorem_applies": nominal_profile(q) is not None,
        }
    with args.output.open("xb") as stream:
        stream.write(encoded({"nominal": controls, "outside_nominal_scope": scope}))
    for name, check in controls.items():
        print(
            name,
            check["position"]["status"],
            check["candidate_heading"]["strict_status"],
            check["nominal_full_proof"]["full_status"],
            check["nominal_full_proof"]["case"],
            flush=True,
        )


if __name__ == "__main__":
    main()
