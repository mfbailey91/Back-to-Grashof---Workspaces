#!/usr/bin/env python3
"""Build the isolated URU 02G.2 research sprint."""
from argparse import ArgumentParser
from importlib import import_module
import os
from pathlib import Path
import sys

from grashof_workspace.pointing_families.uru_02g2 import dependencies as dep, records

ROOT = Path(__file__).resolve().parents[1]
MODULES = {
    "D00": "baseline", "D01": "binding_stage", "D02": "point_stage", "D03": "section_stage",
    "D04": "signed_stage", "D05": "typical_stage", "D06": "reach_stage", "D07": "topology_stage",
    "D08": "geometry_readback", "D09": "gallery_stage", "D10": "release",
}


def hooks(stage):
    module = import_module("grashof_workspace.pointing_families.uru_02g2." + MODULES[stage])
    return records.Hooks(module.produce, getattr(module, "read_stage", None) or module.read)


def interrupt(stage, boundary):
    if os.environ.get("URU02G2_INTERRUPT") == f"{stage}:{boundary}":
        raise InterruptedError(f"controlled interruption {stage}:{boundary}")


def walk(context, stages, *, publish=False, resume=False):
    checked, failed = {}, {}

    def visit(stage):
        if stage in checked:
            return checked[stage]
        if stage in failed:
            raise ValueError(f"{stage} has an unresolved execution error")
        upstream = {key: visit(key) for key in dep.DAG[stage]}
        recipe = dep.identity(stage, context, upstream)
        handler = hooks(stage)
        if publish:
            entry = records.execute(stage, handler, context, recipe, upstream, resume=resume, checkpoint=interrupt)
        else:
            entry = records.verify(context.output / "stages" / stage, stage, handler, context, recipe, upstream)
        checked[stage] = entry
        print(stage, entry["science"]["status"], entry["science_sha256"], file=sys.stderr, flush=True)
        return entry

    for stage in stages:
        try:
            visit(stage)
        except InterruptedError:
            raise
        except Exception as error:
            failed[stage] = f"{type(error).__name__}: {error}"
            print(stage, failed[stage], file=sys.stderr, flush=True)
    return checked, failed


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("kit", "parent", "output", "older"):
        parser.add_argument("--" + name, type=Path, required=name != "older")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", choices=(*dep.DAG, "all"), default="all")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if dep.git(ROOT, "branch", "--show-current") != dep.BRANCH:
        parser.error(f"run from {dep.BRANCH}")
    context = dep.load_context(ROOT, args.kit, args.parent, args.output, args.run_id,
                               args.workers, sys.argv[1:], older=args.older)
    stages = tuple(dep.DAG) if args.stage == "all" else (args.stage,)
    if args.dry_run:
        print(records.encoded({"run": context.output.name, "requested": stages,
                               "dag": dep.DAG, "inputs": context.authority}).decode(), end="")
        return
    context.output.mkdir(parents=True, exist_ok=True)
    for folder in ("stages", "attempts"):
        (context.output / folder).mkdir(exist_ok=True)
    with records.exclusive_run(context.output):
        _, errors = walk(context, stages, publish=True, resume=args.resume)
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
