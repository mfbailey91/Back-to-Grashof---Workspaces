#!/usr/bin/env python3
"""Seal sparse reach receipts and independently reopen the original contours."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f5d.atlas_model import original_profiles
from grashof_workspace.pointing_families.uru_02f5e.reach_replay import SCHEMA, load, prepare, reconstruct


def save(path, content):
    with path.open("xb") as stream:
        stream.write(encoded(content))


def prepare_profile(args):
    return prepare(*args)


def reopen_profile(args):
    row, levels, content = args
    _, result = reconstruct(row, levels, content)
    return row["id"], result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=("produce", "verify"))
    cli.add_argument("--physical", type=Path, required=True)
    cli.add_argument("--receipts", type=Path, required=True)
    cli.add_argument("--topology", type=Path)
    cli.add_argument("--workers", type=int, default=4)
    cli.add_argument("--levels", nargs=2, type=int, default=[32, 52])
    args = cli.parse_args()
    profiles = original_profiles(args.physical)
    if args.stage == "verify" and args.topology is None:
        cli.error("verify requires --topology")
    with ProcessPoolExecutor(args.workers) as pool:
        if args.stage == "produce":
            rows = dict(pool.map(prepare_profile, [(p,args.levels) for p in profiles]))
            payload = {"schema": SCHEMA, "levels": args.levels, "rows": {k: v for k,v in rows.items() if v}}
            save(args.receipts, {**payload, "sha256": digest(payload)})
            print(f"Sealed {sum(len(t['receipts']) for v in rows.values() for t in v.values())} sparse receipts.")
            return
        bundle = load(args.receipts)
        if set(bundle["rows"]) - {row["id"] for row in profiles}:
            raise ValueError("sparse receipt contains foreign profile")
        results = dict(pool.map(reopen_profile, [(p,args.levels,bundle) for p in profiles]))
    affected = {key: results[key] for key in bundle["rows"]}
    tiers = [t for v in affected.values() for t in v["sparse_reach"]["tiers"]]
    totals = {status: sum(t["after"][status] - t["before"][status] for t in tiers) for status in ("YES", "NO", "OPEN")}
    report = {"schema": "uru.02f5e.sparse-reach-reconstruction.v1", "gate": "PASS",
              "scope": "verified position samples and independent reconstruction diagnostics",
              "proof": bundle["sha256"], "before_open": sum(t["before"]["OPEN"] for t in tiers),
              "after_open": sum(t["after"]["OPEN"] for t in tiers), "new_grades": totals,
              "profiles": affected}
    save(args.topology, {**report, "sha256": digest(report)})
    print(report["new_grades"], "remaining OPEN", report["after_open"])


if __name__ == "__main__":
    main()
