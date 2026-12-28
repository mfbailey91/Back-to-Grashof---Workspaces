"""Execute two label-withheld rational enclosure directions on each landmark."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from run_uru_02f import request

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import verify_enclosure
from grashof_workspace.pointing_families.uru_02f1.enclosures import (
    DENOMINATORS,
    ROLES,
    solve_enclosure,
)


def two_directions(entry: dict[str, Any]) -> dict[str, Any]:
    physical = request(entry)
    attempts = []
    status = "OPEN"
    for d in DENOMINATORS:
        transfers = set()
        for relation in ROLES:
            record = solve_enclosure(physical, relation, d)
            try:
                checked = verify_enclosure(physical, json.loads(encoded(record)))
            except (ArithmeticError, ValueError) as exc:
                checked = {"transfer":"OPEN", "verification_failure":str(exc)}
            attempts.append({"relation":relation, "denominator":d, "record":record, "checked":checked})
            if checked["transfer"] != "OPEN":
                transfers.add(checked["transfer"])
        if any("verification_failure" in a["checked"] for a in attempts):
            status = "FAIL"
            break
        if len(transfers) > 1:
            status = "CONFLICT"
            break
        if transfers:
            status = transfers.pop()
            break
    return {"id":entry["id"], "physical":physical.as_dict(), "status":status, "attempts":attempts}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    inputs = json.loads(args.inputs.read_bytes())
    if len(inputs) != 9 or len({r["id"] for r in inputs}) != 9:
        raise ValueError("expected distinct nine landmark positions")
    args.output.mkdir(parents=True)
    summary = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(two_directions, row) for row in inputs]
        for done in as_completed(futures):
            row = done.result()
            (args.output / f"{row['id']}.json").write_bytes(encoded(row))
            summary[row["id"]] = row["status"]
            print(row["id"], row["status"], flush=True)
    (args.output / "summary.json").write_bytes(encoded({
        "schema":"uru.02f1.landmark-enclosures.v1", "row_status":summary,
        "counts":dict(Counter(summary.values())),
    }))


if __name__ == "__main__":
    main()
