"""Write the reproducible SF4-05 numerical behavior pilot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from grashof_workspace.spatial_fourbar_solver.behavior_pilot import (
    build_behavior_pilot_report,
    write_report,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cases-per-family", type=int, choices=(1, 2), default=2)
    parser.add_argument(
        "--no-refinement",
        action="store_true",
        help="diagnostic only: omit the default case-0 h/h2/h4 schedule",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = args.repo_root.resolve()
    payload = build_behavior_pilot_report(
        root,
        str(args.code_commit),
        cases_per_family=int(args.cases_per_family),
        refinement_case_indices=() if args.no_refinement else (0,),
    )
    output = args.out if args.out.is_absolute() else root / args.out
    write_report(output, payload)
    cases = payload["cases"]
    if not isinstance(cases, list):
        raise TypeError("behavior report cases must be a list")
    print(
        json.dumps(
            {
                "out": str(output),
                "specimen_count": len(cases),
                "axis_record_count": 2 * len(cases),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
