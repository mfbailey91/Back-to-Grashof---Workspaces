#!/usr/bin/env python3
"""Stage verified historical wire diagnostics and 02H.4 comparison evidence offline."""

import argparse
from pathlib import Path
from shutil import copyfile

import numpy as np

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2 import triangles as vec

STAGE = "02H.5"
SCHEMA = "uru.02h5.research-comparisons.v1"
CASES = ("01-typical90", "02-typical90", "06-typical90")
VARIANTS = {"V": "cartesian", "C": "R", "C1": "chart-constrained", "B": "B-rep"}
LABELS = {"V": "Cartesian voxels", "C": "Frozen chart R", "C1": "Refined chart", "B": "Analytical boundary mesh"}
FORMATS = ("JS", "OBJ")
EVIDENCE = Path("evidence/mesh-diagnostic")
ASSETS = Path("assets/mesh-diagnostic")


def pinned(run, name, handoff):
    path = records.member(run, name)
    matches = [row["sha256"] for row in handoff["evidence"] if row["path"] == name]
    if matches != [records.sha(path)]:
        raise ValueError(f"input not bound by the verified 02H.4 handoff: {name}")
    return path


def stage_bytes(output, relative, content, verify):
    target = output/relative
    if verify:
        if target.read_bytes() != content:
            raise ValueError(f"offline comparison bytes changed at {relative}")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(content)
    return records.sha(target)


def stage_copy(output, relative, source, verify):
    target = output/relative
    if not verify:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(target)
        copyfile(source, target)
    if records.sha(target) != records.sha(source):
        raise ValueError(f"detached offline archive member: {relative}")
    return relative.as_posix()


def projection(js_path, obj_path, key, triangles):
    """Prove the shared browser buffer while preserving exact separate wire authorities."""
    source = vec.wire_mesh(js_path, key)
    literal = vec.obj_mesh(obj_path, "FL")
    if literal is None or literal.exact_tokens is None or literal.exact_point_tokens is None:
        raise ValueError("missing exact-token literal OBJ geometry")
    if (len(source.faces) != triangles or len(literal.exact_tokens) != len(literal.xyz)
            or len(literal.exact_point_tokens) != len(literal.points)
            or not all(np.array_equal(getattr(source, k), getattr(literal, k))
                       for k in ("xyz", "faces", "points"))):
        raise ValueError("literal OBJ numeric projection does not match the JS browser buffer")
    return {"vertices": len(source.xyz), "triangles": triangles, "points": len(source.points),
            "browser_projection": "Binary32 JS coordinates and numeric projection of exact literal OBJ agree.",
            "literal_coordinates_retained": "Original decimal tokens are reopened by the Python reader."}


def candidate_paths(candidate, archived, frozen, h4, freeze):
    if candidate["method"] == "B":
        frozen_row = freeze[(candidate["case"], candidate["level"])]
        if frozen_row["status"] != "SEALED" or any(
            frozen_row[key] != candidate[key] for key in ("physical_id", "wire", "wire_sha256", "candidate_sha256")
        ):
            raise ValueError("boundary mesh is detached from its pre-holdout freeze")
        receipt = records.member(h4, candidate["wire"])
        if records.sha(receipt) != candidate["wire_sha256"]:
            raise ValueError("boundary wire manifest differs from the frozen release")
        wire = records.unseal(records.read(receipt))
        if wire["format_sha256"] != candidate["format_sha256"]:
            raise ValueError("boundary wire hashes differ from their scoring evidence")
        folder, root, descriptor = receipt.parent, h4, wire["wire"]
    else:
        root = frozen if candidate["source"] == "frozen" else archived
        relative = Path(candidate["directory"])
        folder, descriptor = root/relative, candidate["wire"]
        if relative.is_absolute() or not folder.resolve().is_relative_to(root.resolve()):
            raise ValueError("archival candidate directory escapes its source root")
    paths = {fmt: records.member(folder, descriptor[field]) for fmt, field in (("JS", "mesh"), ("OBJ", "obj"))}
    if any(records.sha(path) != candidate["format_sha256"][fmt] for fmt, path in paths.items()):
        raise ValueError("raw JS or OBJ wire differs from the scored 02H.4 representation")
    return paths, root, descriptor["key"]


