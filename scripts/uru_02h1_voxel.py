#!/usr/bin/env python3
"""Build and reopen the 02H.1 binary Cartesian comparison in a fresh process."""
import argparse
import resource
import sys
from fractions import Fraction as Q
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter

import numpy as np

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections import assets
from grashof_workspace.pointing_families.uru_02g3 import rear_seam
from grashof_workspace.pointing_families.uru_02g5 import patches
from grashof_workspace.pointing_families.uru_02g5.surface_assets import array_digest
from grashof_workspace.pointing_families.uru_02h import voxel

LEVEL = {48: 1, 96: 2, 192: 3}


def model(models, case):
    card = records.read(models)[case]
    physical = make_profile(tuple(map(Q, card["ordered_lengths"])),
                            tuple(tuple(map(Q, row)) for row in card["literal_stops_deg"]))
    if physical_id(physical) != card["physical_id"]:
        raise ValueError("physical card changed its ordered axes, lengths, stops or identity")
    return physical


def storage():
    # Darwin reports bytes. POSIX Linux reports KiB.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def descriptor(folder, name, intervals, mesh):
    item = assets.candidate(folder, name, "FL", LEVEL[intervals], mesh)
    return {**item, "coordinate_encoding": "binary32 shared by packed JS and literal OBJ",
            "format_sha256": {fmt: records.sha(folder / item[key])
                              for fmt, key in (("JS", "mesh"), ("OBJ", "obj"))},
            "preexport_binary64_sha256": array_digest(mesh.vertices, "<f8"),
            "ordered_faces_sha256": array_digest(mesh.faces, "<u4")}


def record(physical, name, intervals, half_shift, mirror_axis, budget, diag, field, known, wire):
    return {"schema": "uru.02h1.voxel.v1", "case": name, "intervals": intervals,
            "half_shift": half_shift, "mirror_axis": mirror_axis, "triangle_budget": budget,
            "physical_id": physical_id(physical), "wire": wire, "analytical_strata": [],
            "positive_nodes": int(field.sum()), "known_nodes": int(known.sum()), "source": diag,
            "classification_sha256": array_digest(field, "u1"),
            "known_mask_sha256": array_digest(known, "u1")}


def build(physical, args):
    start = perf_counter()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError(args.output)
    folder = Path(mkdtemp(prefix=args.output.name + "-attempt-", dir=args.output.parent))
    mesh, diag, field, known = voxel.build(physical, args.intervals, half_shift=args.half_shift,
                                          mirror_axis=args.mirror_axis, triangle_budget=args.budget)
    built = perf_counter()
    wire = descriptor(folder, args.case, args.intervals, mesh) if mesh is not None else None
    serialized = perf_counter()
    np.savez_compressed(folder / "samples.npz", inside=field, known=known)
    receipt = record(physical, args.case, args.intervals, args.half_shift, args.mirror_axis, args.budget,
                     diag, field, known, wire)
    records.write(folder / "receipt.json", records.sealed(receipt))
    records.write(folder / "timing.json", {
        "kind": "cold numerical reconstruction ending after both wire serializations",
        "classify_and_extract_seconds": built - start, "cold_to_js_and_obj_seconds": serialized - start,
        "with_samples_and_receipt_seconds": perf_counter() - start,
        "peak_process_rss_bytes": storage(),
        "core_array_bytes": field.nbytes + known.nbytes + (
            mesh.vertices.nbytes + mesh.faces.nbytes + mesh.points.nbytes if mesh is not None else 0),
        "serialized_wire_bytes": (sum((folder / wire[k]).stat().st_size for k in ("mesh", "obj"))
                                  if wire is not None else 0),
    })
    folder.rename(args.output)
    return {key: receipt[key] for key in ("case", "intervals", "known_nodes", "positive_nodes")}


