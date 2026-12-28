"""Create and reopen independently bound full-pointing atlas shards."""

from __future__ import annotations

import csv
import gzip
import io
import json
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..uru_02f.request import digest, encoded
from .atlas import FULL_STATES

SCHEMA = "uru.02f4.bank.v1"
SHARD = "uru.02f4.shard.v1"
DATASET = "uru.02f4.dataset.v1"
CSV_FIELDS = (
    "index",
    "x",
    "y",
    "z",
    "request_id",
    "ideal_position",
    "ideal_full",
    "position_status",
    "position_strict_status",
    "position_evidence_id",
    "full_status",
    "full_method",
    "full_reason",
    "full_evidence_id",
    "blocked_ray",
    "open_cause",
    "proof_ref",
)


def read(path):
    return json.loads(path.read_bytes())


def write(path, content):
    with NamedTemporaryFile(dir=path.parent, delete=False) as staging:
        temporary = Path(staging.name)
        try:
            staging.write(content)
            staging.flush()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _seal(body):
    return {**body, "sha256": digest(body)}


def _checked(packet, schema):
    body = {key: val for key, val in packet.items() if key != "sha256"}
    return body["schema"] == schema and packet["sha256"] == digest(body)


def csv_row(row):
    ideal, pos, full = row["ideal"], row["limited_position"], row["full"]
    return (
        row["index"],
        *row["p"],
        row["request_id"],
        ideal["position"],
        ideal["full"],
        pos["status"],
        pos["strict_status"],
        pos["evidence_id"],
        full["status"],
        full["method"],
        full["reason"],
        full["evidence_id"],
        encoded(full["blocked_ray"]).decode().strip() if full["blocked_ray"] else None,
        full["open_cause"],
        row["proof_ref"],
    )


def _counter():
    return {
        "full": Counter({status: 0 for status in FULL_STATES}),
        "position": Counter(),
        "by_ideal_full": {
            "FULL": Counter({status: 0 for status in FULL_STATES}),
            "NO": Counter({status: 0 for status in FULL_STATES}),
        },
        "methods": Counter(),
    }


def _count(counts, row):
    verdict = row["full"]["status"]
    counts["full"][verdict] += 1
    counts["by_ideal_full"][row["ideal"]["full"]][verdict] += 1
    counts["methods"][row["full"]["method"]] += 1
    counts["position"][row["limited_position"]["status"]] += 1


def _archived(archive):
    return next(archive) if archive is not None else None


def _name(name):
    if not name or not name.replace("-", "").isalnum():
        raise ValueError("invalid atlas dataset name")
    return name


def _save_sidecars(root, sidecars):
    for identity, body in sidecars.items():
        if digest(body) != identity:
            raise ValueError("proof store identity changed")
        path = root / "proofs" / f"{identity}.json"
        raw = encoded(body)
        if path.exists():
            if path.read_bytes() != raw:
                raise ValueError("proof sidecar already has different bytes")
        else:
            write(path, raw)


def _reopen_sidecars(root, sidecars):
    for identity, body in sidecars.items():
        if digest(body) != identity or (
            root / "proofs" / f"{identity}.json"
        ).read_bytes() != encoded(body):
            raise ValueError("missing or changed proof sidecar")


def _recover_shard(path, grid, start, amount):
    packet = read(path)
    if (
        not _checked(packet, SHARD)
        or packet["grid_id"] != grid["id"]
        or packet["start"] != start
        or len(packet["rows"]) != amount
        or [row["index"] for row in packet["rows"]]
        != list(range(start, start + amount))
    ):
        raise ValueError("changed atlas shard, grid identity, or center order")
    return packet


