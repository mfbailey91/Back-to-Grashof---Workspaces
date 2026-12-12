"""Run the SF4-03 all-six pilot, recovery controls and solved-pose gallery."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import (
    build_pilot_report,
    render_resumable_animation,
    run_or_resume_pilot,
    write_deterministic_report,
)
from grashof_workspace.spatial_fourbar_solver.render import render_provenance


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        default=Path("outputs/sf4/sf4-03-continuation-pilot-v1/checkpoints"),
    )
    parser.add_argument("--animations-dir", type=Path)
    parser.add_argument("--cases-per-family", type=int, default=2, choices=(1, 2))
    parser.add_argument("--deep-controls", action="store_true")
    parser.add_argument("--maximum-animation-frames", type=int)
    parser.add_argument("--animation-fps", type=int)
    parser.add_argument("--animation-dpi", type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo_root = args.repo_root.resolve()
    maximum_animation_frames, animation_fps, animation_dpi = _render_settings(
        repo_root,
        args,
    )
    output = _resolve(args.out, repo_root)
    checkpoint_root = _resolve(args.checkpoint_dir, repo_root)
    animation_root = (
        None
        if args.animations_dir is None
        else _resolve(args.animations_dir, repo_root)
    )
    evidence = run_or_resume_pilot(
        repo_root,
        str(args.code_commit),
        checkpoint_root,
        cases_per_family=args.cases_per_family,
        include_deep_controls=args.deep_controls,
    )
    reproduction = _reproduction_payload(
        repo_root,
        str(args.code_commit),
        output,
        checkpoint_root,
        animation_root,
        cases_per_family=args.cases_per_family,
        deep_controls=args.deep_controls,
        maximum_animation_frames=maximum_animation_frames,
        animation_fps=animation_fps,
        animation_dpi=animation_dpi,
    )
    report = build_pilot_report(
        evidence,
        repo_root,
        str(args.code_commit),
        reproduction=reproduction,
    )
    provenance = render_provenance(
        maximum_frames=maximum_animation_frames,
        fps=animation_fps,
        dpi=animation_dpi,
    )
    provenance["settings_source"] = (
        "configs/sf4/continuation_evidence_v1.json#render"
    )
    provenance["cli_overrides"] = {
        "maximum_frames": args.maximum_animation_frames is not None,
        "fps": args.animation_fps is not None,
        "dpi": args.animation_dpi is not None,
    }
    report["render_provenance"] = provenance
    animation_records: list[dict[str, object]] = []
    if animation_root is not None:
        for family in OrderedFamily:
            case = next(
                item
                for item in evidence.cases
                if item.case.family is family and item.case.case_index == 0
            )
            path = animation_root / f"sf4_{family.value.lower()}_pilot_motion.gif"
            animation_records.append(
                render_resumable_animation(
                    case,
                    path,
                    repo_root,
                    evidence.run_identity,
                    maximum_frames=maximum_animation_frames,
                    fps=animation_fps,
                    dpi=animation_dpi,
                )
            )
    report["animations"] = animation_records
    write_deterministic_report(output, report)
    print(
        json.dumps(
            {
                "out": str(output),
                "checkpoint_dir": str(checkpoint_root),
                "case_count": len(evidence.cases),
                "family_count": 6,
                "animation_count": len(animation_records),
                "deep_control_count": len(evidence.deep_controls),
            },
            sort_keys=True,
        )
    )
    return 0


def _resolve(path: Path, repo_root: Path) -> Path:
    return path.resolve() if path.is_absolute() else (repo_root / path).resolve()


def _render_settings(
    repo_root: Path,
    args: argparse.Namespace,
) -> tuple[int, int, int]:
    config_path = repo_root / "configs/sf4/continuation_evidence_v1.json"
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("render"), dict):
        raise TypeError("continuation evidence config requires a render object")
    configured = payload["render"]
    maximum_frames = (
        _positive_int(configured, "maximum_frames")
        if args.maximum_animation_frames is None
        else int(args.maximum_animation_frames)
    )
    fps = (
        _positive_int(configured, "fps")
        if args.animation_fps is None
        else int(args.animation_fps)
    )
    dpi = (
        _positive_int(configured, "dpi")
        if args.animation_dpi is None
        else int(args.animation_dpi)
    )
    if maximum_frames < 2 or fps <= 0 or dpi <= 0:
        raise ValueError("render frame, fps and dpi values must be positive")
    actual_contract = render_provenance(
        maximum_frames=maximum_frames,
        fps=fps,
        dpi=dpi,
    )
    for key in ("figure_size_inches", "font_family", "writer"):
        if configured.get(key) != actual_contract.get(key):
            raise ValueError(f"render config {key} differs from the implemented contract")
    return maximum_frames, fps, dpi


def _positive_int(payload: dict[object, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise TypeError(f"render {key} must be a positive integer")
    return value


def _display_path(path: Path, repo_root: Path) -> str:
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return str(path)


def _reproduction_payload(
    repo_root: Path,
    code_commit: str,
    output: Path,
    checkpoint_dir: Path,
    animations_dir: Path | None,
    *,
    cases_per_family: int,
    deep_controls: bool,
    maximum_animation_frames: int,
    animation_fps: int,
    animation_dpi: int,
) -> dict[str, object]:
    resume_arguments = _command_arguments(
        code_commit,
        output=_display_path(output, repo_root),
        checkpoint_dir=_display_path(checkpoint_dir, repo_root),
        animations_dir=(
            None
            if animations_dir is None
            else _display_path(animations_dir, repo_root)
        ),
        cases_per_family=cases_per_family,
        deep_controls=deep_controls,
        maximum_animation_frames=maximum_animation_frames,
        animation_fps=animation_fps,
        animation_dpi=animation_dpi,
    )
    clean_checkpoint = checkpoint_dir.with_name(f"{checkpoint_dir.name}-clean")
    clean_output = output.with_name(f"{output.stem}.clean{output.suffix}")
    clean_animations = (
        None
        if animations_dir is None
        else animations_dir.with_name(f"{animations_dir.name}-clean")
    )
    clean_arguments = _command_arguments(
        code_commit,
        output=_display_path(clean_output, repo_root),
        checkpoint_dir=_display_path(clean_checkpoint, repo_root),
        animations_dir=(
            None
            if clean_animations is None
            else _display_path(clean_animations, repo_root)
        ),
        cases_per_family=cases_per_family,
        deep_controls=deep_controls,
        maximum_animation_frames=maximum_animation_frames,
        animation_fps=animation_fps,
        animation_dpi=animation_dpi,
    )
    return {
        "working_directory": str(repo_root),
        "resume_command": shlex.join(resume_arguments),
        "clean_reproduction_command": shlex.join(clean_arguments),
        "resume_reuses_only_hash_verified_checkpoints": True,
        "partial_animation_resume_uses_prepared_file_sha256": True,
        "clean_reproduction_expected_relation": (
            "The scientific identity, cases, denominators, recovery controls, deep "
            "controls and animation file hashes must match. Report bytes differ because "
            "checkpoint, output, animation and embedded command paths are root-specific."
        ),
    }


def _command_arguments(
    code_commit: str,
    *,
    output: str,
    checkpoint_dir: str,
    animations_dir: str | None,
    cases_per_family: int,
    deep_controls: bool,
    maximum_animation_frames: int,
    animation_fps: int,
    animation_dpi: int,
) -> list[str]:
    arguments = [
        "PYTHONDONTWRITEBYTECODE=1",
        "PYTHONPATH=src",
        sys.executable,
        "scripts/write_sf4_continuation_pilot.py",
        "--repo-root",
        ".",
        "--code-commit",
        code_commit,
        "--checkpoint-dir",
        checkpoint_dir,
        "--out",
        output,
        "--cases-per-family",
        str(cases_per_family),
        "--maximum-animation-frames",
        str(maximum_animation_frames),
        "--animation-fps",
        str(animation_fps),
        "--animation-dpi",
        str(animation_dpi),
    ]
    if animations_dir is not None:
        arguments.extend(("--animations-dir", animations_dir))
    if deep_controls:
        arguments.append("--deep-controls")
    return arguments


if __name__ == "__main__":
    raise SystemExit(main())
