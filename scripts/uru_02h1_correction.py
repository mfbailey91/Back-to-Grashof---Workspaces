#!/usr/bin/env python3
"""Build or re-open one C1 Typical90 candidate and its retained ancestry."""

import argparse
import json
import sys
from fractions import Fraction as Q
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from tempfile import mkdtemp
from time import perf_counter

import numpy as np

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh, audit
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections import assets, typical
from grashof_workspace.pointing_families.uru_02g3 import endpoints, rear_seam
from grashof_workspace.pointing_families.uru_02g5 import surface_assets
from grashof_workspace.pointing_families.uru_02h import chart_correction
from grashof_workspace.pointing_families.uru_02h.validation import audit as exact_audit

BASE = "5498daeaeef6e7d91a12a38f79bc8a66763adae3"
LEGACY_SCHEMA = "uru.02h1.chart-correction.v1"
SCHEMA = "uru.02h1.chart-correction.v2"


def parent(path):
    row = records.read(path)
    if row.get("stage") != "02H.0" or row.get("head_commit") != BASE:
        raise ValueError("C1 needs the 5498dae predecessor's local handoff")
    return records.sha(path)


def cut_training(previous, kit, requested):
    for _, case, physical, group in endpoints.inputs(previous, kit):
        if case == requested:
            segments = [endpoints.endpoints(row) for row in group]
            # The construction may use these spatial lines only. Their labels,
            # verdicts, probes, brackets and later challenge rosters stay outside.
            return physical, segments
    raise ValueError("valid case absent from frozen training roster")


def max_rss_bytes():
    value = getrusage(RUSAGE_SELF).ru_maxrss
    return value if sys.platform == "darwin" else value*1024


def build(args):
    started = perf_counter()
    target = args.output
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    attempt = Path(mkdtemp(dir=target.parent, prefix=f".{target.name}-attempt-"))
    source = parent(args.parent_receipt)
    physical, segments = cut_training(args.prior_run, args.prior_kit, args.case)
    segment_wire = [[list(map(str, xyz)) for xyz in segment] for segment in segments]
    core_started = perf_counter()
    seed_orientation = {}

    def observe_seed(seed):
        seed_orientation.update(radial_orientation(seed.vertices, seed.faces, seed.labels, seed.ids))

    chart, layer, disposition = chart_correction.build(physical, segments, args.level, observe_seed=observe_seed)
    geometry_finished = perf_counter()
    wire = assets.candidate(attempt, args.case, "FL", args.level, layer.mesh())
    wire_finished = perf_counter()
    ancestry = surface_assets.owners(attempt, wire["key"], layer)
    np.savez_compressed(attempt/"source.npz", vertices=layer.vertices, faces=layer.faces)
    receipt = {
        "schema": SCHEMA, "stage": "02H.1", "method": "C1", "case": args.case,
        "physical_id": chart.physical_id, "physical": physical,
        "parent_handoff_sha256": source, "level": args.level,
        "training_sha256": records.digest(segment_wire),
        "training_exposure": "02G.5 registered segment geometry and frozen surface seed",
        "wire": wire, "triangles": len(layer.faces), "vertices": len(layer.vertices),
        "format_sha256": {fmt: records.sha(attempt/wire[key]) for fmt, key in
                          (("JS", "mesh"), ("OBJ", "obj"))},
        "source_sha256": records.sha(attempt/"source.npz"),
        "ownership": ancestry, "ownership_sha256": records.sha(attempt/ancestry),
        "core_array_bytes": sum(v.nbytes for v in (layer.vertices, layer.faces, layer.labels,
                                                   layer.ids, layer.parents, layer.seed, *layer.lineage)),
        "source_faces_sha256": surface_assets.array_digest(layer.faces, "<i8"),
        "source_vertices_sha256": surface_assets.array_digest(layer.vertices, "<f8"),
        "disposition": disposition, "pre_refinement_radial_orientation": seed_orientation,
    }
    records.write(attempt/"candidate.json", records.sealed(receipt))
    timing = {
        "cold_wall_to_wires_s": wire_finished-started,
        "input_and_binding_s": core_started-started,
        "geometry_s": geometry_finished-core_started,
        "wire_write_s": wire_finished-geometry_finished,
        "peak_rss_bytes": max_rss_bytes(),
        "timing_scope": "cold process from parent/physical input binding through both wire writes",
    }
    records.write(attempt/"timing.json", timing)
    attempt.rename(target)
    return {"case": args.case, "level": args.level, "disposition": disposition["status"],
            "triangles": len(layer.faces), **timing}


