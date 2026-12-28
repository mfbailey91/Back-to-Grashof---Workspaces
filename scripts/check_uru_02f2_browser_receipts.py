#!/usr/bin/env python3
"""Independently reopen the four physical receipts downloaded by the S1 browser."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f1.verify import reopen

EXPECTED = {
    "W-q4-90.json": ("YES", ("-90", "90")),
    "W-q4-89.json": ("NO", ("-89", "89")),
    "W-q4-90-restored.json": ("YES", ("-90", "90")),
    "W-q4-asymmetric.json": (None, ("-709/8", "711/8")),
}


def check(source: Path) -> dict:
    results = {}
    for filename, (expected, wrist) in EXPECTED.items():
        raw = (source / filename).read_bytes()
        receipt = json.loads(raw)
        checked = reopen(receipt)
        position = receipt["request"]["position"]
        xyz = tuple(x["value"] for x in position["geometry"]["target"])
        stops = tuple(x["value"] for x in position["profile"]["domains"][3][0])
        witness = checked["witness"]
        if xyz != ("0", "1/2", "1") or wrist != stops:
            raise ValueError(f"changed requested position or wrist domain in {filename}")
        if expected is not None and (checked["status"], checked["strict_status"]) != (expected, expected):
            raise ValueError(f"unexpected position or strict grade in {filename}")
        if checked["strict_status"] == "NO" and witness is not None:
            raise ValueError(f"excluded record carries a purported pose in {filename}")
        results[filename] = {
            "sha256": hashlib.sha256(raw).hexdigest(),
            "request_id": receipt["request"]["physical_id"],
            "method": checked["method"],
            "status": checked["status"],
            "strict": checked["strict_status"],
            "target": xyz,
            "q4": stops,
            "witness_id": witness and witness["witness_id"],
            "normalized_errors": witness and [witness["fk_error"], witness["independent_error"]],
        }
    if results["W-q4-90.json"] != results["W-q4-90-restored.json"]:
        raise ValueError("restored point receipt differs")
    return {"status": "PASS", "readback": "02F.1 independent verifier", "records": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser_output", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = check(args.browser_output)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(f"PASS: {len(report['records'])} browser receipt downloads independently reopened.")


if __name__ == "__main__":
    main()
