"""Write the reproducible SF4-02 all-six equation-path audit."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_reconstruction.models import (
    load_campaign_config,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.positive_control import (
    build_positive_control_arm,
    fixture_seed_for_probe,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.spherical_chart import (
    charts_from_config,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.uuru_leaf import (
    problem_from_source_seed,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.derivatives import (
    compare_equation_paths,
    jacobian_step_sweep,
    null_tangent,
    rank_summary,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.reduced import (
    ReducedSphericalCenterProblem,
)
from grashof_workspace.spatial_fourbar_solver.source_uuru import (
    adapt_source_uuru_problem,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--out", type=Path, required=True)
    return parser


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _correct_nonzero(problem: FastLoopProblem) -> np.ndarray:
    seed = np.zeros(7, dtype=float)
    tangent = null_tangent(problem.jacobian(seed, step=1e-6))
    predictor = seed + 0.12 * tangent
    coordinates = predictor.copy()
    for _ in range(25):
        residual = problem.residual(coordinates)
        gauge = float(np.dot(tangent, coordinates - predictor))
        augmented = np.vstack((problem.jacobian(coordinates, step=1e-6), tangent))
        delta = np.linalg.solve(
            augmented,
            -np.concatenate((residual, np.asarray((gauge,), dtype=float))),
        )
        coordinates += delta
        if float(np.linalg.norm(np.concatenate((residual, (gauge,))))) <= 1e-12:
            break
    return coordinates


def _sweep_payload(problem: FastLoopProblem | IndependentBodyProblem, point: np.ndarray) -> list[dict[str, float]]:
    return [
        {
            "step": entry.step,
            "relative_error_to_five_point": entry.relative_error_to_five_point,
        }
        for entry in jacobian_step_sweep(problem.residual, point)
    ]


def _family_record(family: OrderedFamily) -> dict[str, object]:
    geometry = make_planted_reference(family).geometry
    fast = FastLoopProblem(geometry)
    body = IndependentBodyProblem(geometry)
    zero = np.zeros(7, dtype=float)
    pose_zero = body.pose_vector_from_coordinates(zero)
    comparison = compare_equation_paths(fast, body, zero, step=1e-6)
    closure = fast.error_report(zero)
    independent = body.error_report(pose_zero)
    nonzero = _correct_nonzero(fast)
    pose_nonzero = body.pose_vector_from_coordinates(nonzero)
    wrong_fast = FastLoopProblem(geometry, universal_order="yx")
    wrong_body = IndependentBodyProblem(geometry, universal_axis_convention="yx")
    record: dict[str, object] = {
        "family": family.value,
        "geometry_id": geometry.geometry_id,
        "geometry_sha256": geometry.geometry_sha256,
        "zero_witness": {
            "fast_residual_norm": float(np.linalg.norm(fast.residual(zero))),
            "independent_residual_norm": float(np.linalg.norm(body.residual(pose_zero))),
            "raw_translation_error": closure.raw_translation_norm,
            "normalized_translation_error": closure.normalized_translation_norm,
            "rotation_error_rad": closure.rotation_error_rad,
            "maximum_independent_joint_translation_error": independent.maximum_raw_translation_error,
            "maximum_independent_joint_angular_error": independent.maximum_angular_constraint_error,
            "fast_rank": comparison.fast_rank,
            "fast_nullity": comparison.fast_nullity,
            "body_rank": comparison.body_rank,
            "body_nullity": comparison.body_nullity,
            "mapped_tangent_angle_rad": comparison.mapped_tangent_angle_rad,
            "chain_rule_tangent_residual": comparison.chain_rule_tangent_residual,
            "composed_jacobian_relative_error": comparison.composed_jacobian_relative_error,
            "chart_singular_joint_ids": list(comparison.chart_singular_joint_ids),
        },
        "finite_difference_sweeps": {
            "fast": _sweep_payload(fast, zero),
            "independent": _sweep_payload(body, pose_zero),
        },
        "nonzero_wrong_order_control": {
            "coordinate_norm": float(np.linalg.norm(nonzero)),
            "fast_residual_norm": float(np.linalg.norm(fast.residual(nonzero))),
            "independent_residual_norm": float(np.linalg.norm(body.residual(pose_nonzero))),
            "wrong_fast_residual_norm": float(np.linalg.norm(wrong_fast.residual(nonzero))),
            "wrong_independent_residual_norm": float(np.linalg.norm(wrong_body.residual(pose_nonzero))),
        },
    }
    if "S" in family.value:
        reduced = ReducedSphericalCenterProblem(geometry)
        reduced_zero = np.zeros(4, dtype=float)
        lift = reduced.lift(reduced_zero)
        reduced_rank = rank_summary(reduced.jacobian(reduced_zero, step=1e-6))
        record["reduced_s_center"] = {
            "residual_norm": float(np.linalg.norm(reduced.residual(reduced_zero))),
            "rank": reduced_rank.rank,
            "nullity": reduced_rank.nullity,
            "lifted_fast_residual_norm": float(
                np.linalg.norm(fast.residual(np.asarray(lift.full_coordinates, dtype=float)))
            ),
            "orientation_reconstruction_error_rad": lift.orientation_reconstruction_error_rad,
            "chart_singular": lift.chart_singular,
        }
    return record


def _source_uuru_record(repo_root: Path) -> dict[str, object]:
    config = load_campaign_config(repo_root / "configs/l5_positive_control_v1.json")
    probe = config.probe("P1_DEEP_COMPLETE")
    arm = build_positive_control_arm(config.geometry)
    chart = charts_from_config(config.charts)[0]
    source_q = fixture_seed_for_probe(
        arm,
        probe,
        position_tol_m=config.tolerances.position_residual_m,
        pointing_tol_rad=config.tolerances.pointing_geodesic_rad,
    )
    built = problem_from_source_seed(
        arm,
        chart,
        source_q,
        probe.p_star,
        leaf_id="SF4_SOURCE_UURU_AUDIT",
    )
    if built is None:
        raise RuntimeError("real source-derived UURU control did not construct")
    source_problem, source_x = built
    control = adapt_source_uuru_problem(source_problem, source_x)
    fast = FastLoopProblem(control.geometry)
    body = IndependentBodyProblem(control.geometry)
    zero = np.zeros(7, dtype=float)
    comparison = compare_equation_paths(fast, body, zero, step=1e-6)
    return {
        "family": "UURU",
        "geometry_sha256": control.geometry.geometry_sha256,
        "source_geometry_sha256": control.source_geometry_sha256,
        "source_problem_id": control.source_problem_id,
        "source_residual_norm": control.source_residual_norm,
        "fast_residual_norm": float(np.linalg.norm(fast.residual(zero))),
        "independent_residual_norm": comparison.body_residual_norm,
        "fast_rank": comparison.fast_rank,
        "body_rank": comparison.body_rank,
        "mapped_tangent_angle_rad": comparison.mapped_tangent_angle_rad,
        "chain_rule_tangent_residual": comparison.chain_rule_tangent_residual,
        "workspace_equivalence": control.workspace_equivalence,
        "accepted_for_reconstruction": control.accepted_for_reconstruction,
        "provenance": control.provenance,
    }


def build_audit(repo_root: Path, code_commit: str) -> dict[str, object]:
    if len(code_commit) != 40 or any(character not in "0123456789abcdef" for character in code_commit):
        raise ValueError("--code-commit must be a lowercase 40-character Git SHA")
    config_path = repo_root / "configs/sf4/solver_v1.json"
    manifest_path = repo_root / "configs/sf4/corpus_v1/heldout_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise TypeError("held-out manifest must be an object")
    payload: dict[str, object] = {
        "schema_version": "sf4_equation_audit_v1",
        "recorded_date": "2026-12-08",
        "task": "SF4-02",
        "code_commit": code_commit,
        "solver_config_path": "configs/sf4/solver_v1.json",
        "solver_config_sha256": _sha256(config_path),
        "heldout_freeze": {
            "manifest_file_sha256": _sha256(manifest_path),
            "corpus_content_sha256": manifest["corpus_content_sha256"],
            "domain_content_sha256": manifest["domain_content_sha256"],
            "case_count": manifest["case_count"],
            "outcomes_consulted": False,
        },
        "families": [_family_record(family) for family in OrderedFamily],
        "source_uuru_control": _source_uuru_record(repo_root),
        "negative_controls": {
            "wrong_universal_order_required_nonzero_residual": True,
            "physical_rank_loss_regression": "fast_rank_4_body_rank_18",
            "s_chart_seam_regression": "coordinate_gauge_detected_body_rank_20",
        },
        "scope": {
            "provenance": "mechanism_explorer_only",
            "accepted_for_reconstruction": False,
            "workspace_equivalence": False,
            "claim": "equation_path_and_local_regular_rank_validation_only",
        },
    }
    _reject_nonfinite(payload)
    return payload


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
        raise FileExistsError(f"refusing to overwrite differing audit: {path}")
    path.write_text(text, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo_root = args.repo_root.resolve()
    output = args.out if args.out.is_absolute() else repo_root / args.out
    payload = build_audit(repo_root, str(args.code_commit))
    _write_absent_or_identical(output, payload)
    print(json.dumps({"out": str(output), "family_count": 6}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
