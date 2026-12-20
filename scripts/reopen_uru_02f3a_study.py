#!/usr/bin/env python3
"""Reopen a downloaded Work 02F.3A study and its optional physical evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.transfers import check_direction, check_study, selected_ray


def reopen(study,point=None,direction=None,grids=None):
    detached=point if isinstance(point,bytes) or point is None else encoded(point)
    opened=check_study(study,detached=detached,grids=grids)
    record=opened["point"]
    target=opened["sphere"]
    if direction is not None:
        details=check_direction(direction)
        if details["proof"]!=target["sha256"]:
            raise ValueError("study and direction export reference different sphere receipts")
        if selected_ray(opened["physical"])!=selected_ray({"heading":details["selected"]}):
            raise ValueError("study and direction export select different exact oriented rays")
        witness=study["evidence"].get("witness_id")
        if "witness_id" in details and details["witness_id"]!=witness:
            raise ValueError("study and direction export select different assemblies")
        if witness is not None and details["selected"] is not None:
            attachment=direction.get("heading") or {}
            candidates=[attachment.get("witness"),*attachment.get("alternatives",())]
            if not any(item is not None and item["witness_id"]==witness for item in candidates):
                raise ValueError("study and direction export select incompatible poses")
    return {
        "status":target["strict_status"],"base_status":target["base"]["strict_status"],
        "reason":target["reason"],"method":target["method"],"physical_id":target["physical_id"],
        "effective_id":target["calculation_id"],"scope":"admitted-union",
        "atlas_scope":opened["atlas_scope"],
        "position":record["position_evidence"],"heading":None if record["heading"] is None else {
            "status":record["heading"]["status"],"strict_status":record["heading"]["strict_status"],
            "has_pose":record["heading"]["witness"] is not None},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study", type=Path, required=True)
    p.add_argument("--point", type=Path)
    p.add_argument("--direction", type=Path)
    p.add_argument("--grids", type=Path)
    args = p.parse_args()
    load = lambda path: None if path is None else json.loads(path.read_bytes())
    print(json.dumps(reopen(load(args.study), args.point.read_bytes() if args.point else None, load(args.direction), args.grids), indent=2))


if __name__ == "__main__":
    main()
