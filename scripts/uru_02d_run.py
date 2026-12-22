"""Work 02D experiment stages. Reconstruction precedes reference scoring."""

from __future__ import annotations

import csv
import json
import math
import shutil
import tempfile
import time
import zipfile
from collections import Counter
from dataclasses import asdict, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

from run_pointing_work02d import LAB, RELEASE, ROOT, digest, dump, run

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02d.cartesian import (
    Box,
    bisect_transition,
    evaluate_cell,
    explore,
    forward_seeds,
    free_wrist_cell,
)
from grashof_workspace.pointing_families.uru_02d.cylindrical import (
    CylindricalCell,
    CylindricalSweep,
)
from grashof_workspace.pointing_families.uru_02d.evidence import (
    PointRequest,
    evaluate_position,
    validate_witness,
)
from grashof_workspace.pointing_families.uru_02d.mesh_audit import Surface, score

FIXTURE = Path("fixtures/cases.json")
STUDY = Path("reference/URU_02C_Prune_Study")


def read(path: Path) -> Any:
    return json.loads(path.read_text())


def triple(values: Any) -> tuple[float, float, float]:
    a, b, c = values
    return float(a), float(b), float(c)


def stops(values: Any) -> tuple[tuple[float, float] | None, ...]:
    return tuple(None if stop is None else (float(stop[0]), float(stop[1])) for stop in values)


