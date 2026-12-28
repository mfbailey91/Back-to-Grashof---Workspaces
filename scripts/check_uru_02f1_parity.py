"""Compare the sealed variants after aligning opaque join IDs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def canonical(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def indexed(root):
    records = read(root / "candidates.json")
    checked = read(root / "seal.json")
    if hashlib.sha256(canonical(records)).hexdigest() != checked["candidates_sha256"]:
        raise ValueError("candidate seal does not match")
    rows = {r["id"]: hashlib.sha256(canonical(r)).hexdigest() for r in records}
    if len(rows) != len(records):
        raise ValueError("duplicate opaque join")
    return rows, checked


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--variant", type=Path, nargs="+", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    rows, base = indexed(args.base)
    comparisons = []
    for path in args.variant:
        current, seal = indexed(path)
        diff = sorted(k for k in current.keys() | rows.keys() if current.get(k) != rows.get(k))
        comparisons.append({"variant": path.name, "changed": len(diff), "sample_ids": diff[:10],
                            "seal": seal["candidates_sha256"], "canonical_semantic_match": not diff})
    gate = "PASS" if all(not r["changed"] for r in comparisons) else "FAIL"
    with args.output.open("xb") as stream:
        stream.write(canonical({"schema": "uru.02f1.parity.v1", "gate": gate, "rows": len(rows),
            "base_seal": base["candidates_sha256"], "comparisons": comparisons}))
    print(gate, len(rows), len(comparisons))
    if gate != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
