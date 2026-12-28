#!/usr/bin/env python3
"""Measure inherited and corrected inner-boundary evidence with physical inputs only."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, position_input
from grashof_workspace.pointing_families.uru_02f3.directions import (
    heading,
    verify_heading,
)
from grashof_workspace.pointing_families.uru_02f3.inner_alignment import (
    BoundaryEngine,
    inner_geometry,
    reopen_position,
)

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_bytes())


def as_wire(value):
    return json.loads(encoded(value))


def inherited_controls():
    configs = ROOT / "configs" / "uru_02f2a"
    yield from read(configs / "position_regressions.json").items()
    for study in read(configs / "study-controls.json"):
        yield study["label"], {k: v for k, v in study["input"].items() if k != "units"}


def measure(requests):
    legacy = Engine(cache=False)
    boundary = BoundaryEngine(cache=False)
    exact, unchanged = {}, {}
    for item in requests:
        request = item["request"]
        row = position_input(request)
        q = physical_input(row)
        if inner_geometry(q) is None:
            continue
        before = legacy.point(row)
        after = boundary.point(row)
        if encoded(reopen_position(row, as_wire(after))) != encoded(after):
            raise ValueError("inner position serialization did not reopen")
        aligned = after["receipt"]["alignment"]["required_direction"]
        opposite = [str(-Fraction(v)) for v in aligned]
        selected = request.get("heading", aligned)
        selected_result = as_wire(heading(q, selected))
        opposed_result = as_wire(heading(q, opposite))
        if not verify_heading(q, selected, selected_result) or not verify_heading(
            q, opposite, opposed_result
        ):
            raise ValueError("exact direction evidence did not reopen")
        exact[item["id"]] = {
            "request": row,
            "before": before,
            "after": after,
            "selected": selected_result,
            "opposite": opposed_result,
        }
    for label, request in inherited_controls():
        row = position_input(request)
        before, after = legacy.point(row), boundary.point(row)
        if encoded(before) != encoded(reopen_position(row, as_wire(after))):
            raise ValueError(f"inherited position control changed: {label}")
        unchanged[label] = {
            "request": row,
            "request_id": after["request_id"],
            "status": after["status"],
            "strict_status": after["strict_status"],
            "evidence_hash": after["evidence_hash"],
        }
    return {"inner_contacts": exact, "inherited_position_controls": unchanged}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physical", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = measure(read(args.physical))
    with args.output.open("xb") as stream:
        stream.write(encoded(evidence))
    for label, row in evidence["inner_contacts"].items():
        before, after = row["before"], row["after"]
        print(
            label,
            before["status"],
            before["strict_status"],
            "→",
            after["status"],
            after["strict_status"],
            "selected",
            row["selected"]["strict_status"],
            "opposite",
            row["opposite"]["strict_status"],
        )
    print(
        f"{len(evidence['inherited_position_controls'])} inherited position controls replayed unchanged"
    )


if __name__ == "__main__":
    main()
