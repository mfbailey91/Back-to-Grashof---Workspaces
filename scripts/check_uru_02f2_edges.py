#!/usr/bin/env python3
"""Replay the 108 contact neighbors, 16 archived pins and physical S2 edge cases."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from check_uru_02f2_transfer import read, require, sha, worker_solve, write

COUNT = 136


def generate(args):
    it = args.parent
    refs = it / "evidence/development"
    rows = read(refs / "requests.json")
    grades = read(refs / "expected.json")
    require(len(rows) == len(grades) == 1056, "parent development inventory changed")
    cohort = []
    for row, label in zip(rows, grades, strict=True):
        require(row["id"] == label["id"], "parent physical correspondence changed")
        if label["group"] == "W_triplets":
            strict = "OPEN" if label["case"].endswith("/-1") else label["expected"]
            cohort.append((row, {"expected": label["expected"], "strict": strict, "cohort": "W_triplets"}))
    path = it / "viewer/lab/uru_02f1/data.js"
    raw = path.read_text().strip()
    require(raw.startswith("window.uru02f1=") and raw.endswith(";"), "parent viewer data shape changed")
    arms = json.loads(raw[len("window.uru02f1="):-1])["arms"]
    from grashof_workspace.pointing_families.uru_02f1.request import physical_input
    from grashof_workspace.pointing_families.uru_02f1.verify import reopen

    for arm in arms.values():
        for pin in arm["probes"]:
            row = {"id": pin["id"], "abc": arm["abc"], "p": pin["p"], "stops": pin["stops"]}
            q = physical_input(row)
            require(pin["receipt"]["request"]["physical_id"] == q.identity, "named pin geometry changed")
            actual = reopen(pin["receipt"])
            cohort.append((row, {"expected": actual["status"], "strict": actual["strict_status"],
                                 "cohort": "named", "archived_receipt": pin["receipt"]["sha256"]}))
    for y in (-0.5, 0.5):
        for yaw in (59, 60):
            for wrist in (89, 90):
                row = {"id": f"W-coupled/{y}/{yaw}/{wrist}", "abc": [1., 1., .25], "p": [0., y, 1.],
                       "stops": [[-yaw, yaw], [-135, 120], [15, 145], [-wrist, wrist], [-165, 165]]}
                truth = "YES" if (yaw, wrist) == (60, 90) else "NO"
                cohort.append((row, {"expected": truth, "strict": truth, "cohort": "coupled"}))
    for name, elbow, truth in (
        ("extension-positive-tiny", ["0.00000001", "10"], "NO"),
        ("extension-one-turn-positive-tiny", ["360.00000001", "370"], "NO"),
        ("extension-legal-zero", ["0", "10"], "YES"),
        ("extension-legal-one-turn", ["360", "370"], "YES"),
    ):
        row = {"id": name, "abc": [1, 1, 1], "p": [3, 0, 0], "stops": [None, None, elbow, None, None]}
        cohort.append((row, {"expected": truth, "strict": truth, "cohort": "extension"}))
    require(len({r["id"] for r, _ in cohort}) == len(cohort) == COUNT, "supplemental inventory changed")
    args.output.mkdir()
    (args.output / "physical").mkdir()
    (args.output / "scoring").mkdir()
    data = args.output / "physical/requests.json"
    labels = args.output / "scoring/expected.json"
    write(data, [r for r, _ in cohort])
    write(labels, [{"id": r["id"], **g} for r, g in cohort])
    write(args.output / "manifest.json", {"rows": COUNT, "physical_sha256": sha(data),
                                        "labels_sha256": sha(labels)})


def solve(args):
    rows = read(args.inputs)
    require(len(rows) == COUNT and len({r["id"] for r in rows}) == COUNT, "incorrect candidate population")
    args.output.mkdir()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        candidates = list(pool.map(worker_solve, rows, chunksize=4))
    write(args.output / "records.json", candidates)
    write(args.output / "seal.json", {"physical_sha256": sha(args.inputs),
                                     "records_sha256": sha(args.output / "records.json"), "rows": COUNT})


def score(args):
    from grashof_workspace.pointing_families.uru_02f2.engine import reopen_position

    rows, labels = read(args.inputs), read(args.expected)
    records = read(args.candidates / "records.json")
    seal = read(args.candidates / "seal.json")
    input_manifest = read(args.manifest)
    require(len(rows) == len(labels) == len(records) == seal["rows"] == input_manifest["rows"] == COUNT,
            "incorrect scored candidate population")
    require(input_manifest["physical_sha256"] == seal["physical_sha256"] == sha(args.inputs)
            and input_manifest["labels_sha256"] == sha(args.expected)
            and seal["records_sha256"] == sha(args.candidates / "records.json"),
            "candidate or label seal mismatch")
    results = []
    for row, label, candidate in zip(rows, labels, records, strict=True):
        require(row["id"] == label["id"] == candidate["id"], "candidate correspondence changed")
        measured = label.copy()
        if "record" in candidate:
            a = reopen_position(row, candidate["record"])
            measured.update({
                "status": a["status"], "strict_status": a["strict_status"], "method": a["method"],
                "evidence_hash": a["evidence_hash"],
                "pass": a["status"] == label["expected"] and a["strict_status"] == label["strict"],
            })
            if a["status"] == "YES" and a.get("witness"):
                measured["normalized_residual"] = max(a["witness"]["fk_error"], a["witness"]["independent_error"])
        else:
            measured.update({"pass": False, "error": candidate["error"]})
        results.append(measured)
    bad = [r for r in results if not r["pass"]]
    args.output.mkdir()
    write(args.output / "records.json", results)
    write(args.output / "summary.json", {"gate": "PASS" if not bad else "HELD", "rows": COUNT,
                                        "mismatches": bad,
                                        "counts": dict(Counter(r["cohort"] for r in results))})
    if bad:
        raise SystemExit(1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="operation", required=True)
    for name, needed in (
        ("generate", ("parent",)), ("solve", ("inputs",)),
        ("score", ("inputs", "expected", "candidates", "manifest")),
    ):
        c = subs.add_parser(name)
        for field in ("output", *needed):
            c.add_argument("--" + field, type=Path, required=True)
        c.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    {"generate": generate, "solve": solve, "score": score}[args.operation](args)


if __name__ == "__main__":
    main()

