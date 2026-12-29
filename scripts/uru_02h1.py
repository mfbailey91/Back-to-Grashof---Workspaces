#!/usr/bin/env python3
"""Seal and reopen the local 02H.1 comparison catalog."""

import argparse
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from uru_02h1_frozen import CASE_ORDER, VARIANTS, candidate, frozen_inputs

from grashof_workspace.pointing_families.uru_02f5e.registry import physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.chart_correction import POLICY as CORRECTION_POLICY

SCHEMA = "uru.02h1.candidates.v1"
CHALLENGE_FREEZE = "247c4aa9efd89f6a580d9de74c1587df2cdd381e"
VOXEL_LEVELS = (
    ("n48", 48, "cartesian", 1, False, None),
    ("n96", 96, "cartesian", 2, False, None),
    ("n192", 192, "cartesian", 3, False, None),
    ("n48-half", 48, "half-shift", 1, True, None),
    ("n48-mirror", 48, "alternate", 1, False, 0),
)
PACKAGE_FILES = ("REPORT.md", "LOCAL_REPLAY.md", "handoff.json", "claims.csv",
                 "results/candidates.json", "results/matched-budgets.json",
                 "results/comparison/summary.json", "results/comparison/plane-errors.csv",
                 "results/timing-summary.csv", "figures/02h1-comparison.png", "figures/02h1-area-errors.png",
                 "verification/stage-decisions.json")


def verify_wires(row, run, frozen):
    root = {"run": run, "frozen": frozen}[row["source"]]
    relative = PurePosixPath(row["directory"])
    if relative.is_absolute() or ".." in relative.parts or str(relative) != row["directory"]:
        raise ValueError("unsafe comparison directory")
    located = root / relative
    if not located.resolve().is_relative_to(root.resolve()):
        raise ValueError("unsafe comparison directory")
    if set(row["format_sha256"]) != {"JS", "OBJ"}:
        raise ValueError("comparison requires both original wire formats")
    for fmt, field in (("JS", "mesh"), ("OBJ", "obj")):
        path = records.member(located, row["wire"][field])
        if records.sha(path) != row["format_sha256"][fmt]:
            raise ValueError(f"comparison raw wire differs from its sealed bytes: {fmt}")


def nearest(rows):
    pairs = []
    for voxel in rows:
        if (voxel["method"], voxel["variant"]) != ("V", "cartesian") or not voxel["triangles"]:
            continue
        for method in ("C", "C1"):
            candidates = [r for r in rows if r["method"] == method and r["triangles"]
                          and r["case"] == voxel["case"] and r["physical_id"] == voxel["physical_id"]]
            if not candidates:
                continue
            best = min(candidates, key=lambda r: (
                abs(r["triangles"]-voxel["triangles"]), r["level"], r["variant"]))
            ratio = best["triangles"]/voxel["triangles"]
            select = ("method", "variant", "case", "level", "triangles")
            pairs.append({"method": method, "voxel": {k: voxel[k] for k in select},
                          "nominal": [{k: r[k] for k in select} for r in candidates
                                      if r["level"] == voxel["level"]],
                          "nearest": {k: best[k] for k in select},
                          "triangle_ratio_to_voxel": ratio,
                          "poor_match": 5*abs(best["triangles"]-voxel["triangles"])
                          > max(best["triangles"], voxel["triangles"]),
                          "eligible_speed_comparison": voxel.get("geometry") == best.get("geometry") == "ACCEPT"})
    return pairs


def voxel_row(run, case, physical, location, intervals, variant, level, shift, mirror):
    directory = f"results/voxel/{case}/{location}"
    path = records.member(run, f"{directory}/receipt.json")
    receipt = records.unseal(records.read(path))
    if (receipt["case"], receipt["intervals"], receipt["half_shift"], receipt["mirror_axis"],
            receipt["physical_id"]) != (case, intervals, shift, mirror, physical):
        raise ValueError("voxel receipt changed its physical model or grid")
    wire = receipt["wire"]
    if wire is None:
        return None, {"method": "V", "case": case, "level": level, "variant": variant,
                      "reason": receipt["source"]["status"], "receipt": path.relative_to(run).as_posix()}
    if wire["level"] != level:
        raise ValueError("voxel wire has the wrong nominal level")
    return {
        "method": "V", "case": case, "physical_id": physical, "intervals": intervals,
        "level": level, "variant": variant, "triangles": wire["triangles"],
        "geometry": "PARTIAL", "status": receipt["source"]["status"],
        "geometry_scope": "conforming sampled grid and indexed wire; no whole emitted-wire certificate",
        "directory": directory, "source": "run", "wire": wire,
        "format_sha256": wire["format_sha256"], "receipt_sha256": records.sha(path),
        "unknown_cells_omitted": receipt["source"]["unknown_cells_omitted"],
        "training_exposure": "Cartesian physical classification, no registered segments",
    }, None


