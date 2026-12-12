"""Freeze or verify the predeclared SF4 global-control geometry bank."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from grashof_workspace.spatial_fourbar_solver.assembly import (
    GlobalControlSummary,
    verify_frozen_global_controls,
    write_frozen_global_controls,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    return parser


def _payload(summary: GlobalControlSummary) -> dict[str, object]:
    return {
        "case_count": summary.case_count,
        "cases_per_family": summary.cases_per_family,
        "regular_per_family": summary.regular_per_family,
        "empty_per_family": summary.empty_per_family,
        "content_sha256": summary.content_sha256,
    }


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    summary = (
        write_frozen_global_controls(args.repo_root)
        if args.action == "freeze"
        else verify_frozen_global_controls(args.repo_root)
    )
    print(json.dumps(_payload(summary), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
