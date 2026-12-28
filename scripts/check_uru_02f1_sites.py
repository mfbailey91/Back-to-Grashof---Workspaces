"""Run physical-only frozen signed-site requests without either assistance stage."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from run_uru_02f import request

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.atlas import search_atlas
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import verify_site


def single(record: dict[str, Any]) -> dict[str, Any]:
    physical = request(record)
    candidate = search_atlas(physical)
    readback = verify_site(physical, candidate) if candidate["status"] == "YES" else None
    return {"id": record["id"], "physical": physical.as_dict(), "candidate": candidate, "independent": readback}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    rows = json.loads(args.inputs.read_bytes())
    args.output.mkdir(parents=True, exist_ok=False)
    counts: Counter[str] = Counter()
    with (args.output / "candidates.jsonl").open("xb") as stream, ProcessPoolExecutor(max_workers=args.workers) as pool:
        for entry in pool.map(single, rows):
            stream.write(encoded(entry))
            stream.flush()
            counts[entry["candidate"]["status"]] += 1
    summary = {"schema":"uru.02f1.forced-site-study.v1", "total":len(rows), "status_counts":dict(counts)}
    (args.output / "summary.json").write_bytes(encoded(summary))
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
