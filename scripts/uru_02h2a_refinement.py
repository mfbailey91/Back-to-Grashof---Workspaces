#!/usr/bin/env python3
"""Revisit one sealed C1 split batch, then measure its fixed plane challenge."""

import argparse
import json
from fractions import Fraction as Q
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections import assets, typical
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02g3.rear_seam import open_wires
from grashof_workspace.pointing_families.uru_02g5 import surface, surface_assets
from grashof_workspace.pointing_families.uru_02h import chart_correction, comparison


def saved_candidate(path):
    candidate = records.unseal(records.read(path/"candidate.json"))
    source, owner = path/"source.npz", path/candidate["ownership"]
    files = {"JS": path/candidate["wire"]["mesh"], "OBJ": path/candidate["wire"]["obj"]}
    if (candidate["case"], candidate["level"], candidate["method"]) != ("01-typical90", 3, "C1"):
        raise ValueError("this replay is for the registered Arm 01 final L3 split batch")
    if (records.sha(source) != candidate["source_sha256"]
            or records.sha(owner) != candidate["ownership_sha256"]
            or {key: records.sha(value) for key, value in files.items()} != candidate["format_sha256"]):
        raise ValueError("saved split inputs differ from the sealed candidate")
    with np.load(source, allow_pickle=False) as archive:
        vertices, faces = archive["vertices"], archive["faces"]
    with np.load(owner, allow_pickle=False) as archive:
        labels = archive["labels"][archive["codes"]]
        ids, parents, seed, lineage = (archive[key] for key in ("ids", "parents", "seed", "lineage"))
    chart = typical.bind(candidate["physical"])
    if candidate["physical_id"] != chart.physical_id:
        raise ValueError("saved candidate moved to a different mechanism")
    wires = open_wires(files["JS"], files["OBJ"], candidate["wire"]["key"])
    if not (np.array_equal(vertices.astype("<f4"), wires["JS"].xyz)
            and np.array_equal(faces, wires["JS"].faces)):
        raise ValueError("saved source and decoded geometry differ")
    layer = surface.Layer(vertices, faces, labels, ids, parents, seed, int(lineage[-1, 0])+1,
                          (lineage,), wires["JS"].points)
    return candidate, chart, layer, wires


def run(path, output):
    candidate, chart, source, old = saved_candidate(path)
    requests = surface.treatment_edges(chart, source, "RLP", 3)
    if len(requests) != candidate["disposition"]["rounds"][-1]["requested_edges"]:
        raise ValueError("saved source does not recreate the final split batch")
    updated, receipt = chart_correction.refine(chart, source, requests)
    output.mkdir()
    new = old
    new_hashes = candidate["format_sha256"]
    if updated is not source:
        wire = assets.candidate(output, candidate["case"], "FL", 3, updated.mesh())
        new = open_wires(output/wire["mesh"], output/wire["obj"], wire["key"])
        surface_assets.owners(output, wire["key"], updated)
        np.savez_compressed(output/"source.npz", vertices=updated.vertices, faces=updated.faces)
        if not (np.array_equal(updated.vertices.astype("<f4"), new["JS"].xyz)
                and np.array_equal(updated.faces, new["JS"].faces)):
            raise ValueError("replayed source and decoded geometry differ")
        new_hashes = {fmt: records.sha(output/wire[key]) for fmt, key in (("JS","mesh"),("OBJ","obj"))}

    # Measure only after the shared-edge selection and serialization finish.
    plane = Plane.create((0, 0, 1), Q("1799547/1000003"))
    scale = sum(chart.lengths)
    reference = comparison.axial_estimate(candidate["physical"], plane)
    areas = {
        label: {fmt: comparison.observe_plane(mesh, plane, reference, scale) for fmt, mesh in wires.items()}
        for label, wires in (("saved",old),("replay",new))
    }
    report = {
        "schema": "uru.02h2a.c1-split-batch.v1", "case": candidate["case"], "level": candidate["level"],
        "physical_id": chart.physical_id, "source_candidate_sha256": records.sha(path/"candidate.json"),
        "policy": chart_correction.POLICY, "saved_triangles": len(source.faces),
        "replay_triangles": len(updated.faces), "saved_format_sha256": candidate["format_sha256"],
        "replay_format_sha256": new_hashes, "splits": receipt, "cap_plane": plane.wire(),
        "reference": reference, "areas": areas,
    }
    records.write(output/"batch.json", records.sealed(report))
    print(json.dumps({"policy": report["policy"], "requested": len(requests),
                      "accepted": receipt["accepted_edges"], "triangles": len(updated.faces),
                      "areas": {label: {fmt: observation["relative_error"] for fmt, observation in rows.items()}
                                for label, rows in areas.items()}}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.saved, args.output)


if __name__ == "__main__":
    main()
