#!/usr/bin/env python3
"""Verify analytical carrier bounds and finite normals on one stored mesh representation."""

import argparse
from pathlib import Path

import numpy as np
import uru_02h3_wires as wires

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, tessellation_error


def read(graph_path, candidate_path, fmt, directory):
    graph = records.unseal(records.read(graph_path))["graph"]
    arm02.reopen(graph, graph["model"]["physical"])
    body = records.unseal(records.read(candidate_path))
    candidate_sha = records.sha(candidate_path)
    wire_sha = None
    literal = None
    if fmt != "source":
        wire = records.unseal(records.read(records.member(directory, "wire.json")))
        descriptor = wires.descriptor(body["level"], len(body["triangles"]))
        if (wire["candidate_file_sha256"] != candidate_sha or wire["wire"] != descriptor
                or wire["physical_id"] != body["physical_id"] or wire["boundary_sha256"] != body["boundary_sha256"]
                or wire["coordinate_transform"] != {"scale": ["1", "1", "1"], "offset": ["0", "0", "0"]}):
            raise ValueError("physical error readback does not have a matching decoded wire")
        wire_sha = wires.checked_hashes(directory, wire)[fmt]
        xyz, faces, real = wires.decoded(directory, descriptor, fmt)
        wires.check_legacy_mapping(fmt, np.asarray(body["vertices"]), np.asarray(body["triangles"]),
                                   xyz, faces, real)
        body["vertices"] = xyz
        literal = real if fmt == "OBJ" else None
    result = tessellation_error.evaluate(graph, body, literal_vertices=literal)
    return {**result, "level": body["level"], "format": fmt, "candidate_sha256": candidate_sha,
            "boundary_sha256": records.digest(graph), "physical_id": body["physical_id"], "wire_sha256": wire_sha}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--format", choices=wires.REPRESENTATIONS, default="source")
    parser.add_argument("--wire-directory", type=Path)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    if args.format != "source" and not args.wire_directory:
        parser.error("--wire-directory is required for JS and OBJ")
    result = read(args.graph, args.candidate, args.format, args.wire_directory)
    with args.receipt.open("xb") as f:
        f.write(records.encoded(records.sealed(result)))
    print(records.encoded({key: result[key] for key in ("level", "format",
                          "max_flat_simplex_to_untrimmed_carrier_model_units")}).decode().strip())


if __name__ == "__main__":
    main()
