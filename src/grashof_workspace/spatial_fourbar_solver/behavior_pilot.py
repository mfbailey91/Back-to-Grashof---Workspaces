"""Reproducible SF4-05 behavior pilot over frozen non-held-out cases.

The report deliberately keeps one numerical component record per discovered
pilot trace.  It never treats that trace as a globally complete component list,
and it does not use the frozen held-out outcomes.  Both designated axes are
always built from the same audited trace through :mod:`behavior`.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import cast

import numpy as np

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily

from .behavior import (
    AxisBehaviorRecord,
    ComponentBehaviorRecord,
    aggregate_specimen_behavior,
    build_component_behavior,
    verify_component_behavior,
)
from .constraints import FastLoopProblem, IndependentBodyProblem
from .continuation import (
    RefinementEvidence,
    SF4ComponentTrace,
    SF4ContinuationSettings,
    TerminationReason,
    run_refinement_schedule,
    trace_component,
)
from .corpus import CorpusSplit, generate_regular_case
from .provenance import source_tree_identity

PILOT_ID = "sf4-05-behavior-pilot-v1"
SCHEMA_VERSION = "sf4_behavior_pilot_report_v1"
PROGRAM_SEED = 20261208


def build_behavior_pilot_report(
    repo_root: Path,
    code_commit: str,
    *,
    cases_per_family: int = 2,
    refinement_case_indices: Sequence[int] = (0,),
) -> dict[str, object]:
    """Run the bounded pilot and return conservative per-axis behavior evidence."""

    _validate_commit(code_commit)
    if cases_per_family <= 0 or cases_per_family > 2:
        raise ValueError("the frozen behavior pilot allocation is one or two cases per family")
    selected_refinements = tuple(sorted({int(value) for value in refinement_case_indices}))
    if any(value < 0 or value >= cases_per_family for value in selected_refinements):
        raise ValueError("refinement case indices must be inside the selected pilot allocation")

    root = repo_root.resolve()
    solver_config_path = root / "configs/sf4/solver_v1.json"
    heldout_path = root / "configs/sf4/corpus_v1/heldout_manifest.json"
    solver_config = _load_object(solver_config_path)
    heldout = _load_object(heldout_path)
    solver_config_sha256 = _sha256_path(solver_config_path)
    settings = SF4ContinuationSettings.from_solver_config(solver_config)

    cases: list[dict[str, object]] = []
    records_by_family: dict[OrderedFamily, list[ComponentBehaviorRecord]] = {
        family: [] for family in OrderedFamily
    }
    for family in OrderedFamily:
        for case_index in range(cases_per_family):
            case = generate_regular_case(family, CorpusSplit.PILOT, case_index)
            problem = FastLoopProblem(case.geometry)
            independent = IndependentBodyProblem(case.geometry)
            direct = trace_component(problem, independent, np.zeros(7), settings)
            source, source_kind = _select_behavior_trace(
                problem,
                independent,
                direct,
                settings,
            )
            refinement: RefinementEvidence | None = None
            if case_index in selected_refinements:
                refinement = run_refinement_schedule(
                    problem,
                    independent,
                    np.zeros(7),
                    source.settings,
                )
            record = build_component_behavior(
                problem,
                source,
                solver_config_sha256=solver_config_sha256,
                component_id=f"{case.case_id}:observed-component-000",
                refinement=refinement,
            )
            verification = verify_component_behavior(
                record,
                expected_geometry_sha256=case.geometry.geometry_sha256,
                expected_solver_config_sha256=solver_config_sha256,
            )
            if not verification.valid:
                raise AssertionError(
                    f"behavior verification failed for {case.case_id}: {verification.errors}"
                )
            summary = aggregate_specimen_behavior(
                case.geometry.geometry_sha256,
                (record,),
            )
            records_by_family[family].append(record)
            cases.append(
                {
                    "case_id": case.case_id,
                    "family": family.value,
                    "case_index": case_index,
                    "split": case.split.value,
                    "candidate_seed": case.seed,
                    "geometry_sha256": case.geometry.geometry_sha256,
                    "intrinsic_sha256": case.geometry.intrinsic_sha256,
                    "domain_sha256": case.domain_sha256,
                    "source_trace_kind": source_kind,
                    "source_trace_returned": source.returned,
                    "source_terminations": [ray.termination.value for ray in source.rays],
                    "refinement_attempted": refinement is not None,
                    "component_behavior": record.to_json_dict(),
                    "specimen_summary": summary.to_json_dict(),
                    "globally_accounted_component_count": False,
                }
            )

    family_axis_denominators = [
        _family_axis_summary(family, records_by_family[family], cases_per_family)
        for family in OrderedFamily
    ]
    report: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "pilot_id": PILOT_ID,
        "recorded_date": "2026-12-08",
        "task": "SF4-05",
        "program_status": "NUMERICAL_BEHAVIOR_WITH_GLOBAL_CERTIFICATION_PENDING",
        "identity": {
            "code_commit": code_commit,
            "source_tree": source_tree_identity(root, code_commit),
            "solver_config_sha256": solver_config_sha256,
            "heldout_manifest_file_sha256": _sha256_path(heldout_path),
            "heldout_corpus_content_sha256": heldout["corpus_content_sha256"],
            "heldout_domain_content_sha256": heldout["domain_content_sha256"],
        },
        "selection": {
            "program_seed": PROGRAM_SEED,
            "input_split": CorpusSplit.PILOT.value,
            "families": [family.value for family in OrderedFamily],
            "cases_per_family": cases_per_family,
            "specimens_attempted": len(cases),
            "axis_records_attempted": 2 * len(cases),
            "refinement_case_indices_per_family": list(selected_refinements),
            "refinement_specimens_attempted": 6 * len(selected_refinements),
            "all_attempts_retained": True,
            "heldout_outcomes_consulted": False,
        },
        "settings": _settings_payload(settings),
        "family_axis_denominators": family_axis_denominators,
        "cases": cases,
        "observed": {
            "specimens_with_returned_cycle_behavior_scope": sum(
                _case_has_returned_cycle_scope(item) for item in cases
            ),
            "specimens_with_local_trace_only_behavior_scope": sum(
                not _case_has_returned_cycle_scope(item) for item in cases
            ),
            "globally_accounted_specimens": 0,
            "certified_behavior_specimens": 0,
        },
        "reproduction": {
            "command": (
                "PYTHONPATH=src python scripts/write_sf4_behavior_pilot.py "
                f"--repo-root . --code-commit {code_commit} "
                "--out results/spatial_fourbar/sf4/behavior_pilot.json"
            ),
        },
        "remaining_obligations": [
            "Map numerical traces to a globally certified component graph from SF4-04.",
            "Validate full-cycle derivative and inter-sample image bounds before certified behavior claims.",
            "Carry designated-axis tangents through reduced S-overlap traces before promoting those recovered cycles to behavior-cycle evidence.",
            "Retain UNKNOWN rather than infer a negative specimen-wide claim from an incomplete component list.",
        ],
        "scope": {
            "provenance": "mechanism_explorer_only",
            "accepted_for_reconstruction": False,
            "component_completeness_claimed": False,
            "certified_behavior_claimed": False,
            "both_axes_derived_from_same_trace": True,
        },
    }
    _reject_nonfinite(report)
    return report


def write_report(path: Path, payload: Mapping[str, object]) -> None:
    """Write the deterministic report without replacing differing evidence."""

    text = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise FileExistsError(f"refusing to overwrite differing behavior pilot: {path}")
    path.write_text(text, encoding="utf-8")


def _select_behavior_trace(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    direct: SF4ComponentTrace,
    settings: SF4ContinuationSettings,
) -> tuple[SF4ComponentTrace, str]:
    if direct.returned:
        return direct, "direct_sf4_continuation"
    if any(ray.termination is TerminationReason.RAY_BUDGET for ray in direct.rays):
        extended = trace_component(
            problem,
            independent,
            np.zeros(7),
            replace(
                settings,
                maximum_steps_per_ray=max(768, 2 * settings.maximum_steps_per_ray),
            ),
        )
        if extended.returned:
            return extended, "extended_budget_sf4_continuation"
    return direct, "direct_local_sf4_continuation"


def _family_axis_summary(
    family: OrderedFamily,
    records: list[ComponentBehaviorRecord],
    denominator: int,
) -> dict[str, object]:
    if len(records) != denominator:
        raise AssertionError(f"{family.value} behavior denominator mismatch")
    axes = []
    for axis_index, axis_name in enumerate(("a", "b")):
        axis_records = tuple(record.axes[axis_index] for record in records)
        axes.append(
            {
                "axis": axis_name,
                "attempted": len(axis_records),
                "denominator": denominator,
                "evidence_scopes": _counts(item.evidence_scope.value for item in axis_records),
                "covers_full_circle": _claim_counts(
                    axis_records,
                    "covers_full_circle",
                ),
                "local_driveable": _claim_counts(axis_records, "local_driveable"),
                "monotone_driveable": _claim_counts(
                    axis_records,
                    "monotone_driveable",
                ),
                "joint_limit_admissible": _claim_counts(
                    axis_records,
                    "joint_limit_admissible",
                ),
                "winding_status": _counts(item.winding.status.value for item in axis_records),
                "covering_degree_status": _counts(
                    item.input_covering_degree.status.value for item in axis_records
                ),
                "refinement_attempted": sum(item.refinement is not None for item in axis_records),
            }
        )
    return {
        "family": family.value,
        "specimens_attempted": len(records),
        "specimen_denominator": denominator,
        "globally_accounted_specimens": 0,
        "axes": axes,
    }


def _claim_counts(
    records: tuple[AxisBehaviorRecord, ...],
    field: str,
) -> dict[str, int]:
    values = []
    for record in records:
        claim = getattr(record, field)
        values.append(str(claim.verdict.value))
    return _counts(values, expected=("TRUE", "FALSE", "UNKNOWN", "NOT_APPLICABLE"))


def _counts(
    values: Iterable[str],
    *,
    expected: tuple[str, ...] = (),
) -> dict[str, int]:
    counter = Counter(str(value) for value in values)
    return {key: counter.get(key, 0) for key in (*expected, *sorted(counter))}


def _case_has_returned_cycle_scope(value: Mapping[str, object]) -> bool:
    component = cast(Mapping[str, object], value["component_behavior"])
    axes = cast(Sequence[object], component["axes"])
    scopes = {cast(Mapping[str, object], item)["evidence_scope"] for item in axes}
    return scopes == {"RETURNED_CYCLE_NUMERICAL"}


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
    }


def _sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_object(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"expected JSON object: {path}")
    return {str(key): item for key, item in value.items()}


def _validate_commit(value: str) -> None:
    if len(value) != 40 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError("code_commit must be a lowercase 40-character Git SHA")


def _reject_nonfinite(value: object, *, path: str = "$") -> None:
    if isinstance(value, float) and not np.isfinite(value):
        raise ValueError(f"{path} contains a non-finite metric")
    if isinstance(value, Mapping):
        for key, item in value.items():
            _reject_nonfinite(item, path=f"{path}.{key}")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, item in enumerate(value):
            _reject_nonfinite(item, path=f"{path}[{index}]")


__all__ = ["PILOT_ID", "SCHEMA_VERSION", "build_behavior_pilot_report", "write_report"]
