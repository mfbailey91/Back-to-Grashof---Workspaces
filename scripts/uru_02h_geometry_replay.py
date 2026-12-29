#!/usr/bin/env python3
"""Reopen a supplied pair roster from original wires and trace its source ancestry."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

from grashof_workspace.pointing_families.uru_02f5e.registry import physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g3 import endpoints
from grashof_workspace.pointing_families.uru_02g5 import surface
from grashof_workspace.pointing_families.uru_02h.validation import inspect_pair

# The frozen 02G.5 release and its independent 02H planning-kit control roster.
# Keep custom pair diagnostics separate from a full baseline regression.
BASELINE_ROSTER = "88273efd1c9411d0499d379426b062f3631e74d63481dc62e60127bdc740983c"
BASELINE_WIRE_SEAL = "06c4ba090b9eae8c8ca51404256ff22621d6d30bec237d6e2fc32d421c641fa2"
BASELINE_PAIRS = {
    "01/RL": (547822, 547848),
    "01/RLP": (542780, 542806),
    "06/R": (418656, 418618),
    "06/RL": (374296, 374258),
    "06/RP": (364785, 364747),
    "06/RLP": (320459, 320421),
}


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def array_digest(array, dtype):
    return hashlib.sha256(np.ascontiguousarray(array, dtype=dtype)).hexdigest()


def read_js(path, tag):
    raw = path.read_text(encoding="ascii").strip()
    prefix = f'UruMesh("{tag}",'
    if not raw.startswith(prefix) or not raw.endswith(");"):
        raise ValueError("unexpected JS wire envelope")
    doc = json.loads(raw[len(prefix) : -2])
    return tuple(
        np.frombuffer(gzip.decompress(base64.b64decode(doc[key], validate=True)), dtype).reshape(
            -1, 3
        )
        for key, dtype in (("vertices", "<f4"), ("faces", "<u4"))
    )


def select_obj(path, pair, ids):
    wanted = {i for f in ids for i in f}
    vertices, faces = {}, {}
    vertex_id, face_id = 0, 0
    with path.open("rb") as stream:
        for line in stream:
            if line.startswith(b"v "):
                if vertex_id in wanted:
                    vertices[vertex_id] = line.decode("ascii").split()[1:]
                vertex_id += 1
            elif line.startswith(b"f "):
                if face_id in pair:
                    faces[face_id] = [int(i) - 1 for i in line.split()[1:]]
                face_id += 1
                if face_id > max(pair):
                    break
    if [faces[i] for i in pair] != ids:
        raise ValueError("OBJ selected faces detached from JS indices")
    return [[vertices[i] for i in f] for f in ids]


def geometric_observation(ids, coordinates):
    """Keep original IDs in evidence while evaluating only the selected faces."""
    local = {}
    for face, coords in zip(ids, coordinates, strict=True):
        for idx, coord in zip(face, coords, strict=True):
            if idx in local and local[idx] != coord:
                raise ValueError("inconsistent coordinates for shared vertex")
            local[idx] = coord
    index = {idx: i for i, idx in enumerate(local)}
    local_faces = [[index[j] for j in f] for f in ids]
    result = inspect_pair(list(local.values()), local_faces, 0, 1)
    return None if result is None else {"kind": result.kind, "point": result.point}


def ancestors(stable, parents):
    chain = [stable]
    while chain[-1] in parents:
        chain.append(parents[chain[-1]])
    return chain


def wire_observations(root, key, pair, packets):
    arm, treatment = key.split("/")
    tag = f"{arm}-typical90-FL-L3"
    packet = packets[f"{treatment}/{tag}"]
    path = root / "variants" / treatment
    js, obj = (path / "assets" / (tag + suffix) for suffix in (".js", ".obj"))
    owner_file = path / packet["ownership"]
    hashes = {fmt: file_digest(p) for fmt, p in (("JS", js), ("OBJ", obj))}
    if hashes != packet["format_sha256"] or file_digest(owner_file) != packet["ownership_sha256"]:
        raise ValueError(f"changed original wire or ancestry for {key}")
    vertices, faces = read_js(js, tag)
    if (
        array_digest(faces, "<i8") != packet["faces_sha256"]
        or len(vertices) != packet["vertices"]
        or len(faces) != packet["triangles"]
    ):
        raise ValueError(f"changed decoded arrays for {key}")
    indices = faces[list(pair)].tolist()
    js_xyz = vertices[indices].astype("<f8").tolist()
    obj_xyz = select_obj(obj, pair, indices)
    with np.load(owner_file, allow_pickle=False) as data:
        stable = data["ids"][list(pair)].tolist()
        ancestry = dict(data["lineage"].tolist())
        seed = data["seed"][list(pair)].tolist()
        chains = [ancestors(i, ancestry) for i in stable]
        if (
            any(chain[-1] != s for chain, s in zip(chains, seed, strict=True))
            or [chain[1] if len(chain) > 1 else -1 for chain in chains]
            != data["parents"][list(pair)].tolist()
        ):
            raise ValueError(f"refinement ancestry detached for {key}")
        labels = data["labels"][data["codes"][list(pair)]].tolist()
    return {
        "physical_id": packet["physical_id"],
        "face_pair": pair,
        "vertex_ids": indices,
        "face_ancestry": {
            "chart": labels,
            "stable_ids": stable,
            "chains": chains,
            "ownership_sha256": packet["ownership_sha256"],
        },
        "JS": {
            "raw_sha256": hashes["JS"],
            "selected_binary_coordinates": js_xyz,
            "intersection": geometric_observation(indices, js_xyz),
            "decoded_array_sha256": array_digest(vertices, "<f4"),
        },
        "OBJ": {
            "raw_sha256": hashes["OBJ"],
            "selected_literal_coordinates": obj_xyz,
            "intersection": geometric_observation(indices, obj_xyz),
        },
        "face_array_sha256": packet["faces_sha256"],
    }


def stage_observation(layer, chains, name):
    # At each earlier stage a final face has exactly one active ancestor.
    indices = [np.flatnonzero(np.isin(layer.ids, chain)) for chain in chains]
    if [len(i) for i in indices] != [1, 1]:
        raise ValueError(f"ancestry did not resolve at {name}")
    pair = [int(i[0]) for i in indices]
    stable = layer.ids[pair].tolist()
    result = {"stage": name, "ancestor_face_ids": stable, "array_face_pair": pair}
    if pair[0] == pair[1]:
        return {**result, "same_ancestor": True}
    ids = layer.faces[pair].tolist()
    xyz = layer.vertices[ids].tolist()
    return {
        **result,
        "vertices": ids,
        "binary64_coordinates": xyz,
        "intersection": geometric_observation(ids, xyz),
    }


def trace_sources(reports, earlier_run, earlier_kit):
    for _, case, physical, group in endpoints.inputs(earlier_run, earlier_kit):
        arm = case.split("-")[0]
        candidates = {
            key.split("/")[1]: report
            for key, report in reports.items()
            if key.startswith(arm + "/")
        }
        if candidates:
            trace_case(case, physical, group, candidates)


def trace_case(case, physical, group, candidates):
    trace = {name: [] for name in candidates}
    phase = "initial/endpoints"
    refine = surface.refine
    initial = surface.initial
    seen_initial = False
    round_index = 0
    schedule = trace

    def capture(layer, name):
        for treatment, row in schedule.items():
            chains = candidates[treatment]["face_ancestry"]["chains"]
            row.append(stage_observation(layer, chains, name))

    def traced_refine(chart, layer, owners, middle):
        nonlocal seen_initial, round_index
        if not seen_initial:
            capture(layer, "initial/chart")
            seen_initial = True
        output = refine(chart, layer, owners, middle)
        if output is not layer:
            round_index += 1
            capture(output, f"{phase}/{round_index}")
        return output

    def traced_initial(chart, segments):
        nonlocal phase, round_index
        layer = initial(chart, segments)
        phase, round_index = "R/L1", 0
        return layer

    segments = [endpoints.endpoints(row) for row in group]
    with (
        patch.object(surface, "refine", traced_refine),
        patch.object(surface, "initial", traced_initial),
    ):
        for chart, level, baseline in surface.levels(physical, segments):
            phase, round_index = f"R/L{level + 1}", 0
        for treatment, report in candidates.items():
            phase, round_index = f"{treatment}/L{level}", 0
            schedule = {treatment: trace[treatment]}
            layer, _ = surface.treat(chart, baseline, treatment, level)
            # Exact face ordering and encoding transform must reproduce the released arrays.
            face_sha = array_digest(layer.faces, "<i8")
            js_sha = array_digest(layer.vertices, "<f4")
            if (
                face_sha != report["face_array_sha256"]
                or js_sha != report["JS"]["decoded_array_sha256"]
            ):
                raise ValueError(f"pre-export reconstruction detached from wire {case}/{treatment}")
            capture(layer, "pre-export-final")
            checked = trace[treatment]
            selected = list(report["face_pair"])
            if (
                physical_id(physical) != report["physical_id"]
                or checked[-1]["array_face_pair"] != selected
                or layer.labels[selected].tolist() != report["face_ancestry"]["chart"]
            ):
                raise ValueError(f"pre-export face ancestry detached from wire {case}/{treatment}")
            first_crossing = next((s["stage"] for s in checked if s.get("intersection")), None)
            report["pre_export"] = {
                "binary64_vertices_sha256": array_digest(layer.vertices, "<f8"),
                "face_array_sha256": face_sha,
                "binary32_encoding_matches_JS": True,
                "first_observed_defect_on_selected_ancestry": first_crossing,
                "final_defect": checked[-1]["intersection"],
                "trace": checked,
            }


def require_baseline_reports(reports):
    """Reject omitted pairs or incomplete traces even if all available wires pass."""
    if reports.keys() != BASELINE_PAIRS.keys():
        raise ValueError("expected the six 02G.5 baseline cases")
    for key, pair in BASELINE_PAIRS.items():
        report = reports[key]
        if tuple(report["face_pair"]) != pair:
            raise ValueError(f"wrong baseline face pair for {key}")
        if any(
            (report[fmt]["intersection"] or {}).get("kind") != "strict-piercing"
            for fmt in ("JS", "OBJ")
        ):
            raise ValueError(f"missing strict wire piercing for {key}")
        source = report.get("pre_export", {})
        trace = source.get("trace", [])
        arm, treatment = key.split("/")
        first = f"{treatment}/L3/1" if arm == "01" else "initial/endpoints/4"
        observed = next((s for s in trace if s.get("intersection")), None)
        if (
            not observed
            or trace[0]["stage"] != "initial/chart"
            or observed["stage"] != first
            or observed["intersection"]["kind"] != "strict-piercing"
            or source["first_observed_defect_on_selected_ancestry"] != first
            or trace[-1]["stage"] != "pre-export-final"
            or tuple(trace[-1]["array_face_pair"]) != pair
            or (source["final_defect"] or {}).get("kind") != "strict-piercing"
            or source["final_defect"] != trace[-1].get("intersection")
            or source["binary32_encoding_matches_JS"] is not True
        ):
            raise ValueError(f"missing or changed binary64 baseline trace for {key}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument(
        "--roster",
        required=True,
        type=Path,
        help="External readback packet supplying selected face pairs only",
    )
    parser.add_argument("--prior-run", type=Path)
    parser.add_argument("--prior-kit", type=Path)
    parser.add_argument(
        "--require-baseline",
        action="store_true",
        help="Require the pinned six-pair 02G.5 roster, both exports and binary64 ancestry",
    )
    args = parser.parse_args()
    if bool(args.prior_run) != bool(args.prior_kit):
        parser.error("supply both prior paths to trace binary64 arrays")
    if args.require_baseline and not args.prior_run:
        parser.error("--require-baseline requires --prior-run and --prior-kit")
    roster_bytes = args.roster.read_bytes()
    roster_sha = hashlib.sha256(roster_bytes).hexdigest()
    if args.require_baseline and roster_sha != BASELINE_ROSTER:
        raise ValueError("changed 02G.5 baseline roster")
    roster = json.loads(roster_bytes)["cases"]
    surface_root = args.run / "surface"
    seal = surface_root / "wire-seal.json"
    seal_sha = file_digest(seal)
    if args.require_baseline and seal_sha != BASELINE_WIRE_SEAL:
        raise ValueError("changed 02G.5 baseline wire seal")
    packets = records.unseal(records.read(seal))
    reports = {
        key: wire_observations(
            surface_root, key, tuple(row["proper_crossing"]["pair_edge"][:2]), packets
        )
        for key, row in sorted(roster.items())
        if "proper_crossing" in row
    }
    if not reports or not all(
        (report[wire]["intersection"] or {}).get("kind") == "strict-piercing"
        for report in reports.values()
        for wire in ("JS", "OBJ")
    ):
        raise ValueError("a requested strict piercing was not recovered")
    if args.prior_run:
        trace_sources(reports, args.prior_run, args.prior_kit)
    if args.require_baseline:
        require_baseline_reports(reports)
    print(
        json.dumps(
            {
                "scope": "Selected face pairs from actual wires and only their reconstructed ancestry",
                "wire_seal_sha256": seal_sha,
                "roster_sha256": roster_sha,
                "detected_per_format": len(reports),
                "cases": reports,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
