#!/usr/bin/env python3
"""Reopen actual Lab downloads from a fresh process without a service cache."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f3.transfers import (
    DIRECTION, OLD_DIRECTION, OLD_STUDY, STUDY, check_direction, check_study as open_study,
)


def check_study(file,expected,grids=None):
    receipt=file.with_name("checked-point.json")
    result=open_study(expected,detached=receipt.read_bytes() if receipt.exists() else None,grids=grids)
    sphere=result["sphere"]
    return {"verdict":sphere["strict_status"],"proof":sphere["sha256"],"scope":"admitted union",
            "point_receipt_bytes":len(result["point"]["receipt_json"]),
            "selected":result["physical"].get("heading"),"atlas_scope":result["atlas_scope"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="browser evidence folders")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--grids",type=Path)
    args=parser.parse_args()
    names={"checked-direction.json","signed-direction-evidence.json","wfree-yz-direction-evidence.json"}
    files=sorted({file for root in args.folders for file in
                 ([root] if root.is_file() else root.rglob("*.json"))
                 if root.is_file() or file.name in names or file.name.endswith(".study.json") and file.name not in {"inputs.study.json","wrong-stops.study.json"}
                 or file.name.startswith("direction-")})
    if not files:
        raise SystemExit("No actual Lab downloads found")
    report = {}
    for file in files:
        raw = file.read_bytes()
        item = json.loads(raw)
        try:
            schema=item.get("schema")
            if schema in {OLD_STUDY,STUDY}:
                evidence=check_study(file,item,args.grids)
            elif schema in {OLD_DIRECTION,DIRECTION}:
                evidence=check_direction(item)
            else:
                raise ValueError("unsupported download schema")
            result = {"gate": "PASS", **evidence}
        except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError) as error:
            result = {"gate": "HOLD", "reason": str(error)}
        report[str(file)] = {"download_sha256": hashlib.sha256(raw).hexdigest(), **result}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    count = sum(item["gate"] == "PASS" for item in report.values())
    print(f"{count}/{len(report)} actual Lab downloads independently reopened")
    return int(count != len(report))


if __name__ == "__main__":
    raise SystemExit(main())
