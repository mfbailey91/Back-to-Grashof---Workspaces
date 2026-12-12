"""Qualify signed axis-A winding for the two frozen UURU training controls."""

from __future__ import annotations

import argparse
import fcntl
import json
from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from pathlib import Path
from typing import TypedDict, cast

from ..spatial_fourbar_solver.behavior import (
    IntegerStatus,
    _valid_returned_ray,
    build_component_behavior,
    trace_sha256,
    verify_component_behavior,
)
from ..spatial_fourbar_solver.constraints import FastLoopProblem
from ..spatial_fourbar_solver.continuation import (
    ContinuationEvent,
    EventKind,
    IndependentPointAudit,
    RefinementEvidence,
    SeedCorrection,
    SeedStatus,
    SF4BranchPoint,
    SF4ComponentTrace,
    SF4ContinuationSettings,
    SF4RayTrace,
    StepRejection,
    TerminationReason,
    physical_state_distance,
    refinement_settings,
)
from ..spatial_fourbar_solver.models import DesignatedAxisName, SpatialFourBarGeometry
from ..spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
    _load_checkpoint,
    _load_json_object,
    _write_checkpoint,
)
from . import uuru_pilot as pilot

ROOT = Path("outputs/parameter_atlas")
INPUTS = ROOT / "uuru-pilot-input-v3"
ARCHIVE = ROOT / "uuru-pilot-v1"
DESTINATION = ROOT / "uuru-reference-v1"
ARCHIVED_RUN = "8c446d13597a337e855d130e0a6e04a6c1b4d4b7bebe4466fd1e504457c369e7"
CONTROLS = {"uru-0.68-0.14-0": -2, "uru-0.98-0.24-0": 0}
DIVISORS = (1, 2, 4)
DIRECTION = 1


class _SettingsFields(TypedDict, total=False):
    initial_step: float
    minimum_step: float
    maximum_step: float
    maximum_steps_per_ray: int
    newton_max_iterations: int
    maximum_step_reductions: int
    maximum_tangent_rotation_rad: float
    augmented_condition_limit: float
    maximum_correction_to_step_ratio: float
    easy_steps_before_growth: int
    growth_factor: float
    shrink_factor: float
    singular_value_absolute_threshold: float
    event_localization_tolerance: float
    s_chart_transition_abs_cos_pitch_min: float
    corrector_residual_tolerance: float
    corrector_gauge_tolerance: float
    independent_translation_tolerance: float
    independent_angular_tolerance: float
    physical_return_tolerance: float
    return_minimum_arclength: float
    return_minimum_abs_tangent_dot: float
    require_section_crossing: bool
    section_localization_tolerance: float


class _SeedFields(TypedDict):
    status: SeedStatus
    initial_coordinates: tuple[float, ...]
    coordinates: tuple[float, ...] | None
    initial_residual_norm: float
    final_residual_norm: float
    iterations: int
    reason: str | None


class _AuditFields(TypedDict):
    maximum_normalized_translation_error: float
    maximum_angular_constraint_error: float
    maximum_quaternion_norm_error: float
    residual_norm: float
    revolute_orientation_hemisphere_ok: bool


class _PointFields(TypedDict):
    arclength: float
    coordinates: tuple[float, ...]
    lifted_coordinates: tuple[float, ...]
    tangent: tuple[float, ...]
    step_size: float
    newton_iterations: int
    fast_residual_norm: float
    smallest_singular_value: float
    independent_audit: IndependentPointAudit


class _RejectionFields(TypedDict):
    attempted_step_size: float
    reason: str
    residual_norm: float
    correction_norm: float
    candidate_coordinates: tuple[float, ...] | None


class _EventFields(TypedDict):
    kind: str
    arclength: float
    coordinates: Sequence[float]
    details: Sequence[Sequence[str]]


