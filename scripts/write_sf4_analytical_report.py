"""Write the bounded SF4-11 equation and criterion investigation report."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.analytical import (
    equation_summary,
    family_criteria,
    length_only_equation_counterexample,
    proven_transformations,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    return parser


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_report(repo_root: Path, code_commit: str) -> dict[str, object]:
    if len(code_commit) != 40 or any(item not in "0123456789abcdef" for item in code_commit):
        raise ValueError("--code-commit must be a lowercase 40-character Git SHA")
    config_path = repo_root / "configs/sf4/solver_v1.json"
    corpus_path = repo_root / "configs/sf4/corpus_v1/heldout_manifest.json"
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    if not isinstance(corpus, dict):
        raise TypeError("held-out corpus manifest must be an object")
    families: list[dict[str, object]] = []
    for family in OrderedFamily:
        families.append(
            {
                "family": family.value,
                "equation_summary": equation_summary(family).to_json_dict(),
                "criteria": [item.to_json_dict() for item in family_criteria(family)],
                "length_only_equation_counterexample": (
                    length_only_equation_counterexample(family).to_json_dict()
                ),
            }
        )
    report: dict[str, object] = {
        "schema_version": "sf4_analytical_investigation_v1",
        "recorded_date": "2026-12-08",
        "task": "SF4-11",
        "program_status": "PARTIAL_WITH_OPEN_PROOFS",
        "code_commit": code_commit,
        "solver_config_sha256": _sha256(config_path),
        "heldout_freeze": {
            "manifest_file_sha256": _sha256(corpus_path),
            "corpus_content_sha256": corpus["corpus_content_sha256"],
            "outcomes_consulted": False,
        },
        "proved_transformations": [item.to_json_dict() for item in proven_transformations()],
        "families": families,
        "aggregate_disposition": {
            "proved": [
                "exact ordered body-local defining equations",
                "cyclic loop-reading closure equivalence",
                "loop-reversal closure equivalence",
                "uniform-scale invariance of normalized equations",
                "world-frame invariance",
            ],
            "disproved": [
                "normalized link-length ratios determine the defining equations"
            ],
            "unresolved": [
                "normalized link-length ratios determine A/B behavior",
                "universal necessary-and-sufficient spatial Grashof inequalities",
                "closed-form global component-count rules",
                "transfer of a behavior criterion between family orders without a role map",
            ],
        },
        "scope": {
            "provenance": "mechanism_explorer_only",
            "accepted_for_reconstruction": False,
            "universal_family_classification_claimed": False,
            "note": (
                "Unequal closure equations at fixed length ratios do not by themselves prove "
                "unequal behavior; the behavior counterexample search remains open."
            ),
        },
    }
    _reject_nonfinite(report)
    return report


def _reject_nonfinite(value: object, *, path: str = "$") -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{path} contains a non-finite metric")
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_nonfinite(item, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_nonfinite(item, path=f"{path}[{index}]")


def _write_absent_or_identical(path: Path, payload: dict[str, object]) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise FileExistsError(f"refusing to overwrite differing analytical report: {path}")
    path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo_root = args.repo_root.resolve()
    output = args.out if args.out.is_absolute() else repo_root / args.out
    report = build_report(repo_root, str(args.code_commit))
    _write_absent_or_identical(output, report)
    print(json.dumps({"out": str(output), "family_count": 6}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
