#!/usr/bin/env python3
"""Build or independently reopen the isolated URU 02G.3 first repairs."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from grashof_workspace.pointing_families.uru_02g2 import dependencies, records
from grashof_workspace.pointing_families.uru_02g3 import review, stages

ROOT = Path(__file__).resolve().parents[1]
LANES = {
    "BASE": records.Hooks(stages.baseline_produce, stages.baseline_read),
    "TOPOLOGY": records.Hooks(stages.topology_produce, stages.topology_read),
    "SEAM": records.Hooks(stages.seam_produce, stages.seam_read),
}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("previous", "kit", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--stage", choices=("all", *LANES), default="all")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verify", action="store_true")
    action.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    previous, kit = args.previous.resolve(strict=True), args.kit.resolve(strict=True)
    output = args.output.resolve()
    if any(output.is_relative_to(root) or root.is_relative_to(output) for root in (ROOT, previous, kit)):
        parser.error("output must be separate from source and read-only inputs")
    if subprocess.run(["git", "merge-base", "--is-ancestor", review.BASE, "HEAD"], cwd=ROOT).returncode:
        parser.error("source does not descend from the verified 02G.2 commit")
    if not args.verify and dependencies.git(ROOT, "branch", "--show-current") != review.BRANCH:
        parser.error(f"build from {review.BRANCH}")
    if not args.verify:
        output.mkdir(parents=True, exist_ok=args.resume)
        for name in ("stages", "attempts"):
            (output / name).mkdir(exist_ok=args.resume)
    context = SimpleNamespace(review=review.open_review(previous, kit), output=output, workers=1,
                              command=tuple(sys.argv[1:]))
    authority = {"parent": review.BASE, "parent_stage_sha256": review.PARENT_STAGES,
                 "kit_sha256": dependencies.KIT_LEDGER,
                 "source": dependencies.git(ROOT, "rev-parse", "HEAD"),
                 "source_fingerprint": records.digest(dependencies.source_code(ROOT)),
                 "runtime": dependencies.runtime()}
    done, failed = {}, {}
    selected = tuple(LANES) if args.stage == "all" else tuple(dict.fromkeys(("BASE", args.stage)))
    with records.exclusive_run(output):
        for name in selected:
            if name != "BASE" and "BASE" not in done:
                failed[name] = "verified baseline unavailable"
                continue
            prior = {} if name == "BASE" else {"BASE": done["BASE"]}
            identity = {**authority, "stage": name, "upstream": {k: v["science_sha256"] for k, v in prior.items()}}
            try:
                if args.verify:
                    receipt = records.verify(output / "stages" / name, name, LANES[name], context, identity, prior)
                else:
                    receipt = records.execute(name, LANES[name], context, identity, prior, resume=args.resume)
            except (ValueError, OSError, RuntimeError) as error:
                failed[name] = f"{type(error).__name__}: {error}"
                print(f"{name} {failed[name]}", file=sys.stderr, flush=True)
                continue
            done[name] = receipt
            print(f"{name} {receipt['science']['status']} {receipt['science_sha256']}", file=sys.stderr, flush=True)
        if args.stage == "all" and not args.verify:
            report = {"schema": "uru.02g3.handoff.v1", "run": output.name, "authority": authority,
                      "decisions": {name: item["science"]["status"] for name, item in done.items()},
                      "stage_digests": {name: item["science_sha256"] for name, item in done.items()},
                      "execution_errors": failed}
            path = output / ("manifest.json" if not failed else "incomplete.json")
            records.write(path, records.sealed(report))
        if args.verify and args.stage == "all" and not failed:
            report = records.unseal(records.read(output / "manifest.json"))
            if report["authority"] != authority or report["stage_digests"] != {
                name: item["science_sha256"] for name, item in done.items()
            }:
                parser.error("handoff manifest differs from verified stage custody")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