def _trace_from_json(data: Mapping[str, object]) -> SF4ComponentTrace:
    """Read the strict, finite trace format stored in a verified receipt."""
    seed = dict(cast(Mapping[str, object], data["seed"]))
    seed["status"] = SeedStatus(cast(str, seed["status"]))
    seed["initial_coordinates"] = tuple(cast(Sequence[float], seed["initial_coordinates"]))
    if seed["coordinates"] is not None:
        seed["coordinates"] = tuple(cast(Sequence[float], seed["coordinates"]))
    rays = []
    for ray in cast(Sequence[Mapping[str, object]], data["rays"]):
        points = tuple(
            SF4BranchPoint(
                **cast(
                    _PointFields,
                    {
                        **point,
                        "coordinates": tuple(cast(Sequence[float], point["coordinates"])),
                        "lifted_coordinates": tuple(
                            cast(Sequence[float], point["lifted_coordinates"])
                        ),
                        "tangent": tuple(cast(Sequence[float], point["tangent"])),
                        "independent_audit": IndependentPointAudit(
                            **cast(_AuditFields, point["independent_audit"])
                        ),
                    },
                )
            )
            for point in cast(Sequence[Mapping[str, object]], ray["points"])
        )
        events = tuple(
            ContinuationEvent(
                EventKind(event["kind"]),
                event["arclength"],
                tuple(event["coordinates"]),
                tuple(cast(tuple[str, str], tuple(pair)) for pair in event["details"]),
            )
            for event in cast(Sequence[_EventFields], ray["events"])
        )
        rejections = []
        for item in cast(Sequence[Mapping[str, object]], ray["rejections"]):
            candidate = cast(Sequence[float] | None, item["candidate_coordinates"])
            rejections.append(
                StepRejection(
                    **cast(
                        _RejectionFields,
                        {
                            **item,
                            "candidate_coordinates": None
                            if candidate is None
                            else tuple(candidate),
                        },
                    )
                )
            )
        rays.append(
            SF4RayTrace(
                cast(int, ray["direction"]),
                points,
                tuple(rejections),
                events,
                TerminationReason(cast(str, ray["termination"])),
                cast(bool, ray["returned"]),
            )
        )
    positive, negative = rays
    tangent = cast(Sequence[float] | None, data["seed_tangent"])
    return SF4ComponentTrace(
        cast(str, data["problem_id"]),
        cast(str, data["geometry_sha256"]),
        SeedCorrection(**cast(_SeedFields, seed)),
        None if tangent is None else tuple(tangent),
        (positive, negative),
        SF4ContinuationSettings(**cast(_SettingsFields, data["settings"])),
    )


def _validated_trace(
    problem: FastLoopProblem,
    record: Mapping[str, object],
    row: Mapping[str, object],
    settings: SF4ContinuationSettings,
    config_hash: str,
) -> SF4ComponentTrace:
    evidence = cast(Mapping[str, object], record.get("evidence", {}))
    if (
        record["status"] != "returned_numerical"
        or evidence.get("case") != row
        or evidence.get("behavior_status") != "numerical_record_verified"
    ):
        raise ValueError(f"Missing verified returned trace ({record['status']})")
    behavior = cast(Mapping[str, object], evidence["behavior"])
    trace = _trace_from_json(cast(Mapping[str, object], evidence["trace"]))
    samples = cast(Sequence[Sequence[Mapping[str, object]]], evidence["output_samples"])
    source = pilot._source_verification(samples, problem.geometry.reference_length)
    verified = cast(Mapping[str, object], evidence["source_verification"])
    capsule = cast(Mapping[str, object], row["geometry"])
    if (
        not verified["passed"]
        or not source["passed"]
        or any(source[key] != verified[key] for key in pilot.SOURCE_RESIDUALS)
        or ("sample_count" in verified and source["sample_count"] != verified["sample_count"])
        or [len(ray) for ray in samples] != [len(ray.points) for ray in trace.rays]
        or trace.settings != settings
        or trace.seed.initial_coordinates
        != tuple(cast(Sequence[float], capsule["standalone_witness"]))
        or trace_sha256(trace) != behavior["source_trace_sha256"]
        or behavior["solver_config_sha256"] != config_hash
    ):
        raise ValueError(
            "Stored trace differs from the scheduled seed, configuration or source checks"
        )
    ray = _valid_returned_ray(trace, preferred_direction=DIRECTION)
    if ray is None or ray.direction != DIRECTION:
        raise ValueError("The positive ray does not meet the SF4 physical-return checks")
    return trace


