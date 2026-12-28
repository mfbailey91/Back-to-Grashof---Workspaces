"""Replay the 02B review's numerical cases against the 02C Python solver.

Run from source with the project environment activated:

    python -B tests/replay_uru_02c_bounds.py /path/to/review/reference-kit

Reads the reviewed coordinates and profile, never the prior witness or subdivision
data. The comparison uses the named numerical decisions as independent controls.
The default summary lives beside source in verification/ledger-python.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from grashof_workspace.pointing_families.limited_a_position import position
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk

POLICY = {"recovered_yes": "YES", "excluded_distance": "NO", "excluded_refinement": "NO"}


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def replay(kit: Path) -> dict[str, Any]:
    summary, ledger = kit / "reach.json", kit / "evidence.jsonl"
    reference = json.loads(summary.read_text(encoding="utf-8"))
    profile = LimitProfile.from_degrees(
        name="02C reviewed five stops", family="A", intervals=reference["limits"]
    )
    arms = {row["id"]: row for row in reference["results"]}
    seen: set[tuple[str, int, int, int]] = set()
    expected: Counter[str] = Counter()
    actual: Counter[str] = Counter({"YES": 0, "NO": 0, "UNKNOWN": 0})
    counts: dict[str, Counter[str]] = {name: Counter() for name in arms}
    proofs: Counter[str] = Counter()
    max_error, max_boxes, max_depth = 0.0, 0, 0
    mismatches = 0
    first: list[dict[str, object]] = []
    with ledger.open(encoding="utf-8") as stream:
        for line, raw in enumerate(stream, 1):
            row = json.loads(raw)
            key, label, indices = row["id"], row["decision"], row["indices"]
            arm = arms[key]
            i, j, k = indices
            if (key, i, j, k) in seen:
                raise ValueError(f"duplicate ledger entry on line {line}")
            seen.add((key, i, j, k))
            if not all(isinstance(n, int) and abs(n) <= reference["grid"] // 2 for n in indices):
                raise ValueError(f"invalid grid coordinates on line {line}")
            point = [n * arm["step"] for n in indices]
            if point != row["p"]:
                raise ValueError(f"grid and target disagree on line {line}")
            a, b, c = arm["lengths"]
            lengths = (float(a), float(b), float(c))
            result = position(lengths, point, profile)
            expected[label] += 1
            actual[result.decision] += 1
            counts[key][label] += 1
            if result.decision != POLICY[label]:
                mismatches += 1
                if len(first) < 10:
                    first.append(
                        {
                            "id": key,
                            "indices": indices,
                            "expected": POLICY[label],
                            "actual": result.decision,
                        }
                    )
            if result.decision == "YES":
                witness = result.witness
                if witness is None or not all(
                    joint.admits_literal(q)
                    for joint, q in zip(profile.joints, witness.source_angles, strict=True)
                ):
                    raise ValueError(f"missing or out-of-bounds witness on line {line}")
                error = max(
                    math.dist(fk("A", lengths, witness.source_angles).position, point),
                    result.production_position_error,
                    result.independent_position_error,
                )
                if not math.isfinite(error) or error > 1e-10:
                    raise ValueError(f"unverified position on line {line}")
                max_error = max(max_error, error)
            if result.decision == "NO":
                audit = result.refinement
                if (
                    not result.exhaustive
                    or result.proof_status != "PROVED"
                    or audit is None
                    or not audit.excluded
                    or audit.boxes != 2 * (audit.distance_leaves + audit.wrist_leaves) - 1
                ):
                    raise ValueError(f"incomplete exclusion on line {line}")
                proofs.update(
                    {
                        "certificates": 1,
                        "boxes": audit.boxes,
                        "distance_leaves": audit.distance_leaves,
                        "wrist_leaves": audit.wrist_leaves,
                    }
                )
                max_depth = max(max_depth, audit.max_depth)
                max_boxes = max(max_boxes, audit.boxes)
    for key, arm in arms.items():
        for label in POLICY:
            if counts[key][label] != arm[label]:
                raise ValueError(f"count mismatch for {key} / {label}")
        if counts[key].total() != arm["prior_unknown"]:
            raise ValueError(f"missing cases for {key}")
    if len(seen) != reference["totals"]["prior_unknown"] or not seen:
        raise ValueError("incomplete review ledger")
    return {
        "schema": "uru_02c_python_bounds_replay_v1",
        "scope": "02B five-stop review coordinates only, evaluated as exact binary64 inputs",
        "global_certificate_claimed": False,
        "reference_sha256": {p.name: sha256(p) for p in (summary, ledger)},
        "source_sha256": {
            p.name: sha256(p)
            for p in [
                Path(__file__),
                *(
                    ROOT / "src/grashof_workspace/pointing_families" / name
                    for name in (
                        "limited_a_position.py",
                        "limited_a_bounds.py",
                        "limits.py",
                        "source.py",
                    )
                ),
            ]
        },
        "grid": reference["grid"],
        "rows": len(seen),
        "policy": POLICY,
        "reference_counts": dict(expected),
        "production_counts": dict(actual),
        "disagreements": mismatches,
        "first_disagreements": first,
        "maximum_witness_error": max_error,
        "integer_exclusions": dict(proofs, max_boxes=max_boxes, max_depth=max_depth),
        "status": "PASS" if not mismatches else "FAIL",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, help="Directory with reach.json and evidence.jsonl")
    parser.add_argument(
        "--output", type=Path, default=ROOT.parent / "verification" / "ledger-python.json"
    )
    args = parser.parse_args()
    result = replay(args.kit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, indent=2, sort_keys=True, allow_nan=False)
    args.output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    if result["disagreements"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