def objective_crossings(result):
    return [issue for issue in result.issues if issue.kind in {
        "strict-piercing", "coplanar-overlap", "overlap-beyond-simplex", "nonincident-contact",
    }]


def _literal_obj_subset(path, indices):
    if not len(indices):
        return []
    wanted = set(indices)
    with path.open(encoding="ascii") as stream:
        n = 0
        coords = {}
        for row in stream:
            if row.startswith("v "):
                if n in wanted:
                    coords[n] = row.split()[1:]
                n += 1
                if len(coords) == len(wanted):
                    return [coords[i] for i in indices]
    raise ValueError("OBJ misses a selected exact vertex")


def _determinant_terms(xyz):
    x, y, z = xyz
    return (x[0]*y[1]*z[2], x[1]*y[2]*z[0], x[2]*y[0]*z[1],
            -x[2]*y[1]*z[0], -x[1]*y[0]*z[2], -x[0]*y[2]*z[1])


def radial_orientation(vertices, faces, labels, ids):
    """Check the exact sign of the oriented area normal against the radial ray."""
    points = np.asarray(vertices).reshape(-1, 3)
    checks = {}
    for support, expected in (("inner", -1), ("outer", 1)):
        selected = np.flatnonzero(np.char.startswith(labels, support+"-"))
        rows = faces[selected]
        xyz = points[rows].astype(np.float64)
        # The radial dot product at a triangle centroid is det(A,B,C).
        # Six three-factor terms and their sum admit a generous rounding bound
        # including the conversion from literal decimals. Only this filter
        # uses those rounded decimals. Large inputs and ambiguous signs fall
        # back to exact determinant arithmetic on the source representation.
        terms = np.asarray(_determinant_terms(xyz.transpose(1, 2, 0)))
        residual = np.sum(terms, axis=0)
        limit = 32*np.finfo(float).eps*np.sum(np.abs(terms), axis=0) + 2**24*np.finfo(float).tiny
        certain = (np.max(np.abs(xyz), axis=(1, 2)) <= 128) & (np.abs(residual) > limit)
        signs = np.zeros(len(rows), dtype=np.int8)
        signs[certain] = np.sign(residual[certain])
        for i in np.flatnonzero(~certain):
            exact = sum(_determinant_terms([[Q(value.item()) for value in row] for row in points[rows[i]]]))
            signs[i] = (exact > 0) - (exact < 0)
        wrong = ids[selected[signs == -expected]].tolist()
        unclear = ids[selected[signs == 0]].tolist()
        checks.update({f"checked_{support}": len(selected), f"wrong_facing_{support}": len(wrong),
                       f"wrong_facing_{support}_ids": wrong,
                       f"zero_or_indeterminate_{support}_ids": unclear})
    return checks