def correction_rows(run, profiles, parent):
    root = run / "results/correction"
    paths = sorted(root.glob("*/*/candidate.json"))
    if not paths:
        raise ValueError("the documented C1 attempt has no receipt")
    rows, held = [], []
    seen = set()
    for path in paths:
        receipt = records.unseal(records.read(path))
        case, level = receipt["case"], receipt["level"]
        if (case not in profiles or level not in (1, 2, 3)
                or receipt["physical_id"] != physical_id(profiles[case])
                or receipt["parent_handoff_sha256"] != records.sha(parent)
                or receipt["disposition"]["policy"] != CORRECTION_POLICY
                or path.parent.relative_to(root).as_posix() != f"{case}/L{level}"
                or (case, level) in seen):
            raise ValueError("C1 receipt detached from its model or level")
        seen.add((case, level))
        wire = receipt["wire"]
        status = receipt["disposition"]["status"]
        if not wire:
            held.append({"method": "C1", "case": case, "level": level,
                         "reason": status, "receipt": path.relative_to(run).as_posix()})
            continue
        rows.append({
            "method": "C1", "case": case, "physical_id": receipt["physical_id"],
            "variant": "chart-constrained", "level": level, "triangles": wire["triangles"],
            "status": status, "geometry": "PARTIAL", "wire": wire,
            "geometry_scope": "candidate, separately audited in C1 readback",
            "source": "run", "directory": path.parent.relative_to(run).as_posix(),
            "format_sha256": receipt["format_sha256"], "receipt_sha256": records.sha(path),
            "training_exposure": "same registered segment policy as the frozen chart",
        })
    if {case for case, _ in seen} != set(profiles):
        raise ValueError("C1 does not record an attempt for each transfer arm")
    return rows, held


def catalog(run, frozen, parent, models):
    packets, _, profiles, crossings = frozen_inputs(frozen, parent, models)
    stored_path = records.member(run, "results/frozen-candidates.json")
    observed = records.unseal(records.read(stored_path))
    checked = ["file-bytes", "face-order", "chart-owners", "vertex-incidence"]
    expected = {"schema": "uru.02h1.frozen.v1", "rows": [
        {**candidate(case, variant, level, packets[f"{variant}/{case}-FL-L{level}"], crossings),
         "checked": checked}
        for case in CASE_ORDER for level in (1, 2, 3) for variant in VARIANTS
    ]}
    if observed != expected:
        raise ValueError("independently reopened C inventory differs from the frozen seal")
    rows = observed["rows"]
    held = []
    for case in CASE_ORDER:
        physical = physical_id(profiles[case])
        for setup in VOXEL_LEVELS:
            row, hold = voxel_row(run, case, physical, *setup)
            (held if hold else rows).append(hold if hold else row)
    corrected, limitations = correction_rows(run, profiles, parent)
    rows.extend(corrected)
    held.extend(limitations)
    for row in rows:
        verify_wires(row, run, frozen)
    return records.sealed({
        "schema": SCHEMA, "challenge_policy_commit": CHALLENGE_FREEZE,
        "parent_handoff_sha256": records.sha(parent), "models_sha256": records.sha(models),
        "rows": rows, "held": held,
    })


def emit_or_compare(path, value, write):
    raw = records.encoded(value)
    if write:
        with path.open("xb") as stream:
            stream.write(raw)
    elif path.read_bytes() != raw:
        raise ValueError(f"02H.1 scientific replay differs: {path.name}")


def package(run, destination):
    members = {name: records.member(run, name).read_bytes() for name in PACKAGE_FILES}
    with ZipFile(destination, "x") as archive:
        for name, blob in members.items():
            archive.writestr(ZipInfo(name), blob, compress_type=ZIP_DEFLATED)
    with ZipFile(destination) as archive:
        if archive.namelist() != list(members) or any(archive.read(name) != blob for name, blob in members.items()):
            raise ValueError("02H.1 compact package differs")
    return records.sha(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "resume", "verify", "package"))
    parser.add_argument("--stage", required=True, choices=("02H.1",))
    parser.add_argument("--parent-receipt", required=True, type=Path)
    parser.add_argument("--frozen", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.action == "package" and args.archive is None:
        parser.error("package requires --archive")
    doc = catalog(args.output, args.frozen, args.parent_receipt, args.models)
    path = args.output / "results/candidates.json"
    budgets = args.output / "results/matched-budgets.json"
    write = args.action == "build" or args.action == "resume" and not path.exists()
    emit_or_compare(path, doc, write)
    emit_or_compare(budgets, records.sealed({"catalog_sha256": doc["sha256"], "pairs": nearest(doc["rows"])}), write)
    if args.action == "package":
        print("Comparison package SHA-256", package(args.output, args.archive))
    print("Comparison candidate rows", len(doc["rows"]), "held without a wire", len(doc["held"]), doc["sha256"])


if __name__ == "__main__":
    main()