def csv_file(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def cylindrical_box(point: tuple[float, float, float], half: float) -> CylindricalCell:
    x, y, z = point
    radius, alpha = math.hypot(x, y), math.atan2(y, x)
    angular = half / max(radius, half)
    return CylindricalCell((max(0, radius - half), radius + half), (z - half, z + half),
                           (alpha - angular, alpha + angular))


def build_a(ref: Path, out: Path, configs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    data = out / "reference-configs.json"
    dump(data, configs)
    process = run(["node", str(ROOT / "scripts/uru_02d_reference.cjs"), str(ref),
                   str(data), str(out)], ROOT, out / "reference-build.jsonl")
    dump(out / "reference-build-command.json", process)
    if process["exit"]:
        raise RuntimeError((out / "reference-build.jsonl").read_text()[-3000:])
    return [json.loads(line) for line in (out / "reference-build.jsonl").read_text().splitlines()]


def sections(ref: Path, kit: Path, out: Path, prior: dict[str, Any]) -> dict[str, Any]:
    cases = read(kit / FIXTURE)
    controls, arms, five = cases["regressions"], cases["arms"], stops(cases["five"])
    w_ray = controls["W-reentry"]
    narrow = controls["10-thin"]
    pocket = controls["10-pocket"]
    gap = controls["09-gap"]
    labels = ["10-pocket", "09-gap", "W-reentry", "06-edge", "02-crease", "10-thin"]
    edge = read(kit / STUDY / "edge-check.json")
    edge06 = edge["arms"]["06"]
    # The archive's mesh audit records an actual excluded midpoint for 06.
    six = next(row for row in map(json.loads, (kit / STUDY / "mesh.jsonl").read_text().splitlines())
               if row["id"] == "06" and row["mode"] == "refined")
    coordinates = {
        "10-pocket": [pocket["p"]], "09-gap": gap["points"],
        "W-reentry": [[r * x for x in w_ray["unit"]] for r in w_ray["radii"]],
        "06-edge": [six["edgeExample"]], "02-crease": [],
        "10-thin": [narrow["p"]],
    }
    study02 = read(ref / RELEASE / "review/verification/arm02-surface.json")
    coordinates["02-crease"] = [[0.0, 0.8, 0.2], [-0.05, 0.8, 0.2], [0.05, 0.8, 0.2]]
    configs = [{"id": id, "lengths": arms[id], "stops": five, "phase": [0, 0, 0],
                "n": 52, "refined": False, "key": f"{id}_fast"}
               for id in ("10", "09", "W", "06", "02")]
    builds = build_a(ref, out, configs)
    a_rows = {row["id"]: row for row in builds}
    records, flat = [], []
    for label in labels:
        arm = label.split("-")[0]
        lengths = triple(arms[arm])
        profile_stops = stops(narrow["stops_deg"]) if label == "10-thin" else five
        request = PointRequest(arm, lengths, profile_stops, (0.0, 0.0, 0.0),
                               provenance="derived-section", expression=label)
        profile = request.profile()
        model = CylindricalSweep(lengths, profile)
        seeds = forward_seeds(lengths, profile, 224)
        do_parity = label != "10-thin"
        if do_parity:
            archived = Surface.load(ref / RELEASE / f"meshes/meshes/{arm}_five_reachable.obj")
            fast = Surface.load(out / a_rows[arm]["outfile"])
        rows = []
        for index, point in enumerate(map(triple, coordinates[label])):
            request = replace(request, target=point)
            cell_b = cylindrical_box(point, 1e-6)
            cell_c = Box.around(point, 1e-6)
            started = time.monotonic()
            b_point = model.point(point)
            b_cell = model.world_cell(cell_b)
            b_time = time.monotonic() - started
            started = time.monotonic()
            c_cell = evaluate_cell(lengths, profile, cell_c, seeds=seeds, joint_budget=65536)
            c_time = time.monotonic() - started
            b_q = b_point.witness.source_angles if b_point.witness else None
            c_q = c_cell.witness.q if c_cell.witness else None
            b_witness = validate_witness(request, b_q) if b_q is not None else None
            c_witness = validate_witness(request, c_q) if c_q is not None else None
            if (b_q is not None and b_witness is None) or (c_q is not None and c_witness is None):
                raise ValueError(f"witness failed independent replay at {label}/{index}")
            reference = evaluate_position(request)
            if reference["decision"] == "NO" and (b_witness or c_witness):
                raise ValueError(f"reference exclusion and witnessed YES conflict at {label}/{index}")
            fast_status = fast.parity(point) if do_parity else "OPEN"
            refined_status = archived.parity(point) if do_parity else "OPEN"
            row = {
                "case": label, "index": index, "x": point[0], "y": point[1], "z": point[2],
                "request_id": request.request_id, "reference": reference["decision"],
                "A-fast": fast_status, "A-refined": refined_status, "B-point": b_point.decision,
                "B-cell": b_cell.decision, "C-cell": c_cell.status,
                "B-cell-formal": "OPEN", "C-cell-formal": c_cell.formal_status,
            }
            flat.append(row)
            rows.append({
                **row, "request": request.record(), "reference_evidence": reference,
                "cylindrical_point": asdict(b_point), "cylindrical_cell": asdict(b_cell),
                "cylindrical_bounds": asdict(cell_b), "cylindrical_validated_witness": b_witness,
                "cartesian_cell": asdict(c_cell), "cartesian_bounds": asdict(cell_c),
                "cartesian_validated_witness": c_witness, "elapsed_s_B": b_time,
                "elapsed_s_C": c_time,
            })
        record: dict[str, Any] = {"id": label, "arm": arm, "lengths": lengths, "stops": profile_stops,
                                  "points": rows, "scope": "reviewed local section controls"}
        if do_parity:
            ideal = Surface.load(ref / RELEASE / f"meshes/meshes/{arm}_ideal_reachable.obj")
            full_mesh = ref / RELEASE / f"meshes/meshes/{arm}_ideal_full_pointing.obj"
            with full_mesh.open() as stream:
                has_full_faces = any(line.startswith("f ") for line in stream)
            z = coordinates[label][0][2]
            record["cutaway"] = {
                "z": z, "ideal_reach": ideal.horizontal_cut(z),
                "ideal_full": Surface.load(full_mesh).horizontal_cut(z) if has_full_faces else [],
                "ideal_full_surface": "TESSELLATED" if has_full_faces else "NO_SOLID_FACES",
                "A_fast": fast.horizontal_cut(z), "A_refined": archived.horizontal_cut(z),
                "scope": "horizontal intersections with serialized 02C display meshes",
            }
        if label == "10-pocket":
            x, y, z = triple(pocket["p"])
            az = math.atan2(y, x)
            record["section"] = asdict(model.trace(
                (0.0, sum(lengths)), radius_at_zero=0, height_at_zero=z,
                radial_slope=1, vertical_slope=0, azimuth=az,
            ))
        elif label == "09-gap":
            x, y, z = coordinates[label][0]
            record["section"] = asdict(model.trace(
                (z, gap["points"][-1][2]), radius_at_zero=math.hypot(x, y), height_at_zero=0,
                radial_slope=0, vertical_slope=1, azimuth=math.atan2(y, x),
            ))
            record["cartesian_brackets"] = [
                asdict(bisect_transition(
                    triple(a["request"]["target"]), triple(b["request"]["target"]),
                    a["C-cell"], b["C-cell"],
                    lambda p, ls=lengths, stop_profile=profile, seed_bank=seeds: evaluate_cell(
                        ls, stop_profile, Box.around(p, 1e-6), seeds=seed_bank,
                        joint_budget=65536,
                    ).status, max_probes=4, tolerance=1e-6,
                ))
                for a, b in pairwise(rows)
                if {a["C-cell"], b["C-cell"]} == {"IN", "OUT"}
            ]
        elif label == "W-reentry":
            unit = triple(w_ray["unit"])
            record["section"] = asdict(model.trace(
                (0.0, sum(lengths)), radius_at_zero=0, height_at_zero=0,
                radial_slope=math.hypot(*unit[:2]), vertical_slope=unit[2],
                azimuth=math.atan2(unit[1], unit[0]),
            ))
            record["cartesian_bracket_replay"] = [
                {"radii": [lo, hi], "endpoints": [
                    asdict(evaluate_cell(lengths, profile, Box.around(
                        triple([r * v for v in unit]), 1e-8), seeds=seeds, joint_budget=65536))
                    for r in (lo, hi)]}
                for lo, hi, _, _ in w_ray["brackets"]
            ]
            record["rings"] = [asdict(model.tile((1.2, 1.2), (z, z), seam=-math.pi / 2))
                               for z in (0.0, 0.8)]
        elif label == "06-edge":
            record["legacy_edge_audit"] = edge06
        elif label == "02-crease":
            record["legacy_phase_study"] = study02
        elif label == "10-thin":
            # Select an interior target from legal FK on the center of the proximal
            # stop box, with free wrist yaw/pitch away from the folded chart.
            q = tuple(map(math.radians, (45, 10, 90, 40, 30)))
            p = triple(fk("A", lengths, q).position)
            record["free_wrist"] = [
                {"n": n, "anchor": p, "result": asdict(free_wrist_cell(
                    lengths, profile, Box.around(p, sum(lengths) / (1024 * n))))}
                for n, _ in narrow["02C_n_faces"]
            ]
            record["legacy_faces"] = narrow["02C_n_faces"]
        records.append(record)
    dump(out / "sections.json", records)
    csv_file(out / "sections.csv", flat)
    return {"scope": "local discovery and numerical enclosures", "cases": labels,
            "point_rows": len(flat), "baseline_input": prior["baseline"],
            "decisions": {key: dict(Counter(row[key] for row in flat))
                          for key in ("reference", "A-fast", "A-refined", "B-point",
                                      "B-cell", "C-cell")}}


def pilot(ref: Path, kit: Path, out: Path, prior: dict[str, Any]) -> dict[str, Any]:
    data = read(kit / FIXTURE)
    five = stops(data["five"])
    configs = [{"id": "02", "lengths": data["arms"]["02"], "stops": five, "phase": phase,
                "n": n, "refined": True}
               for n in (52, 76) for phase in ([0, 0, 0], [.5, .5, .5], [0, .5, .5])]
    comparisons = build_a(ref, out, configs)
    centered = next(row for row in comparisons if row["n"] == 52 and row["phase"] == [0, 0, 0])
    if (centered["faces"], centered["ledger"], centered["refinement"]["centroid_audit"]["no"]) != (
        65812, {"YES": 33173, "NO": 15131, "UNKNOWN": 0}, 14,
    ):
        raise ValueError("centered A-refined reproduction drifted")
    audit = run(["node", str(ROOT / "scripts/uru_02d_surface_audit.cjs"), str(ref),
                 str(out), str(out / "reference-build.jsonl")], ROOT, out / "surface-audit.jsonl")
    dump(out / "surface-audit-command.json", audit)
    if audit["exit"]:
        raise RuntimeError("serialized OBJ audit failed; see surface-audit.jsonl")
    archived = Surface.load(ref / RELEASE / "meshes/meshes/02_five_reachable.obj")
    lengths = triple(data["arms"]["02"])
    req = PointRequest("02", lengths, five, (0, 0, 0))
    probes = [triple(p) for p in archived.area_samples(32, 20261217)]
    reference = [evaluate_position(replace(req, target=p))["decision"] for p in probes]
    for row in comparisons:
        surface = Surface.load(out / row["outfile"])
        row["mesh_structure"] = asdict(surface.defects)
        row["common_probe_census"] = score(zip(reference, map(surface.parity, probes), strict=True))
    dump(out / "arm02-lattice-phases.json", comparisons)
    dump(out / "arm02-common-probes.json", [
        {"point": point, "reference": state} for point, state in zip(probes, reference, strict=True)
    ])
    covers = []
    for arm in ("10", "09", "W", "06", "02"):
        lengths = triple(data["arms"][arm])
        profile = PointRequest(arm, lengths, five, (0, 0, 0)).profile()
        scale = sum(lengths)
        for quota in (16, 64):
            started = time.monotonic()
            cell = Box.around((0, 0, 0), scale)
            cartesian = explore(lengths, profile, cell, max_depth=12, cell_budget=quota,
                                joint_budget=96, seed_count=0)
            covers.append({"arm": arm, "method": "C", "budget": quota,
                           "elapsed_s": time.monotonic() - started,
                           "evidence": [asdict(v) for v in cartesian],
                           "estimate_counts": dict(Counter(v.result.status for v in cartesian)),
                           "formal_open_volume": cell.volume})
            started = time.monotonic()
            model = CylindricalSweep(lengths, profile)
            tile = model.cover(CylindricalCell((0, scale), (-scale, scale), (-math.pi, math.pi)),
                               budget=quota)
            covers.append({"arm": arm, "method": "B", "budget": quota,
                           "elapsed_s": time.monotonic() - started, "evidence": asdict(tile),
                           "estimate_counts": dict(Counter(v.result.decision for v in tile.leaves)),
                           "formal_open_volume": 2 * math.pi * scale ** 3})
    dump(out / "development-covers.json", covers)
    pocket = triple(data["regressions"]["10-pocket"]["p"])
    lengths = triple(data["arms"]["10"])
    model = CylindricalSweep(lengths, PointRequest("10", lengths, five, (0, 0, 0)).profile())
    started = time.monotonic()
    blind = model.cover(CylindricalCell((0, sum(lengths)), (pocket[2], pocket[2]),
                                         (-math.pi, math.pi)),
                        budget=32768, max_depth=32, angular_budget=96)
    target_r, target_alpha = math.hypot(*pocket[:2]), math.atan2(pocket[1], pocket[0])
    containing = [asdict(leaf) for leaf in blind.leaves
                  if leaf.cell.radius[0] <= target_r <= leaf.cell.radius[1]
                  and leaf.cell.azimuth[0] <= target_alpha <= leaf.cell.azimuth[1]]
    blind_summary = {"tiles": blind.tiles_evaluated, "angular_evaluations": blind.angular_evaluations,
                     "leaves": dict(Counter(leaf.result.decision for leaf in blind.leaves)),
                     "target_cells": containing, "elapsed_s": time.monotonic() - started}
    dump(out / "arm10-blind-cut.json", {"summary": blind_summary, "tree": asdict(blind)})
    return {"scope": "development budgets, phase controls for arm 02 only",
            "phase_runs": len(comparisons), "development_covers": len(covers),
            "blind_cut": blind_summary,
            "matched_time": "NOT_RUN", "confirmation": "NOT_ELIGIBLE",
            "selected_method": "neither"}


def report(ref: Path, kit: Path, out: Path, prior: dict[str, Any]) -> dict[str, Any]:
    if not {"baseline", "sections", "pilot"}.issubset(prior):
        raise ValueError("report requires completed baseline, sections and pilot receipts")
    for name in ("baseline", "sections", "pilot"):
        shutil.copytree(prior[name]["path"], out / name)
    shutil.copy2(kit / FIXTURE, out / "input-cases.json")
    shutil.copy2(kit / "experiment.json", out / "input-experiment.json")
    shutil.copytree(kit, out / "input-kit", ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    lab = ROOT / LAB
    shutil.copytree(lab, out / "lab", ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    shutil.copytree(ref / RELEASE / "explorer/mesh-data", out / "lab/mesh-data")
    rows = read(out / "sections/sections.json")
    phases = [json.loads(line) for line in (out / "pilot/surface-audit.jsonl").read_text().splitlines()]
    (out / "points").mkdir()
    (out / "meshes").mkdir()
    for record in rows:
        for item in record["points"]:
            dump(out / f"points/{record['id']}-{item['index']}.json", item)
    for arm in ("10", "09", "W", "06", "02"):
        mode = "A-refined"
        mesh = out / f"meshes/{arm}_{mode}.obj"
        shutil.copy2(ref / RELEASE / f"meshes/meshes/{arm}_five_reachable.obj", mesh)
        mesh.with_suffix(".download.js").write_text(
            "window.uru02dMeshDownload = " + json.dumps(mesh.read_text()) + ";\n"
        )
        request = next(row for row in rows if row["arm"] == arm)["points"][0]["request"]
        dump(mesh.with_suffix(".json"), {
            "arm": arm, "method": mode, "lengths": request["lengths"],
            "stops": request["stops_deg"], "effective_grid": 52, "frame": "base_xyz",
            "scope": "frozen visual 02C mesh", "sha256": digest(mesh),
            "reference_manifest_sha256": digest(ref / RELEASE / "manifest.json"),
        })
    # The section stage preserves its first contour as a compact reference.
    # Package exact-height cuts for the remaining selectable targets as well.
    for record in rows:
        cut = record.get("cutaway")
        if cut is None:
            continue
        arm = record["arm"]
        ideal = Surface.load(ref / RELEASE / f"meshes/meshes/{arm}_ideal_reachable.obj")
        full = (Surface.load(ref / RELEASE / f"meshes/meshes/{arm}_ideal_full_pointing.obj")
                if cut["ideal_full_surface"] == "TESSELLATED" else None)
        limited = Surface.load(out / f"meshes/{arm}_A-refined.obj")
        fast = Surface.load(out / f"sections/{arm}_fast.obj")
        for item in record["points"]:
            z = item["z"]
            item["cutaway"] = cut if z == cut["z"] else {
                "z": z, "ideal_reach": ideal.horizontal_cut(z),
                "ideal_full": full.horizontal_cut(z) if full else [],
                "ideal_full_surface": cut["ideal_full_surface"],
                "A_fast": fast.horizontal_cut(z), "A_refined": limited.horizontal_cut(z),
                "scope": cut["scope"],
            }
            dump(out / f"points/{record['id']}-{item['index']}.json", item)
    dump(out / "reference-calculations.json", {
        "baseline_receipt": prior["baseline"]["sha256"],
        "positions": [item["reference_evidence"] for row in rows for item in row["points"]],
    })
    dump(out / "measured-returns.json", {"physical_motion": "NOT_RUN", "returns": []})
    dump(out / "new-numerical-estimates.json", {
        "sections": prior["sections"]["sha256"], "pilot": prior["pilot"]["sha256"],
        "phases": phases, "formal_cell_acceptance": "OPEN", "geometry_promotion": "BLOCKED",
    })
    data_script = "window.Uru02DReview = " + json.dumps(
        {"cases": rows, "phases": phases, "sectionCsv": (out / "sections/sections.csv").read_text()},
        separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c") + ";\n"
    (out / "review-data.js").write_text(data_script)
    for name in ("uru_02d_review.css", "uru_02d_review.js"):
        shutil.copy2(lab / name, out / name)
    html = (lab / "uru_02d_review.html").read_text()
    (out / "index.html").write_text(html)
    standalone = html.replace('<link rel="stylesheet" href="uru_02d_review.css">',
                              "<style>\n" + (lab / "uru_02d_review.css").read_text() + "</style>")
    standalone = standalone.replace('<script defer src="review-data.js"></script>', "")
    standalone = standalone.replace('<script defer src="uru_02d_review.js"></script>', "")
    (out / "URU_02D.html").write_text(standalone.replace(
        "</body>", "<script>\n" + data_script + (lab / "uru_02d_review.js").read_text()
        + "\n</script>\n</body>"
    ))
    browser = out / "browser"
    browser.mkdir()
    fixture = read(out / "input-cases.json")
    rings = []
    for arm in ("W", "09"):
        lengths = triple(fixture["arms"][arm])
        five = stops(fixture["five"])
        model = CylindricalSweep(lengths, PointRequest(arm, lengths, five, (0, 0, 0)).profile())
        for height in (0, .8):
            tile = model.tile((1.2, 1.2), (height, height), angular_tol=1e-6, seam=0)
            rings.append({"arm": arm, "height": height, "radius": 1.2, "lengths": lengths,
                          "inner": tile.limited_inner, "outer": tile.limited_outer,
                          "angular_evaluations": tile.evaluations})
    dump(out / "cylindrical-ring-inputs.json", {"stops": fixture["five"], "rings": rings})
    checks = {
        "pointing-controls": ["node", str(lab / "check_uru_02d_evidence.cjs")],
        "mixed": ["node", "tests/check_uru_02c_full.cjs", str(lab), "--02d"],
        "review-browser": ["node", "scripts/check_uru_02d_review_browser.cjs", str(out),
                           str(browser / "review")],
        "standalone-browser": ["node", "scripts/check_uru_02d_review_browser.cjs", str(out),
                               str(browser / "standalone"), "URU_02D.html"],
        "pointing-browser": ["node", str(lab / "check_uru_02d_browser.cjs"), str(out / "lab"),
                             str(browser / "pointing")],
        "ring-replay": ["node", "scripts/uru_02d_ring_replay.cjs", str(ref),
                        str(out / "cylindrical-ring-inputs.json")],
    }
    # Browser pages link to the stage receipts while the final gate table is written after the runs.
    logs = {name: run(cmd, ROOT, browser / f"{name}.log") for name, cmd in checks.items()}
    dump(browser / "commands.json", logs)
    baseline_pass = all(row["exit"] == 0 for row in read(out / "baseline/manifest.json")["checks"].values())
    product_pass = all(logs[name]["exit"] == 0 for name in
                       ("review-browser", "standalone-browser", "pointing-browser"))
    gates = {
        "G0": {"status": "PASS" if baseline_pass else "BLOCKED",
               "scope": "pinned extended diagnostics and selected replays"},
        "G1": {"status": "PASS" if all(logs[n]["exit"] == 0 for n in
                                      ("pointing-controls", "mixed", "ring-replay"))
               else "BLOCKED", "scope": "tested point, request and candidate-policy controls"},
        "G2": {"status": "HELD", "scope": "blind arm 10 cell and tight W Cartesian budget exits"},
        "G3": {"status": "NOT_ELIGIBLE", "scope": "no matched-time confirmation or scored experimental solid"},
        "G4": {"status": "BLOCKED", "scope": "outward arithmetic and volume interval remain open"},
        "G5": {"status": "BLOCKED", "scope": "contact-aware topology unresolved"},
        "G6": {"status": "PASS_PREVIEW" if product_pass else "BLOCKED",
               "scope": "offline review and retained position solver routes"},
    }
    dump(out / "gates.json", gates)
    profiles = {
        "standard-five": "B and C numerical local preview, retain 02C point solver",
        "narrow-free-wrist": "C local interior preview, B unsupported",
        "W-pitch-45": "profile-specific empty full-pointing set; nonempty reach",
        "W-pitch-60-and-80": "scoped equal-link radial theorem with contact records",
        "half-pitch": "ideal coverage under the free-proximal reflection preconditions",
        "other-profiles": "pointwise fallback and explicit unresolved coverage",
    }
    disposition = {"selected_reconstruction": "neither", "preview": "LOCAL",
                   "quantitative_volume": "BLOCKED", "topology": "BLOCKED",
                   "default_candidate_use": "HELD", "profiles": profiles}
    dump(out / "review-receipt.json", {"gates": gates, "disposition": disposition, "inputs": prior})
    archive = out / "Pointing_Atlas_02D_Offline.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in sorted(out.rglob("*")):
            if not file.is_file() or file == archive:
                continue
            member = zipfile.ZipInfo(str(file.relative_to(out)), date_time=(1980, 1, 1, 0, 0, 0))
            member.external_attr = 0o100644 << 16
            bundle.writestr(member, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    with zipfile.ZipFile(archive) as bundle:
        if bundle.testzip() is not None:
            raise RuntimeError("offline ZIP failed CRC replay")
        members = len(bundle.namelist())
        with tempfile.TemporaryDirectory(prefix="uru-02d-offline-") as directory:
            bundle.extractall(directory)
            reopen = run(["node", "scripts/check_uru_02d_review_browser.cjs", directory,
                          str(browser / "unpacked")], ROOT, browser / "unpacked.log")
    dump(browser / "unpacked-command.json", reopen)
    if product_pass and reopen["exit"]:
        raise RuntimeError("unpacked browser regression failed; see browser/unpacked.log")
    return {"gates": gates, "disposition": disposition, "offline_members": members,
            "unpacked_browser": reopen}
