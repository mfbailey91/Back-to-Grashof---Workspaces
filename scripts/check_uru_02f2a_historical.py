#!/usr/bin/env python3
"""Bind replayed 02F.2 requests to a new freeze, then explain verified changes."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from check_uru_02f2_transfer import N, read, require, sha, write

FIELDS = ("status", "strict_status", "method")


def bind(parent, freeze, output):
    manifest = read(parent / "manifest.json")
    require(manifest["rows"] == N, "unexpected historical population")
    require(sha(parent / "physical/requests.json") == manifest["physical_sha256"], "changed historical physical inputs")
    require(sha(parent / "scoring/withheld.json") == manifest["label_sha256"], "changed historical grading rules")
    write(output, {**manifest, "source_freeze_sha256": sha(freeze), "historical_manifest_sha256": sha(parent / "manifest.json")})


def compare(parent, verified, candidates, output):
    baseline = read(parent / "checked/records.json")
    current = read(verified / "records.json")
    sealed = read(candidates / "seal.json")
    require(sha(candidates / "candidates.json") == sealed["candidates_sha256"], "changed candidate archive")
    envelopes = read(candidates / "candidates.json")
    labels = read(parent / "scoring/withheld.json")
    require(all(len(items) == N for items in (baseline, current, envelopes, labels)), "missing historical replay rows")
    wrong_grade, changes = [], []
    labeled = Counter()
    for previous, candidate, envelope, label in zip(baseline, current, envelopes, labels, strict=True):
        require(previous["id"] == candidate["id"] == envelope["id"] == label["id"], "historical order changed")
        require(previous["expected"] == candidate["expected"] == label.get("expected"), "grading rule changed")
        labeled["external" if label.get("expected") is not None else "unlabeled"] += 1
        old = {key: previous.get(key) for key in FIELDS}
        new = {key: candidate.get(key) for key in FIELDS}
        if old == new:
            continue
        proof = envelope.get("record", {}).get("receipt", {})
        kind = proof.get("kind")
        explanation = {
            "outer-alignment": "Exact outer alignment enumerates coupled physical branches.",
            "position-refinement": "An originally OPEN request reopened through verified child receipts and parent coverage.",
        }.get(kind)
        if (not explanation or candidate.get("status") in {None, "CONFLICT"}
                or (old["status"] in {"YES", "NO"} and new["status"] != old["status"])):
            wrong_grade.append(previous["id"])
        changes.append({"id": previous["id"], "expected": label.get("expected"), "old": old, "new": new,
                        "proof_kind": kind, "reason": explanation, "envelope_sha256": proof.get("sha256")})
    require(labeled == {"external": 652, "unlabeled": 128}, "historical labeled denominator changed")
    score = read(verified / "summary.json")
    gate = "PASS" if score["gate"] == "PASS" and not wrong_grade else "HELD"
    write(output, {"gate": gate, "rows": N, "denominators": labeled, "method_or_grade_changes": changes,
                   "unexplained": wrong_grade, "score": score})
    if gate != "PASS":
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    for operation, paths in (("bind", ("parent", "freeze", "output")),
                             ("compare", ("parent", "verified", "candidates", "output"))):
        command = operations.add_parser(operation)
        for name in paths:
            command.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.operation == "bind":
        bind(args.parent, args.freeze, args.output)
    else:
        compare(args.parent, args.verified, args.candidates, args.output)


if __name__ == "__main__":
    main()