def check_seed_ancestry(faces, labels, owner, seed_faces, seed_labels):
    """Bind active face IDs and every ancestor chain to the regenerated seed."""
    ids, parents, seed_ids, lineage = (owner[key] for key in ("ids", "parents", "seed", "lineage"))
    count = len(seed_faces)
    stop = count+len(lineage)
    if (any(v.dtype.kind not in "iu" for v in (ids, parents, seed_ids, lineage))
            or any(v.shape != (len(faces),) for v in (ids, parents, seed_ids))
            or lineage.shape != (len(lineage), 2)
            or not np.array_equal(lineage[:, 0], np.arange(count, stop))
            or np.any(lineage[:, 1] < 0) or np.any(lineage[:, 1] >= lineage[:, 0])
            or np.any(ids < 0) or np.any(ids >= stop)):
        raise ValueError("invalid C1 seed ancestry domain")
    superseded, multiplicity = np.unique(lineage[:, 1], return_counts=True)
    active = np.ones(stop, dtype=bool)
    active[superseded] = False
    if (np.any(multiplicity < 2) or np.any(multiplicity > 4)
            or not np.array_equal(np.sort(ids), np.flatnonzero(active))):
        raise ValueError("invalid C1 seed ancestry coverage")
    initial = ids < count
    if (np.any(parents[initial] != -1)
            or not np.array_equal(parents[~initial], lineage[ids[~initial]-count, 1])
            or not np.array_equal(faces[initial], seed_faces[ids[initial]])):
        raise ValueError("C1 seed ancestry differs from recorded immediate parents")
    roots = ids.copy()
    for depth in range(chart_correction.ROUND_LIMIT+1):
        descend = roots >= count
        if not np.any(descend):
            if np.array_equal(roots, seed_ids) and np.array_equal(labels, seed_labels[roots]):
                return {"status":"PASS", "seed_faces":count, "active_faces":len(faces),
                        "lineage_rows":len(lineage), "max_depth":depth}
            break
        roots[descend] = lineage[roots[descend]-count, 1]
    raise ValueError("C1 seed ancestry disagrees with the regenerated root or chart")


def check_orientation(path, data, seed, source, owner, wires, labels):
    before = radial_orientation(seed.vertices, seed.faces, seed.labels, seed.ids)
    if ("pre_refinement_radial_orientation" in data
            and data["pre_refinement_radial_orientation"] != before):
        raise ValueError("C1 pre-refinement orientation detached from the seed")
    if data["disposition"]["policy"] == chart_correction.POLICY and "pre_refinement_radial_orientation" not in data:
        raise ValueError("C1 pre-refinement orientation record missing")
    faces = source["faces"]
    final = {fmt: radial_orientation(xyz, faces, labels, owner["ids"])
             for fmt, xyz in (("source", source["vertices"]), ("JS", wires["JS"].xyz))}
    radial = np.char.startswith(labels, "inner-") | np.char.startswith(labels, "outer-")
    wanted, inverse = np.unique(faces[radial], return_inverse=True)
    literal = _literal_obj_subset(path/data["wire"]["obj"], wanted.tolist())
    final["OBJ"] = radial_orientation(literal, inverse.reshape(-1, 3), labels[radial], owner["ids"][radial])
    bad = any(value for row in (before, *final.values()) for key, value in row.items()
              if key.startswith(("wrong_facing_", "zero_or_indeterminate_")))
    return {"status": "REJECT" if bad else "PASS",
            "method": "radial winding determinant with conservative binary filter and exact coordinate fallback",
            "seed": before, "final": final}


def _localized(args, packet, source, owner, decoded, roster):
    arm = args.case[:2]
    relevant = {}
    for key, entry in roster["cases"].items():
        if not key.startswith(arm + "/") or entry["physical_id"] != packet["physical_id"]:
            continue
        shared = tuple(chain[-1] for chain in entry["face_ancestry"]["chains"])
        relevant.setdefault(shared, []).append(key)
    fmt_xy = {
        "source": source["vertices"],
        "JS": decoded["JS"].xyz,
        "OBJ": None,
    }
    result = []
    for pair, source_issues in relevant.items():
        rows = np.flatnonzero(np.isin(owner["seed"], pair))
        if set(owner["seed"][rows].tolist()) != set(pair):
            raise ValueError("targeted descendant seed lost")
        faces = source["faces"][rows]
        vertices, index = np.unique(faces, return_inverse=True)
        local_faces = index.reshape(-1, 3)
        checks = {}
        for fmt, array in fmt_xy.items():
            coords = (_literal_obj_subset(args.output/packet["wire"]["obj"], vertices.tolist())
                      if array is None else array[vertices])
            # Local submesh has a deliberately open boundary; only pair
            # intersection findings decide this scoped query.
            inspected = exact_audit(coords, local_faces, max_candidate_pairs=80_000)
            findings = objective_crossings(inspected)
            checks[fmt] = {
                "faces": len(faces), "candidate_pairs_checked": inspected.candidate_pairs,
                "pair_budget_reached": any(i.kind == "pair-budget" for i in inspected.issues),
                "crossing_pairs": len(findings),
                "example": None if not findings else {
                    "candidate_rows": rows[list(findings[0].faces)].tolist(), "point": findings[0].point,
                    "kind": findings[0].kind,
                },
            }
        result.append({"seed_pair": pair, "frozen_controls": source_issues, "checked": checks})
    return result