def _qualify(
    problem: FastLoopProblem,
    row: Mapping[str, object],
    config_hash: str,
    traces: Sequence[SF4ComponentTrace],
) -> dict[str, object]:
    base = traces[0]
    distance = []
    for trace in traces:
        ray = trace.rays[0]
        distance.append(
            {
                "start_from_h_seed": physical_state_distance(
                    problem, base.rays[0].points[0].coordinates, ray.points[0].coordinates
                ).maximum,
                "end_from_h_seed": physical_state_distance(
                    problem, base.rays[0].points[0].coordinates, ray.points[-1].coordinates
                ).maximum,
            }
        )
    refinement = RefinementEvidence(
        DIVISORS,
        tuple(traces),
        len({trace.returned for trace in traces}) == 1,
        len({tuple(ray.termination for ray in trace.rays) for trace in traces}) == 1,
    )
    behavior = build_component_behavior(
        problem,
        base,
        solver_config_sha256=config_hash,
        component_id=cast(str, row["case_id"]) + ":seed",
        refinement=refinement,
    )
    check = verify_component_behavior(
        behavior,
        expected_geometry_sha256=problem.geometry.geometry_sha256,
        expected_solver_config_sha256=config_hash,
    )
    axis = next(axis for axis in behavior.axes if axis.axis is DesignatedAxisName.A)
    issues = []
    if not check.valid:
        issues.append("SF4 behavior record verification failed")
    if any(max(pair.values()) > base.settings.physical_return_tolerance for pair in distance):
        issues.append("Start or end does not match the retained physical seed")
    if axis.winding.status is not IntegerStatus.KNOWN:
        issues.append(axis.winding.reason)
    return {
        "status": "insufficient_evidence" if issues else "qualified_numerical",
        "signed_winding": None if issues else axis.winding.value,
        "issues": issues,
        "distance_from_retained_seed": distance,
        "sf4_winding": axis.winding.to_json_dict(),
        "sf4_refinement": None if axis.refinement is None else axis.refinement.to_json_dict(),
        "refinement_sha256": behavior.refinement_sha256,
    }


def _receipt(path: Path, identity: Mapping[str, object]) -> dict[str, object]:
    return _load_checkpoint(path, expected_kind=pilot.KIND, expected_identity=identity)[0]


def _audit_initial_attempts(
    repo: Path,
    rows: Sequence[Mapping[str, object]],
    archived: Mapping[str, object],
    charged: Sequence[pilot.ChargedAttempt],
) -> None:
    """Bind all initial slots, including those outside the reference controls."""
    run_digest = _canonical_sha256(archived)
    slots = {row["case_id"]: row for row in rows if row["status"] == "witness_verified"}
    jobs = [job for job in charged if job["kind"] == "initial"]
    if len(jobs) != len(slots) or {job["slot"] for job in jobs} != slots.keys():
        raise StalePilotCheckpointError("Initial pilot allocation does not match frozen inputs")
    for job in jobs:
        slot = job["slot"]
        aid = pilot._attempt_identity(archived, slots[slot], 1)
        if job["run"] != run_digest or job != {**aid, "kind": "initial", "status": job["status"]}:
            raise StalePilotCheckpointError(f"Initial pilot attempt identity changed for {slot}")
        receipt = _receipt(repo / ARCHIVE / slot / "1/receipt.json", aid)
        if receipt["status"] != job["status"] or job["status"] == "started":
            raise StalePilotCheckpointError(f"Initial pilot budget and receipt disagree for {slot}")


