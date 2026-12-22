"""Bind display-only geometry to the reopened landmark evidence."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.uru_02f.arrangement import axis_events, groups
from grashof_workspace.pointing_families.uru_02f.coordinates import Geometry, Q, Quad
from grashof_workspace.pointing_families.uru_02f.cuts import build_cuts
from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import (
    verify_chart_plan,
    verify_enclosure,
)
from grashof_workspace.pointing_families.uru_02f1.enclosures import coordinate_transport


def exact_sample(parts: list[str]) -> float:
    return float(Quad(*map(Q, parts)))


def diagram(raw: dict[str, Any], *, deep: bool = False) -> dict[str, Any]:
    parent = Request.reopen(raw["physical"])
    candidate = next((a for a in raw["attempts"] if a["checked"]["transfer"] == raw["status"]), None)
    if raw["status"] not in {"NO", "YES"} or candidate is None:
        return {"parent_request_id": parent.identity, "status": "OPEN", "coverage": "OPEN",
                "basis": "no decisive rational transfer", "x_events": [], "strata": []}
    proof, checked = candidate["record"], candidate["checked"]
    plan = proof["plan"]
    if proof["id"] != digest({k:v for k,v in proof.items() if k != "id"}) or checked["chart_id"] != plan["chart_id"]:
        raise ValueError("changed transfer or verification receipt")
    verify_chart_plan(parent, plan)
    if deep and verify_enclosure(parent, proof) != checked:
        raise ValueError("transfer verification differs")
    geometry = Geometry.normalized(parent.query)
    normalized_c, normalized_radius2 = float(geometry.c), float(geometry.r2)
    role = plan["role"]
    if "ledger" in proof:
        record = proof["ledger"]
        events = record["x_events"]
        rows = record["strata"]
        strata = [[entry["x"], entry["s"], entry["dimension"], len(entry["admitted"])] for entry in rows]
        site = None
        cuts = record["hard_cut_values"]
        coverage = "COMPLETE FOR OUTER PROFILE"
        pose = None
    else:
        transport = coordinate_transport(plan["axes"], role)
        if transport is None:
            raise ValueError("positive diagram has no auxiliary chart")
        hard_cuts = build_cuts(geometry, transport.directions)
        cuts = [cut.as_dict() for cut in hard_cuts]
        events = [{"x":float(e.x), "labels":e.labels} for e in axis_events(geometry, hard_cuts, groups(hard_cuts))]
        site = proof["site"]
        xx, ss = (exact_sample(v) for v in site["sample"])
        strata = [[xx, ss, site["dimension"], 1]]
        coverage = "ONE ADMITTED INNER SITE"
        pose = proof["original_profile_pose"]
    return {"parent_request_id":parent.identity, "status":raw["status"], "coverage":coverage,
            "basis":f"checked {role} rational transfer, projected for display", "normalized_c":normalized_c,
            "normalized_radius2":normalized_radius2, "relation":role, "level":plan["denominator"],
            "chart_id":plan["chart_id"], "ledger_id":proof["id"], "x_events":events, "strata":strata,
            "hard_cut_values":cuts, "site":site, "auxiliary_pose":pose,
            "note":"The displayed projection shows only recorded representatives. Geometry appears in model units."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--landmarks", type=Path, required=True)
    parser.add_argument("--names", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--deep", action="store_true")
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    ids = json.loads(args.names.read_bytes())
    results = {}
    for identifier, name in ids.items():
        path = args.landmarks / f"{identifier}.json"
        if args.partial and not path.exists():
            continue
        raw = json.loads(path.read_bytes())
        if raw["id"] != identifier or len(raw["attempts"]) < 2:
            raise ValueError(f"unregistered landmark archive {path}")
        results[name] = diagram(raw, deep=args.deep)
    with args.output.open("xb") as out:
        out.write(encoded(results))


if __name__ == "__main__":
    main()