def check_disposition(data, seed_faces, training_count):
    """Recount the declared split transaction from sealed arrays."""
    disposition = data["disposition"]
    rounds = disposition["rounds"]
    maximum = chart_correction.surface.MAX_TRIANGLES
    limit = chart_correction.ROUND_LIMIT
    if (not rounds or len(rounds) > limit or disposition["max_refinement_rounds"] != limit
        or disposition["max_triangles"] != maximum or data["triangles"] > maximum
        or disposition["registered_training_segments"] != training_count
        or disposition["round_limit_reached"] is not (len(rounds) == limit)):
        raise ValueError("construction scope or budget detached")
    partial = len(rounds) == limit
    count = int(seed_faces)
    for row in rounds:
        requested, accepted = row["requested_edges"], row["accepted_edges"]
        if (type(requested) is not int or type(accepted) is not int
            or not 0 <= accepted <= requested or not 0 < row["triangles"] <= maximum):
            raise ValueError("impossible shared split counts")
        count += 2*accepted
        if count != row["triangles"]:
            raise ValueError("claimed split counts changed construction history")
        partial |= accepted < requested
    if count != data["triangles"] or disposition["status"] != ("PARTIAL" if partial else "FINISHED"):
        raise ValueError("construction disposition detached from its counts")


def verify(args):
    started = perf_counter()
    root = args.output
    data = records.unseal(records.read(root/"candidate.json"))
    if (data["stage"], data["method"], data["case"], data["level"]) != (
        "02H.1", "C1", args.case, args.level
    ) or data["parent_handoff_sha256"] != parent(args.parent_receipt):
        raise ValueError("candidate receipt differs from the explicit request")
    if records.sha(root/"source.npz") != data["source_sha256"]:
        raise ValueError("candidate binary64 source arrays changed")
    profile, training = cut_training(args.prior_run, args.prior_kit, args.case)
    chart = typical.bind(profile)
    if (records.encoded(profile) != records.encoded(data["physical"])
        or chart.physical_id != data["physical_id"]
        or data["training_sha256"] != records.digest(
            [[list(map(str, xyz)) for xyz in segment] for segment in training]
        )
        or (data["schema"], data["disposition"]["policy"]) not in (
            (LEGACY_SCHEMA, chart_correction.LEGACY_POLICY), (SCHEMA, chart_correction.POLICY)
        )):
        raise ValueError("candidate physical model, training exposure or method detached")
    with np.load(root/"source.npz", allow_pickle=False) as stored:
        source = {key: stored[key] for key in stored.files}
    if surface_assets.array_digest(source["vertices"], "<f8") != data["source_vertices_sha256"]:
        raise ValueError("candidate source vertex hash changed")
    if surface_assets.array_digest(source["faces"], "<i8") != data["source_faces_sha256"]:
        raise ValueError("candidate source face hash changed")
    wire = data["wire"]
    if {fmt: records.sha(root/wire[key]) for fmt, key in (("JS", "mesh"), ("OBJ", "obj"))} != data["format_sha256"]:
        raise ValueError("candidate JS/OBJ hash changed")
    meshes = rear_seam.open_wires(root/wire["mesh"], root/wire["obj"], wire["key"])
    js = meshes["JS"]
    if (not np.array_equal(source["vertices"].astype("<f4"), js.xyz)
        or not np.array_equal(source["faces"], js.faces)
        or (len(js.xyz), len(js.faces)) != (data["vertices"], data["triangles"])):
        raise ValueError("source and exported triangle identities differ")
    if records.sha(root/data["ownership"]) != data["ownership_sha256"]:
        raise ValueError("candidate ancestry changed")
    with np.load(root/data["ownership"], allow_pickle=False) as stored:
        owner = {key: stored[key] for key in stored.files}
    codes = owner["codes"]
    if (codes.shape != (len(js.faces),) or codes.dtype.kind not in "iu"
            or np.any(codes < 0) or np.any(codes >= len(owner["labels"]))):
        raise ValueError("invalid chart owner codes")
    labels = owner["labels"][codes]
    seed = chart_correction.initial_layer(chart)
    if not np.array_equal(source["vertices"][:len(seed.vertices)], seed.vertices):
        raise ValueError("source prefix differs from the frozen seed vertices")
    ancestry = check_seed_ancestry(source["faces"], labels, owner, seed.faces, seed.labels)
    check_disposition(data, len(seed.faces), len(training))
    incidence = np.zeros(len(js.xyz), dtype=np.uint64)
    bits = np.left_shift(np.uint64(1), owner["codes"].astype(np.uint64))
    for column in js.faces.T:
        np.bitwise_or.at(incidence, column, bits)
    if not np.array_equal(incidence, owner["vertex_charts"]):
        raise ValueError("decoded vertex chart incidence differs")
    mesh = Mesh(js.xyz, js.faces, js.points)
    summary = audit(mesh)
    orientation = check_orientation(root, data, seed, source, owner, meshes, labels)
    quality = chart_correction.child_quality(chart, js.xyz[js.faces], labels)
    failures = np.flatnonzero(~np.isfinite(quality) | (quality <= 0))
    chart_screen = {
        "decoded_inward_degenerate_or_indeterminate_faces": len(failures),
        "first_face_id": None if not len(failures) else int(failures[0]),
        "scope": "normal at triangle centroid, numerical screen",
    }
    opened = perf_counter()
    queries = {}
    for fmt, obj in meshes.items():
        initialized = perf_counter()
        wire_index = endpoints.IndexedWire(obj)
        p, q = ((Q(0), Q(0), Q(0)), (sum(map(Q, profile["abc"])), Q(0), Q(0)))
        before = perf_counter()
        first = wire_index.edge(p, q, ())
        measured = perf_counter()
        for _ in range(8):
            if wire_index.edge(p, q, ()) != first:
                raise ValueError("repeated wire section differs")
        queries[fmt] = {"index_s": before-initialized, "first_query_s": measured-before,
                        "repeat_query_mean_s": (perf_counter()-measured)/8}
    result = {"case": args.case, "level": args.level, "physical_id": chart.physical_id,
              "format_sha256": data["format_sha256"], "source_sha256": data["source_sha256"],
              "ownership_sha256": data["ownership_sha256"], "seed_ancestry": ancestry,
              "triangles": len(js.faces), "vertices": len(js.xyz), "topology": summary,
              "chart_screen": chart_screen, "radial_orientation": orientation, "readback_s": opened-started,
              "query_costs": queries, "peak_rss_bytes": max_rss_bytes(),
              "whole_mesh_validity": ("REJECT_RADIAL_ORIENTATION" if orientation["status"] == "REJECT"
                                      else "OPEN_WITHOUT_EXACT_WHOLE_PAIR_AUDIT")}
    if args.local_review:
        result["local_ancestry_diagnostics"] = _localized(args, data, source, owner, meshes,
                                                         records.read(args.local_review))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("build", "verify", "resume"))
    p.add_argument("--stage", choices=("02H.1",), default="02H.1")
    p.add_argument("--parent-receipt", type=Path, required=True)
    p.add_argument("--prior-run", type=Path, required=True)
    p.add_argument("--prior-kit", type=Path, required=True)
    p.add_argument("--case", choices=tuple(endpoints.ROSTER), required=True)
    p.add_argument("--level", type=int, choices=(1, 2, 3), required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--local-review", type=Path)
    args = p.parse_args()
    if args.local_review and (args.action == "build" or not args.output.exists()):
        p.error("known defect ancestries are available only after candidates seal")
    action = build if args.action == "build" or (args.action == "resume" and not args.output.exists()) else verify
    print(json.dumps(action(args), allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
