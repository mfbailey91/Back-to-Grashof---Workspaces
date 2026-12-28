#!/usr/bin/env python3
"""Run Work 02G.1 stages on authenticated inputs."""
from argparse import ArgumentParser
from importlib import import_module
import os
from pathlib import Path
import sys

from grashof_workspace.pointing_families.uru_02g1.dependencies import BRANCH, DAG, git, identity, load_context
from grashof_workspace.pointing_families.uru_02g1.records import Hooks, encoded, execute, exclusive_run, verify

ROOT = Path(__file__).resolve().parents[1]
MODULE = {
    "C00": "baseline", "C01": "verify_records", "C02": "point_stage", "C03": "transfer_stage",
    "C04": "reach08_stage", "C05": "typical01_stage", "C06": "geometry_audit_stage",
    "C07": "c07", "C08": "gallery", "C09": "handoff",
}


def hooks(stage):
    stage_module = import_module("grashof_workspace.pointing_families.uru_02g1." + MODULE[stage])
    reader = getattr(stage_module, "read_stage", None) or stage_module.read
    return Hooks(stage_module.produce, reader)


def walk(context, wanted, *, publish=False, resume=False, checkpoint=None):
    checked, errors = {}, {}

    def visit(stage, allow_new):
        if stage in checked:
            return checked[stage]
        if stage in errors:
            raise ValueError(f"{stage}: failed previously in this run")
        upstream = {pre: visit(pre, False) for pre in DAG[stage]}
        recipe = identity(stage, context, upstream)
        handler = hooks(stage)
        if allow_new:
            answer = execute(stage, handler, context, recipe, upstream, resume=resume, checkpoint=checkpoint)
        else:
            answer = verify(context.output / "stages" / stage, stage, handler, context, recipe, upstream)
        checked[stage] = answer
        print(stage, answer["science"]["status"], answer["science_sha256"], flush=True, file=sys.stderr)
        return answer

    for stage in wanted:
        try:
            visit(stage, publish)
        except (ValueError, OSError, ImportError, RuntimeError, KeyError) as error:
            errors[stage] = str(error)
            print(f"{stage}: {type(error).__name__}: {error}", file=sys.stderr, flush=True)
    return checked, errors


def interrupt(stage, boundary):
    if os.environ.get("URU_02G1_INTERRUPT") == f"{stage}:{boundary}":
        raise InterruptedError(f"controlled interruption at {stage} {boundary}")


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("kit", "parent", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", choices=(*DAG, "all"), default="all")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if git(ROOT, "branch", "--show-current") != BRANCH:
        parser.error(f"run from the dedicated {BRANCH} successor branch")
    context = load_context(ROOT, args.kit, args.parent, args.output, args.run_id, args.workers, sys.argv[1:])
    wanted = tuple(DAG) if args.stage == "all" else (args.stage,)
    if args.dry_run:
        print(encoded({"dag": {key: DAG[key] for key in wanted}, "inputs": context.authority,
                       "output": str(context.output), "source": str(ROOT)}).decode(), end="")
        return
    context.output.mkdir(parents=True, exist_ok=True)
    for key in ("stages", "attempts"):
        (context.output / key).mkdir(exist_ok=True)
    with exclusive_run(context.output):
        _, errors = walk(context, wanted, publish=True, resume=args.resume, checkpoint=interrupt)
        if errors:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