def run(repo: Path, *, launch: bool, recorded: bool = False) -> dict[str, object]:
    if launch and recorded:
        raise ValueError("Recorded reference audit cannot launch jobs")
    manifest, rows = pilot.load_inputs(repo, repo / INPUTS, verify_live_producer=not recorded)
    archived = pilot.recorded_identity(repo / ARCHIVE, manifest, rows)
    config_path = repo / pilot.CONFIG
    config_hash = cast(str, archived["solver_config_sha256"])
    if _canonical_sha256(archived) != ARCHIVED_RUN or (
        not recorded and pilot._file_sha(config_path) != config_hash
    ):
        raise StalePilotCheckpointError("The frozen pilot producer or solver configuration changed")
    settings = (
        None
        if recorded
        else SF4ContinuationSettings.from_solver_config(_load_json_object(config_path))
    )
    controls = {row["case_id"]: row for row in rows if row["case_id"] in CONTROLS}
    initial = {}
    problems = {}
    bases = {}
    for case_id, candidate in CONTROLS.items():
        row = controls[case_id]
        aid = pilot._attempt_identity(archived, row, 1)
        path = ARCHIVE / case_id / "1/receipt.json"
        initial_record = _receipt(repo / path, aid)
        evidence = cast(Mapping[str, object], initial_record["evidence"])
        if settings is None:
            stored_trace = cast(Mapping[str, object], evidence["trace"])
            settings = SF4ContinuationSettings(**cast(_SettingsFields, stored_trace["settings"]))
        capsule = cast(Mapping[str, object], row["geometry"])
        standalone = cast(Mapping[str, object], capsule["standalone"])
        geometry = SpatialFourBarGeometry.from_json_dict(
            cast(Mapping[str, object], standalone["geometry"])
        )
        problem = FastLoopProblem(geometry)
        base = _validated_trace(problem, initial_record, row, settings, config_hash)
        behavior = cast(Mapping[str, object], evidence["behavior"])
        axis = next(
            a for a in cast(Sequence[Mapping[str, object]], behavior["axes"]) if a["axis"] == "a"
        )
        winding = cast(Mapping[str, object], axis["winding"])
        if winding["status"] != "UNKNOWN" or winding["candidate_value"] != candidate:
            raise StalePilotCheckpointError(f"Base winding evidence changed for {case_id}")
        problems[case_id], bases[case_id] = problem, base
        initial[case_id] = {**aid, "receipt": str(path), "sha256": pilot._file_sha(repo / path)}

    jobs: list[dict[str, object]] = [
        {**controls[case_id], "refinement_divisor": divisor}
        for case_id in CONTROLS
        for divisor in DIVISORS[1:]
    ]
    destination = repo / DESTINATION
    run_path = destination / "run.json"
    bindings = {
        "schema": "pa_uuru_axis_a_reference_v1",
        "manifest": manifest["identity"],
        "case_inputs_sha256": _canonical_sha256(jobs),
        "solver_config_sha256": config_hash,
        "caps": pilot.CAPS,
        "retained_run": ARCHIVED_RUN,
        "retained_attempts": initial,
        "divisors": list(DIVISORS),
        "direction": DIRECTION,
        "observable": "signed winding of axis A (beta increment)",
    }
    if recorded:
        identity = cast(dict[str, object], _load_json_object(run_path)["identity"])
        _receipt(run_path, identity)
        if any(identity.get(key) != value for key, value in bindings.items()):
            raise StalePilotCheckpointError("Frozen inputs do not match the recorded reference run")
    else:
        identity = {**pilot.run_identity(repo, manifest, jobs), **bindings}
    run_digest = _canonical_sha256(identity)
    parent = repo / pilot.PARENT
    budget_path = parent / "budget.json"
    budget_identity = {"schema": pilot.SCHEMA, "caps": pilot.CAPS}
    planned = {
        (cast(str, row["case_id"]), cast(int, row["refinement_divisor"]) // 2 + 1): row
        for row in jobs
    }
    traces = {case_id: [base] for case_id, base in bases.items()}
    reports: dict[str, list[dict[str, object]]] = {case_id: [] for case_id in CONTROLS}
    lock_path = parent / "worker.lock"
    # A portable recorded export may omit the lock file. Never create it for an audit.
    with (
        nullcontext()
        if recorded and not lock_path.exists()
        else lock_path.open("a+" if launch else "r")
    ) as lock:
        if lock is not None:
            fcntl.flock(lock, (fcntl.LOCK_EX if launch else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        ledger = _receipt(budget_path, budget_identity)
        charged = cast(list[pilot.ChargedAttempt], ledger["jobs"])
        if recorded:
            _audit_initial_attempts(repo, rows, archived, charged)
        prior = {}
        for case_id in CONTROLS:
            existing = [job for job in charged if job["slot"] == case_id]
            retained = {
                key: value
                for key, value in initial[case_id].items()
                if key not in {"receipt", "sha256"}
            }
            if not existing or existing[0] != {
                **retained,
                "kind": "initial",
                "status": "returned_numerical",
            }:
                raise StalePilotCheckpointError(f"Retained job identity changed for {case_id}")
            for charged_job in existing[1:]:
                key = case_id, charged_job["attempt"]
                planned_row = planned.get(key)
                if (
                    key in prior
                    or planned_row is None
                    or charged_job
                    != {
                        **pilot._attempt_identity(identity, planned_row, key[1]),
                        "kind": "shared",
                        "status": charged_job["status"],
                    }
                ):
                    raise StalePilotCheckpointError(f"Unexpected charged refinement for {case_id}")
                prior[key] = charged_job
        if sum(job["run"] == run_digest for job in charged) != len(prior):
            raise StalePilotCheckpointError("Reference budget contains an unscheduled charge")
        missing = len(planned) - len(prior)
        if launch and (
            len(charged) + missing > pilot.CAPS["total"]
            or sum(job["kind"] == "shared" for job in charged) + missing > pilot.CAPS["shared"]
        ):
            raise ValueError("Shared budget cannot accommodate the complete four-job schedule")
        if run_path.exists() or prior:
            _receipt(run_path, identity)
        elif launch:
            if not pilot._memory_limit_kib():
                raise ValueError("Cannot establish the sampled RSS limit before launch")
            pilot._load_or_create(run_path, identity, {})
        records: dict[tuple[str, int], dict[str, object]] = {}
        for key, row in planned.items():
            case_id, index = key
            path = destination / case_id / str(index) / "receipt.json"
            job = prior.get(key)
            if path.exists():
                if job is None:
                    raise StalePilotCheckpointError(f"Uncharged refinement receipt at {path}")
                stored_record = _receipt(path, pilot._attempt_identity(identity, row, index))
                if job["status"] not in ("started", stored_record["status"]):
                    raise StalePilotCheckpointError(f"Budget and receipt disagree at {path}")
                records[key] = stored_record
            elif job is not None and job["status"] != "started":
                raise StalePilotCheckpointError(f"Completed refinement receipt missing at {path}")
        stop = False
        for (case_id, index), row in planned.items():
            divisor = cast(int, row["refinement_divisor"])
            aid = pilot._attempt_identity(identity, row, index)
            directory = destination / case_id / str(index)
            path = directory / "receipt.json"
            job = prior.get((case_id, index))
            record = records.get((case_id, index))
            if job is None and launch and not stop:
                directory.mkdir(parents=True, exist_ok=True)
                job = {**aid, "kind": "shared", "status": "started"}
                charged.append(job)
                _write_checkpoint(
                    budget_path, kind=pilot.KIND, identity=budget_identity, payload=ledger
                )
                try:
                    assert lock is not None
                    record = pilot._case_job(repo, row, directory, lock.fileno())
                except KeyboardInterrupt:
                    record = {"status": "interrupted"}
                _write_checkpoint(path, kind=pilot.KIND, identity=aid, payload=record)
                print(f"{case_id} h/{divisor}: {record['status']}", flush=True)
                stop = record["status"] == "interrupted"
            if job is None:
                reports[case_id].append({"divisor": divisor, "status": "queued"})
                continue
            if record is None and launch:
                record = {
                    "status": "interrupted",
                    "reason": "Charged without completed receipt",
                }
                _write_checkpoint(
                    path,
                    kind=pilot.KIND,
                    identity=aid,
                    payload=record,
                )
            if record is None:
                record = {"status": "started"}
            if launch and job["status"] != record["status"]:
                job["status"] = cast(str, record["status"])
                _write_checkpoint(
                    budget_path, kind=pilot.KIND, identity=budget_identity, payload=ledger
                )
            details = {key: value for key, value in record.items() if key != "evidence"}
            sample_evidence = cast(Mapping[str, object], record.get("evidence", {}))
            details.update(
                divisor=divisor,
                receipt=str(path.relative_to(repo)),
                sha256=pilot._file_sha(path) if path.exists() else None,
                termination=sample_evidence.get("termination"),
                source_verification=sample_evidence.get("source_verification"),
            )
            try:
                assert settings is not None
                trace = _validated_trace(
                    problems[case_id],
                    record,
                    row,
                    refinement_settings(settings, divisor),
                    config_hash,
                )
            except ValueError as error:
                details["trace_gate"] = str(error)
            else:
                traces[case_id].append(trace)
                details["trace_gate"] = "passed"
            reports[case_id].append(details)

    outcomes: dict[str, dict[str, object]] = {}
    result: dict[str, object] = {
        "identity": identity,
        "run_sha256": run_digest,
        "refinement_jobs_charged": sum(job["run"] == run_digest for job in charged),
        "provenance": "mechanism_explorer_only",
        "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
        "accepted_for_reconstruction": False,
        "controls": outcomes,
    }
    for case_id, attempts in reports.items():
        outcome = (
            _qualify(problems[case_id], controls[case_id], config_hash, traces[case_id])
            if len(traces[case_id]) == len(DIVISORS)
            else {
                "status": "insufficient_evidence",
                "signed_winding": None,
                "issues": ["The schedule lacks three matching verified returned traces"],
            }
        )
        outcomes[case_id] = {**outcome, "refinements": attempts}
    if launch:
        pilot.write_summary(destination, result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "run"))
    parser.add_argument(
        "--recorded", action="store_true", help="audit the stored producer identity"
    )
    args = parser.parse_args()
    if args.recorded and args.command != "status":
        parser.error("--recorded requires status")
    report = run(Path.cwd().resolve(), launch=args.command == "run", recorded=args.recorded)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
