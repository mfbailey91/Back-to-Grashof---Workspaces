#!/usr/bin/env python3
"""Check volume arithmetic on the decoded meshes with two compensated sums."""

import argparse
from fractions import Fraction as Q
from itertools import chain
from math import fsum
from pathlib import Path

import numpy as np
from uru_02h1 import verify_wires

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections.assets import signed_volume
from grashof_workspace.pointing_families.uru_02g3.rear_seam import open_wires


def shifted_sum(mesh, scale):
    """Independent scalar triple products about a displaced origin."""
    ref = scale * np.array((1/7, -1/11, 1/13))
    vertices = mesh.xyz.astype(np.float64, copy=False) - ref

    def determinants():
        for start in range(0, len(mesh.faces), 65_536):
            a, b, c = vertices[mesh.faces[start:start+65_536]].transpose(1, 2, 0)
            ax, ay, az = a
            bx, by, bz = b
            cx, cy, cz = c
            yield ax*(by*cz-bz*cy) + ay*(bz*cx-bx*cz) + az*(bx*cy-by*cx)

    return fsum(chain.from_iterable(determinants())) / 6


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--frozen", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    catalog = records.read(args.run / "results/candidates.json")
    models = records.read(args.models)
    rows = []
    for row in records.unseal(catalog)["rows"]:
        verify_wires(row, args.run, args.frozen)
        location = (args.run if row["source"] == "run" else args.frozen) / row["directory"]
        wire = row["wire"]
        decoded = open_wires(location/wire["mesh"], location/wire["obj"], wire["key"])
        model = models[row["case"]]
        if row["physical_id"] != model["physical_id"]:
            raise ValueError("volume record is detached from its physical model")
        scale = float(sum(map(Q, model["ordered_lengths"])))
        measurements = {}
        for fmt, value in decoded.items():
            native = signed_volume(Mesh(value.xyz, value.faces, value.points))
            shifted = shifted_sum(value, scale)
            bound = 1e-10*scale**3
            measurements[fmt] = {
                "origin_sum_model3": native, "shifted_sum_model3": shifted,
                "absolute_difference_model3": abs(shifted-native), "absolute_limit_model3": bound,
                "arithmetic_pass": abs(shifted-native) <= bound,
            }
        rows.append({"method": row["method"], "case": row["case"], "variant": row["variant"],
                     "level": row["level"], "physical_id": row["physical_id"],
                     "format_sha256": row["format_sha256"], "formats": measurements})
    out = records.sealed({
        "schema": "uru.02h1.volume-arithmetic.v1", "catalog_sha256": catalog["sha256"],
        "scope": "compensated arithmetic on decoded coordinates with two origins",
        "rows": rows,
    })
    with args.output.open("xb") as stream:
        stream.write(records.encoded(out))
    print("Arithmetic passes", sum(v["arithmetic_pass"] for row in rows for v in row["formats"].values()),
          "of", 2*len(rows))


if __name__ == "__main__":
    main()
