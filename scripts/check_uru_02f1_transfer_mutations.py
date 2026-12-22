"""Reseal malformed auxiliary proofs and ensure arithmetic replay refuses them."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from unittest.mock import patch

from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import verify_enclosure


def seal(row):
    chart = row["plan"]
    chart["chart_id"] = digest({k:v for k,v in chart.items() if k != "chart_id"})
    row["id"] = digest({k:v for k,v in row.items() if k != "id"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("proof", "other", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    proof = json.loads(args.proof.read_bytes())
    other = json.loads(args.other.read_bytes())
    physical = Request.reopen(proof["physical"])
    alien = Request.reopen(other["physical"])
    outer = next(a["record"] for a in proof["attempts"] if a["relation"] == "outer")
    initial_proof = verify_enclosure(physical, outer)
    if initial_proof["transfer"] != "NO":
        raise ValueError("mutation checks require a decisive outer exclusion")
    failures = {}
    for change in ("forged-bracket", "reversed-calibration", "swapped-endpoint-side", "forged-turn", "opposite-ray",
                   "delete-stratum", "delete-coincident-event-label", "swap-request", "open-to-strict"):
        row = copy.deepcopy(outer)
        endpoint = row["plan"]["axes"][0][0][0]
        selected = physical
        if change == "forged-bracket":
            endpoint["bracket"][0] = "0"
        elif change == "reversed-calibration":
            endpoint["endpoint"]["sign"] *= -1
        elif change == "swapped-endpoint-side":
            endpoint["endpoint"]["side"] = "upper"
        elif change == "forged-turn":
            endpoint["direction"]["turn"] += 1
        elif change == "opposite-ray":
            from fractions import Fraction as Q

            endpoint["direction"]["ray"] = [str(-Q(v)) for v in endpoint["direction"]["ray"]]
        elif change == "delete-stratum":
            removed = row["ledger"]["strata"].pop(0)
            row["ledger"]["counts"]["strata"] -= 1
            row["ledger"]["counts"][f"dim{removed['dimension']}"] -= 1
        elif change == "delete-coincident-event-label":
            event = next(e for e in row["ledger"]["x_events"] if len(e["labels"]) > 1)
            event["labels"].pop()
        elif change == "swap-request":
            row["plan"]["request_id"] = alien.identity
            selected = alien
        elif change == "open-to-strict":
            row["ledger"]["coverage"] = "OPEN"
        seal(row)
        with patch("grashof_workspace.pointing_families.uru_02f1.enclosures.solve_enclosure",
                   side_effect=RuntimeError("producer called during independent proof readback")):
            try:
                verify_enclosure(selected, row)
            except ValueError as exc:
                failures[change] = str(exc)
            else:
                raise ValueError(f"mutated proof was accepted: {change}")
    with args.output.open("xb") as out:
        out.write(encoded({"schema":"uru.02f1.transfer-mutators.v1", "status":"PASS",
                           "original":initial_proof, "rejections":failures}))


if __name__ == "__main__":
    main()
