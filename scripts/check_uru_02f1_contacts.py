#!/usr/bin/env python3
"""Replay the staged linkage contact evidence against the exact authored requests."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
from typing import Any

from run_uru_02f import request as old_request
from score_uru_02f import witness as verify_witness

from grashof_workspace.pointing_families.uru_02f._predicate_math import sqrt_bounds, trig
from grashof_workspace.pointing_families.uru_02f.predicates import analytical_rules
from grashof_workspace.pointing_families.uru_02f.request import FIVE_STOP_DEGREES, Request, encoded
from grashof_workspace.pointing_families.uru_02f.solver import witness_record
from grashof_workspace.pointing_families.uru_02f1.contact import forced_contact
from grashof_workspace.pointing_families.uru_02f1.guards import exact_guards
from grashof_workspace.pointing_families.uru_02f1.strict_verify import verify_strict


def pose_receipt(req: Request, value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    row = witness_record(req, value.source, contact=value.contact, free=value.free,
                         incident=value.incident_assemblies)
    if row is None:
        raise ValueError("stored witness does not reopen on the authored position")
    reopened = json.loads(encoded(row))
    verify_witness(req, reopened)
    return reopened


def inspect(req: Request) -> dict[str, Any]:
    proof = next(iter(exact_guards(req)), None) or forced_contact(req)
    if proof is not None:
        verify_strict(req, proof.method, proof.status, proof.certificate)
        record = pose_receipt(req, proof.witness)
        return {"strict_status": proof.status, "position_status": proof.status, "method": proof.method,
                "certificate": proof.certificate, "checked_pose": record}
    # The inward adjacent sample is a numerical control. Keep the inherited
    # three-link rule separate and do not attribute its pose to forced contact.
    rows = analytical_rules(req.query, req.profile, degrees=req.physical_profile.source_degrees,
                            names=("first-three-distance",))
    record = pose_receipt(req, rows[-1].witness)
    return {"strict_status": "OPEN", "position_status": "YES" if record is not None else "OPEN",
            "method": "first-three-distance" if record is not None else "abstained", "checked_pose": record}


def edge_controls():
    rows = []
    h2 = Q(3,16)
    for degrees, high in ((145, False), (15, True)):
        cosine = trig(Q(degrees), True)[0]
        lower = sqrt_bounds(2+2*cosine.lo-h2).lo
        upper = sqrt_bounds(2+2*cosine.hi-h2).hi
        low = math.nextafter(float(lower), -math.inf)
        up = math.nextafter(float(upper), math.inf)
        for height_sign in (-1,1):
            rows.extend((
                {"id": f"edge-{degrees}-{height_sign}-lower", "abc": [1,1,.25],
                 "p": [0,.5,height_sign*low], "expected": "YES" if high else "NO",
                 "exact_edge_height_bracket": [str(lower), str(upper)]},
                {"id": f"edge-{degrees}-{height_sign}-upper", "abc": [1,1,.25],
                 "p": [0,.5,height_sign*up], "expected": "NO" if high else "YES",
                 "exact_edge_height_bracket": [str(lower), str(upper)]},
            ))
    return rows


def transformed_controls():
    def row(name, expected, *, abc=(1,1,.25), p=(0,.5,1), stops=FIVE_STOP_DEGREES, angles=None):
        return {"id": name, "abc": abc, "p": p, "stops": stops, "angles": angles or {}, "expected": expected}
    return [
        row("rescale", "YES", p=(0,2,4), abc=(4,4,1)),
        row("reflect-y-z", "YES", p=(0,-.5,-1)),
        row("negative-yaw-calibration", "YES", stops=((-50,70), *FIVE_STOP_DEGREES[1:]),
            angles={"signs": [-1,1,1,1,1], "offsets": [10,0,0,0,0]}),
        row("widen-yaw", "YES", stops=((-61,61), *FIVE_STOP_DEGREES[1:])),
        row("narrow-yaw", "NO", stops=((-59,59), *FIVE_STOP_DEGREES[1:])),
        row("wrist-90-disabled", "NO", stops=(*FIVE_STOP_DEGREES[:3],(-89,89),(-165,165))),
        row("wrist-alternate-180", "YES", stops=(*FIVE_STOP_DEGREES[:3],(-90,-90),(180,180))),
        row("rotation-90", "YES", p=(-.5,0,1), stops=((30,150), *FIVE_STOP_DEGREES[1:])),
    ]


def run(development: Path) -> dict[str, Any]:
    requests = json.loads((development/"requests.json").read_bytes())
    expected = {row["id"]:row for row in json.loads((development/"expected.json").read_bytes())}
    if len(requests) != 1056 or len(expected) != 1056:
        raise ValueError("development inventory size differs")
    data = [({"id": row["id"], "expected": expected[row["id"]]["expected"],
              "name": expected[row["id"]]["case"], "scope": expected[row["id"]]["group"]}, row)
            for row in requests if expected[row["id"]]["group"] in ("W_triplets", "boundary")]
    transforms = edge_controls() + transformed_controls()
    data.extend(({"id": row["id"], "expected": row["expected"], "name": row["id"], "scope": "transformed",
                  "edge_bracket": row.get("exact_edge_height_bracket")},
                 {k:v for k,v in row.items() if k not in {"expected", "exact_edge_height_bracket"}})
                for row in transforms)
    if Counter(meta["scope"] for meta,_ in data) != Counter(W_triplets=108, boundary=11, transformed=16):
        raise ValueError("authority cohort is incomplete")
    findings = []
    for meta, physical in data:
        req = old_request(physical)
        result = inspect(req)
        required = ((meta["scope"] == "boundary")
                    or (meta["scope"] == "W_triplets" and not meta["name"].endswith("/-1"))
                    or (meta["scope"] == "transformed" and meta["name"] != "widen-yaw"))
        same = meta["expected"] == result["position_status"]
        complete = same and (result["strict_status"] == meta["expected"] if required
                             else result["checked_pose"] is not None)
        findings.append({**meta, "request": req.as_dict(), **result, "passed": complete})
    summary = {}
    for cohort in ("W_triplets","boundary","transformed"):
        rows = [f for f in findings if f["scope"] == cohort]
        samples = [w for r in rows if (w := r["checked_pose"])]
        summary[cohort] = {
            "rows": len(rows), "passed": sum(r["passed"] for r in rows),
            "strict": dict(Counter(r["strict_status"] for r in rows)), "poses": len(samples),
            "worst_normalized_fk": max((max(p["fk_error"],p["independent_error"]) for p in samples), default=None),
        }
    return {"schema":"uru.02f1.strict-development.v1", "summary":summary, "rows":findings,
            "required": "symbolic center and exterior; independently rechecked numerical inward poses"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = run(args.development)
    with args.output.open("xb") as stream:
        stream.write(encoded(receipt))
    print(json.dumps(receipt["summary"], sort_keys=True))
    if not all(row["passed"] for row in receipt["rows"]):
        raise SystemExit(1)
