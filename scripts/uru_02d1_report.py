"""Assemble the offline review from verified 02D.1 stage receipts."""

from __future__ import annotations

import csv
import io
import json
import math
import shutil
import sys
import tempfile
import zipfile
from argparse import Namespace
from pathlib import Path
from typing import Any

from run_pointing_work02d import run
from uru_02d1_protocol import LAB, PARENT_02D, as_json, gate_results, sha, write


def compressed_cells(rows: list[Any]) -> dict[str, list[list[float]]]:
    return {name: [[lo, hi, a, b] for lo, hi, inner, outer, _ in rows
                   for a, b in (inner if name == "inner" else outer)]
            for name in ("inner", "outer")}


def comparison_table(rows: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(("method", "divisions", "shift", "seam", "target_decision", "evaluations",
                     "estimated_inner_area", "estimated_outer_area", "estimated_open_area"))
    for row in rows:
        writer.writerow(["B1", *(row[key] for key in ("divisions", "shift", "seam", "decision",
                                                       "evaluations", "inner_area", "outer_area",
                                                       "open_area"))])
    return buffer.getvalue()


def read_deep(path: Path, out: Path) -> None:
    (out / "deep-b1").mkdir()
    files = ("blind.jsonl", "cuts.jsonl", "replay_blind.py", "replay_cuts.py", "README.md")
    for name in files:
        if (path / name).is_file():
            shutil.copy2(path / name, out / "deep-b1" / name)


def build_review(
    root: Path, ref: Path, kit: Path, out: Path, args: Namespace,
    sections: dict[str, Any], candidates: dict[str, Any],
) -> dict[str, Any]:
    lab = root / LAB
    old = root / PARENT_02D
    shutil.copytree(lab, out / "lab", ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    shutil.copytree(old / "lab/mesh-data", out / "lab/mesh-data")
    shutil.copytree(kit, out / "input-kit")
    shutil.copytree(args.baseline, out / "baseline")
    shutil.copytree(args.sections, out / "sections")
    (out / "pilots").mkdir()
    pilot_rows = []
    for index, path in enumerate(args.pilot, start=1):
        recorded = as_json(path / "manifest.json")["result"]
        shutil.copytree(path, out / "pilots" / f"{index:02d}-{recorded['method']}")
        pilot_rows += recorded["runs"]
    if args.timing:
        shutil.copytree(args.timing, out / "timing")
    if args.deep_b1:
        read_deep(args.deep_b1, out)
    if args.freeze:
        shutil.copytree(args.freeze, out / "freeze")
    shutil.copytree(args.confirmation, out / "confirmation")
    shutil.copytree(args.audit_receipt, out / "audit")
    (out / "reference").mkdir()
    mesh = "10_A-refined.obj"
    for name in (mesh, mesh.replace(".obj", ".json")):
        shutil.copy2(old / "meshes" / name, out / "reference" / name)
    for dir_name in ("pointing", "calibration", "browser"):
        (out / dir_name).mkdir()
    logs = {}
    logs["source_tests"] = run([
        sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
        "tests/test_uru_02c_position.py", "tests/test_uru_02d_cartesian.py",
        "tests/test_uru_02d_cylindrical.py", "tests/test_uru_02d_evidence.py",
        "tests/test_uru_02d1_cartesian.py", "tests/test_uru_02d1_protocol.py",
        "tests/test_uru_02d1_strips.py",
    ], root, out / "pointing/source-tests.log")
    logs["W59"] = run(["node", "scripts/uru_02d1_review_data.cjs", str(root)],
                      root, out / "pointing/w59.json")
    logs["theorem"] = run(["node", str(lab / "check_uru_02d1_pointing.cjs")],
                          root, out / "pointing/theorem.log")
    logs["archive_replay"] = run([
        "node", str(lab / "check_uru_02d1_missing.cjs"), str(kit / "evidence/missing_cases.jsonl"),
        str(kit / "tools/audit_mixed.cjs"), str(args.frozen_source.resolve()),
    ], root, out / "pointing/branch-replay.json")
    logs["mixed_full"] = run(["node", "tests/check_uru_02c_full.cjs", str(lab), "--02d"],
                             root, out / "pointing/full-challenge.json")
    logs["W60"] = run(["node", "scripts/uru_02d1_calibrate.cjs", str(root),
                       str(out / "calibration")], root, out / "calibration/w60.json")
    if logs["W59"]["exit"] or logs["W60"]["exit"]:
        raise RuntimeError("review data replay failed; see W59 or W60 receipt")
    fixture = as_json(old / "input-cases.json")
    b0: dict[str, Any] = {"inner": [], "outer": []}
    blind = as_json(old / "pilot/arm10-blind-cut.json")
    for entry in blind["tree"]["leaves"]:
        radius, angle = entry["cell"]["radius"], entry["cell"]["azimuth"]
        vote = entry["result"]["decision"]
        if vote == "IN":
            b0["inner"].append([*radius, *angle])
        elif vote == "OPEN":
            b0["outer"].append([*radius, *angle])
    b0["evaluations"] = blind["summary"]["angular_evaluations"]
    selected = [{"summary": row,
                 "cells": compressed_cells(as_json(out / "sections/arcs" / row["evidence"]))}
                for row in sections["runs"]]
    table = comparison_table(sections["runs"])
    (out / "section-comparison.csv").write_text(table, encoding="utf-8")
    gates = gate_results(sections, candidates, {})
    snapshot = (out / "baseline/snapshot-check.log").read_text()
    gates["G0"] = {"status": "PASS" if "PASS 22 kit files, 42 pinned inputs, 358 release hashes" in snapshot
                   else "HELD", "scope": "reviewed uncommitted 02D snapshot and release inventory"}
    gates["G1"] = {"status": "PASS" if sections["controls_pass"] and all(
        logs[k]["exit"] == 0
        for k in ("source_tests", "W59", "theorem", "archive_replay", "mixed_full", "W60")
    ) else "HELD", "scope": "paired point decisions and independent numerical section audit"}
    display = {
        "arms": fixture["arms"], "five": fixture["five"], "w59": [None]*4+[[-59, 59]],
        "heading": as_json(out / "pointing/w59.json"), "target": fixture["regressions"]["10-pocket"]["p"],
        "gap": fixture["regressions"]["09-gap"]["points"][1], "b0": b0, "sections": selected,
        "csv": table, "pilots": pilot_rows,
        "disposition": "Pointing and fixed-height section review · blind 3D held · default 02C reconstruction",
        "surfaceReason": "B1 and C have open cells and no qualifying candidate OBJ. A-refined is the frozen comparator.",
    }
    js_data = "window.Uru02D1Data = " + json.dumps(display, allow_nan=False, separators=(",", ":")
                                                  ).replace("<", "\\u003c") + ";\n"
    (out / "d1-review-data.js").write_text(js_data, encoding="utf-8")
    for name in ("uru_02d_review.css", "uru_02d1_review.js"):
        shutil.copy2(lab / name, out / name)
    html = (lab / "uru_02d1_review.html").read_text()
    (out / "index.html").write_text(html, encoding="utf-8")
    single = html.replace('<link rel="stylesheet" href="uru_02d_review.css">',
                          "<style>" + (lab / "uru_02d_review.css").read_text() + "</style>")
    for name in ("d1-review-data.js", "uru_02d1_review.js"):
        single = single.replace(f'<script defer src="{name}"></script>', "")
    (out / "URU_02D1.html").write_text(
        single.replace("</body>", "<script>\n" + js_data + (lab / "uru_02d1_review.js").read_text()
                       + "\n</script>\n</body>"), encoding="utf-8",
    )
    scripts = {
        "review": ["node", "scripts/check_uru_02d1_product.cjs", str(out),
                   str(out / "browser/review")],
        "standalone": ["node", "scripts/check_uru_02d1_product.cjs", str(out),
                       str(out / "browser/standalone"), "URU_02D1.html"],
        "pointing": ["node", str(lab / "check_uru_02d1_browser.cjs"), str(out / "lab"),
                     str(out / "browser/pointing")],
    }
    for key, command in scripts.items():
        logs[key] = run(command, root, out / f"browser/{key}.log")
    ready = all(logs[name]["exit"] == 0 for name in scripts)
    gates["G6"] = {"status": "PASS_PREVIEW" if ready else "HELD",
                   "scope": "offline point evidence, exact section links and diagnostic downloads"}
    write(out / "gates.json", gates)
    write(out / "measured-returns.json", {"physical_motion": "NOT_RUN", "returns": []})
    write(out / "reference-calculations.json", {"W60_shell": [1.25, 1.75],
          "W60_volume": 4 * math.pi / 3 * (1.75**3 - 1.25**3),
          "parent_manifest_sha256": sha(old / "manifest.json")})
    write(out / "numerical-estimates.json", {"sections": sections, "pilots": pilot_rows,
                                             "formal_volume": "OPEN", "topology": "OPEN"})
    statuses = "\n".join(f"- {gate} {row['status']}" for gate, row in sorted(gates.items()))
    (out / "decision.md").write_text(
        "# Work 02D.1 review decision\n\n"
        "Retain the 02C reconstruction as the default. B1 earns a fixed-height development "
        "preview. Both candidate solids await blind discovery.\n\n"
        "For the reviewed W pitch profile and its uniform scalings, use the bounded analytical "
        "point theorem. For upstream-free half-pitch containment, use the reflected ideal result. "
        "Other profiles retain point checks and unresolved coverage where evidence is incomplete.\n\n"
        + statuses + "\n", encoding="utf-8"
    )
    write(out / "commands.json", logs)
    offline_payload = {file.relative_to(out).as_posix(): sha(file)
                       for file in sorted(out.rglob("*")) if file.is_file()}
    write(out / "offline-manifest.json", {
        "schema": "uru-02d1-offline-v1", "gates": gates,
        "source_snapshot": as_json(out / "freeze/manifest.json")["identity"],
        "files": offline_payload,
    })
    archive = out / "URU_02D1_Offline.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in sorted(out.rglob("*")):
            if file.is_file() and file != archive:
                name = file.relative_to(out).as_posix()
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                bundle.writestr(info, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED,
                                compresslevel=6)
    with zipfile.ZipFile(archive) as bundle, tempfile.TemporaryDirectory(prefix="uru-02d1-offline-") as scratch:
        if bundle.testzip() is not None:
            raise ValueError("offline ZIP CRC failure")
        members = len(bundle.namelist())
        bundle.extractall(scratch)
        if any(sha(Path(scratch) / name) != digest for name, digest in offline_payload.items()):
            raise ValueError("offline payload differs from manifest")
        reopened = run(["node", "scripts/check_uru_02d1_product.cjs", scratch,
                        str(out / "browser/unpacked")], root, out / "browser/unpacked.log")
    if ready and reopened["exit"]:
        raise RuntimeError("unpacked release did not pass offline replay")
    return {"gates": gates, "selected_reconstruction": "02C", "members": members,
            "unpacked_browser_exit": reopened["exit"], "checks": logs}
