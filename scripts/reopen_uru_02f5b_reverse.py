#!/usr/bin/env python3
"""Bind every cold-reverse packet to the exact independently verified forward proof."""
from collections import Counter
from pathlib import Path
import argparse

from grashof_workspace.pointing_families.uru_02f.request import digest
from uru_02f5b_spatial import (
    bundle_policy, checked_seal, read_json, seal, stage_read, validate_chunk, write,
)


def reopen(stage, directory, phase, jobs, admitted=None):
    policy = read_json(directory / "policy.json")
    reverse = admitted is not None
    size = policy["shard_size"]
    if policy != bundle_policy(directory, stage, phase, reverse, jobs, size):
        raise ValueError("run policy, source or roster changed")
    success = read_json(directory / "manifest.json")
    counts = Counter()
    ledger = []
    collected = {}
    for index, start in enumerate(range(0, len(jobs), size)):
        records, metadata = validate_chunk(directory, index, jobs[start:start + size], policy)
        ledger.append(metadata["sha256"])
        for row in records:
            ident = row["physical_id"]
            packet = row["packet"]
            fingerprint = digest(packet)
            grade = packet["strict_status"] if packet is not None else "ABSTAIN"
            counts[grade] += 1
            if admitted is None:
                collected[ident] = (fingerprint, grade, packet and packet["sha256"])
            else:
                raw, proof = admitted[ident]
                if (fingerprint, grade, packet and packet["sha256"]) != raw:
                    raise ValueError(f"{ident}: cold reverse scientific proof differs")
                collected[ident] = {**proof, "seconds": row["seconds"], "shard": index}
    if success != seal({"policy": policy["sha256"], "scope": phase, "shards": ledger,
                        "count": len(jobs), "outcomes": counts}):
        raise ValueError("cold run inventory or summary differs")
    return success, counts, collected


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("stage", "forward", "forward-readback", "reverse", "out"):
        cli.add_argument("--" + name, type=Path, required=True)
    cli.add_argument("--scope", choices=("b4","b5"), required=True)
    a = cli.parse_args()
    stage, _, jobs = stage_read(a.stage)
    if a.scope == "b4":
        jobs = [row for row in jobs if row["baseline"] == "O"]
    independent = read_json(a.forward_readback)
    if not (checked_seal(independent) and independent["scope"] == a.scope and
            independent["stage"] == stage["sha256"] and independent["verified"] is True):
        raise ValueError("missing verified forward readback")
    forward, counts, raw = reopen(stage, a.forward, a.scope, jobs)
    if independent["run"] != forward["sha256"] or independent["outcomes"] != counts:
        raise ValueError("forward readback never independently accepted these packets")
    proofs = {row["physical_id"]: row for row in independent["rows"]}
    if len(proofs) != len(jobs) or proofs.keys() != raw.keys():
        raise ValueError("forward readback changed the exact query roster")
    for ident, (_, grade, proof) in raw.items():
        if grade != proofs[ident]["grade"] or proof != proofs[ident]["proof"]:
            raise ValueError(f"{ident}: independent forward proof metadata differs")
    admitted = {ident: (value, proofs[ident]) for ident, value in raw.items()}
    jobs.reverse()
    reverse, totals, matched = reopen(stage, a.reverse, a.scope, jobs, admitted)
    if totals != counts:
        raise ValueError("reversed classifications differ")
    a.out.mkdir()
    report = seal({"schema": independent["schema"], "scope": a.scope, "run": reverse["sha256"],
                   "stage": stage["sha256"], "count": len(jobs), "rows": list(matched.values()),
                   "verified": True, "outcomes": totals})
    write(a.out / "readback.json", report)
    write(a.out / "parity.json", seal({"gate":"PASS","scope":a.scope,"cold_reverse":reverse["sha256"],
                                      "independent_forward":independent["sha256"],"identical_packets":len(jobs),
                                      "timings_excluded_from_equality":True}))
    print(f"PASS {a.scope}: {len(jobs)} exact reversed packets match independent forward proofs")


if __name__ == "__main__":
    main()