def write_dataset(
    root,
    name,
    evaluator,
    *,
    archive=None,
    corrected=None,
    resume=False,
    interrupted=lambda: False,
):
    """Write sealed complete shards, and publish no completed index after interruption."""
    root = Path(root)
    dataset = root / _name(name)
    dataset.mkdir(parents=True, exist_ok=resume)
    chunks = dataset / "chunks"
    chunks.mkdir(exist_ok=resume)
    (root / "proofs").mkdir(exist_ok=True)
    corrected = corrected or {}
    archive = iter(archive) if archive is not None else None
    grid = evaluator.grid
    width = grid["n"] ** 2 if grid["axis"] == "volume" else min(2048, grid["total"])
    counts = _counter()
    shards = []
    for first in range(0, grid["total"], width):
        amount = min(width, grid["total"] - first)
        target = chunks / f"{first:06d}.json"
        if interrupted():
            return None
        if resume and target.exists():
            packet = _recover_shard(target, grid, first, amount)
            for index, row in enumerate(packet["rows"], first):
                valid, sidecars = evaluator.verify_row(
                    row, archive=_archived(archive), corrected=corrected.get(index)
                )
                if not valid:
                    raise ValueError("partial shard did not reopen")
                _reopen_sidecars(root, sidecars)
        else:
            rows = []
            for index in range(first, first + amount):
                if interrupted():
                    return None
                row, sidecars = evaluator.row(
                    index, archive=_archived(archive), corrected=corrected.get(index)
                )
                _save_sidecars(root, sidecars)
                rows.append(row)
            packet = _seal(
                {"schema": SHARD, "grid_id": grid["id"], "start": first, "rows": rows}
            )
            write(target, encoded(packet))
        for row in packet["rows"]:
            _count(counts, row)
        shards.append(
            {
                "start": first,
                "count": amount,
                "path": f"chunks/{target.name}",
                "sha256": packet["sha256"],
            }
        )
    if archive is not None and next(archive, None) is not None:
        raise ValueError("inherited position rows extend beyond this exact lattice")
    index = _seal(
        {
            "schema": DATASET,
            "grid": grid,
            "counts": counts,
            "global": evaluator.global_proof,
            "shards": shards,
        }
    )
    with (
        (dataset / "centers.csv.gz").open("wb") as stream,
        gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed,
        io.TextIOWrapper(compressed, encoding="utf-8", newline="") as text,
    ):
        writer = csv.writer(text, lineterminator="\n")
        writer.writerow(CSV_FIELDS)
        for item in shards:
            packet = _recover_shard(
                dataset / item["path"], grid, item["start"], item["count"]
            )
            writer.writerows(csv_row(row) for row in packet["rows"])
    write(dataset / "index.json", encoded(index))
    return index


def open_dataset(root, name, evaluator, *, archive=None, corrected=None):
    """Recheck registration, proof scope, every row, sidecars and exported CSVs."""
    root = Path(root)
    dataset = root / _name(name)
    index = read(dataset / "index.json")
    grid = evaluator.grid
    if (
        not _checked(index, DATASET)
        or encoded(index["grid"]) != encoded(grid)
        or encoded(index["global"]) != encoded(evaluator.global_proof)
    ):
        raise ValueError("different physical lattice, theorem scope, or policy")
    archive = iter(archive) if archive is not None else None
    corrected = corrected or {}
    expected_start = 0
    counts = _counter()
    with gzip.open(
        dataset / "centers.csv.gz", "rt", newline="", encoding="utf-8"
    ) as stream:
        csv_rows = csv.reader(stream)
        if next(csv_rows, None) != list(CSV_FIELDS):
            raise ValueError("changed column mapping in center export")
        for piece in index["shards"]:
            start, length = piece["start"], piece["count"]
            if (
                start != expected_start
                or length <= 0
                or start + length > grid["total"]
                or piece["path"] != f"chunks/{start:06d}.json"
            ):
                raise ValueError("missing, reordered or substituted atlas chunk")
            packet = _recover_shard(dataset / piece["path"], grid, start, length)
            if packet["sha256"] != piece["sha256"]:
                raise ValueError("different sealed atlas chunk")
            for row in packet["rows"]:
                valid, sidecars = evaluator.verify_row(
                    row,
                    archive=_archived(archive),
                    corrected=corrected.get(row["index"]),
                )
                if not valid:
                    raise ValueError(
                        "misplaced or changed full-pointing evidence at a center"
                    )
                _reopen_sidecars(root, sidecars)
                expected_csv = [
                    "" if value is None else str(value) for value in csv_row(row)
                ]
                if next(csv_rows, None) != expected_csv:
                    raise ValueError(
                        "center CSV changed its physical or evidence fields"
                    )
                _count(counts, row)
            expected_start += length
        if (
            expected_start != grid["total"]
            or next(csv_rows, None) is not None
            or archive is not None
            and next(archive, None) is not None
            or encoded(counts) != encoded(index["counts"])
        ):
            raise ValueError("atlas denominator or exact exported rows changed")
    return index


def finish_registry(root, registration, results):
    root = Path(root)
    rows = {}
    for name, index in sorted(results.items()):
        if not _checked(index, DATASET):
            raise ValueError("invalid dataset index for bank registration")
        rows[_name(name)] = {
            **index["grid"],
            "path": f"{name}/index.json",
            "sha256": index["sha256"],
            "counts": index["counts"],
            "global": index["global"],
        }
    body = {"schema": SCHEMA, "registration_id": digest(registration), "datasets": rows}
    output = _seal(body)
    write(root / "registry.json", encoded(output))
    return output
