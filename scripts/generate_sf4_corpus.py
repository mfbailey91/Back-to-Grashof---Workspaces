"""Freeze or verify the predeclared SF4 held-out geometry bank."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from grashof_workspace.spatial_fourbar_solver.corpus import (
    FrozenCorpusSummary,
    verify_frozen_heldout,
    write_frozen_heldout,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path.cwd(),
        help="repository root containing configs/sf4 (default: current directory)",
    )
    return parser


def _summary_payload(summary: FrozenCorpusSummary) -> dict[str, object]:
    return {
        "case_count": summary.case_count,
        "family_counts": summary.family_counts,
        "corpus_content_sha256": summary.corpus_content_sha256,
        "domain_content_sha256": summary.domain_content_sha256,
        "total_rejected_attempts": summary.total_rejected_attempts,
    }


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo_root: Path = args.repo_root
    if args.action == "freeze":
        summary = write_frozen_heldout(repo_root)
    else:
        summary = verify_frozen_heldout(repo_root)
    print(json.dumps(_summary_payload(summary), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
