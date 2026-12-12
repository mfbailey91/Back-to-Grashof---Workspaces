"""A fresh six-slot UURU confirmation allocation; historical jobs stay separate."""

from __future__ import annotations

import argparse
import fcntl
import json
import sys
from collections.abc import Iterator, Mapping, Sequence, Sized
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol, TextIO, TypedDict, cast

from ..spatial_fourbar_solver.constraints import FastLoopProblem
from ..spatial_fourbar_solver.continuation import (
    SF4ComponentTrace,
    SF4ContinuationSettings,
    refinement_settings,
)
from ..spatial_fourbar_solver.models import SpatialFourBarGeometry
from ..spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
    _load_checkpoint,
    _load_json_object,
    _required_mapping,
    _write_checkpoint,
)
from . import uuru_frozen_worker as frozen
from . import uuru_pilot as pilot
from . import uuru_reference as reference

ALLOCATION = "pa-overnight-reference-confirmation-v1"
KIND = "pa-uuru-confirmation"
CAPS = {"jobs": 6, "per_case": 3, "seconds": 120, "workers": 1, "automatic_retries": 0}
AUTHORITY_ID = {"allocation": ALLOCATION, "caps": CAPS}
DESTINATION = reference.ROOT / "pa-overnight-20261209" / "confirmation"


class LedgerJob(TypedDict):
    run: str
    status: str


class ConfirmationLedger(TypedDict):
    destination: str
    active: str | None
    jobs: dict[str, LedgerJob]


Manifest = tuple[dict[str, object], Path, SF4ContinuationSettings]


class ConfirmationRunner(Protocol):
    def __call__(
        self,
        repo: Path,
        row: Mapping[str, object],
        directory: Path,
        lock_fd: int,
        *,
        producer_dir: Path,
        expected: Mapping[str, object],
    ) -> Mapping[str, object]: ...


def _checkpoint(path: Path, identity: Mapping[str, object]) -> dict[str, object]:
    return _load_checkpoint(path, expected_kind=KIND, expected_identity=identity)[0]


def _inputs(repo: Path) -> tuple[dict[str, object], list[dict[str, object]], dict[str, object]]:
    manifest, rows = pilot.load_inputs(repo, repo / reference.INPUTS, verify_live_producer=False)
    witnesses = {row["case_id"]: row for row in rows if row["status"] == "witness_verified"}
    if not reference.CONTROLS.keys() <= witnesses.keys():
        raise StalePilotCheckpointError("A frozen source witness is unavailable")
    schedule = [
        {**witnesses[slot], "refinement_divisor": divisor}
        for slot in reference.CONTROLS
        for divisor in reference.DIVISORS
    ]
    budget_path = repo / pilot.PARENT / "budget.json"
    budget = reference._receipt(budget_path, {"schema": pilot.SCHEMA, "caps": pilot.CAPS})
    provenance = {
        "generation_manifest": manifest["identity"],
        "generation_manifest_sha256": pilot._file_sha(
            repo / reference.INPUTS / "input_manifest.json"
        ),
        "historical_reference_run": reference.run(repo, launch=False, recorded=True)["run_sha256"],
        "historical_ledger_sha256": pilot._file_sha(budget_path),
        "historical_jobs": len(cast(Sized, budget["jobs"])),
        "schedule_sha256": _canonical_sha256(schedule),
    }
    return manifest, schedule, provenance


def _authority(_repo: Path | None) -> Path:
    # An exported directory or another Git clone cannot mint this host's slots.
    return Path.home() / ".codex" / "parameter-atlas-allocations" / ALLOCATION


