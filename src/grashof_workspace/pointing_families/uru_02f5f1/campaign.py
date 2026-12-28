"""Recompute and independently audit both corrected registration traversals."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip
from json import loads

from ..uru_02f.request import digest, encoded
from ..uru_02f5f import baseline as io, campaign as old

from .verify_point import verify
from .scope import request


_STATE = None


def initialize(release, topology_path):
    global _STATE
    profiles = old.physical_context(release)
    topology = {arm: row["cover"] for arm, row in io.read(topology_path)["profiles"].items()}
    _STATE = profiles, topology


def _query(job):
    catalog, profiles = _STATE[0]
    query = request(profiles[job["arm"]], job["tip"], registry=catalog)
    return query, _STATE[1][job["arm"]]


def evaluate(job):
    from .point import classify
    query, topo = _query(job)
    return {**job, "receipt": classify(query, topology=topo)}


def read_row(job, row):
    query, topo = _query(job)
    # Rebuild the query directly from the frozen physical roster.
    if (job != {k: v for k, v in row.items() if k != "receipt"}
            or not verify(query, row["receipt"], topology=topo)):
        raise ValueError(f"corrected candidate is detached or unverified at {query.query_id}")
    return digest(row), row["receipt"]["grade"]


def _open_rows(path):
    with gzip.open(path, "rb") as stream:
        for raw in stream:
            row = loads(raw)
            if not isinstance(row, dict) or encoded(row) != raw:
                raise ValueError("noncanonical corrected receipt row")
            yield row


def _reopen_pair(pair):
    return read_row(*pair)


def _traversal(jobs, release, topology_path, path, workers):
    with ProcessPoolExecutor(max_workers=workers, initializer=initialize,
                             initargs=(release, topology_path)) as pool:
        io.write_stream(path, pool.map(evaluate, jobs, chunksize=24))


def roster(root):
    return old.physical_jobs(io.read_stream(root/"baseline/registrations.jsonl.gz"))


def produce(release, parent, destination, workers):
    jobs = roster(parent)
    path = parent/"topology/topology_package.json"
    _traversal(jobs, release, path, destination/"forward.jsonl.gz", workers)
    _traversal(list(reversed(jobs)), release, path, destination/"reverse.jsonl.gz", workers)


def compare(release, parent, destination, workers):
    jobs = roster(parent)
    label_rows = list(io.read_stream(parent/"baseline/reference-labels.jsonl.gz"))
    labels = {io.key(row): row for row in label_rows}
    if len(labels) != len(label_rows):
        raise ValueError("duplicate historical registration")
    path = parent/"topology/topology_package.json"
    with ProcessPoolExecutor(max_workers=workers, initializer=initialize,
                             initargs=(release, path)) as pool:
        first_rows = _open_rows(destination/"forward.jsonl.gz")
        second_rows = _open_rows(destination/"reverse.jsonl.gz")
        forward = {}
        for job, checked in zip(jobs, pool.map(_reopen_pair, zip(jobs, first_rows, strict=True), chunksize=24), strict=True):
            if old.key(job) in forward:
                raise ValueError("duplicate exact physical request")
            forward[old.key(job)] = checked
        for row, expected in zip(second_rows, reversed(jobs), strict=True):
            if expected != {k: v for k, v in row.items() if k != "receipt"} or digest(row) != forward[old.key(expected)][0]:
                raise ValueError("independent cold orders differ")
    complete, former = Counter(), Counter()
    conflicts, unresolved = [], []
    for job in jobs:
        grade = forward[old.key(job)][1]
        for dest in job["destinations"]:
            original = labels.pop((job["arm"], *dest))
            complete[grade] += 1
            if original["grade"] == "OPEN":
                former[grade] += 1
            if grade == "OPEN":
                unresolved.append({**job, "grade": grade, "registration": dest})
            elif grade != original["after"]:
                conflicts.append({**job, "grade": grade, "reference": original, "registration": dest})
    if labels:
        raise ValueError("orphan historical destination after corrected replay")
    return {"distinct": len(forward), "registrations": sum(complete.values()), "grades": dict(complete),
            "former_open": dict(former), "order_parity": True, "conflicts": conflicts, "unresolved": unresolved,
            "forward": io.sha(destination/"forward.jsonl.gz"), "reverse": io.sha(destination/"reverse.jsonl.gz")}


if __name__ == "__main__":
    from argparse import ArgumentParser

    cli = ArgumentParser(description=__doc__)
    for flag in ("release", "parent", "output"):
        cli.add_argument("--" + flag, type=Path, required=True)
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if not args.verify:
        args.output.mkdir()
        produce(args.release, args.parent, args.output, args.workers)
    result = compare(args.release, args.parent, args.output, args.workers)
    print(io.encoded(io.seal(result)).decode(), end="")
