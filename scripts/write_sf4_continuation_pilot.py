"""Run the SF4-03 all-six pilot, recovery controls and solved-pose gallery."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.pilot import (
    run_pilot_suite,
    write_report,
)
from grashof_workspace.spatial_fourbar_solver.render import render_pilot_animation


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--animations-dir", type=Path)
    parser.add_argument("--cases-per-family", type=int, default=2, choices=(1, 2))
    parser.add_argument("--deep-controls", action="store_true")
    parser.add_argument("--maximum-animation-frames", type=int, default=72)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo_root = args.repo_root.resolve()
    suite = run_pilot_suite(
        repo_root,
        cases_per_family=args.cases_per_family,
        include_deep_controls=args.deep_controls,
    )
    report = suite.report(repo_root, str(args.code_commit))
    animation_records: list[dict[str, object]] = []
    if args.animations_dir is not None:
        animation_root = (
            args.animations_dir
            if args.animations_dir.is_absolute()
            else repo_root / args.animations_dir
        )
        for family in OrderedFamily:
            run = next(
                item
                for item in suite.cases
                if item.case.family is family and item.case.case_index == 0
            )
            path = animation_root / f"sf4_{family.value.lower()}_pilot_motion.gif"
            if path.exists():
                raise FileExistsError(f"refusing to overwrite animation: {path}")
            render_pilot_animation(
                run,
                path,
                maximum_frames=args.maximum_animation_frames,
            )
            animation_records.append(
                {
                    "family": family.value,
                    "case_id": run.case.case_id,
                    "path": _display_path(path, repo_root),
                    "file_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "source": (
                        "reduced_s_overlap_recovery"
                        if run.reduced_recovery is not None
                        and run.reduced_recovery.returned
                        else (
                            "extended_budget_sf4_continuation"
                            if run.budget_recovery is not None
                            and run.budget_recovery.returned
                            else "direct_sf4_continuation"
                        )
                    ),
                    "ground_body_id": run.case.geometry.ground_body_id,
                    "endpoint_snapping": False,
                    "closure_error_visible": True,
                }
            )
    report["animations"] = animation_records
    output = args.out if args.out.is_absolute() else repo_root / args.out
    write_report(output, report)
    print(
        json.dumps(
            {
                "out": str(output),
                "case_count": len(suite.cases),
                "family_count": 6,
                "animation_count": len(animation_records),
                "deep_control_count": len(suite.deep_controls),
            },
            sort_keys=True,
        )
    )
    return 0


def _display_path(path: Path, repo_root: Path) -> str:
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