@contextmanager
def _execution_lock(repo: Path, destination: Path) -> Iterator[tuple[Path, TextIO]]:
    if destination.resolve() != (repo / DESTINATION).resolve():
        raise ValueError("Execution requires the canonical confirmation destination")
    authority = _authority(repo)
    authority.mkdir(parents=True, exist_ok=True)
    with (authority / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield authority / "authorization.json", lock


def _version(destination: Path, run: str) -> Path:
    return destination / "producers" / run


def _manifest(
    destination: Path,
    run: str,
    schedule: Sequence[Mapping[str, object]],
    provenance: Mapping[str, object],
) -> Manifest:
    path = _version(destination, run) / "manifest.json"
    if not path.exists():
        path = destination / "manifest.json"
    identity = _required_mapping(_load_json_object(path), "identity")
    payload = _checkpoint(path, identity)
    producer = _required_mapping(identity, "producer")
    if (
        _canonical_sha256(identity) != run
        or any(identity.get(key) != value for key, value in {**AUTHORITY_ID, **provenance}.items())
        or payload != {"schedule": schedule}
        or producer["manifest"] != provenance["generation_manifest"]
        or producer["case_inputs_sha256"] != provenance["schedule_sha256"]
    ):
        raise StalePilotCheckpointError(
            "Frozen allocation, schedule or historical evidence changed"
        )
    config = path.parent / frozen.CONFIG
    config_bytes = config.read_bytes()
    if frozen._sha(config_bytes) != producer["solver_config_sha256"]:
        raise StalePilotCheckpointError("Frozen solver configuration changed")
    if (
        "frozen_worker" in identity
        and pilot._file_sha(path.parent / frozen.SOURCE)
        != _required_mapping(identity, "frozen_worker")["source_sha256"]
    ):
        raise StalePilotCheckpointError("Frozen worker source changed")
    settings = SF4ContinuationSettings.from_solver_config(json.loads(config_bytes))
    return identity, path.parent, settings


def _legacy_state(destination: Path) -> ConfirmationLedger:
    if not (destination / "manifest.json").exists():
        return {"destination": str(destination.resolve()), "active": None, "jobs": {}}
    path = destination / "manifest.json"
    identity = _required_mapping(_load_json_object(path), "identity")
    _checkpoint(path, identity)
    run = _canonical_sha256(identity)
    budget = destination / "budget.json"
    charges = (
        cast(dict[str, str], _checkpoint(budget, identity)["jobs"]) if budget.exists() else {}
    )
    return {
        "destination": str(destination.resolve()),
        "active": run,
        "jobs": {number: {"run": run, "status": status} for number, status in charges.items()},
    }


def _write_state(path: Path, destination: Path, state: ConfirmationLedger) -> None:
    _write_checkpoint(path, kind=KIND, identity=AUTHORITY_ID, payload=state)
    _write_checkpoint(
        destination / "authorization.json", kind=KIND, identity=AUTHORITY_ID, payload=state
    )


def _live_state(path: Path, destination: Path) -> ConfirmationLedger:
    if path.exists():
        state = cast(ConfirmationLedger, _checkpoint(path, AUTHORITY_ID))
        if state["destination"] != str(destination.resolve()):
            raise StalePilotCheckpointError("This authorization is bound to another worktree")
        return state
    if (destination / "authorization.json").exists():
        raise StalePilotCheckpointError("Authoritative confirmation ledger is missing")
    return _legacy_state(destination)


def _receipt_path(destination: Path, row: Mapping[str, object]) -> Path:
    return destination / cast(str, row["case_id"]) / str(row["refinement_divisor"]) / "receipt.json"


def _worker_mismatch(result: Mapping[str, object], expected: object) -> bool:
    evidence = cast(Mapping[str, object], result.get("evidence", {}))
    observed = result.get("observed_producer")
    reported = evidence.get("observed_producer")
    scientific = result["status"] not in {
        "interrupted",
        "worker_failed",
        "memory_budget_unavailable",
        "memory_monitor_unavailable",
        "time_budget_exhausted",
        "memory_budget_exhausted",
    }
    return (
        result["status"] == "producer_mismatch"
        or (observed is not None and observed != expected)
        or (reported is not None and reported != expected)
        or (scientific and (observed != expected or reported != expected))
    )


def _observed_attempt(result: Mapping[str, object], expected: object) -> dict[str, object]:
    if _worker_mismatch(result, expected):
        evidence = cast(Mapping[str, object], result.get("evidence", {}))
        return {
            "status": "producer_mismatch",
            "expected_producer": expected,
            "observed_producer": result.get("observed_producer")
            or evidence.get("observed_producer"),
            "worker_disposition": result["status"],
            "diagnostic": evidence.get(
                "reason", "Missing or mismatched worker observation"
            ),
            "wall_seconds": result.get("wall_seconds"),
        }
    return {**result, "expected_producer": expected}


def _read_attempts(
    destination: Path,
    state: ConfirmationLedger,
    schedule: Sequence[Mapping[str, object]],
    manifests: Mapping[str, Manifest],
) -> dict[str, dict[str, object]]:
    jobs = state["jobs"]
    if not jobs.keys() <= {str(index) for index in range(1, len(schedule) + 1)}:
        raise StalePilotCheckpointError("Unscheduled charge in confirmation ledger")
    attempts = {}
    for index, row in enumerate(schedule, start=1):
        number = str(index)
        path = _receipt_path(destination, row)
        job = jobs.get(number)
        if job is None:
            if path.exists():
                raise StalePilotCheckpointError(f"Uncharged confirmation receipt at {path}")
            continue
        identity, _, _ = manifests[job["run"]]
        aid = pilot._attempt_identity(identity, row, index)
        if not path.exists():
            if job["status"] != "started":
                raise StalePilotCheckpointError(f"Charged completion is missing at {path}")
            continue
        attempt = _checkpoint(path, aid)
        if job["status"] not in ("started", attempt["status"]):
            raise StalePilotCheckpointError(f"Receipt and charge disagree at {path}")
        if "frozen_worker" in identity:
            expected = frozen.expected(identity, aid["input"])
            if attempt.get("expected_producer") != expected or (
                attempt["status"] != "producer_mismatch" and _worker_mismatch(attempt, expected)
            ):
                raise StalePilotCheckpointError(f"Receipt worker observation disagrees at {path}")
        attempts[number] = attempt
    return attempts


def _manifests(
    destination: Path,
    state: ConfirmationLedger,
    schedule: Sequence[Mapping[str, object]],
    provenance: Mapping[str, object],
) -> dict[str, Manifest]:
    runs = {job["run"] for job in state["jobs"].values()}
    if state["active"] is not None:
        runs.add(state["active"])
    return {run: _manifest(destination, run, schedule, provenance) for run in runs}


def _solver_config_sha256(identity: Mapping[str, object]) -> str:
    return cast(str, _required_mapping(identity, "producer")["solver_config_sha256"])


def freeze(repo: Path, destination: Path) -> dict[str, object]:
    """Append a producer supersession under the same six-slot authorization."""
    with _execution_lock(repo, destination) as (path, _lock):
        manifest, schedule, provenance = _inputs(repo)
        state = _live_state(path, destination)
        manifests = _manifests(destination, state, schedule, provenance)
        _read_attempts(destination, state, schedule, manifests)
        producer = pilot.run_identity(repo, manifest, schedule)
        config = (repo / pilot.CONFIG).read_bytes()
        source = frozen.source_bytes(repo)
        if frozen._sha(config) != producer["solver_config_sha256"]:
            raise StalePilotCheckpointError("Source solver configuration changed during freeze")
        if (
            state["active"]
            and _solver_config_sha256(manifests[state["active"]][0])
            != producer["solver_config_sha256"]
        ):
            raise StalePilotCheckpointError(
                "Confirmation supersession cannot change solver settings"
            )
        identity = {
            **AUTHORITY_ID,
            **provenance,
            "producer": producer,
            "frozen_worker": frozen.identity(source),
        }
        if (
            pilot.run_identity(repo, manifest, schedule) != producer
            or frozen.source_bytes(repo) != source
        ):
            raise StalePilotCheckpointError("Live producer changed during capture")
        run = _canonical_sha256(identity)
        producer_dir = _version(destination, run)
        frozen.preserve(producer_dir / frozen.CONFIG, config)
        frozen.preserve(producer_dir / frozen.SOURCE, source)
        manifest_path = producer_dir / "manifest.json"
        if manifest_path.exists():
            _checkpoint(manifest_path, identity)
        else:
            _write_checkpoint(
                manifest_path, kind=KIND, identity=identity, payload={"schedule": schedule}
            )
        if run != state["active"]:
            lineage = destination / "supersessions" / f"{run}.json"
            transition = {
                "previous": state["active"],
                "active": run,
                "retained_charges": len(state["jobs"]),
            }
            if lineage.exists():
                if _checkpoint(lineage, AUTHORITY_ID) != transition:
                    raise StalePilotCheckpointError("Producer supersession lineage disagrees")
            else:
                _write_checkpoint(lineage, kind=KIND, identity=AUTHORITY_ID, payload=transition)
            state["active"] = run
        _write_state(path, destination, state)
        return identity


def _report(
    state: ConfirmationLedger,
    schedule: Sequence[Mapping[str, object]],
    attempts: Mapping[str, dict[str, object]],
    manifests: Mapping[str, Manifest],
) -> dict[str, object]:
    run = cast(str, state["active"])
    identity, _, _ = manifests[run]
    cases: dict[
        str, list[tuple[Mapping[str, object], dict[str, object], str | None]]
    ] = {slot: [] for slot in reference.CONTROLS}
    for index, row in enumerate(schedule, start=1):
        slot = cast(str, row["case_id"])
        job = state["jobs"].get(str(index))
        if job is None:
            cases[slot].append((row, {"status": "queued"}, None))
        else:
            attempt = attempts.get(str(index), {"status": job["status"]})
            cases[slot].append((row, attempt, job["run"]))
    outcomes = {}
    for slot, entries in cases.items():
        capsule = _required_mapping(entries[0][0], "geometry")
        standalone = _required_mapping(capsule, "standalone")
        geometry = SpatialFourBarGeometry.from_json_dict(_required_mapping(standalone, "geometry"))
        problem = FastLoopProblem(geometry)
        traces: list[SF4ComponentTrace] = []
        details: list[dict[str, object]] = []
        used_runs = {key for _, _, key in entries if key is not None}
        for row, attempt, key in entries:
            divisor = cast(int, row["refinement_divisor"])
            evidence = cast(Mapping[str, object], attempt.get("evidence", {}))
            detail = {name: value for name, value in attempt.items() if name != "evidence"}
            detail.update(
                divisor=divisor,
                producer_run=key,
                termination=evidence.get("termination"),
                source_verification=evidence.get("source_verification"),
            )
            try:
                if key is None or "frozen_worker" not in manifests[key][0]:
                    raise ValueError("No verified frozen-producer trace")
                worker_identity, _, worker_settings = manifests[key]
                trace = reference._validated_trace(
                    problem,
                    attempt,
                    row,
                    refinement_settings(worker_settings, divisor),
                    _solver_config_sha256(worker_identity),
                )
            except ValueError as error:
                detail["trace_gate"] = str(error)
            else:
                traces.append(trace)
                detail["trace_gate"] = "passed"
            details.append(detail)
        if len(used_runs) == 1 and len(traces) == len(reference.DIVISORS):
            config_hash = _solver_config_sha256(manifests[next(iter(used_runs))][0])
            result = reference._qualify(problem, entries[0][0], config_hash, traces)
        else:
            issue = (
                "Mixed producer triple" if len(used_runs) > 1 else "Missing verified fresh trace"
            )
            result = {"status": "insufficient_evidence", "signed_winding": None, "issues": [issue]}
        outcomes[slot] = {**result, "attempts": details}
    charged = len(state["jobs"])
    historical_jobs = cast(int, identity["historical_jobs"])
    return {
        "allocation": ALLOCATION,
        "allocation_sha256": run,
        "charged_jobs": charged,
        "historical_jobs": historical_jobs,
        "cumulative_jobs": historical_jobs + charged,
        "provenance": "mechanism_explorer_only",
        "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
        "accepted_for_reconstruction": False,
        "controls": outcomes,
    }


def status(repo: Path, destination: Path) -> dict[str, object]:
    """Read a live output or a portable archive without taking execution authority."""
    _, schedule, provenance = _inputs(repo)
    path = destination / "authorization.json"
    state = (
        cast(ConfirmationLedger, _checkpoint(path, AUTHORITY_ID))
        if path.exists()
        else _legacy_state(destination)
    )
    authority = _authority(repo) / "authorization.json"
    if authority.exists():
        live = cast(ConfirmationLedger, _checkpoint(authority, AUTHORITY_ID))
        if live["destination"] == str(destination.resolve()):
            state = live
    manifests = _manifests(destination, state, schedule, provenance)
    attempts = _read_attempts(destination, state, schedule, manifests)
    return _report(state, schedule, attempts, manifests)


def _dispatch(
    repo: Path,
    row: Mapping[str, object],
    directory: Path,
    lock_fd: int,
    *,
    producer_dir: Path,
    expected: Mapping[str, object],
) -> dict[str, object]:
    return pilot._case_job(
        repo, row, directory, lock_fd, worker_command=frozen.command(producer_dir, expected)
    )


def execute(
    repo: Path,
    destination: Path,
    *,
    launch: bool,
    runner: ConfirmationRunner | None = None,
) -> dict[str, object]:
    """Spend only uncharged slots, binding each receipt to the producer it used."""
    if not launch:
        return status(repo, destination)
    with _execution_lock(repo, destination) as (path, lock):
        if not path.exists():
            raise StalePilotCheckpointError("Freeze the canonical confirmation authorization first")
        manifest, schedule, provenance = _inputs(repo)
        state = _live_state(path, destination)
        manifests = _manifests(destination, state, schedule, provenance)
        run = cast(str, state["active"])
        identity, producer_dir, _ = manifests[run]
        producer = identity["producer"]
        if pilot.run_identity(repo, manifest, schedule) != producer or frozen.identity(
            frozen.source_bytes(repo)
        ) != identity.get("frozen_worker"):
            raise StalePilotCheckpointError("Live confirmation producer changed")
        attempts = _read_attempts(destination, state, schedule, manifests)
        jobs = state["jobs"]
        if len(jobs) < CAPS["jobs"] and not pilot._memory_limit_kib():
            raise ValueError("Sampled RSS ceiling is unavailable")
        for index, row in enumerate(schedule, start=1):
            number = str(index)
            receipt = _receipt_path(destination, row)
            prior = jobs.get(number)
            if prior is not None:
                previous, _, _ = manifests[prior["run"]]
                aid = pilot._attempt_identity(previous, row, index)
                record = attempts.get(number)
                if record is None:
                    record = {"status": "interrupted", "reason": "lost charged worker"}
                    if "frozen_worker" in previous:
                        record["expected_producer"] = frozen.expected(previous, aid["input"])
                    _write_checkpoint(receipt, kind=KIND, identity=aid, payload=record)
                    attempts[number] = record
                if prior["status"] != record["status"]:
                    prior["status"] = cast(str, record["status"])
                    _write_state(path, destination, state)
                continue
            # Workers also verify the exact bytes they read, even if an edit occurs after this check.
            _manifest(destination, run, schedule, provenance)
            aid = pilot._attempt_identity(identity, row, index)
            expected = frozen.expected(identity, aid["input"])
            jobs[number] = {"run": run, "status": "started"}
            _write_state(path, destination, state)
            receipt.parent.mkdir(parents=True, exist_ok=True)
            try:
                result = (runner or _dispatch)(
                    repo,
                    row,
                    receipt.parent,
                    lock.fileno(),
                    producer_dir=producer_dir,
                    expected=expected,
                )
            except KeyboardInterrupt:
                result = {"status": "interrupted"}
            record = _observed_attempt(result, expected)
            _write_checkpoint(receipt, kind=KIND, identity=aid, payload=record)
            attempts[number] = record
            jobs[number]["status"] = cast(str, record["status"])
            _write_state(path, destination, state)
            print(
                f"{row['case_id']} divisor {row['refinement_divisor']}: {record['status']}",
                file=sys.stderr,
                flush=True,
            )
            if record["status"] in (
                "interrupted",
                "producer_mismatch",
                "memory_monitor_unavailable",
            ):
                break
        report = _report(state, schedule, attempts, manifests)
        pilot.write_summary(destination, report)
        return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "status", "run"))
    args = parser.parse_args()
    repo = Path.cwd().resolve()
    destination = repo / DESTINATION
    result = (
        freeze(repo, destination)
        if args.command == "freeze"
        else execute(repo, destination, launch=args.command == "run")
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