def verify(physical, args):
    start = perf_counter()
    receipt = records.unseal(records.read(args.output / "receipt.json"))
    request = (args.case, args.intervals, args.half_shift, args.mirror_axis, args.budget, physical_id(physical))
    keys = ("case", "intervals", "half_shift", "mirror_axis", "triangle_budget", "physical_id")
    if tuple(receipt[k] for k in keys) != request:
        raise ValueError("voxel receipt differs from the physical request")
    grid = voxel.cartesian(sum(map(Q, physical["abc"])), args.intervals, half_shift=args.half_shift)
    with np.load(args.output / "samples.npz", allow_pickle=False) as samples:
        field, known = samples["inside"], samples["known"]
        if set(samples.files) != {"inside", "known"} or field.dtype != np.bool_ or known.dtype != np.bool_:
            raise ValueError("invalid voxel sample arrays")
    profile = patches.bind(physical)
    independent, checked, reader_counts = voxel.classify_grid(profile, grid, reader=True)
    if not np.array_equal(field, independent) or not np.array_equal(known, checked):
        raise ValueError("voxel samples or masks disagree with independent meridian")
    _, _, producer_counts = voxel.classify_grid(profile, grid)
    mesh, diag = voxel.extract(grid, field, known, mirror_axis=args.mirror_axis, triangle_budget=args.budget)
    diag.update(physical_id=profile.identity, intervals=args.intervals, half_shift=args.half_shift,
                sample_method="outward-binary64-filter+exact-rational-fallback.v1",
                signs=producer_counts, signed_dimensions=list(map(str, profile.lengths)),
                frame=patches.FRAME, units=patches.UNITS, task=patches.TASK)
    wire = None
    if mesh is not None:
        case = args.case
        level = LEVEL[args.intervals]
        key = f"{case}-FL-L{level}"
        js, obj = f"assets/{key}.js", f"assets/{key}.obj"
        paths = records.member(args.output, js), records.member(args.output, obj)
        wire = {"level": level, "key": key, "mesh": js, "obj": obj, "triangles": len(mesh.faces),
                "coordinate_encoding": "binary32 shared by packed JS and literal OBJ",
                "format_sha256": {fmt: records.sha(path) for fmt, path in zip(("JS", "OBJ"), paths, strict=True)},
                "preexport_binary64_sha256": array_digest(mesh.vertices, "<f8"),
                "ordered_faces_sha256": array_digest(mesh.faces, "<u4")}
        for fmt, actual in rear_seam.open_wires(*paths, key).items():
            if not (np.array_equal(actual.xyz, mesh.vertices.astype("<f4"))
                    and np.array_equal(actual.faces, mesh.faces)
                    and np.array_equal(actual.points, mesh.points.astype("<f4"))):
                raise ValueError(f"{fmt} wire differs from replayed arrays")
    expected = record(physical, args.case, args.intervals, args.half_shift, args.mirror_axis, args.budget,
                      diag, field, known, wire)
    if records.encoded(expected) != records.encoded(receipt):
        raise ValueError("voxel receipt changed the sample inventory or scientific metadata")
    return {"case": args.case, "intervals": args.intervals, "agreement_nodes": int(field.size),
            "unknown_vertices": int((~known).sum()), "triangles": wire["triangles"] if wire else None,
            "independent_signs": reader_counts, "readback_seconds": perf_counter() - start,
            "peak_process_rss_bytes": storage(), "reopened_formats": ["JS", "OBJ"] if wire else []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify", "resume", "calibration"))
    parser.add_argument("--models", type=Path)
    parser.add_argument("--case")
    parser.add_argument("--intervals", type=int, choices=LEVEL, default=48)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--half-shift", action="store_true")
    parser.add_argument("--mirror-axis", type=int, choices=range(3))
    parser.add_argument("--budget", type=int, default=voxel.BUDGET)
    args = parser.parse_args()
    if args.action == "calibration":
        with args.output.open("xb") as stream:
            stream.write(records.encoded(voxel.calibration()))
        return
    if args.models is None or args.case is None:
        parser.error("--models and --case are required")
    physical = model(args.models, args.case)
    action = args.action
    if action == "resume":
        action = "verify" if args.output.exists() else "build"
    result = (verify if action == "verify" else build)(physical, args)
    print(records.encoded(result).decode(), end="")


if __name__ == "__main__":
    main()
