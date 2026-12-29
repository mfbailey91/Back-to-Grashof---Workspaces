#!/usr/bin/env python3
"""Time the same decoded-wire query for one sealed comparison candidate."""

import argparse
from fractions import Fraction as Q
from pathlib import Path
from time import perf_counter

from uru_02h1 import verify_wires
from uru_02h1_frozen import measure_query, peak_bytes

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g3.rear_seam import open_wires


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--frozen", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--method", required=True, choices=("V", "C", "C1"))
    parser.add_argument("--variant", required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--level", type=int, choices=(1, 2, 3), required=True)
    args = parser.parse_args()
    want = (args.method, args.variant, args.case, args.level)
    db = records.unseal(records.read(args.run / "results/candidates.json"))
    matches = [row for row in db["rows"]
               if tuple(row[field] for field in ("method", "variant", "case", "level")) == want]
    if len(matches) != 1:
        raise ValueError("the timing request does not identify one sealed wire pair")
    row = matches[0]
    model = records.read(args.models)[args.case]
    physical = make_profile(model["ordered_lengths"], model["literal_stops_deg"])
    if physical_id(physical) != row["physical_id"]:
        raise ValueError("timing query uses a different model")
    verify_wires(row, args.run, args.frozen)
    top = args.frozen if row["source"] == "frozen" else args.run
    path = top / row["directory"]
    wire = row["wire"]
    paths = {fmt: records.member(path, wire[item]) for fmt, item in (("JS", "mesh"), ("OBJ", "obj"))}
    begin = perf_counter()
    decoded = open_wires(paths["JS"], paths["OBJ"], wire["key"])
    seconds = perf_counter() - begin
    fmt_rows = {}
    for fmt, mesh in decoded.items():
        fmt_rows[fmt] = {
            **measure_query(mesh, sum(map(Q, physical["abc"]))),
            "serialized_bytes": paths[fmt].stat().st_size,
            "decoded_core_bytes": sum(array.nbytes for array in (mesh.xyz, mesh.faces, mesh.points)),
        }
    out = {
        "schema": "uru.02h1.common-wire-timing.v1", "case": args.case, "physical_id": row["physical_id"],
        "method": args.method, "variant": args.variant, "level": args.level,
        "triangles": row["triangles"], "format_sha256": row["format_sha256"],
        "decode_both_and_order_s": seconds, "process_peak_rss_bytes": peak_bytes(), "formats": fmt_rows,
    }
    print(records.encoded(out).decode().strip())


if __name__ == "__main__":
    main()
