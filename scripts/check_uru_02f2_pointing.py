#!/usr/bin/env python3
"""Exercise the registered position and pointing distinctions through the engine."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f2.engine import (
    Engine,
    position_input,
    reopen_position,
)
from grashof_workspace.pointing_families.uru_02f2.pointing import verify_pointing


def require(value, why):
    if not value:
        raise ValueError(why)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    engine = Engine()
    results = {}

    def inspect(name, row, *, position, heading=None, full=None):
        sample = engine.point(row)
        actual = reopen_position(row, sample)
        require(actual["status"] == position, f"{name}: position changed")
        if heading is not None:
            require(actual["heading"]["status"] == heading, f"{name}: requested heading changed")
        if full is not None:
            require(actual["full_pointing"]["strict_status"] == full, f"{name}: full grade changed")
        if position == "YES" and row.get("heading") is not None:
            q = physical_input(position_input(row))
            require(verify_pointing(q, row.get("heading"), actual["heading"], actual["full_pointing"]),
                    f"{name}: independent pointing readback failed")
        results[name] = {"input": row, "record": actual}
        return actual

    ideal = {"abc": [1, 1, ".25"], "p": [1, 0, 0], "heading": [1, 0, 0]}
    narrow = {**ideal, "stops": [[-14, 14], None, [80, 140], None, None]}
    wide = {**ideal, "stops": [[-15, 15], None, [80, 140], None, None]}
    a = inspect("W-15", wide, position="YES", heading="YES", full="YES")
    b = inspect("W-14-positive-x", narrow, position="YES", heading="YES", full="NO")
    rejected = inspect("W-14-near-tangent", {**narrow, "heading": ["9/41", "-40/41", "0"]},
                       position="YES", heading="NO", full="NO")
    require("witness" not in rejected["heading"], "a blocked heading supplied a fabricated pose")
    require(b["profile_id"] == rejected["profile_id"] and b["request_id"] == rejected["request_id"]
            and b["calculation_id"] == rejected["calculation_id"]
            and b["evidence_hash"] == rejected["evidence_hash"], "heading edit changed the position receipt")
    require(a["p"] == b["p"] == rejected["p"], "same target lost on heading or limits edit")

    stops = [[-60, 60], [-135, 120], [15, 145], [-90, 90], [-165, 165]]
    target = {"abc": [1, 1, .25], "p": [0, .5, 1], "stops": stops}
    contact = inspect("W-contact", target, position="YES")
    tightened = [*stops[:3], [-89, 89], stops[4]]
    inspect("W-wrist-stop-removed", {**target, "stops": tightened}, position="NO", heading="NO", full="NO")
    witness = contact["witness"]
    require(math.isclose(math.degrees(witness["physical"][0]), 60., abs_tol=1e-10)
            and math.isclose(math.degrees(witness["physical"][3]), 90., abs_tol=1e-10),
            "the accepted W contact changed its physical stop configuration")

    a09 = {"abc": [1.5, .75, .75], "p": [-.35826923076923073, -.47769230769230764, .17913461538461536]}
    recovered = inspect("09-gap-raised-shoulder", {**a09,
        "stops": [[-60,60], [-135,122], [15,145], [-165,165], [-165,165]]}, position="YES")
    require(recovered["witness"] is not None, "Arm 09 recovery has no verified pose")

    with args.output.open("x", encoding="utf-8") as stream:
        json.dump({"gate": "PASS", "controls": results, "cache": engine.counters()},
                  stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"gate": "PASS", "controls": len(results)}))


if __name__ == "__main__":
    main()