def compact_plane_observations(planes, request_map):
    output = []
    for item in planes:
        request = request_map[item["request_id"]]
        row = {"request_id": item["request_id"], "plane": request["plane"], "status": item["status"]}
        for field in ("observed_area_model2", "reference_area_model2", "relative_error", "signed_error_model2",
                      "absolute_error_model2", "loops", "open_chains", "contacts", "coincident_strata"):
            if field in item:
                row[field] = item[field]
        if "symmetric_difference" in item:
            row["symmetric_difference"] = item["symmetric_difference"]
        output.append(row)
    return output


def format_view(summary, body, fmt, lazy, key, raw_path, root, evidence, fallback_note, format_stats):
    measures = body["formats"][fmt]
    refs = format_stats
    hist = compact_plane_observations(measures["historical_planes"], refs)
    unseen = compact_plane_observations(measures["unseen_planes"], refs)
    return {
        "asset": lazy, "asset_key": key, "wire_sha256": body["candidate"]["format_sha256"][fmt],
        "wire_origin": {"archive": root.name, "path": raw_path.relative_to(root).as_posix()},
        "geometry": summary["geometry"], "geometry_scope": summary["geometry_scope"],
        "scientific_fitness": summary["scientific_fitness"], "qualified": summary["qualified"],
        "historical_area": summary["historical_area"], "unseen_area": summary["unseen_area"],
        "historical": hist,
        "holdout": {"grades": summary["unseen_line_grades"], "plane_grades": summary["unseen_plane_grades"],
                    "mean_signed_area_bias_model2": summary["mean_signed_area_bias_model2"],
                    "known_loop_mismatches": summary["known_loop_mismatches"],
                    "maximum_symmetric_difference_model2_estimate": summary["maximum_symmetric_difference_model2_estimate"],
                    "plane_observations": unseen},
        "historical_checks": {"connected_pass": summary["connected_history_pass"],
                              "true_gap_pass": summary["true_gap_history_pass"],
                              "false_gap_pass": summary["historical_false_gaps_pass"]},
        "historical_max_relative": summary["historical_area"]["maximum_relative"],
        "historical_p95_relative": summary["historical_area"]["p95_nearest_rank"],
        "display_scope": fallback_note, "evidence": evidence,
    }


def data_js(payload):
    # External classic script for disconnected file:// use.
    text = records.encoded(payload).decode().rstrip().replace("\u2028", r"\u2028").replace("\u2029", r"\u2029")
    return f"window.Uru02h5Comparisons={text};\n".encode()


def artifacts(args, handoff, measurements, verify):
    target = args.output
    h4 = args.h4
    external = {
        "holdout_csv": (measurements, "results/holdout-summary.csv"),
        "holdout_matrix": (measurements, "results/holdout-summary.json"),
        "holdout_roster": (h4, "requests/holdout.json"),
        "holdout_times": (measurements, "results/holdout-timings.json"),
        "polar_counterexample": (h4, "verification/smallest-polar-mismatch.json"),
        "onset_counterexample": (args.h3, "verification/near-onset-counterexample.json"),
        "historic_crossings": (args.h0, "verification/clean-geometry.json"),
    }
    links = {}
    for link, (root, name) in external.items():
        path = records.member(root, name)
        if root == h4:
            pinned(root, name, handoff)
        if root == args.h3:
            pinned(root, name, records.read(records.member(root, "handoff.json")))
        if link == "historic_crossings" and records.sha(path) != HISTORIC_CROSSINGS:
            raise ValueError("historical exact crossing witness differs from the corrected geometry audit")
        links[link] = stage_copy(target, EVIDENCE/path.name, path, verify)
    return links


