"""Atomic, content-bound production checkpoints for the SF4-03 pilot.

The checkpoints contain inspectable JSON only.  Case checkpoints retain the
compact scientific report fragment and the solved coordinates needed for
animation; process timings are deliberately excluded from scientific identity.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Protocol, cast

import numpy as np
from PIL import Image

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily

from .constraints import FastLoopProblem, IndependentBodyProblem
from .continuation import SF4ComponentTrace, SF4ContinuationSettings, trace_component
from .corpus import PROGRAM_SEED, CorpusCase, CorpusSplit, generate_regular_case
from .models import SpatialFourBarGeometry
from .pilot import (
    ContinuationEvidencePolicy,
    PilotCaseRun,
    _case_payload,
    _load_evidence_policy,
    _run_deep_control,
    _run_recovery_controls,
    _settings_payload,
)
from .provenance import source_tree_identity
from .reduced_recovery import ReducedRecoveryTrace, trace_spherical_center_component
from .render import render_motion_gif, render_provenance

CHECKPOINT_SCHEMA_VERSION = "sf4_continuation_checkpoint_v1"
REPORT_SCHEMA_VERSION = "sf4_continuation_pilot_v1"
ANIMATION_SIDECAR_SCHEMA_VERSION = "sf4_animation_resume_v1"

_PRODUCER_ENTRY_FILES = (
    "scripts/write_sf4_continuation_pilot.py",
)
_PRODUCER_SOURCE_DIRECTORIES = (
    "src/grashof_workspace/spatial_fourbar_solver",
    "src/grashof_workspace/spatial_experiments",
    "src/grashof_workspace/spatial4bar_explorer",
)
_WALL_TIME_KEYS = (
    "direct_wall_seconds",
    "budget_recovery_wall_seconds",
    "recovery_wall_seconds",
)

CaseRunner = Callable[[CorpusCase, SF4ContinuationSettings], PilotCaseRun]
DeepRunner = Callable[
    [PilotCaseRun, SF4ContinuationSettings, ContinuationEvidencePolicy],
    dict[str, object],
]
RecoveryRunner = Callable[[SF4ContinuationSettings], tuple[dict[str, object], ...]]


class AnimationRenderer(Protocol):
    def __call__(
        self,
        geometry: SpatialFourBarGeometry,
        coordinates: tuple[tuple[float, ...], ...],
        output: Path,
        *,
        maximum_frames: int,
        fps: int,
        dpi: int,
        label: str | None = None,
    ) -> Path: ...


class StalePilotCheckpointError(ValueError):
    """Raised when a checkpoint or resumable artifact fails identity checks."""


@dataclass(frozen=True, slots=True)
class PilotCaseEvidence:
    case: CorpusCase
    report_fragment: dict[str, object]
    animation_coordinates: tuple[tuple[float, ...], ...]
    animation_source: str
    checkpoint_payload_sha256: str


@dataclass(frozen=True, slots=True)
class ResumablePilotEvidence:
    cases: tuple[PilotCaseEvidence, ...]
    recovery_controls: tuple[dict[str, object], ...]
    deep_controls: tuple[dict[str, object], ...]
    settings: SF4ContinuationSettings
    evidence_policy: ContinuationEvidencePolicy
    run_identity: dict[str, object]
    source_tree: dict[str, object]
    checkpoint_dir: Path
    recovery_checkpoint_payload_sha256: str
    deep_checkpoint_payload_sha256: tuple[tuple[str, str], ...]


def _execute_case(
    case: CorpusCase,
    settings: SF4ContinuationSettings,
) -> PilotCaseRun:
    """Execute one frozen pilot case without recording nondeterministic timings."""

    fast = FastLoopProblem(case.geometry)
    independent = IndependentBodyProblem(case.geometry)
    direct = trace_component(fast, independent, np.zeros(7), settings)
    budget_recovery: SF4ComponentTrace | None = None
    if (
        not all(ray.returned for ray in direct.rays)
        and any(ray.termination.value == "RAY_BUDGET" for ray in direct.rays)
    ):
        budget_recovery = trace_component(
            fast,
            independent,
            np.zeros(7),
            replace(
                settings,
                maximum_steps_per_ray=max(768, 2 * settings.maximum_steps_per_ray),
            ),
        )
    reduced_recovery: ReducedRecoveryTrace | None = None
    needs_overlap = any(
        ray.termination.value == "CHART_TRANSITION_REQUIRED" for ray in direct.rays
    )
    if needs_overlap and any(joint.kind is JointKind.S for joint in case.geometry.joints):
        reduced_recovery = trace_spherical_center_component(case.geometry, np.zeros(7))
    return PilotCaseRun(
        case=case,
        direct_trace=direct,
        direct_wall_seconds=0.0,
        budget_recovery=budget_recovery,
        budget_recovery_wall_seconds=None,
        reduced_recovery=reduced_recovery,
        recovery_wall_seconds=None,
    )


def run_or_resume_pilot(
    repo_root: Path,
    code_commit: str,
    checkpoint_dir: Path,
    *,
    cases_per_family: int = 2,
    include_deep_controls: bool = False,
    settings: SF4ContinuationSettings | None = None,
    case_runner: CaseRunner | None = None,
    deep_runner: DeepRunner | None = None,
    recovery_runner: RecoveryRunner | None = None,
    enforce_source_identity: bool = True,
) -> ResumablePilotEvidence:
    """Execute pending case/control units and resume every validated checkpoint."""

    if cases_per_family <= 0 or cases_per_family > 2:
        raise ValueError("the frozen pilot allocation is one or two cases per family")
    _validate_commit(code_commit)
    root = repo_root.resolve()
    checkpoint_root = checkpoint_dir.resolve()
    live_source_tree = source_tree_identity(root, code_commit)
    if enforce_source_identity and not live_source_tree["head_matches_declared_commit"]:
        raise StalePilotCheckpointError("current HEAD differs from declared code commit")
    solver_config = _load_object(root / "configs/sf4/solver_v1.json")
    policy = settings or SF4ContinuationSettings.from_solver_config(solver_config)
    evidence_policy = _load_evidence_policy(
        root / "configs/sf4/continuation_evidence_v1.json"
    )
    run_identity = _build_run_identity(root, code_commit, policy, evidence_policy)
    manifest_identity = {
        "run_identity_sha256": _canonical_sha256(run_identity),
        "unit_kind": "run_manifest",
    }
    manifest_path = checkpoint_root / "run_manifest.json"
    if manifest_path.exists():
        manifest_payload, _ = _load_checkpoint(
            manifest_path,
            expected_kind="run_manifest",
            expected_identity=manifest_identity,
        )
    else:
        if enforce_source_identity and not live_source_tree[
            "worktree_clean_before_output_write"
        ]:
            raise StalePilotCheckpointError(
                "a new production checkpoint root requires a clean source tree"
            )
        manifest_payload = {
            "run_identity": run_identity,
            "source_tree": live_source_tree,
        }
        _write_checkpoint(
            manifest_path,
            kind="run_manifest",
            identity=manifest_identity,
            payload=manifest_payload,
        )
    if _required_mapping(manifest_payload, "run_identity") != run_identity:
        raise StalePilotCheckpointError("run manifest identity payload does not match")
    source_tree = dict(_required_mapping(manifest_payload, "source_tree"))

    execute_case = case_runner or _execute_case
    execute_deep = deep_runner or _run_deep_control
    execute_recovery = recovery_runner or _run_recovery_controls
    run_identity_sha = _canonical_sha256(run_identity)
    cases: list[PilotCaseEvidence] = []
    live_runs: dict[str, PilotCaseRun] = {}
    for family in OrderedFamily:
        for case_index in range(cases_per_family):
            case = generate_regular_case(family, CorpusSplit.PILOT, case_index)
            identity = _case_checkpoint_identity(run_identity_sha, case)
            path = checkpoint_root / "cases" / f"{case.case_id}.json"
            if path.exists():
                payload, payload_sha = _load_checkpoint(
                    path,
                    expected_kind="case",
                    expected_identity=identity,
                )
            else:
                run = execute_case(case, policy)
                _validate_case_run(case, run)
                payload = _case_checkpoint_payload(run)
                payload_sha = _write_checkpoint(
                    path,
                    kind="case",
                    identity=identity,
                    payload=payload,
                )
                live_runs[case.case_id] = run
            cases.append(_case_evidence(case, payload, payload_sha))

    recovery_identity = {
        "run_identity_sha256": run_identity_sha,
        "unit_kind": "recovery_controls",
    }
    recovery_path = checkpoint_root / "recovery_controls.json"
    if recovery_path.exists():
        recovery_payload, recovery_sha = _load_checkpoint(
            recovery_path,
            expected_kind="recovery_controls",
            expected_identity=recovery_identity,
        )
    else:
        recovery_payload = {"records": list(execute_recovery(policy))}
        recovery_sha = _write_checkpoint(
            recovery_path,
            kind="recovery_controls",
            identity=recovery_identity,
            payload=recovery_payload,
        )
    recovery_controls = _record_tuple(recovery_payload, "records")

    deep_controls: list[dict[str, object]] = []
    deep_hashes: list[tuple[str, str]] = []
    if include_deep_controls:
        for evidence in cases:
            if evidence.case.case_index != 0:
                continue
            deep_identity = {
                "run_identity_sha256": run_identity_sha,
                "unit_kind": "deep_control",
                "case_id": evidence.case.case_id,
                "case_checkpoint_payload_sha256": evidence.checkpoint_payload_sha256,
            }
            deep_path = checkpoint_root / "deep_controls" / f"{evidence.case.case_id}.json"
            if deep_path.exists():
                deep_payload, deep_sha = _load_checkpoint(
                    deep_path,
                    expected_kind="deep_control",
                    expected_identity=deep_identity,
                )
            else:
                deep_run = live_runs.get(evidence.case.case_id)
                if deep_run is None:
                    deep_run = execute_case(evidence.case, policy)
                    _validate_case_run(evidence.case, deep_run)
                    replay_payload_sha = _canonical_sha256(
                        _case_checkpoint_payload(deep_run)
                    )
                    if replay_payload_sha != evidence.checkpoint_payload_sha256:
                        raise StalePilotCheckpointError(
                            "deep-control replay differs from its case checkpoint"
                        )
                record = execute_deep(deep_run, policy, evidence_policy)
                deep_payload = {"record": record}
                deep_sha = _write_checkpoint(
                    deep_path,
                    kind="deep_control",
                    identity=deep_identity,
                    payload=deep_payload,
                )
            deep_controls.append(dict(_required_mapping(deep_payload, "record")))
            deep_hashes.append((evidence.case.case_id, deep_sha))

    return ResumablePilotEvidence(
        cases=tuple(cases),
        recovery_controls=recovery_controls,
        deep_controls=tuple(deep_controls),
        settings=policy,
        evidence_policy=evidence_policy,
        run_identity=run_identity,
        source_tree=source_tree,
        checkpoint_dir=checkpoint_root,
        recovery_checkpoint_payload_sha256=recovery_sha,
        deep_checkpoint_payload_sha256=tuple(deep_hashes),
    )


def build_pilot_report(
    evidence: ResumablePilotEvidence,
    repo_root: Path,
    code_commit: str,
    *,
    reproduction: Mapping[str, object],
) -> dict[str, object]:
    """Build the compact deterministic report from validated checkpoint fragments."""

    _validate_commit(code_commit)
    root = repo_root.resolve()
    if evidence.run_identity.get("code_commit") != code_commit:
        raise StalePilotCheckpointError("report commit differs from checkpoint identity")
    heldout_path = root / "configs/sf4/corpus_v1/heldout_manifest.json"
    heldout = _load_object(heldout_path)
    case_fragments = [dict(item.report_fragment) for item in evidence.cases]
    family_denominators: list[dict[str, object]] = []
    for family in OrderedFamily:
        runs = [item for item in case_fragments if item.get("family") == family.value]
        direct_records = [_required_mapping(item, "direct") for item in runs]
        family_denominators.append(
            {
                "family": family.value,
                "attempted": len(runs),
                "nontrivial_both_rays": sum(
                    all(_required_int(ray, "point_count") > 1 for ray in _ray_records(direct))
                    for direct in direct_records
                ),
                "direct_both_rays_returned": sum(
                    _required_bool(direct, "both_rays_returned") for direct in direct_records
                ),
                "direct_verified_cycle": sum(
                    any(_required_bool(ray, "returned") for ray in _ray_records(direct))
                    for direct in direct_records
                ),
                "resolved_cycle_after_recovery": sum(
                    _required_bool(item, "resolved_cycle") for item in runs
                ),
                "unresolved": sum(
                    not _required_bool(item, "resolved_cycle") for item in runs
                ),
            }
        )
    checkpoint_root = evidence.checkpoint_dir
    payload: dict[str, object] = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "task": "SF4-03",
        "code_commit": code_commit,
        "scientific_identity_sha256": _canonical_sha256(evidence.run_identity),
        "source_tree": dict(evidence.source_tree),
        "solver_config_sha256": evidence.run_identity["solver_config_sha256"],
        "continuation_evidence_config_sha256": evidence.run_identity[
            "continuation_evidence_config_sha256"
        ],
        "continuation_evidence_policy": evidence.evidence_policy.to_json_dict(),
        "program_seed": PROGRAM_SEED,
        "input_split": CorpusSplit.PILOT.value,
        "heldout_freeze": {
            "manifest_file_sha256": _sha256_path(heldout_path),
            "corpus_content_sha256": heldout["corpus_content_sha256"],
            "outcomes_consulted": False,
        },
        "environment": dict(
            _required_mapping(evidence.run_identity, "runtime_environment")
        ),
        "timing_policy": {
            "wall_clock_values_in_scientific_report": False,
            "wall_clock_values_in_checkpoint_identity": False,
        },
        "settings": _settings_payload(evidence.settings),
        "family_denominators": family_denominators,
        "cases": case_fragments,
        "recovery_controls": [dict(item) for item in evidence.recovery_controls],
        "deep_controls": [dict(item) for item in evidence.deep_controls],
        "checkpointing": {
            "schema_version": CHECKPOINT_SCHEMA_VERSION,
            "directory": _display_path(checkpoint_root, root),
            "atomic_replace": True,
            "inspectable_json_only": True,
            "completed_case_checkpoints": len(evidence.cases),
            "case_payload_sha256": {
                item.case.case_id: item.checkpoint_payload_sha256 for item in evidence.cases
            },
            "recovery_controls_payload_sha256": (
                evidence.recovery_checkpoint_payload_sha256
            ),
            "deep_control_payload_sha256": dict(
                evidence.deep_checkpoint_payload_sha256
            ),
        },
        "reproduction": dict(reproduction),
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


def write_deterministic_report(path: Path, payload: Mapping[str, object]) -> None:
    """Atomically write a report, reusing an existing byte-identical artifact."""

    data = _pretty_json_bytes(payload)
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError(f"refusing to overwrite differing pilot report: {path}")
        return
    _atomic_write_bytes(path, data)


def animation_sidecar_path(output: Path) -> Path:
    return output.with_name(f"{output.name}.resume.json")


def animation_partial_path(output: Path) -> Path:
    return output.with_name(f".{output.name}.partial.gif")


def render_resumable_animation(
    evidence: PilotCaseEvidence,
    output: Path,
    repo_root: Path,
    run_identity: Mapping[str, object],
    *,
    maximum_frames: int = 72,
    fps: int = 12,
    dpi: int = 100,
    renderer: AnimationRenderer = render_motion_gif,
) -> dict[str, object]:
    """Render or resume one GIF using a hash-bound PENDING/PREPARED sidecar."""

    root = repo_root.resolve()
    output = output.resolve()
    sidecar = animation_sidecar_path(output)
    partial = animation_partial_path(output)
    provenance = render_provenance(
        maximum_frames=maximum_frames,
        fps=fps,
        dpi=dpi,
    )
    figure_size = provenance.get("figure_size_inches")
    if (
        not isinstance(figure_size, list)
        or len(figure_size) != 2
        or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in figure_size)
    ):
        raise ValueError("render provenance lacks a two-dimensional figure size")
    expected_artifact_contract: dict[str, object] = {
        "frame_count": min(maximum_frames, len(evidence.animation_coordinates)),
        "pixel_size": [
            round(float(figure_size[0]) * dpi),
            round(float(figure_size[1]) * dpi),
        ],
    }
    coordinates_payload = [list(point) for point in evidence.animation_coordinates]
    coordinates_sha = _canonical_sha256(coordinates_payload)
    identity: dict[str, object] = {
        "run_identity_sha256": _canonical_sha256(run_identity),
        "unit_kind": "animation",
        "case_id": evidence.case.case_id,
        "family": evidence.case.family.value,
        "geometry_sha256": evidence.case.geometry.geometry_sha256,
        "case_checkpoint_payload_sha256": evidence.checkpoint_payload_sha256,
        "animation_coordinates_sha256": coordinates_sha,
        "render_provenance": provenance,
        "expected_artifact_contract": expected_artifact_contract,
    }
    if not sidecar.exists():
        if output.exists():
            raise StalePilotCheckpointError(
                f"animation exists without a verified resume sidecar: {output}"
            )
        if partial.exists():
            raise StalePilotCheckpointError(
                f"partial animation exists without a verified resume sidecar: {partial}"
            )
        _write_animation_sidecar(sidecar, identity, state="PENDING", artifact=None)

    sidecar_payload = _load_animation_sidecar(sidecar, identity)
    state = _required_str(sidecar_payload, "state")
    if state == "PENDING":
        if output.exists():
            raise StalePilotCheckpointError(
                "PENDING animation has an output but no prepared content hash"
            )
        if partial.exists():
            try:
                artifact = _gif_artifact(partial)
            except (OSError, ValueError):
                _render_animation_candidate(
                    renderer,
                    evidence,
                    partial,
                    maximum_frames=maximum_frames,
                    fps=fps,
                    dpi=dpi,
                )
                artifact = _gif_artifact(partial)
        else:
            _render_animation_candidate(
                renderer,
                evidence,
                partial,
                maximum_frames=maximum_frames,
                fps=fps,
                dpi=dpi,
            )
            artifact = _gif_artifact(partial)
        _validate_gif_contract(artifact, expected_artifact_contract)
        _write_animation_sidecar(sidecar, identity, state="PREPARED", artifact=artifact)
        state = "PREPARED"
        sidecar_payload = _load_animation_sidecar(sidecar, identity)

    if state == "PREPARED":
        expected_artifact = dict(_required_mapping(sidecar_payload, "artifact"))
        _validate_gif_contract(expected_artifact, expected_artifact_contract)
        if output.exists():
            _verify_gif_artifact(output, expected_artifact)
        elif partial.exists():
            _verify_gif_artifact(partial, expected_artifact)
            output.parent.mkdir(parents=True, exist_ok=True)
            os.replace(partial, output)
            _verify_gif_artifact(output, expected_artifact)
        else:
            _render_animation_candidate(
                renderer,
                evidence,
                partial,
                maximum_frames=maximum_frames,
                fps=fps,
                dpi=dpi,
            )
            _verify_gif_artifact(partial, expected_artifact)
            os.replace(partial, output)
        _write_animation_sidecar(
            sidecar,
            identity,
            state="COMPLETE",
            artifact=expected_artifact,
        )
        state = "COMPLETE"
        sidecar_payload = _load_animation_sidecar(sidecar, identity)

    if state != "COMPLETE":
        raise StalePilotCheckpointError(f"unsupported animation sidecar state: {state}")
    expected_artifact = dict(_required_mapping(sidecar_payload, "artifact"))
    _validate_gif_contract(expected_artifact, expected_artifact_contract)
    if not output.exists():
        _render_animation_candidate(
            renderer,
            evidence,
            partial,
            maximum_frames=maximum_frames,
            fps=fps,
            dpi=dpi,
        )
        _verify_gif_artifact(partial, expected_artifact)
        os.replace(partial, output)
    _verify_gif_artifact(output, expected_artifact)
    return {
        "family": evidence.case.family.value,
        "case_id": evidence.case.case_id,
        "path": _display_path(output, root),
        "resume_sidecar_path": _display_path(sidecar, root),
        "file_sha256": expected_artifact["file_sha256"],
        "byte_size": expected_artifact["byte_size"],
        "frame_count": expected_artifact["frame_count"],
        "pixel_size": expected_artifact["pixel_size"],
        "content_identity_sha256": _canonical_sha256(identity),
        "animation_coordinates_sha256": coordinates_sha,
        "render_provenance_sha256": _canonical_sha256(provenance),
        "source": evidence.animation_source,
        "ground_body_id": evidence.case.geometry.ground_body_id,
        "endpoint_snapping": False,
        "closure_error_visible": True,
    }


def _build_run_identity(
    repo_root: Path,
    code_commit: str,
    settings: SF4ContinuationSettings,
    evidence_policy: ContinuationEvidencePolicy,
) -> dict[str, object]:
    solver_path = repo_root / "configs/sf4/solver_v1.json"
    evidence_path = repo_root / "configs/sf4/continuation_evidence_v1.json"
    heldout_path = repo_root / "configs/sf4/corpus_v1/heldout_manifest.json"
    heldout = _load_object(heldout_path)
    settings_payload = asdict(settings)
    return {
        "schema_version": CHECKPOINT_SCHEMA_VERSION,
        "code_commit": code_commit,
        "solver_config_sha256": _sha256_path(solver_path),
        "continuation_evidence_config_sha256": _sha256_path(evidence_path),
        "heldout_manifest_file_sha256": _sha256_path(heldout_path),
        "heldout_corpus_content_sha256": heldout["corpus_content_sha256"],
        "settings_sha256": _canonical_sha256(settings_payload),
        "continuation_evidence_policy_sha256": _canonical_sha256(
            evidence_policy.to_json_dict()
        ),
        "runtime_environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
        },
        "producer_file_sha256": {
            relative: _sha256_path(repo_root / relative)
            for relative in _producer_files(repo_root)
        },
    }


def _producer_files(repo_root: Path) -> tuple[str, ...]:
    paths = {relative for relative in _PRODUCER_ENTRY_FILES}
    for relative_directory in _PRODUCER_SOURCE_DIRECTORIES:
        directory = repo_root / relative_directory
        paths.update(
            path.relative_to(repo_root).as_posix()
            for path in directory.glob("*.py")
            if path.is_file()
        )
    return tuple(sorted(paths))


def _case_checkpoint_identity(
    run_identity_sha256: str,
    case: CorpusCase,
) -> dict[str, object]:
    return {
        "run_identity_sha256": run_identity_sha256,
        "unit_kind": "case",
        "case_id": case.case_id,
        "family": case.family.value,
        "split": case.split.value,
        "case_index": case.case_index,
        "candidate_seed": case.seed,
        "geometry_sha256": case.geometry.geometry_sha256,
        "intrinsic_sha256": case.geometry.intrinsic_sha256,
        "domain_sha256": case.domain_sha256,
    }


def _case_checkpoint_payload(run: PilotCaseRun) -> dict[str, object]:
    summary = _case_payload(run)
    for key in _WALL_TIME_KEYS:
        summary.pop(key, None)
    coordinates = run.animation_coordinates()
    _validate_coordinates(coordinates)
    coordinates_payload = [list(point) for point in coordinates]
    return {
        "report_fragment": summary,
        "animation": {
            "source": _animation_source(run),
            "ground_body_id": run.case.geometry.ground_body_id,
            "coordinates": coordinates_payload,
            "coordinates_sha256": _canonical_sha256(coordinates_payload),
        },
    }


def _case_evidence(
    case: CorpusCase,
    payload: Mapping[str, object],
    payload_sha256: str,
) -> PilotCaseEvidence:
    fragment = dict(_required_mapping(payload, "report_fragment"))
    for key in _WALL_TIME_KEYS:
        if key in fragment:
            raise StalePilotCheckpointError(
                f"case checkpoint contains nondeterministic timing key: {key}"
            )
    expected_scalars: dict[str, object] = {
        "case_id": case.case_id,
        "family": case.family.value,
        "split": case.split.value,
        "case_index": case.case_index,
        "candidate_seed": case.seed,
        "geometry_sha256": case.geometry.geometry_sha256,
        "intrinsic_sha256": case.geometry.intrinsic_sha256,
        "domain_sha256": case.domain_sha256,
    }
    for key, expected in expected_scalars.items():
        if fragment.get(key) != expected:
            raise StalePilotCheckpointError(
                f"case checkpoint field {key!r} does not match {case.case_id}"
            )
    animation = _required_mapping(payload, "animation")
    if animation.get("ground_body_id") != case.geometry.ground_body_id:
        raise StalePilotCheckpointError("animation ground-body identity does not match")
    coordinates = _coordinate_tuple(animation.get("coordinates"))
    coordinates_payload = [list(point) for point in coordinates]
    if animation.get("coordinates_sha256") != _canonical_sha256(coordinates_payload):
        raise StalePilotCheckpointError("animation coordinate content hash mismatch")
    source = _required_str(animation, "source")
    if source not in {
        "direct_sf4_continuation",
        "extended_budget_sf4_continuation",
        "reduced_s_overlap_recovery",
    }:
        raise StalePilotCheckpointError(f"unsupported animation source: {source}")
    return PilotCaseEvidence(
        case=case,
        report_fragment=fragment,
        animation_coordinates=coordinates,
        animation_source=source,
        checkpoint_payload_sha256=payload_sha256,
    )


def _validate_case_run(case: CorpusCase, run: PilotCaseRun) -> None:
    if run.case.case_id != case.case_id:
        raise ValueError("case runner returned a different case")
    expected_sha = case.geometry.geometry_sha256
    traces = [run.direct_trace, run.budget_recovery, run.reduced_recovery]
    if any(trace is not None and trace.geometry_sha256 != expected_sha for trace in traces):
        raise ValueError("case runner returned a trace for a different geometry")


def _animation_source(run: PilotCaseRun) -> str:
    if run.reduced_recovery is not None and run.reduced_recovery.returned:
        return "reduced_s_overlap_recovery"
    if run.budget_recovery is not None and run.budget_recovery.returned:
        return "extended_budget_sf4_continuation"
    return "direct_sf4_continuation"


def _record_tuple(
    payload: Mapping[str, object],
    key: str,
) -> tuple[dict[str, object], ...]:
    records = _required_list(payload, key)
    result: list[dict[str, object]] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise StalePilotCheckpointError(f"{key}[{index}] must be an object")
        result.append({str(name): value for name, value in record.items()})
    return tuple(result)


def _ray_records(direct: Mapping[str, object]) -> tuple[Mapping[str, object], ...]:
    rays = _required_list(direct, "rays")
    if len(rays) != 2 or any(not isinstance(ray, dict) for ray in rays):
        raise StalePilotCheckpointError("a direct trace must retain exactly two ray records")
    return cast(tuple[Mapping[str, object], ...], tuple(rays))


def _render_animation_candidate(
    renderer: AnimationRenderer,
    evidence: PilotCaseEvidence,
    partial: Path,
    *,
    maximum_frames: int,
    fps: int,
    dpi: int,
) -> None:
    partial.parent.mkdir(parents=True, exist_ok=True)
    renderer(
        evidence.case.geometry,
        evidence.animation_coordinates,
        partial,
        maximum_frames=maximum_frames,
        fps=fps,
        dpi=dpi,
        label=evidence.case.case_id,
    )
    if not partial.is_file():
        raise RuntimeError(f"animation renderer did not create {partial}")


def _write_animation_sidecar(
    path: Path,
    identity: Mapping[str, object],
    *,
    state: str,
    artifact: Mapping[str, object] | None,
) -> None:
    if state not in {"PENDING", "PREPARED", "COMPLETE"}:
        raise ValueError(f"unsupported animation state: {state}")
    artifact_payload = None if artifact is None else dict(artifact)
    payload: dict[str, object] = {
        "schema_version": ANIMATION_SIDECAR_SCHEMA_VERSION,
        "state": state,
        "identity": dict(identity),
        "identity_sha256": _canonical_sha256(identity),
        "artifact": artifact_payload,
        "artifact_sha256": (
            None if artifact_payload is None else _canonical_sha256(artifact_payload)
        ),
    }
    _atomic_write_bytes(path, _pretty_json_bytes(payload))


def _load_animation_sidecar(
    path: Path,
    expected_identity: Mapping[str, object],
) -> dict[str, object]:
    payload = _load_json_object(path)
    if payload.get("schema_version") != ANIMATION_SIDECAR_SCHEMA_VERSION:
        raise StalePilotCheckpointError(f"animation sidecar schema mismatch: {path}")
    identity = _required_mapping(payload, "identity")
    if payload.get("identity_sha256") != _canonical_sha256(identity):
        raise StalePilotCheckpointError(f"animation sidecar identity hash mismatch: {path}")
    if identity != expected_identity:
        raise StalePilotCheckpointError(f"animation sidecar identity is stale: {path}")
    state = _required_str(payload, "state")
    artifact = payload.get("artifact")
    artifact_sha = payload.get("artifact_sha256")
    if state == "PENDING":
        if artifact is not None or artifact_sha is not None:
            raise StalePilotCheckpointError("PENDING animation sidecar has an artifact hash")
    elif state in {"PREPARED", "COMPLETE"}:
        if not isinstance(artifact, dict):
            raise StalePilotCheckpointError(f"{state} animation sidecar lacks artifact metadata")
        if artifact_sha != _canonical_sha256(artifact):
            raise StalePilotCheckpointError("animation artifact metadata hash mismatch")
    else:
        raise StalePilotCheckpointError(f"unsupported animation sidecar state: {state}")
    return payload


def _gif_artifact(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    try:
        with Image.open(path) as image:
            if image.format != "GIF":
                raise ValueError(f"expected GIF, found {image.format!r}")
            frame_count = int(getattr(image, "n_frames", 1))
            size = [int(image.size[0]), int(image.size[1])]
            for frame_index in range(frame_count):
                image.seek(frame_index)
                image.load()
    except OSError as error:
        raise ValueError(f"invalid GIF artifact: {path}") from error
    if not data or frame_count <= 0 or any(value <= 0 for value in size):
        raise ValueError(f"invalid GIF artifact dimensions: {path}")
    return {
        "file_sha256": hashlib.sha256(data).hexdigest(),
        "byte_size": len(data),
        "frame_count": frame_count,
        "pixel_size": size,
    }


def _verify_gif_artifact(path: Path, expected: Mapping[str, object]) -> None:
    actual = _gif_artifact(path)
    if actual != expected:
        raise StalePilotCheckpointError(
            f"animation content hash or GIF metadata mismatch: {path}"
        )


def _validate_gif_contract(
    artifact: Mapping[str, object],
    expected_contract: Mapping[str, object],
) -> None:
    for key in ("frame_count", "pixel_size"):
        if artifact.get(key) != expected_contract.get(key):
            raise StalePilotCheckpointError(
                f"animation {key} violates the render contract"
            )


def _write_checkpoint(
    path: Path,
    *,
    kind: str,
    identity: Mapping[str, object],
    payload: Mapping[str, object],
) -> str:
    _reject_nonfinite(identity)
    _reject_nonfinite(payload)
    payload_sha = _canonical_sha256(payload)
    envelope: dict[str, object] = {
        "schema_version": CHECKPOINT_SCHEMA_VERSION,
        "kind": kind,
        "identity": dict(identity),
        "identity_sha256": _canonical_sha256(identity),
        "payload": dict(payload),
        "payload_sha256": payload_sha,
    }
    _atomic_write_bytes(path, _pretty_json_bytes(envelope))
    return payload_sha


def _load_checkpoint(
    path: Path,
    *,
    expected_kind: str,
    expected_identity: Mapping[str, object],
) -> tuple[dict[str, object], str]:
    envelope = _load_json_object(path)
    if envelope.get("schema_version") != CHECKPOINT_SCHEMA_VERSION:
        raise StalePilotCheckpointError(f"checkpoint schema mismatch: {path}")
    if envelope.get("kind") != expected_kind:
        raise StalePilotCheckpointError(f"checkpoint kind mismatch: {path}")
    identity = _required_mapping(envelope, "identity")
    if envelope.get("identity_sha256") != _canonical_sha256(identity):
        raise StalePilotCheckpointError(f"checkpoint identity hash mismatch: {path}")
    if identity != expected_identity:
        raise StalePilotCheckpointError(f"checkpoint identity is stale: {path}")
    payload = dict(_required_mapping(envelope, "payload"))
    payload_sha = _canonical_sha256(payload)
    if envelope.get("payload_sha256") != payload_sha:
        raise StalePilotCheckpointError(f"checkpoint payload hash mismatch: {path}")
    _reject_nonfinite(payload)
    return payload, payload_sha


def _coordinate_tuple(value: object) -> tuple[tuple[float, ...], ...]:
    if not isinstance(value, list):
        raise StalePilotCheckpointError("animation coordinates must be a JSON array")
    points: list[tuple[float, ...]] = []
    for point_index, point in enumerate(value):
        if not isinstance(point, list) or len(point) != 7:
            raise StalePilotCheckpointError(
                f"animation coordinate {point_index} must contain seven values"
            )
        converted: list[float] = []
        for coordinate in point:
            if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)):
                raise StalePilotCheckpointError("animation coordinates must be numeric")
            number = float(coordinate)
            if not math.isfinite(number):
                raise StalePilotCheckpointError("animation coordinates must be finite")
            converted.append(number)
        points.append(tuple(converted))
    result = tuple(points)
    _validate_coordinates(result)
    return result


def _validate_coordinates(coordinates: tuple[tuple[float, ...], ...]) -> None:
    if not coordinates:
        raise ValueError("animation checkpoint requires at least one solved state")
    if any(len(point) != 7 for point in coordinates):
        raise ValueError("animation checkpoint coordinates must have dimension seven")
    if any(not math.isfinite(value) for point in coordinates for value in point):
        raise ValueError("animation checkpoint coordinates must be finite")


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    if temporary.exists():
        temporary.unlink()
    try:
        with temporary.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if temporary.exists():
            temporary.unlink()


def _pretty_json_bytes(value: object) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode(
        "utf-8"
    )


def _canonical_sha256(value: object) -> str:
    data = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _load_json_object(path: Path) -> dict[str, object]:
    value = json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_json_constant,
    )
    if not isinstance(value, dict):
        raise StalePilotCheckpointError(f"expected a JSON object: {path}")
    return {str(key): item for key, item in value.items()}


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise StalePilotCheckpointError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> object:
    raise StalePilotCheckpointError(f"non-finite JSON constant is forbidden: {value}")


def _load_object(path: Path) -> dict[str, object]:
    return _load_json_object(path)


def _required_mapping(payload: Mapping[str, object], key: str) -> dict[str, object]:
    value = payload.get(key)
    if not isinstance(value, dict):
        raise StalePilotCheckpointError(f"{key!r} must be an object")
    return {str(name): item for name, item in value.items()}


def _required_list(payload: Mapping[str, object], key: str) -> list[object]:
    value = payload.get(key)
    if not isinstance(value, list):
        raise StalePilotCheckpointError(f"{key!r} must be an array")
    return value


def _required_str(payload: Mapping[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise StalePilotCheckpointError(f"{key!r} must be a string")
    return value


def _required_int(payload: Mapping[str, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise StalePilotCheckpointError(f"{key!r} must be an integer")
    return value


def _required_bool(payload: Mapping[str, object], key: str) -> bool:
    value = payload.get(key)
    if not isinstance(value, bool):
        raise StalePilotCheckpointError(f"{key!r} must be a boolean")
    return value


def _reject_nonfinite(value: object, *, path: str = "$") -> None:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{path} contains a non-finite value")
    if isinstance(value, Mapping):
        for key, item in value.items():
            _reject_nonfinite(item, path=f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_nonfinite(item, path=f"{path}[{index}]")


def _sha256_path(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _display_path(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def _validate_commit(value: str) -> None:
    if len(value) != 40 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError("code commit must be a lowercase 40-character Git SHA")


__all__ = [
    "ANIMATION_SIDECAR_SCHEMA_VERSION",
    "CHECKPOINT_SCHEMA_VERSION",
    "PilotCaseEvidence",
    "ResumablePilotEvidence",
    "StalePilotCheckpointError",
    "animation_partial_path",
    "animation_sidecar_path",
    "build_pilot_report",
    "render_resumable_animation",
    "run_or_resume_pilot",
    "write_deterministic_report",
]
