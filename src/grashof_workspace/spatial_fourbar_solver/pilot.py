"""Reproducible SF4 continuation pilot and recovery evidence."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import time
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily

from .constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
    joint_motion_rotation,
)
from .continuation import (
    SF4ComponentTrace,
    SF4ContinuationSettings,
    compare_trace_overlap,
    retrace_from_point,
    run_refinement_schedule,
    trace_component,
    verify_reversal_overlap,
)
from .corpus import CorpusCase, CorpusSplit, generate_regular_case
from .derivatives import rank_summary
from .geometry import compose, make_planted_reference
from .models import RigidTransform, SpatialFourBarGeometry
from .provenance import source_tree_identity
from .reduced_recovery import (
    ReducedRecoverySettings,
    ReducedRecoveryTrace,
    trace_spherical_center_component,
)


@dataclass(frozen=True, slots=True)
class PilotCaseRun:
    case: CorpusCase
    direct_trace: SF4ComponentTrace
    direct_wall_seconds: float
    budget_recovery: SF4ComponentTrace | None
    budget_recovery_wall_seconds: float | None
    reduced_recovery: ReducedRecoveryTrace | None
    recovery_wall_seconds: float | None

    @property
    def resolved_cycle(self) -> bool:
        if self.direct_trace.returned:
            return True
        if self.budget_recovery is not None and self.budget_recovery.returned:
            return True
        return self.reduced_recovery is not None and self.reduced_recovery.returned

    def animation_coordinates(self) -> tuple[tuple[float, ...], ...]:
        if self.reduced_recovery is not None and self.reduced_recovery.returned:
            return tuple(point.full_coordinates for point in self.reduced_recovery.rays[0].points)
        if self.budget_recovery is not None and self.budget_recovery.returned:
            ray = next(item for item in self.budget_recovery.rays if item.returned)
            return tuple(point.coordinates for point in ray.points)
        ray = next(
            (item for item in self.direct_trace.rays if item.returned),
            self.direct_trace.rays[0],
        )
        return tuple(point.coordinates for point in ray.points)


@dataclass(frozen=True, slots=True)
class PilotSuite:
    cases: tuple[PilotCaseRun, ...]
    recovery_controls: tuple[dict[str, object], ...]
    deep_controls: tuple[dict[str, object], ...]
    settings: SF4ContinuationSettings

    def report(self, repo_root: Path, code_commit: str) -> dict[str, object]:
        _validate_commit(code_commit)
        root = repo_root.resolve()
        config_path = root / "configs/sf4/solver_v1.json"
        heldout_path = root / "configs/sf4/corpus_v1/heldout_manifest.json"
        heldout = _load_object(heldout_path)
        by_family: list[dict[str, object]] = []
        for family in OrderedFamily:
            runs = tuple(item for item in self.cases if item.case.family is family)
            by_family.append(
                {
                    "family": family.value,
                    "attempted": len(runs),
                    "nontrivial_both_rays": sum(
                        all(len(ray.points) > 1 for ray in item.direct_trace.rays)
                        for item in runs
                    ),
                    "direct_both_rays_returned": sum(
                        all(ray.returned for ray in item.direct_trace.rays)
                        for item in runs
                    ),
                    "direct_verified_cycle": sum(
                        item.direct_trace.returned for item in runs
                    ),
                    "resolved_cycle_after_recovery": sum(
                        item.resolved_cycle for item in runs
                    ),
                    "unresolved": sum(not item.resolved_cycle for item in runs),
                }
            )
        payload: dict[str, object] = {
            "schema_version": "sf4_continuation_pilot_v1",
            "task": "SF4-03",
            "code_commit": code_commit,
            "source_tree": source_tree_identity(root, code_commit),
            "solver_config_sha256": _sha256(config_path),
            "program_seed": 20261208,
            "input_split": CorpusSplit.PILOT.value,
            "heldout_freeze": {
                "manifest_file_sha256": _sha256(heldout_path),
                "corpus_content_sha256": heldout["corpus_content_sha256"],
                "outcomes_consulted": False,
            },
            "environment": {
                "python": platform.python_version(),
                "numpy": np.__version__,
            },
            "settings": _settings_payload(self.settings),
            "family_denominators": by_family,
            "cases": [_case_payload(item) for item in self.cases],
            "recovery_controls": list(self.recovery_controls),
            "deep_controls": list(self.deep_controls),
            "scope": {
                "evidence": "local_trace_or_verified_returned_cycle",
                "component_completeness_claimed": False,
                "global_assembly_completeness_claimed": False,
                "provenance": "mechanism_explorer_only",
                "accepted_for_reconstruction": False,
            },
        }
        _reject_nonfinite(payload)
        return payload


def run_pilot_suite(
    repo_root: Path,
    *,
    cases_per_family: int = 2,
    include_deep_controls: bool = False,
    settings: SF4ContinuationSettings | None = None,
) -> PilotSuite:
    if cases_per_family <= 0 or cases_per_family > 2:
        raise ValueError("the frozen pilot allocation is one or two cases per family")
    root = repo_root.resolve()
    policy = settings or SF4ContinuationSettings.from_solver_config(
        _load_object(root / "configs/sf4/solver_v1.json")
    )
    runs: list[PilotCaseRun] = []
    for family in OrderedFamily:
        for case_index in range(cases_per_family):
            case = generate_regular_case(family, CorpusSplit.PILOT, case_index)
            fast = FastLoopProblem(case.geometry)
            independent = IndependentBodyProblem(case.geometry)
            start = time.perf_counter()
            direct = trace_component(fast, independent, np.zeros(7), policy)
            direct_seconds = time.perf_counter() - start
            budget_recovery: SF4ComponentTrace | None = None
            budget_recovery_seconds: float | None = None
            if (
                not all(ray.returned for ray in direct.rays)
                and any(ray.termination.value == "RAY_BUDGET" for ray in direct.rays)
            ):
                start = time.perf_counter()
                budget_recovery = trace_component(
                    fast,
                    independent,
                    np.zeros(7),
                    replace(
                        policy,
                        maximum_steps_per_ray=max(
                            768,
                            2 * policy.maximum_steps_per_ray,
                        ),
                    ),
                )
                budget_recovery_seconds = time.perf_counter() - start
            needs_recovery = any(
                ray.termination.value == "CHART_TRANSITION_REQUIRED"
                for ray in direct.rays
            )
            recovery: ReducedRecoveryTrace | None = None
            recovery_seconds: float | None = None
            if needs_recovery and any(
                joint.kind is JointKind.S for joint in case.geometry.joints
            ):
                start = time.perf_counter()
                recovery = trace_spherical_center_component(
                    case.geometry,
                    np.zeros(7),
                )
                recovery_seconds = time.perf_counter() - start
            runs.append(
                PilotCaseRun(
                    case=case,
                    direct_trace=direct,
                    direct_wall_seconds=direct_seconds,
                    budget_recovery=budget_recovery,
                    budget_recovery_wall_seconds=budget_recovery_seconds,
                    reduced_recovery=recovery,
                    recovery_wall_seconds=recovery_seconds,
                )
            )
    recovery_controls = _run_recovery_controls(policy)
    deep_controls = (
        tuple(_run_deep_control(item, policy) for item in runs if item.case.case_index == 0)
        if include_deep_controls
        else ()
    )
    return PilotSuite(
        cases=tuple(runs),
        recovery_controls=recovery_controls,
        deep_controls=deep_controls,
        settings=policy,
    )


def _run_recovery_controls(
    settings: SF4ContinuationSettings,
) -> tuple[dict[str, object], ...]:
    records: list[dict[str, object]] = []
    uruu = make_planted_reference(OrderedFamily.URUU).geometry
    fast = FastLoopProblem(uruu)
    independent = IndependentBodyProblem(uruu)
    baseline = trace_component(fast, independent, np.zeros(7), settings)
    extended = trace_component(
        fast,
        independent,
        np.zeros(7),
        replace(settings, maximum_steps_per_ray=max(768, settings.maximum_steps_per_ray)),
    )
    records.append(
        {
            "control_id": "canonical_uruu_budget_recovery",
            "family": OrderedFamily.URUU.value,
            "demonstrated_failure": [ray.termination.value for ray in baseline.rays],
            "recovery": "increase ray budget from 512 to 768 without changing tolerances",
            "recovered_terminations": [ray.termination.value for ray in extended.rays],
            "both_rays_returned": all(ray.returned for ray in extended.rays),
            "baseline_point_counts": [len(ray.points) for ray in baseline.rays],
            "recovered_point_counts": [len(ray.points) for ray in extended.rays],
        }
    )
    for family in (OrderedFamily.USRR, OrderedFamily.URSR, OrderedFamily.URRS):
        geometry = make_planted_reference(family).geometry
        direct = trace_component(
            FastLoopProblem(geometry),
            IndependentBodyProblem(geometry),
            np.zeros(7),
            settings,
        )
        demonstrated_seam_stop = any(
            ray.termination.value == "CHART_TRANSITION_REQUIRED" for ray in direct.rays
        )
        reduced = trace_spherical_center_component(geometry, np.zeros(7))
        records.append(
            {
                "control_id": f"canonical_{family.value.lower()}_s_overlap_recovery",
                "family": family.value,
                "demonstrated_failure": [ray.termination.value for ray in direct.rays],
                "demonstrated_seam_stop": demonstrated_seam_stop,
                "physical_endpoint": False if demonstrated_seam_stop else None,
                "recovery": "reduced spherical-center overlap chart with full-equation lift",
                "recovered_terminations": [ray.termination.value for ray in reduced.rays],
                "both_rays_returned": reduced.returned,
                "near_seam_point_counts": [
                    ray.near_seam_point_count for ray in reduced.rays
                ],
                "maximum_fast_residual_norm": max(
                    point.fast_residual_norm
                    for ray in reduced.rays
                    for point in ray.points
                ),
                "maximum_independent_residual_norm": max(
                    point.independent_residual_norm
                    for ray in reduced.rays
                    for point in ray.points
                ),
            }
        )
        seam_geometry, seam_seed = _exact_s_seam_fixture(family)
        seam_independent = IndependentBodyProblem(seam_geometry)
        seam_pose_vector = seam_independent.pose_vector_from_coordinates(seam_seed)
        seam_rank = rank_summary(
            seam_independent.jacobian(seam_pose_vector, step=1e-6)
        ).rank
        seam_trace = trace_spherical_center_component(
            seam_geometry,
            seam_seed,
            ReducedRecoverySettings(maximum_steps_per_ray=12),
        )
        records.append(
            {
                "control_id": f"exact_{family.value.lower()}_s_seam_overlap",
                "family": family.value,
                "fixture": "S attachment composed with Ry(pi/2); seed pitch pi/2",
                "independent_body_rank": seam_rank,
                "physical_rank_regular": seam_rank == 20,
                "terminations": [ray.termination.value for ray in seam_trace.rays],
                "point_counts": [len(ray.points) for ray in seam_trace.rays],
                "accepted_arclengths": [
                    ray.accepted_arclength for ray in seam_trace.rays
                ],
                "near_seam_point_counts": [
                    ray.near_seam_point_count for ray in seam_trace.rays
                ],
                "treated_as_physical_endpoint": False,
                "maximum_fast_residual_norm": max(
                    point.fast_residual_norm
                    for ray in seam_trace.rays
                    for point in ray.points
                ),
                "maximum_independent_residual_norm": max(
                    point.independent_residual_norm
                    for ray in seam_trace.rays
                    for point in ray.points
                ),
            }
        )
    return tuple(records)


def _exact_s_seam_fixture(
    family: OrderedFamily,
) -> tuple[SpatialFourBarGeometry, np.ndarray]:
    geometry = make_planted_reference(family).geometry
    joint_index = next(
        index
        for index, joint in enumerate(geometry.joints)
        if joint.kind is JointKind.S
    )
    joint = geometry.joints[joint_index]
    rotation = joint_motion_rotation(
        JointKind.S,
        np.asarray((0.0, math.pi / 2.0, 0.0), dtype=float),
    )
    motion = RigidTransform(
        rotation=tuple(
            tuple(float(value) for value in row) for row in rotation
        ),  # type: ignore[arg-type]
        translation=(0.0, 0.0, 0.0),
    )
    joints = list(geometry.joints)
    joints[joint_index] = replace(
        joint,
        attachment_b=compose(joint.attachment_b, motion),
    )
    modified = replace(
        geometry,
        geometry_id=f"{geometry.geometry_id}_exact_s_seam",
        joints=(joints[0], joints[1], joints[2], joints[3]),
    )
    seed = np.zeros(7, dtype=float)
    start = sum(len(item.coordinates) for item in modified.joints[:joint_index])
    seed[start + 1] = math.pi / 2.0
    return modified, seed


def _run_deep_control(
    run: PilotCaseRun,
    settings: SF4ContinuationSettings,
) -> dict[str, object]:
    fast = FastLoopProblem(run.case.geometry)
    independent = IndependentBodyProblem(run.case.geometry)
    reversal = verify_reversal_overlap(fast, run.direct_trace, tolerance=0.1)
    positive = run.direct_trace.rays[0]
    point_index = min(max(1, len(positive.points) // 3), len(positive.points) - 1)
    reseeded = retrace_from_point(
        fast,
        independent,
        run.direct_trace,
        ray_index=0,
        point_index=point_index,
        settings=settings,
    )
    reseed_overlap = compare_trace_overlap(
        fast,
        run.direct_trace,
        reseeded,
        tolerance=0.1,
    )
    refinement = run_refinement_schedule(
        fast,
        independent,
        np.zeros(7),
        settings,
    )
    return {
        "case_id": run.case.case_id,
        "family": run.case.family.value,
        "reversal_overlap": _overlap_payload(reversal),
        "reseed_point_index": point_index,
        "reseed_overlap": _overlap_payload(reseed_overlap),
        "refinement_divisors": list(refinement.divisors),
        "refinement_return_labels": [trace.returned for trace in refinement.traces],
        "refinement_termination_labels": [
            [ray.termination.value for ray in trace.rays]
            for trace in refinement.traces
        ],
        "return_labels_stable": refinement.return_labels_stable,
        "termination_labels_stable": refinement.termination_labels_stable,
    }


def _case_payload(run: PilotCaseRun) -> dict[str, object]:
    return {
        "case_id": run.case.case_id,
        "family": run.case.family.value,
        "split": run.case.split.value,
        "case_index": run.case.case_index,
        "candidate_seed": run.case.seed,
        "geometry_sha256": run.case.geometry.geometry_sha256,
        "intrinsic_sha256": run.case.geometry.intrinsic_sha256,
        "domain_sha256": run.case.domain_sha256,
        "direct_wall_seconds": run.direct_wall_seconds,
        "direct": _direct_trace_payload(run.direct_trace),
        "budget_recovery_wall_seconds": run.budget_recovery_wall_seconds,
        "budget_recovery": (
            None
            if run.budget_recovery is None
            else _direct_trace_payload(run.budget_recovery)
        ),
        "recovery_wall_seconds": run.recovery_wall_seconds,
        "reduced_s_overlap_recovery": (
            None
            if run.reduced_recovery is None
            else _reduced_trace_payload(run.reduced_recovery)
        ),
        "resolved_cycle": run.resolved_cycle,
    }


def _direct_trace_payload(trace: SF4ComponentTrace) -> dict[str, object]:
    return {
        "seed_status": trace.seed.status.value,
        "seed_initial_residual_norm": trace.seed.initial_residual_norm,
        "seed_final_residual_norm": trace.seed.final_residual_norm,
        "both_rays_retained": len(trace.rays) == 2,
        "both_rays_returned": all(ray.returned for ray in trace.rays),
        "rays": [_direct_ray_payload(ray) for ray in trace.rays],
    }


def _direct_ray_payload(ray: object) -> dict[str, object]:
    from .continuation import SF4RayTrace

    if not isinstance(ray, SF4RayTrace):
        raise TypeError("expected SF4RayTrace")
    rejection_counts = Counter(item.reason for item in ray.rejections)
    return {
        "direction": ray.direction,
        "termination": ray.termination.value,
        "returned": ray.returned,
        "point_count": len(ray.points),
        "accepted_arclength": ray.accepted_arclength,
        "start_coordinates": list(ray.points[0].coordinates) if ray.points else None,
        "end_coordinates": list(ray.points[-1].coordinates) if ray.points else None,
        "maximum_fast_residual_norm": max(
            (point.fast_residual_norm for point in ray.points), default=None
        ),
        "maximum_independent_residual_norm": max(
            (point.independent_audit.residual_norm for point in ray.points), default=None
        ),
        "maximum_independent_translation": max(
            (
                point.independent_audit.maximum_normalized_translation_error
                for point in ray.points
            ),
            default=None,
        ),
        "maximum_independent_angular_error": max(
            (
                point.independent_audit.maximum_angular_constraint_error
                for point in ray.points
            ),
            default=None,
        ),
        "rejection_reason_counts": dict(sorted(rejection_counts.items())),
        "events": [
            {
                "kind": event.kind.value,
                "arclength": event.arclength,
                "coordinates": list(event.coordinates),
                "details": dict(event.details),
            }
            for event in ray.events
        ],
    }


def _reduced_trace_payload(trace: ReducedRecoveryTrace) -> dict[str, object]:
    return {
        "problem_id": trace.problem_id,
        "both_rays_retained": len(trace.rays) == 2,
        "both_rays_returned": trace.returned,
        "settings": {
            "step_size": trace.settings.step_size,
            "maximum_steps_per_ray": trace.settings.maximum_steps_per_ray,
            "return_physical_tolerance": trace.settings.return_physical_tolerance,
            "return_tangent_dot_minimum": trace.settings.return_tangent_dot_minimum,
        },
        "rays": [
            {
                "direction": ray.direction,
                "termination": ray.termination.value,
                "returned": ray.returned,
                "point_count": len(ray.points),
                "accepted_arclength": ray.accepted_arclength,
                "near_s_chart_seam_point_count": ray.near_seam_point_count,
                "maximum_fast_residual_norm": max(
                    point.fast_residual_norm for point in ray.points
                ),
                "maximum_independent_residual_norm": max(
                    point.independent_residual_norm for point in ray.points
                ),
                "maximum_orientation_reconstruction_error_rad": max(
                    point.orientation_reconstruction_error_rad for point in ray.points
                ),
                "return_physical_distance": ray.return_physical_distance,
                "return_tangent_dot": ray.return_tangent_dot,
                "return_section_residual": ray.return_section_residual,
                "physical_limit_coordinate": ray.physical_limit_coordinate,
                "physical_limit_boundary": ray.physical_limit_boundary,
                "rejection_reason_counts": dict(ray.rejection_reason_counts),
            }
            for ray in trace.rays
        ],
    }


def _overlap_payload(value: object) -> dict[str, object]:
    from .continuation import OverlapEvidence

    if not isinstance(value, OverlapEvidence):
        raise TypeError("expected OverlapEvidence")
    return {
        "left_point_count": value.left_point_count,
        "right_point_count": value.right_point_count,
        "left_covered_fraction": value.left_covered_fraction,
        "right_covered_fraction": value.right_covered_fraction,
        "tolerance": value.tolerance,
        "mutually_recovered": value.mutually_recovered,
    }


def _settings_payload(settings: SF4ContinuationSettings) -> dict[str, object]:
    return {
        "initial_step": settings.initial_step,
        "minimum_step": settings.minimum_step,
        "maximum_step": settings.maximum_step,
        "maximum_steps_per_ray": settings.maximum_steps_per_ray,
        "corrector_residual_tolerance": settings.corrector_residual_tolerance,
        "independent_translation_tolerance": settings.independent_translation_tolerance,
        "independent_angular_tolerance": settings.independent_angular_tolerance,
        "physical_return_tolerance": settings.physical_return_tolerance,
        "return_minimum_arclength": settings.return_minimum_arclength,
        "return_minimum_abs_tangent_dot": settings.return_minimum_abs_tangent_dot,
        "require_section_crossing": settings.require_section_crossing,
    }


def write_report(path: Path, payload: dict[str, object]) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise FileExistsError(f"refusing to overwrite differing pilot report: {path}")
    path.write_text(text, encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_object(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"expected a JSON object: {path}")
    return {str(key): item for key, item in value.items()}


def _validate_commit(value: str) -> None:
    if len(value) != 40 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError("code commit must be a lowercase 40-character Git SHA")


def _reject_nonfinite(value: object, *, path: str = "$") -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{path} contains a non-finite value")
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_nonfinite(item, path=f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_nonfinite(item, path=f"{path}[{index}]")


__all__ = [
    "PilotCaseRun",
    "PilotSuite",
    "run_pilot_suite",
    "write_report",
]
