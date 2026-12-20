#!/usr/bin/env python3
"""Reproduce the registered A4 position cases and export reopened proof trees."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.solver import decide
from grashof_workspace.pointing_families.uru_02f1.verify import reopen
from grashof_workspace.pointing_families.uru_02f2.engine import Grid
from grashof_workspace.pointing_families.uru_02f2.fallback import POLICY, reopen_fallback, search

ROOT = Path(__file__).resolve().parents[1]


def solve(row):
    return decide(physical_input(row), policy=POLICY, authored=row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inputs = json.loads((ROOT / "configs/uru_02f2a/position_regressions.json").read_bytes())
    registration = json.loads((ROOT / "configs/uru_02f2/grids.json").read_bytes())
    grid = Grid.create(registration["09-edited-27"])
    results = {}
    for name, row in inputs.items():
        is_volume_center = name.isdecimal()
        if is_volume_center and row != grid.point(int(name)):
            raise ValueError("physical input did not round trip through the registered lattice")
        query = physical_input(row)
        original = solve(row)
        if reopen(original)["status"] != "OPEN":
            raise ValueError("02F.1 baseline is no longer OPEN")
        cases = [("complete", {}), ("budget_interruption", {"max_calls": 1})]
        if is_volume_center:
            cases.append(("coarse", {"pieces": 2}))
        results[name] = {"request": row, "original": original, "cases": {}}
        for mode, options in cases:
            proof = search(query, original, solve, **options)
            reopened = reopen_fallback(query, original, proof)
            expected = ("NO" if is_volume_center else "YES") if mode == "complete" else "OPEN"
            if reopened["status"] != expected:
                raise ValueError(f"unexpected {name} {mode} status")
            results[name]["cases"][mode] = {"proof": proof, "reopened": reopened}
    with args.output.open("xb") as stream:
        stream.write(encoded({"gate": "PASS", "ticket": "A4", "studies": results}))
    print(f"A4 PASS {len(results)} registered physical requests")


if __name__ == "__main__":
    main()
