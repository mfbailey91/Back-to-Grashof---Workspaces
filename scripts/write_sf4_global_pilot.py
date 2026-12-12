"""Execute or resume the frozen SF4-04 global-control pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.global_pilot import (
    advance_global_pilot_ibex,
    build_global_pilot_report,
    write_report,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--code-commit", required=True)
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        default=Path("outputs/sf4/sf4-04-global-pilot-v1/checkpoints"),
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--advance-ibex-seconds",
        type=float,
        help="resume the latest durable COV into one new immutable stage",
    )
    parser.add_argument(
        "--advance-ibex-family",
        choices=tuple(family.value for family in OrderedFamily),
        default=OrderedFamily.UURU.value,
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = args.repo_root.resolve()
    checkpoint_dir = (
        args.checkpoint_dir if args.checkpoint_dir.is_absolute() else root / args.checkpoint_dir
    )
    output = args.out if args.out.is_absolute() else root / args.out
    report = build_global_pilot_report(
        root,
        str(args.code_commit),
        checkpoint_dir,
    )
    if args.advance_ibex_seconds is not None:
        advance_global_pilot_ibex(
            root,
            str(args.code_commit),
            checkpoint_dir,
            family=OrderedFamily(str(args.advance_ibex_family)),
            timeout_seconds=float(args.advance_ibex_seconds),
        )
        report = build_global_pilot_report(
            root,
            str(args.code_commit),
            checkpoint_dir,
        )
    write_report(output, report)
    observed = report["observed"]
    print(json.dumps({"out": str(output), "observed": observed}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
