"""Freeze UURU input groups and serialize the eight development witness checks."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, is_dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import uuru


def _json_default(value: object) -> dict[str, object]:
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    raise TypeError(f"Cannot serialize {type(value).__name__}")


def _encode(value: object) -> str:
    return json.dumps(value, default=_json_default, sort_keys=True, allow_nan=False)


def build(repo: Path) -> tuple[dict[str, object], list[dict[str, object]]]:
    parents = uuru.parent_designs()
    config = uuru.source_config(repo)
    training = [item for item in parents if item.split == "train"]
    pilot_parents = (training[0], training[-1])
    ledger: list[dict[str, object]] = []
    for parent in pilot_parents:
        for slot in range(len(uuru.WITNESSES)):
            case_id = f"{parent.group}-{slot}"
            try:
                generated = uuru.generate(parent, slot, config)
            except ValueError as exc:
                ledger.append(
                    {"case_id": case_id, "status": "generation_rejected", "reason": str(exc)}
                )
            else:
                ledger.append(
                    {"case_id": case_id, "status": "witness_verified", "geometry": generated}
                )
    pilot_ids = {row["case_id"] for row in ledger}
    package = repo / "src/grashof_workspace"
    source_files = [
        Path(uuru.__file__),
        Path(__file__),
        repo / uuru.SOURCE_CONFIG,
        package / "spatial_fourbar_solver/source_uuru.py",
        package / "spatial_fourbar_solver/constraints.py",
        package / "spatial_fourbar_solver/models.py",
        package / "spatial_experiments/l5_behavior_atlas/uuru_geometry.py",
        package / "spatial_experiments/l5_reconstruction/uuru_leaf.py",
        package / "spatial_experiments/l5_reconstruction/positive_control.py",
    ]
    queries = [
        {
            "case_id": f"{parent.group}-{slot}",
            "parent_group": parent.group,
            "split": parent.split,
            "source_q_rad": q,
            "pilot": f"{parent.group}-{slot}" in pilot_ids,
        }
        for parent in parents
        for slot, q in enumerate(uuru.WITNESSES)
    ]
    inputs = {
        "schema": "pa_uuru_input_manifest_v1",
        "parents": parents,
        "queries": queries,
        "protocol": uuru.PROTOCOL,
        "pilot_witnesses_sha256": sha256(
            "".join(_encode(row) + "\n" for row in ledger).encode()
        ).hexdigest(),
        "versions": [
            uuru.GEOMETRY_SCHEMA,
            uuru.QUERY_SCHEMA,
            uuru.FEATURE_SCHEMA,
            uuru.METRIC_SCHEMA,
        ],
        "source_hashes": {
            str(path.resolve().relative_to(repo.resolve())): sha256(path.read_bytes()).hexdigest()
            for path in source_files
        },
    }
    manifest = {
        "identity": sha256(_encode(inputs).encode()).hexdigest(),
        "inputs": inputs,
        "solve_jobs_attempted": 0,
        "solve_queries_queued": len(queries),
        "witness_checks_verified": sum(row["status"] == "witness_verified" for row in ledger),
        "witness_checks_rejected": sum(row["status"] == "generation_rejected" for row in ledger),
    }
    return manifest, ledger


def _write(path: Path, contents: str) -> None:
    if path.exists():
        if path.read_text(encoding="utf-8") != contents:
            raise ValueError(f"Existing manifest or witness ledger differs: {path}")
        return
    with NamedTemporaryFile(dir=path.parent, prefix=path.name, delete=False) as handle:
        handle.write(contents.encode())
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    manifest, ledger = build(Path.cwd())
    args.output.mkdir(parents=True, exist_ok=True)
    _write(args.output / "input_manifest.json", _encode(manifest) + "\n")
    _write(args.output / "pilot_witnesses.ndjson", "".join(_encode(row) + "\n" for row in ledger))
    print(_encode({key: value for key, value in manifest.items() if key != "inputs"}))


if __name__ == "__main__":
    main()