def corrected_holdout(folder, original, original_refs):
    """Check corrective metrics against the locked requests and representation inventory."""
    summary = records.unseal(records.read(records.member(folder, "results/holdout-summary.json")))
    path = records.member(folder, "requests/holdout-references.json")
    refs = records.unseal(records.read(path))
    if (summary["references_file_sha256"] != records.sha(path)
            or refs["roster_file_sha256"] != original_refs["roster_file_sha256"]):
        raise ValueError("corrective measurements use a different holdout roster")
    if refs["cases"].keys() != original_refs["cases"].keys():
        raise ValueError("corrective measurements change the registered mechanisms")
    for case, prior in original_refs["cases"].items():
        current = refs["cases"][case]
        if current.keys() != prior.keys() or any(
            [row["request"] for row in current[lane]] != [row["request"] for row in prior[lane]]
            for lane in prior
        ):
            raise ValueError("corrective measurements change a physical request")
    identity = ("candidate", "format", "case", "method", "variant", "level", "triangles", "geometry")
    if ([tuple(row[key] for key in identity) for row in summary["representations"]]
            != [tuple(row[key] for key in identity) for row in original["representations"]]):
        raise ValueError("corrective measurements change a frozen representation")
    return summary, refs


def compile_comparisons(args, *, verify=False):
    output, h4 = args.output, args.h4
    handoff_path = records.member(h4, "handoff.json")
    handoff = records.read(handoff_path)
    if handoff["stage"] != "02H.4":
        raise ValueError("research diagnostics require the completed 02H.4 handoff")
    original = records.unseal(records.read(pinned(h4, "results/holdout-summary.json", handoff)))
    original_refs = records.unseal(records.read(pinned(h4, "requests/holdout-references.json", handoff)))
    frozen_rows = records.unseal(records.read(pinned(h4, "requests/candidate-freeze.json", handoff)))
    freeze = {(r["case"], r["level"]):r for r in frozen_rows["candidates"]}
    replay = args.holdout_replay
    measurements = h4 if replay is None else replay
    summary, refs = (original, original_refs) if replay is None else corrected_holdout(replay, original, original_refs)
    if (len(summary["representations"]) != 147 or summary["observed_candidates"] != 69
            or summary["qualified_representations"] != 0
            or summary["references_file_sha256"] != records.sha(measurements/"requests/holdout-references.json")):
        raise ValueError("release comparison inventory or scoped gate is inconsistent")
    indexed = {(r["case"], r["method"], r["variant"], r["level"], r["format"]):r
               for r in summary["representations"]}
    if len(indexed) != len(summary["representations"]):
        raise ValueError("duplicate reviewed format candidate")
    rows = {}
    links = artifacts(args, handoff, measurements, verify)
    manifests = {}
    for case in CASES:
        rows[case] = {}
        case_refs = refs["cases"][case]
        planes = {row["request"]["request_id"]:row["request"] for lane in ("unseen_planes", "historical_planes")
                  for row in case_refs[lane]}
        for method, variant in VARIANTS.items():
            rows[case][method] = {}
            for level in (1, 2, 3):
                summaries = {fmt: indexed[case, method, variant, level, fmt] for fmt in FORMATS}
                label = summaries["JS"]["candidate"]
                score_key = f"results/holdout/{label}.json"
                source = records.member(measurements, score_key)
                digest = records.sha(source)
                if any(row["candidate"] != label or row["score_file_sha256"] != digest for row in summaries.values()):
                    raise ValueError("archived scores do not apply to the selected format")
                body = records.unseal(records.read(source))
                candidate = body["candidate"]
                if body["references_file_sha256"] != summary["references_file_sha256"]:
                    raise ValueError("wire observation is detached from the holdout references")
                if replay is not None:
                    archived = records.unseal(records.read(records.member(h4, score_key)))
                    if candidate != archived["candidate"] or body["stage"] != archived["stage"]:
                        raise ValueError("corrective measurements substitute a frozen wire")
                if (body["stage"], candidate["case"], candidate["method"], candidate["variant"], candidate["level"]) != (
                    handoff["stage"], case, method, variant, level
                ) or any(row["triangles"] != candidate["triangles"] or row["qualified"] for row in summaries.values()):
                    raise ValueError("mesh identity or qualification label changed")
                paths, origin, key = candidate_paths(candidate, args.h1, args.frozen, h4, freeze)
                stats = projection(paths["JS"], paths["OBJ"], key, candidate["triangles"])
                lazy = stage_copy(output, ASSETS/(label+".js"), paths["JS"], verify)
                proof = stage_copy(output, EVIDENCE/"rows"/(label+".json"), source, verify)
                formats = {fmt: format_view(summaries[fmt], body, fmt, lazy, key, paths[fmt], origin, proof,
                           ("Literal OBJ projected to the same browser numeric buffer"
                            if fmt == "OBJ" else "Original packed JS wire"), planes) for fmt in FORMATS}
                rows[case][method][str(level)] = {
                    "candidate": label, "case": case, "method": method, "variant": variant, "level": level,
                    "source_stage": body["stage"],
                    "physical_id": candidate["physical_id"], "triangles": candidate["triangles"],
                    "construction": candidate["status"], "formats": formats,
                    "budget_matches": summary["matching_triangle_budgets"].get(label),
                }
                manifests[label] = {**stats, "asset": lazy, "asset_sha256": records.sha(output/lazy),
                                    "scientific_receipt": proof, "scientific_receipt_sha256": digest,
                                    "exact_format_sha256": candidate["format_sha256"]}
                print(f"{label} {stats['triangles']} triangles and both wire authorities reopened.", flush=True)
    module = {"schema": SCHEMA, "stage": STAGE, "rows": rows, "methods": LABELS, "formats": list(FORMATS),
              "links": links, "geometry_counts": summary["geometry_counts"],
              "scientific_fitness_counts": summary["scientific_fitness_counts"],
              "qualified_representations": 0, "default_mode": "analytical", "default_diagnostic_overlays": False,
              "historical_wire_slots_per_arm": 12, "full_comparison_representations": 147,
              "parent_handoff_sha256": records.sha(handoff_path)}
    if replay is not None:
        module["corrected_measurements"] = {"stage": "02H.5A",
                                            "holdout_summary_sha256": records.sha(replay/"results/holdout-summary.json"),
                                            "references_sha256": summary["references_file_sha256"]}
    data = records.sealed(module)
    json_hash = stage_bytes(output, Path("comparisons.json"), records.encoded(data), verify)
    js_hash = stage_bytes(output, Path("comparisons.js"), data_js(data), verify)
    receipt = records.sealed({"schema": SCHEMA, "stage": STAGE, "parent_handoff_sha256": records.sha(handoff_path),
                              "scope": {"assets": len(manifests), "display_format_options": 2*len(manifests)},
                              "canonical_data_sha256": json_hash, "module_sha256": js_hash, "assets": manifests,
                              "evidence": {k: {"path": v, "sha256": records.sha(output/v)} for k, v in links.items()},
                              "files": records.inventory(output, exclude=("receipt.json",))})
    stage_bytes(output, Path("receipt.json"), records.encoded(receipt), verify)
    print(f'{len(manifests)} lazy mesh assets and {2*len(manifests)} reviewed diagnostic options checked.')


HISTORIC_CROSSINGS = "86056514cd63576f3f0fb5f31f8e24f2301b72f016ab4a3105d3b1c1417849d3"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    for name in ("h0", "h1", "h3", "h4", "frozen", "output"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--holdout-replay", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        args.output.mkdir()
    compile_comparisons(args, verify=args.action == "verify")


if __name__ == "__main__":
    main()
