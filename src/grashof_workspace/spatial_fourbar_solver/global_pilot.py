"""Resumable SF4-04 global-control pilot with strict evidence scopes.

The pilot deliberately combines two different kinds of evidence without
conflating them: deterministic Sobol/local discovery on two frozen regular
controls per family, and exact whole-domain polygon exclusions on every frozen
negative control.  Discovery records always retain an unresolved domain leaf.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import math
import platform
import shutil
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import cast

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import (
    canonical_json_sha256,
)

from .assembly import (
    GLOBAL_CONTROL_BANK_ID,
    GlobalControlCase,
    build_global_control_cases,
    evaluate_family_global_quota,
    verify_frozen_global_controls,
)
from .backends.base import (
    BackendIdentity,
    ComponentEdgeEvidence,
    DomainOutcome,
    DomainRegion,
    EvidenceScope,
    GlobalAccountingRecord,
    RegionDisposition,
    WitnessEvidence,
    verify_global_accounting,
)
from .backends.scipy_discovery import (
    DiscoverySettings,
    SciPySobolDiscoveryBackend,
    certified_polygon_exclusion_accounting,
)
from .ibex_adapter import (
    DEFAULT_IBEXSOLVE,
    IBEX_SOURCE_COMMIT,
    IBEX_VERSION,
    SOPLEX_VERSION,
    IbexRunResult,
    MinibexExport,
    export_reduced_minibex,
    parse_cov_solver_data,
    run_ibexsolve,
)
from .provenance import source_tree_identity

PILOT_ID = "sf4-04-global-pilot-v1"
PILOT_SCHEMA_VERSION = "sf4_global_pilot_report_v1"
CASE_SCHEMA_VERSION = "sf4_global_pilot_case_v1"
REGULAR_PILOT_PER_FAMILY = 2


class StaleCheckpointError(ValueError):
    """Raised when a cached case is not bound to the requested inputs."""


def build_global_pilot_report(
    repo_root: Path,
    code_commit: str,
    checkpoint_dir: Path,
    *,
    clock: Callable[[], float] = time.perf_counter,
) -> dict[str, object]:
    """Execute or resume the bounded SF4-04 pilot and return its report."""

    _validate_commit(code_commit)
    root = repo_root.resolve()
    checkpoint_root = checkpoint_dir.resolve()
    frozen = verify_frozen_global_controls(root)
    global_config_path = root / "configs/sf4/global_controls_v1.json"
    manifest_path = root / "configs/sf4/global_controls_v1/manifest.json"
    solver_config_path = root / "configs/sf4/solver_v1.json"
    global_config = _load_object(global_config_path)
    settings = _settings_from_config(global_config)
    settings_sha256 = canonical_json_sha256(settings.to_json_dict())
    identity = {
        "code_commit": code_commit,
        "solver_config_sha256": _sha256_path(solver_config_path),
        "global_config_sha256": _sha256_path(global_config_path),
        "global_manifest_file_sha256": _sha256_path(manifest_path),
        "global_content_sha256": frozen.content_sha256,
        "discovery_settings_sha256": settings_sha256,
    }
    manifest = _load_object(manifest_path)
    entries = _manifest_entries(manifest)
    all_cases = build_global_control_cases()
    selected = tuple(
        case
        for case in all_cases
        if case.control_kind == "polygon_excluded_full_periodic"
        or (
            case.control_kind == "regular_full_periodic_candidate"
            and case.case_index < REGULAR_PILOT_PER_FAMILY
        )
    )
    if len(selected) != 6 * (REGULAR_PILOT_PER_FAMILY + 4):
        raise AssertionError("global pilot selection has the wrong denominator")

    records: list[dict[str, object]] = []
    accounting_by_family: dict[OrderedFamily, list[GlobalAccountingRecord]] = {
        family: [] for family in OrderedFamily
    }
    for case in selected:
        checkpoint_path = checkpoint_root / f"{case.case_id}.json"
        if checkpoint_path.exists():
            payload = _load_case_checkpoint(
                checkpoint_path,
                case,
                identity=identity,
                manifest_entry=entries[case.case_id],
            )
        else:
            payload = _execute_case(
                case,
                identity=identity,
                manifest_entry=entries[case.case_id],
                settings=settings,
                clock=clock,
            )
            _write_checkpoint(checkpoint_path, payload)
        accounting = _accounting_from_payload(_required_mapping(payload, "accounting"))
        verification = verify_global_accounting(
            accounting,
            expected_geometry_sha256=case.geometry.geometry_sha256,
            expected_intrinsic_sha256=case.geometry.intrinsic_sha256,
            expected_domain_sha256=case.domain_sha256,
        )
        if not verification.valid:
            raise StaleCheckpointError(
                f"case {case.case_id} failed accounting verification: {verification.errors}"
            )
        accounting_by_family[case.family].append(accounting)
        records.append(payload)

    quotas = [
        asdict(
            evaluate_family_global_quota(
                family,
                all_cases,
                tuple(accounting_by_family[family]),
            )
        )
        for family in OrderedFamily
    ]
    regular_records = [
        item for item in records if item["control_kind"] == "regular_full_periodic_candidate"
    ]
    empty_records = [
        item for item in records if item["control_kind"] == "polygon_excluded_full_periodic"
    ]
    regular_feasible = sum(
        _required_mapping(item, "accounting").get("outcome") == DomainOutcome.FEASIBLE.value
        for item in regular_records
    )
    empty_certified = sum(
        _required_mapping(item, "verification").get("no_assembly_supported") is True
        for item in empty_records
    )
    inventory = audit_global_backend_inventory()
    ibex_attempts: list[dict[str, object]] = []
    for family in OrderedFamily:
        ibex_case = next(
            case
            for case in selected
            if case.family is family
            and case.control_kind == "regular_full_periodic_candidate"
            and case.case_index == 0
        )
        ibex_attempt, _ibex_executed = _execute_or_resume_ibex_attempt(
            ibex_case,
            checkpoint_root / f"ibex-{family.value.lower()}-regular-00",
            run_identity=identity,
        )
        ibex_attempts.append(
            {
                "family": family.value,
                "case_id": ibex_case.case_id,
                "attempt": ibex_attempt,
            }
        )
    ibex_covs = [
        _required_mapping(_required_mapping(item, "attempt"), "cov")
        for item in ibex_attempts
    ]
    report: dict[str, object] = {
        "schema_version": PILOT_SCHEMA_VERSION,
        "pilot_id": PILOT_ID,
        "recorded_date": "2026-12-08",
        "task": "SF4-04",
        "program_status": "PARTIAL_WITH_GLOBAL_COVERAGE_BLOCKER",
        "identity": identity,
        "source_tree": source_tree_identity(root, code_commit),
        "selection": {
            "bank_id": GLOBAL_CONTROL_BANK_ID,
            "program_seed": settings.program_seed,
            "families": [family.value for family in OrderedFamily],
            "regular_indices_per_family": list(range(REGULAR_PILOT_PER_FAMILY)),
            "regular_attempted": len(regular_records),
            "regular_bank_denominator": 72,
            "empty_attempted": len(empty_records),
            "empty_bank_denominator": 24,
            "total_attempted": len(records),
            "total_bank_denominator": frozen.case_count,
            "all_attempts_retained": True,
            "heldout_outcomes_consulted": False,
        },
        "resume": {
            "checkpoint_directory": "outputs/sf4/sf4-04-global-pilot-v1/checkpoints",
            "completed_case_checkpoints": len(records),
            "ibex_checkpoint_recorded": True,
            "ibex_completed_stage_counts": {
                str(item["family"]): (
                    _required_int(_required_mapping(item, "attempt"), "stage_index") + 1
                    if _required_mapping(item, "attempt").get("stage_index") is not None
                    else 0
                )
                for item in ibex_attempts
            },
            "resume_command": (
                "PYTHONPATH=src python scripts/write_sf4_global_pilot.py "
                f"--repo-root . --code-commit {code_commit} "
                "--checkpoint-dir outputs/sf4/sf4-04-global-pilot-v1/checkpoints "
                "--out results/spatial_fourbar/sf4/global_pilot.json"
            ),
            "clean_reproduction_command": (
                "PYTHONPATH=src python scripts/write_sf4_global_pilot.py "
                f"--repo-root . --code-commit {code_commit} "
                "--checkpoint-dir outputs/sf4/sf4-04-global-pilot-v1-clean/checkpoints "
                "--out /tmp/sf4-global-pilot-clean.json"
            ),
            "advance_ibex_commands": {
                family.value: (
                    "PYTHONPATH=src python scripts/write_sf4_global_pilot.py "
                    f"--repo-root . --code-commit {code_commit} "
                    "--checkpoint-dir outputs/sf4/sf4-04-global-pilot-v1/checkpoints "
                    f"--advance-ibex-family {family.value} --advance-ibex-seconds 120 "
                    f"--out /tmp/sf4-global-pilot-after-{family.value.lower()}-resume.json"
                )
                for family in OrderedFamily
            },
        },
        "backend_inventory": inventory,
        "ibex_reduced_whole_domain_attempts": ibex_attempts,
        "discovery_settings": settings.to_json_dict(),
        "cases": records,
        "family_global_quotas": quotas,
        "observed": {
            "regular_discovery_feasible": regular_feasible,
            "regular_discovery_attempted": len(regular_records),
            "regular_specimen_domain_certified": 0,
            "empty_specimen_domain_certified": empty_certified,
            "empty_attempted": len(empty_records),
            "ibex_regular_attempted": len(ibex_attempts),
            "ibex_search_complete": sum(
                cov.get("search_complete") is True for cov in ibex_covs
            ),
            "ibex_whole_domain_coverage_complete": sum(
                _required_mapping(item, "attempt").get(
                    "whole_periodic_reduced_box_coverage_complete"
                )
                is True
                for item in ibex_attempts
            ),
            "families_passing_release_global_quota": sum(bool(item["passes"]) for item in quotas),
        },
        "recovery_ladder": [
            {
                "attempt": 1,
                "method": "installed backend inventory",
                "result": (
                    "Pinned Ibex 2.9.1 with bundled SoPlex 4.0.2 is available; the SoPlex "
                    "build is restricted to academic research use."
                ),
                "scientific_effect": "a real interval recovery path is available",
            },
            {
                "attempt": 2,
                "method": "stable-seed Sobol reduced discovery with independent checks",
                "result": f"{regular_feasible}/{len(regular_records)} regular controls yielded witnesses",
                "scientific_effect": "existence only; every full domain remains unresolved",
            },
            {
                "attempt": 3,
                "method": "pinned Ibex reduced-equation full-periodic-domain search",
                "result": (
                    "; ".join(
                        f"{item['family']}: status {cov['search_status']}, "
                        f"{cov['unknown_box_count']} unknown, "
                        f"{cov['pending_box_count']} pending"
                        for item, cov in zip(ibex_attempts, ibex_covs, strict=True)
                    )
                ),
                "scientific_effect": (
                    "validated boxes are retained, but unresolved boxes and missing "
                    "connectivity prevent a component certificate"
                ),
                "requested_boundary_test": "full-rank",
                "reported_manifold_boundary_types": {
                    str(item["family"]): _required_mapping(item, "attempt").get(
                        "reported_manifold_boundary_type_name"
                    )
                    for item in ibex_attempts
                },
            },
            {
                "attempt": 4,
                "method": "exact binary-rational center-polygon exclusion",
                "result": f"{empty_certified}/{len(empty_records)} negative controls certified empty",
                "scientific_effect": "whole-domain NO_ASSEMBLY is supported only for those controls",
            },
        ],
        "remaining_obligations": [
            "scale or reformulate the pinned Ibex search until no unknown/pending regular boxes remain",
            "cover periodic seams, singular sets, and boundaries for every regular control",
            "validate component connections and separations rather than using box adjacency",
            "certify at least eight feasible controls and twelve total controls per family",
            "add independently established multi-component controls when available",
        ],
        "scope": {
            "provenance": "mechanism_explorer_only",
            "accepted_for_reconstruction": False,
            "regular_discovery_is_completeness": False,
            "failed_search_is_no_assembly": False,
        },
    }
    _reject_nonfinite(report)
    return report


def advance_global_pilot_ibex(
    repo_root: Path,
    code_commit: str,
    checkpoint_dir: Path,
    *,
    family: OrderedFamily = OrderedFamily.UURU,
    timeout_seconds: float,
) -> dict[str, object]:
    """Resume the durable UURU pilot COV into a new immutable stage."""

    _validate_commit(code_commit)
    if not math.isfinite(timeout_seconds) or timeout_seconds <= 0.0:
        raise ValueError("Ibex resume timeout must be finite and positive")
    root = repo_root.resolve()
    checkpoint_root = checkpoint_dir.resolve()
    frozen = verify_frozen_global_controls(root)
    global_config_path = root / "configs/sf4/global_controls_v1.json"
    manifest_path = root / "configs/sf4/global_controls_v1/manifest.json"
    solver_config_path = root / "configs/sf4/solver_v1.json"
    settings = _settings_from_config(_load_object(global_config_path))
    identity = {
        "code_commit": code_commit,
        "solver_config_sha256": _sha256_path(solver_config_path),
        "global_config_sha256": _sha256_path(global_config_path),
        "global_manifest_file_sha256": _sha256_path(manifest_path),
        "global_content_sha256": frozen.content_sha256,
        "discovery_settings_sha256": canonical_json_sha256(settings.to_json_dict()),
    }
    case = next(
        item
        for item in build_global_control_cases()
        if item.family is family
        and item.control_kind == "regular_full_periodic_candidate"
        and item.case_index == 0
    )
    return _advance_ibex_attempt(
        case,
        checkpoint_root / f"ibex-{family.value.lower()}-regular-00",
        run_identity=identity,
        timeout_seconds=timeout_seconds,
    )


def audit_global_backend_inventory() -> dict[str, object]:
    """Record the bounded local capability audit used by recovery step one."""

    packages = []
    for import_name, distribution in (
        ("scipy", "scipy"),
        ("sympy", "sympy"),
        ("mpmath", "mpmath"),
        ("pyibex", "pyibex"),
        ("interval", "interval"),
        ("cyipopt", "cyipopt"),
        ("homotopy", "homotopy"),
    ):
        available = importlib.util.find_spec(import_name) is not None
        version: str | None = None
        if available:
            try:
                version = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError:
                version = "installed-version-unavailable"
        packages.append(
            {
                "name": distribution,
                "import_name": import_name,
                "available": available,
                "version": version,
            }
        )
    binaries: list[dict[str, object]] = [
        {"name": name, "available": shutil.which(name) is not None}
        for name in ("cuiksolve", "ibexsolve", "phc", "julia", "bertini")
    ]
    pinned_ibex_available = DEFAULT_IBEXSOLVE.is_file()
    binaries.append(
        {
            "name": "ibexsolve-pinned",
            "available": pinned_ibex_available,
            "version": IBEX_VERSION if pinned_ibex_available else None,
            "source_commit": IBEX_SOURCE_COMMIT if pinned_ibex_available else None,
            "binary_sha256": (_sha256_path(DEFAULT_IBEXSOLVE) if pinned_ibex_available else None),
            "ibex_license": "LGPL-3.0-only",
            "bundled_lp_backend": f"SoPlex {SOPLEX_VERSION}",
            "bundled_lp_license": "ZIB Academic License",
            "authorized_scope": "noncommercial academic research only",
        }
    )
    return {
        "python_version": platform.python_version(),
        "platform_system": platform.system(),
        "platform_machine": platform.machine(),
        "python_packages": packages,
        "binaries": binaries,
        "integrated_whole_domain_backend": "ibexsolve-pinned",
        "audited_whole_domain_backend_available": pinned_ibex_available,
    }


def _execute_or_resume_ibex_attempt(
    case: GlobalControlCase,
    attempt_dir: Path,
    *,
    run_identity: Mapping[str, object],
) -> tuple[dict[str, object], bool]:
    """Run one bounded full-periodic reduced search or verify its durable COV."""

    export = export_reduced_minibex(case.geometry)
    expected_identity = _expected_ibex_identity(case, export, run_identity)
    latest_path = attempt_dir / "latest.json"
    if latest_path.exists():
        payload, _, _ = _load_latest_ibex_attempt(
            attempt_dir,
            export=export,
            expected_identity=expected_identity,
        )
        return payload, False
    if not DEFAULT_IBEXSOLVE.is_file():
        payload = {
            "identity": expected_identity,
            "status": "BACKEND_UNAVAILABLE",
            "cov": {
                "search_status": None,
                "unknown_box_count": None,
                "pending_box_count": None,
            },
            "component_connectivity_certified": False,
        }
        payload["attempt_payload_sha256"] = _payload_hash(payload)
        return payload, False
    stage_dir = attempt_dir / "stage-000"
    result = run_ibexsolve(
        export,
        stage_dir,
        eps_min=0.75,
        eps_max=0.75,
        timeout_seconds=2.0,
    )
    payload = _ibex_attempt_payload(
        result,
        expected_identity=expected_identity,
        attempt_dir=attempt_dir,
        stage_index=0,
        stage_kind="INITIAL",
        parent_cov_sha256=None,
        timeout_seconds=2.0,
    )
    _record_ibex_stage(attempt_dir, stage_dir, payload)
    return payload, True


def _advance_ibex_attempt(
    case: GlobalControlCase,
    attempt_dir: Path,
    *,
    run_identity: Mapping[str, object],
    timeout_seconds: float,
) -> dict[str, object]:
    export = export_reduced_minibex(case.geometry)
    expected_identity = _expected_ibex_identity(case, export, run_identity)
    previous, previous_cov, _ = _load_latest_ibex_attempt(
        attempt_dir,
        export=export,
        expected_identity=expected_identity,
    )
    stage_index = _required_int(previous, "stage_index") + 1
    stage_dir = attempt_dir / f"stage-{stage_index:03d}"
    result = run_ibexsolve(
        export,
        stage_dir,
        eps_min=0.75,
        eps_max=0.75,
        timeout_seconds=timeout_seconds,
        input_cov=previous_cov,
    )
    payload = _ibex_attempt_payload(
        result,
        expected_identity=expected_identity,
        attempt_dir=attempt_dir,
        stage_index=stage_index,
        stage_kind="COV_RESUME",
        parent_cov_sha256=_required_string(_required_mapping(previous, "cov"), "file_sha256"),
        timeout_seconds=timeout_seconds,
    )
    _record_ibex_stage(attempt_dir, stage_dir, payload)
    return payload


def _expected_ibex_identity(
    case: GlobalControlCase,
    export: MinibexExport,
    run_identity: Mapping[str, object],
) -> dict[str, object]:
    return {
        "code_commit": run_identity["code_commit"],
        "solver_config_sha256": run_identity["solver_config_sha256"],
        "global_config_sha256": run_identity["global_config_sha256"],
        "geometry_sha256": case.geometry.geometry_sha256,
        "domain_sha256": case.domain_sha256,
        "minibex_text_sha256": export.text_sha256,
        "ibex_binary_sha256": (
            _sha256_path(DEFAULT_IBEXSOLVE) if DEFAULT_IBEXSOLVE.is_file() else None
        ),
        "ibex_source_commit": IBEX_SOURCE_COMMIT,
        "ibex_version": IBEX_VERSION,
        "soplex_version": SOPLEX_VERSION,
    }


def _ibex_attempt_payload(
    result: IbexRunResult,
    *,
    expected_identity: Mapping[str, object],
    attempt_dir: Path,
    stage_index: int,
    stage_kind: str,
    parent_cov_sha256: str | None,
    timeout_seconds: float,
) -> dict[str, object]:
    output_cov = Path(result.output_cov_path).resolve()
    source_path = Path(result.command[-1]).resolve()
    if result.input_cov_sha256 != parent_cov_sha256:
        raise ValueError("Ibex resume parent hash does not match the requested input COV")
    payload: dict[str, object] = {
        "identity": dict(expected_identity),
        "stage_index": stage_index,
        "stage_kind": stage_kind,
        "parent_cov_sha256": parent_cov_sha256,
        "input_cov_sha256": result.input_cov_sha256,
        "source_path": source_path.relative_to(attempt_dir.resolve()).as_posix(),
        "cov_path": output_cov.relative_to(attempt_dir.resolve()).as_posix(),
        "command": list(result.command),
        "requested_boundary_test": "full-rank",
        "reported_manifold_boundary_type": result.cov.manifold_boundary_type,
        "reported_manifold_boundary_type_name": result.cov.to_json_dict()[
            "manifold_boundary_type_name"
        ],
        "timeout_seconds": timeout_seconds,
        "status": "SEARCH_COMPLETE" if result.cov.search_complete else "UNRESOLVED",
        "elapsed_seconds": result.elapsed_seconds,
        "return_code": result.return_code,
        "stdout_sha256": result.stdout_sha256,
        "stderr_sha256": result.stderr_sha256,
        "cov": result.cov.to_json_dict(),
        "license_scope": {
            "ibex": "LGPL-3.0-only",
            "bundled_soplex": "ZIB Academic License",
            "use": "noncommercial academic research only",
        },
        "whole_periodic_reduced_box_coverage_complete": (
            result.cov.search_complete
            and result.cov.unknown_box_count == 0
            and result.cov.pending_box_count == 0
        ),
        "component_connectivity_certified": False,
        "accepted_for_reconstruction": False,
    }
    payload["attempt_payload_sha256"] = _payload_hash(payload)
    return payload


def _record_ibex_stage(
    attempt_dir: Path,
    stage_dir: Path,
    payload: Mapping[str, object],
) -> None:
    metadata_path = stage_dir / "attempt.json"
    _write_checkpoint(metadata_path, payload)
    pointer: dict[str, object] = {
        "stage_index": payload["stage_index"],
        "metadata_path": metadata_path.relative_to(attempt_dir).as_posix(),
        "metadata_file_sha256": _sha256_path(metadata_path),
    }
    pointer["pointer_payload_sha256"] = _payload_hash(pointer)
    _write_checkpoint(attempt_dir / "latest.json", pointer)


def _load_latest_ibex_attempt(
    attempt_dir: Path,
    *,
    export: MinibexExport,
    expected_identity: Mapping[str, object],
) -> tuple[dict[str, object], Path, Path]:
    pointer = _load_object(attempt_dir / "latest.json")
    pointer_digest = pointer.pop("pointer_payload_sha256", None)
    if not isinstance(pointer_digest, str) or pointer_digest != _payload_hash(pointer):
        raise StaleCheckpointError("Ibex latest-pointer content hash mismatch")
    pointer["pointer_payload_sha256"] = pointer_digest
    metadata_path = (attempt_dir / _required_string(pointer, "metadata_path")).resolve()
    if not metadata_path.is_relative_to(attempt_dir.resolve()):
        raise StaleCheckpointError("Ibex metadata path escapes the attempt directory")
    if _sha256_path(metadata_path) != _required_string(pointer, "metadata_file_sha256"):
        raise StaleCheckpointError("Ibex stage metadata file hash mismatch")
    payload = _load_object(metadata_path)
    digest = payload.pop("attempt_payload_sha256", None)
    if not isinstance(digest, str) or digest != _payload_hash(payload):
        raise StaleCheckpointError("Ibex attempt checkpoint content hash mismatch")
    payload["attempt_payload_sha256"] = digest
    if payload.get("identity") != dict(expected_identity):
        raise StaleCheckpointError("Ibex attempt checkpoint input identity mismatch")
    if payload.get("stage_index") != pointer.get("stage_index"):
        raise StaleCheckpointError("Ibex latest-pointer stage mismatch")
    source_path = (attempt_dir / _required_string(payload, "source_path")).resolve()
    cov_path = (attempt_dir / _required_string(payload, "cov_path")).resolve()
    if not source_path.is_relative_to(attempt_dir.resolve()) or not cov_path.is_relative_to(
        attempt_dir.resolve()
    ):
        raise StaleCheckpointError("Ibex stage artifact path escapes the attempt directory")
    if _sha256_path(source_path) != export.text_sha256:
        raise StaleCheckpointError("Ibex Minibex source hash mismatch")
    cov = parse_cov_solver_data(cov_path)
    if cov.file_sha256 != _required_mapping(payload, "cov").get("file_sha256"):
        raise StaleCheckpointError("Ibex COV artifact hash mismatch")
    return payload, cov_path, source_path


def _execute_case(
    case: GlobalControlCase,
    *,
    identity: Mapping[str, object],
    manifest_entry: Mapping[str, object],
    settings: DiscoverySettings,
    clock: Callable[[], float],
) -> dict[str, object]:
    started = clock()
    if case.control_kind == "regular_full_periodic_candidate":
        result = SciPySobolDiscoveryBackend().account(case.geometry, settings=settings)
        accounting = result.accounting
        attempts = [
            {
                "attempt_id": item.attempt_id,
                "source": item.source,
                "driver_index": item.driver_index,
                "converged": item.converged,
                "reduced_residual_norm": item.reduced_residual_norm,
                "reason": item.reason,
            }
            for item in result.attempts
        ]
        raw_candidates = result.raw_candidate_count
        deduplicated = result.deduplicated_witness_count
    elif case.control_kind == "polygon_excluded_full_periodic":
        accounting = certified_polygon_exclusion_accounting(case.geometry)
        attempts = []
        raw_candidates = 0
        deduplicated = 0
    else:
        raise ValueError(f"unsupported global pilot control kind {case.control_kind!r}")
    elapsed = clock() - started
    if not math.isfinite(elapsed) or elapsed < 0.0:
        raise ValueError("case elapsed time must be finite and nonnegative")
    verification = verify_global_accounting(
        accounting,
        expected_geometry_sha256=case.geometry.geometry_sha256,
        expected_intrinsic_sha256=case.geometry.intrinsic_sha256,
        expected_domain_sha256=case.domain_sha256,
    )
    if not verification.valid:
        raise AssertionError(f"case accounting failed verification: {verification.errors}")
    payload: dict[str, object] = {
        "schema_version": CASE_SCHEMA_VERSION,
        "pilot_id": PILOT_ID,
        "identity": dict(identity),
        "case_id": case.case_id,
        "family": case.family.value,
        "control_kind": case.control_kind,
        "case_index": case.case_index,
        "manifest_path": manifest_entry["path"],
        "manifest_file_sha256": manifest_entry["file_sha256"],
        "geometry_sha256": case.geometry.geometry_sha256,
        "intrinsic_sha256": case.geometry.intrinsic_sha256,
        "domain_sha256": case.domain_sha256,
        "elapsed_seconds": elapsed,
        "attempts": attempts,
        "raw_candidate_count": raw_candidates,
        "deduplicated_witness_count": deduplicated,
        "accounting": accounting.to_json_dict(),
        "verification": {
            "valid": verification.valid,
            "specimen_domain_certified": verification.specimen_domain_certified,
            "no_assembly_supported": verification.no_assembly_supported,
            "errors": list(verification.errors),
        },
        "exclusion_certificate": (
            None
            if case.exclusion_certificate is None
            else case.exclusion_certificate.to_json_dict()
        ),
    }
    payload["case_payload_sha256"] = _payload_hash(payload)
    return payload


def _load_case_checkpoint(
    path: Path,
    case: GlobalControlCase,
    *,
    identity: Mapping[str, object],
    manifest_entry: Mapping[str, object],
) -> dict[str, object]:
    payload = _load_object(path)
    expected_hash = payload.pop("case_payload_sha256", None)
    if not isinstance(expected_hash, str) or expected_hash != _payload_hash(payload):
        raise StaleCheckpointError(f"checkpoint content hash mismatch: {path}")
    payload["case_payload_sha256"] = expected_hash
    if payload.get("schema_version") != CASE_SCHEMA_VERSION or payload.get("pilot_id") != PILOT_ID:
        raise StaleCheckpointError(f"checkpoint schema mismatch: {path}")
    if payload.get("identity") != dict(identity):
        raise StaleCheckpointError(f"checkpoint input identity mismatch: {path}")
    expected = {
        "case_id": case.case_id,
        "family": case.family.value,
        "control_kind": case.control_kind,
        "case_index": case.case_index,
        "manifest_path": manifest_entry["path"],
        "manifest_file_sha256": manifest_entry["file_sha256"],
        "geometry_sha256": case.geometry.geometry_sha256,
        "intrinsic_sha256": case.geometry.intrinsic_sha256,
        "domain_sha256": case.domain_sha256,
    }
    for key, value in expected.items():
        if payload.get(key) != value:
            raise StaleCheckpointError(f"checkpoint {key} mismatch: {path}")
    return payload


def _accounting_from_payload(payload: Mapping[str, object]) -> GlobalAccountingRecord:
    backend_raw = _required_mapping(payload, "backend")
    backend = BackendIdentity(
        name=_required_string(backend_raw, "name"),
        version=_required_string(backend_raw, "version"),
        method=_required_string(backend_raw, "method"),
        certifying=_required_bool(backend_raw, "certifying"),
    )
    regions = tuple(_region_from_payload(item) for item in _required_sequence(payload, "regions"))
    witnesses = tuple(
        _witness_from_payload(item) for item in _required_sequence(payload, "witnesses")
    )
    edges = tuple(
        _edge_from_payload(item) for item in _required_sequence(payload, "component_edges")
    )
    return GlobalAccountingRecord(
        geometry_sha256=_required_string(payload, "geometry_sha256"),
        intrinsic_sha256=_required_string(payload, "intrinsic_sha256"),
        domain_sha256=_required_string(payload, "domain_sha256"),
        backend=backend,
        evidence_scope=EvidenceScope(_required_string(payload, "evidence_scope")),
        outcome=DomainOutcome(_required_string(payload, "outcome")),
        regions=regions,
        witnesses=witnesses,
        candidate_component_count=_optional_int(payload, "candidate_component_count"),
        certified_component_count=_optional_int(payload, "certified_component_count"),
        component_graph_complete=_required_bool(payload, "component_graph_complete"),
        component_edges=edges,
        unresolved_obligations=tuple(_string_sequence(payload, "unresolved_obligations")),
        no_assembly=_required_bool(payload, "no_assembly"),
        provenance=_required_string(payload, "provenance"),
        accepted_for_reconstruction=_required_bool(payload, "accepted_for_reconstruction"),
        schema_version=_required_string(payload, "schema_version"),
    )


def _region_from_payload(value: object) -> DomainRegion:
    payload = _as_mapping(value, path="region")
    raw_bounds = _required_sequence(payload, "bounds")
    bounds: list[tuple[float, float]] = []
    for raw in raw_bounds:
        pair = _as_sequence(raw, path="region.bounds[]")
        if len(pair) != 2:
            raise TypeError("region bounds require two entries")
        bounds.append((_number(pair[0]), _number(pair[1])))
    disposition_raw = payload.get("disposition")
    return DomainRegion(
        region_id=_required_string(payload, "region_id"),
        parent_id=_optional_string(payload, "parent_id"),
        bounds=tuple(bounds),
        children=tuple(_string_sequence(payload, "children")),
        disposition=(None if disposition_raw is None else RegionDisposition(str(disposition_raw))),
        proof_kind=_optional_string(payload, "proof_kind"),
        artifact_sha256=_optional_string(payload, "artifact_sha256"),
        reason=_optional_string(payload, "reason"),
    )


def _witness_from_payload(value: object) -> WitnessEvidence:
    payload = _as_mapping(value, path="witness")
    raw_coordinates = _required_sequence(payload, "coordinates")
    if len(raw_coordinates) != 7:
        raise TypeError("witness coordinates require seven entries")
    coordinates = tuple(_number(item) for item in raw_coordinates)
    return WitnessEvidence(
        witness_id=_required_string(payload, "witness_id"),
        source=_required_string(payload, "source"),
        coordinates=(
            coordinates[0],
            coordinates[1],
            coordinates[2],
            coordinates[3],
            coordinates[4],
            coordinates[5],
            coordinates[6],
        ),
        physical_state_sha256=_required_string(payload, "physical_state_sha256"),
        fast_residual_norm=_required_number(payload, "fast_residual_norm"),
        independent_residual_norm=_required_number(payload, "independent_residual_norm"),
        fast_rank=_required_int(payload, "fast_rank"),
        independent_rank=_required_int(payload, "independent_rank"),
    )


def _edge_from_payload(value: object) -> ComponentEdgeEvidence:
    payload = _as_mapping(value, path="component edge")
    return ComponentEdgeEvidence(
        edge_id=_required_string(payload, "edge_id"),
        node_a=_required_string(payload, "node_a"),
        node_b=_required_string(payload, "node_b"),
        evidence_kind=_required_string(payload, "evidence_kind"),
        artifact_sha256=_required_string(payload, "artifact_sha256"),
    )


def _settings_from_config(payload: Mapping[str, object]) -> DiscoverySettings:
    raw = _required_mapping(payload, "discovery_defaults_frozen_before_execution")
    return DiscoverySettings(
        program_seed=_required_int(payload, "program_seed"),
        sobol_power=_required_int(raw, "sobol_power"),
        maximum_function_evaluations=_required_int(raw, "maximum_function_evaluations"),
        reduced_residual_tolerance=_required_number(raw, "reduced_residual_tolerance"),
        fast_residual_tolerance=_required_number(raw, "fast_residual_tolerance"),
        independent_residual_tolerance=_required_number(raw, "independent_residual_tolerance"),
        state_translation_tolerance=_required_number(raw, "state_translation_tolerance"),
        state_rotation_tolerance=_required_number(raw, "state_rotation_tolerance"),
    )


def _manifest_entries(manifest: Mapping[str, object]) -> dict[str, Mapping[str, object]]:
    result: dict[str, Mapping[str, object]] = {}
    for raw in _required_sequence(manifest, "cases"):
        item = _as_mapping(raw, path="manifest case")
        case_id = _required_string(item, "case_id")
        if case_id in result:
            raise ValueError(f"duplicate global-control case id {case_id}")
        result[case_id] = item
    return result


def _write_checkpoint(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def write_report(path: Path, report: Mapping[str, object]) -> None:
    """Write a report without replacing a differing scientific artifact."""

    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise FileExistsError(f"refusing to overwrite differing global pilot report: {path}")
    path.write_text(text, encoding="utf-8")


def _payload_hash(payload: Mapping[str, object]) -> str:
    body = {str(key): value for key, value in payload.items() if key != "case_payload_sha256"}
    return canonical_json_sha256(body)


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
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{path} contains a non-finite metric")
    if isinstance(value, Mapping):
        for key, item in value.items():
            _reject_nonfinite(item, path=f"{path}.{key}")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, item in enumerate(value):
            _reject_nonfinite(item, path=f"{path}[{index}]")


def _as_mapping(value: object, *, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise TypeError(f"{path} must be an object with string keys")
    return cast(Mapping[str, object], value)


def _as_sequence(value: object, *, path: str) -> Sequence[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"{path} must be an array")
    return cast(Sequence[object], value)


def _required_mapping(payload: Mapping[str, object], key: str) -> Mapping[str, object]:
    return _as_mapping(payload.get(key), path=key)


def _required_sequence(payload: Mapping[str, object], key: str) -> Sequence[object]:
    return _as_sequence(payload.get(key), path=key)


def _required_string(payload: Mapping[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string")
    return value


def _optional_string(payload: Mapping[str, object], key: str) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string or null")
    return value


def _required_bool(payload: Mapping[str, object], key: str) -> bool:
    value = payload.get(key)
    if not isinstance(value, bool):
        raise TypeError(f"{key} must be a boolean")
    return value


def _required_int(payload: Mapping[str, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer")
    return value


def _optional_int(payload: Mapping[str, object], key: str) -> int | None:
    value = payload.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer or null")
    return value


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("value must be a number")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("value must be finite")
    return parsed


def _required_number(payload: Mapping[str, object], key: str) -> float:
    return _number(payload.get(key))


def _string_sequence(payload: Mapping[str, object], key: str) -> tuple[str, ...]:
    values = _required_sequence(payload, key)
    if any(not isinstance(item, str) for item in values):
        raise TypeError(f"{key} must contain only strings")
    return tuple(cast(str, item) for item in values)


__all__ = [
    "CASE_SCHEMA_VERSION",
    "PILOT_ID",
    "PILOT_SCHEMA_VERSION",
    "REGULAR_PILOT_PER_FAMILY",
    "StaleCheckpointError",
    "advance_global_pilot_ibex",
    "audit_global_backend_inventory",
    "build_global_pilot_report",
    "write_report",
]
