"""Assemble the research ledger, held-slot report, and preview receipts."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

from uru_02d1_protocol import sha
from uru_02d2_protocol import Slot, fingerprint, read, slots, verify_slot, write
from uru_02d2_runner import CASES, read_timing, write_replay


def csv_file(path: Path, records: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        keys = list(dict.fromkeys(k for record in records for k in record))
        writer = csv.DictWriter(stream, keys)
        writer.writeheader()
        writer.writerows(records)


def research_rows(
    kit: Path, research: Path, measured: Path, shifted: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    files = sorted(research.glob("*/pilot-summary.json"))
    pilots = {}
    for source in files:
        receipt = read(source)
        for row in receipt["slots"]:
            slot = Slot(**row["slot"])
            if slot in pilots:
                raise ValueError(f"duplicate pilot slot {slot.key}")
            pilots[slot] = (row, source.parent)
    rows, timebook = [], []
    for arm in ("10", "09", "06", "W", "02"):
        for n in (52, 76):
            timebook.append(read_timing(measured, arm, n))
    limits = {(record["arm"], record["n"]): record["T_s"] for record in timebook}
    for slot in slots(kit / "contracts/pilot_slots.csv"):
        base = {**asdict(slot), "ceiling_s": limits[slot.arm, slot.n]*slot.ceiling_T}
        if slot.method == "A-refined":
            source = (measured if slot.phase == 0 else shifted) / slot.arm
            lines = [json.loads(s) for s in (source / "builds.jsonl").read_text().splitlines()]
            name = f"{slot.arm}-{slot.n}-{slot.phase}.obj"
            actual = [r for r in lines if r["outfile"] == name]
            if len(actual) != 1:
                raise ValueError(f"incomplete reference phase {slot.key}")
            row = actual[0]
            rows.append({**base, "status": "REFERENCE", "elapsed_s": row["buildAndWriteMs"]/1000,
                         "peak_bytes": 1024*row["peak_rss_kib"], "faces": row["faces"],
                         "mesh_sha256": sha(source / name), "reference_record": str(source / name),
                         "reason": "pinned numerical comparator, parallel reference calibration"})
            continue
        if slot not in pilots:
            rows.append({**base, "status": "HELD", "reason": "missing required slot"})
            continue
        row, source = pilots.pop(slot)
        subdir = source / "provisional" / slot.key
        record = {**base, **{k: v for k, v in row.items() if k != "slot"},
                  "receipt_directory": str(subdir)}
        if row.get("audit_sha256"):
            raw = read(subdir / "audit.json")
            sidecar = read(subdir / "sidecar.json")
            if (row["audit_sha256"] != sha(subdir / "audit.json")
                    or raw["slot"] != asdict(slot) or raw["source"] != row["source"]
                    or raw["sidecar_sha256"] != sha(subdir / "sidecar.json")
                    or sidecar["cell_sha256"] != sha(subdir / "cells.json.gz")):
                raise ValueError(f"inconsistent pilot artifact {slot.key}")
            obj = subdir / "surface.obj"
            if obj.exists() and sha(obj) != sidecar["surface_sha256"]:
                raise ValueError(f"changed pilot geometry {slot.key}")
            record.update({
                "mesh_sha256": sidecar["surface_sha256"],
                "cell_sha256": sidecar["cell_sha256"], "faces": raw["mesh"].get("faces"),
                "mesh_valid": raw["mesh"]["valid"],
                "surface_disposition": sidecar["extraction"]["status"],
                "surface_reason": sidecar["extraction"].get("reason"),
                "decoded_probes": "/".join(p["mesh"] for p in raw["probes"]),
                "partition_probes": "/".join(p["partition"] for p in raw["probes"]),
                "formal_volume": "OPEN",
            })
        rows.append(record)
    if pilots:
        raise ValueError("unscheduled pilot rows")
    return rows, timebook


def prepare(args: argparse.Namespace) -> None:
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    frozen = read(args.freeze / "design.json")
    if fingerprint(frozen["design"]) != frozen["digest"]:
        raise ValueError("unexpected frozen design")
    eligible = read(args.freeze / "eligibility.json")
    confirmed = read(args.confirm / "decision.json")
    if (confirmed["status"] == "NOT_ELIGIBLE") != (not frozen["design"]["eligible"]):
        raise ValueError("confirmation and eligibility receipts differ")
    rows, timing = research_rows(args.kit, args.pilot, args.timing, args.reference_shifts)
    csv_file(out / "pilot.csv", rows)
    write(out / "reference-timing.json", timing)
    csv_file(out / "confirmation-slots.csv", [
        {**asdict(slot), "status": "HELD" if not frozen["design"]["eligible"] else "PENDING",
         "reason": "qualification requires all reopened-solid pilot controls"}
        for slot in slots(args.kit / "contracts/confirmation_slots.csv")
    ])
    shutil.copytree(args.freeze, out / "freeze")
    shutil.copytree(args.confirm, out / "confirmation")
    paired = []
    for source in sorted((args.cuts / "diagnostic-cut").glob("*")):
        raw = read(source / "audit.json")
        exact = Slot(**raw["slot"])
        receipt = verify_slot(source, exact, raw["source"])
        shutil.copytree(source, out / "diagnostic-cut" / source.name)
        for q in receipt["probes"]:
            paired.append({"method": exact.method, "arm": exact.arm, "source": exact.split,
                           "name": q["name"], "x": q["p"][0], "y": q["p"][1], "z": q["p"][2],
                           "reference": q["referee"]["position"], "partition": q["partition"],
                           "reopened_obj": q["mesh"], "passed": q["passed"]})
    csv_file(out / "paired.csv", paired)
    cut_gates = {arm: ("PASS" if points and all(q["passed"] for q in points) else "HELD")
                 for arm in ("09", "10", "W") if (points := [q for q in paired if q["arm"] == arm])}
    demo = args.development / "provisional/C-seeded-09-52-0-4"
    if demo.is_dir():
        shutil.copytree(demo, out / "provisional" / demo.name)
    (out / "baseline").mkdir()
    for name in ("SHA256SUMS", "REPLAY-SHA256SUMS", "base.txt", "runtime.txt", "recovered-worktree.log",
                 "baseline-smoke.json", "baseline-red.json", "baseline-local.json", "status.txt",
                 "release-manifest.json", "release-SHA256SUMS", "kit-verification.log"):
        shutil.copy2(args.baseline / name, out / "baseline" / name)
    (out / "pointing").mkdir()
    for name in ("packaged-check-red.json", "packaged-check-green.json", "pitch-and-shell.json",
                 "paired-mixed-and-missing.json", "repeatable-pitch-and-shell.json",
                 "exact-contact-headings-summary.json", "shell-measured-cost.jsonl"):
        if (args.pointing / name).is_file():
            shutil.copy2(args.pointing / name, out / "pointing" / name)
    if (args.pointing / "obj").is_dir():
        shutil.copytree(args.pointing / "obj", out / "pointing/obj")
    shutil.copy2(args.tests, out / "pointing/source-tests.log")
    (out / "development").mkdir()
    for name in (
        "b2-dev.py", "b2-stencil.py", "b2-stencils-square.json", "b2-stencils-controls.json",
        "b2-10-base-1800-balanced.json", "b2-10-shift-1800-balanced.json",
        "b2-10-base-5800.json", "b2-10-minimized-sensitivity.json", "b2-10-square-1800-reopen.json",
        "b2-W-base-1800-ray-independent.json", "b2-w-crossing-audit.cjs",
        "b2-09-base-1800.json", "b2-W-base-1800.json", "b1-10-base-1800.json",
        "narrow-wrist.json", "bounded-recovery.log",
    ):
        if (args.cuts.parent / name).is_file():
            shutil.copy2(args.cuts.parent / name, out / "development" / name)
    for file in (args.reference_shifts / "06-reference-edge.log",
                 args.reference_shifts / "02/independent-surface.jsonl"):
        if file.is_file():
            shutil.copy2(file, out / "development" / file.name)
    profile = read(out / "pointing/paired-mixed-and-missing.json")
    baseline = (out / "baseline/recovered-worktree.log").read_text()
    source_ok = " passed" in (out / "pointing/source-tests.log").read_text()
    g0 = "PASS" if "368 records, 1074 source hashes, 362 offline ZIP members" in baseline else "HELD"
    g1 = ("PASS" if source_ok and profile["verified"] == 149 and profile["verifiedDistinct"] == 113
          and not profile["disagreements"] else "HELD")
    browser = read(args.browser)
    gates = {
        "G0": {"status": g0, "scope": "verified starting release and recovered snapshot"},
        "G1": {"status": g1, "scope": "pointing source verification and supplied branch replay"},
        "G2": {"status": "PASS" if frozen["design"]["eligible"] else "HELD",
               "methods": eligible, "diagnostic_cuts": cut_gates},
        "G3": {"status": "HELD", "reason": confirmed["status"],
               "scope": "no matched confirmation ledger"},
        "G4": {"status": "HELD", "scope": "independent validated volume enclosures absent"},
        "G5": {"status": "HELD", "scope": "whole-domain connections and contacts remain open"},
        "G6": {"status": browser["status"], "scope": "actual offline preview controls and downloads"},
    }
    write(out / "gates.json", gates)
    write(out / "reference-calculations.json", {"W60_full_radial_band": [1.25, 1.75],
                                                "analytical_volume": 14.268066635053643})
    write(out / "measured-returns.json", {"physical_motion": "NOT_RUN", "returns": []})
    write(out / "numerical-estimates.json", {
        "scope": "blind development partitions and local cut exports",
        "cuts": cut_gates, "formal_volume": "OPEN", "global_topology": "OPEN",
    })
    write_replay(out)
    write(out / "commands.json", {
        "foundation": "python -B PACKAGE/tools/preflight.py --repo ORIGINAL",
        "point": "node PACKAGE/tools/check_d2.cjs REPOSITORY",
        "pilot": "sh replay.sh pilot --kit PACKAGE --arm ARM --timing TIMING --out FRESH",
        "cut": "python -B scripts/uru_02d2_cut.py --arm ARM --partition CELLS --cases CASES "
               "--source SOURCE --out FRESH",
        "freeze": "sh replay.sh freeze --reference REFERENCE --kit PACKAGE --pilot PILOT --out FRESH",
        "confirm": "sh replay.sh confirm --reference REFERENCE --kit PACKAGE --freeze FREEZE --out FRESH",
        "product": "python -B scripts/uru_02d2_product.py --cases CASES --reference REFERENCE_MESHES "
                   "--run REPORT --unpack FRESH",
        "browser": "node scripts/check_uru_02d2_product.cjs UNPACKED RECEIPTS",
        "case_sha256": sha(args.kit / CASES),
    })
    (out / "decision.md").write_text(
        "# URU 02D.2 review decision\n\n"
        "Open arm 09 first. Its diagnostic B2 OBJ reopens as IN / OUT / IN. "
        "The articulated Lab accepts the two endpoint poses. The local arm 10 pocket and W "
        "cut also replay from the exported bytes. Whole-domain candidates remain held.\n\n"
        "In the blind search, the square initial B2 tiles recovered the arm 10 pocket in both seam "
        "placements. The rectangular version remained open at the larger work allocation. The "
        "separated cut windows carry scope and source-cell identities. Whole-domain extraction "
        "still needs to resolve touching edges and vertices without joining disjoint lobes. "
        "For W, the local transition senses agree and the cut boundaries are displaced. The cut "
        "exports do not establish the matched displacement or volume gates.\n\n"
        "Equivalent W pitch profiles retain the analytical coverage. The W ±49.66° shell retains "
        "its analytical section and volume with an explicit withheld solid. At ±60° both "
        "resolution controls export bounded tessellations with separately recorded strict incursions. "
        "The five-stop FULL exclusion retains its own proof scope.\n\n"
        "**Selection:** neither method qualifies for production. The 02C reconstruction remains "
        "the default. The confirmation bank was withheld.\n", encoding="utf-8",
    )


def finalize(args: argparse.Namespace) -> None:
    out = args.out
    receipt = read(out / "browser/02d2-browser.json")
    gates = read(out / "gates.json")
    if receipt["status"] != gates["G6"]["status"] or receipt["errors"] or receipt["network"]:
        raise ValueError("final offline browser outcome differs from the review")
    frozen = read(out / "freeze/design.json")
    files = {p.relative_to(out).as_posix(): sha(p) for p in sorted(out.rglob("*"))
             if p.is_file() and p not in {out / "SHA256SUMS", out / "manifest.json"}}
    write(out / "manifest.json", {
        "schema": "uru02d2.review.v1", "git_base": read(out / "freeze/source.json")["implementation"]["git_base"],
        "source": frozen["design"]["source"], "freeze": frozen["digest"], "gates": gates,
        "reviewed_default": "02C", "recommendation": "no production promotion",
        "browser_receipt_sha256": sha(out / "browser/02d2-browser.json"), "files": files,
    })
    with (out / "SHA256SUMS").open("x", encoding="utf-8") as stream:
        for path, digest in sorted({**files, "manifest.json": sha(out / "manifest.json")}.items()):
            stream.write(f"{digest}  {path}\n")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="mode", required=True)
    prep = cmd.add_parser("prepare")
    for key in ("out", "kit", "freeze", "confirm", "pilot", "timing", "reference_shifts",
                "cuts", "development", "baseline", "pointing", "tests", "browser"):
        prep.add_argument("--" + key.replace("_", "-"), type=Path, required=True)
    done = cmd.add_parser("finalize")
    done.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    (prepare if args.mode == "prepare" else finalize)(args)


if __name__ == "__main__":
    main()
