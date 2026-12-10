"""A fresh six-slot UURU confirmation allocation; historical jobs stay separate."""

from __future__ import annotations

import argparse
import fcntl
import json
from pathlib import Path

from ..spatial_fourbar_solver.constraints import FastLoopProblem
from ..spatial_fourbar_solver.continuation import SF4ContinuationSettings, refinement_settings
from ..spatial_fourbar_solver.models import SpatialFourBarGeometry
from ..spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
    _load_checkpoint,
    _load_json_object,
    _write_checkpoint,
)
from . import uuru_pilot as pilot
from . import uuru_reference as reference

ALLOCATION = "pa-overnight-reference-confirmation-v1"
KIND = "pa-uuru-confirmation"
CAPS = {"jobs": 6, "per_case": 3, "seconds": 120, "workers": 1, "automatic_retries": 0}
DESTINATION = reference.ROOT / "pa-overnight-20261209" / "confirmation"


def _checkpoint(path, identity):
    return _load_checkpoint(path, expected_kind=KIND, expected_identity=identity)[0]


def _inputs(repo):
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
        "historical_jobs": len(budget["jobs"]),
        "schedule_sha256": _canonical_sha256(schedule),
    }
    return manifest, schedule, provenance


def freeze(repo: Path, destination: Path) -> dict:
    """Freeze the exact schedule and current producer without allocating a job."""
    manifest, schedule, provenance = _inputs(repo)
    producer = pilot.run_identity(repo, manifest, schedule)
    identity = {"allocation": ALLOCATION, "caps": CAPS, **provenance, "producer": producer}
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        config = destination / "solver-config.json"
        source = (repo / pilot.CONFIG).read_bytes()
        if config.exists() and config.read_bytes() != source:
            raise StalePilotCheckpointError("The frozen solver configuration changed")
        manifest_path = destination / "manifest.json"
        if manifest_path.exists():
            if _checkpoint(manifest_path, identity) != {"schedule": schedule}:
                raise StalePilotCheckpointError("The frozen schedule changed")
        else:
            config.write_bytes(source)
            _write_checkpoint(
                manifest_path, kind=KIND, identity=identity, payload={"schedule": schedule}
            )
    return identity


def _load_allocation(repo, destination, *, live):
    manifest_path = destination / "manifest.json"
    identity = _load_json_object(manifest_path)["identity"]
    payload = _checkpoint(manifest_path, identity)
    manifest, schedule, provenance = _inputs(repo)
    bindings = {"allocation": ALLOCATION, "caps": CAPS, **provenance}
    producer = identity["producer"]
    config = destination / "solver-config.json"
    if (
        any(identity.get(key) != value for key, value in bindings.items())
        or payload != {"schedule": schedule}
        or producer["manifest"] != manifest["identity"]
        or producer["case_inputs_sha256"] != provenance["schedule_sha256"]
        or pilot._file_sha(config) != producer["solver_config_sha256"]
        or (live and pilot.run_identity(repo, manifest, schedule) != producer)
    ):
        raise StalePilotCheckpointError("Frozen allocation, inputs, or solver producer changed")
    settings = SF4ContinuationSettings.from_solver_config(_load_json_object(config))
    return identity, schedule, settings


def _receipt_path(destination, row):
    return destination / row["case_id"] / str(row["refinement_divisor"]) / "receipt.json"


def _report(identity, schedule, attempts, settings):
    cases = {}
    for row, attempt in zip(schedule, attempts, strict=True):
        cases.setdefault(row["case_id"], []).append((row, attempt))
    config_hash = identity["producer"]["solver_config_sha256"]
    outcomes = {}
    for slot, entries in cases.items():
        row = entries[0][0]
        geometry = SpatialFourBarGeometry.from_json_dict(row["geometry"]["standalone"]["geometry"])
        problem = FastLoopProblem(geometry)
        traces, details = [], []
        for row, attempt in entries:
            divisor = row["refinement_divisor"]
            evidence = attempt.get("evidence", {})
            detail = {key: value for key, value in attempt.items() if key != "evidence"}
            detail.update(
                divisor=divisor,
                termination=evidence.get("termination"),
                source_verification=evidence.get("source_verification"),
            )
            try:
                trace = reference._validated_trace(
                    problem, attempt, row, refinement_settings(settings, divisor), config_hash
                )
            except ValueError as error:
                detail["trace_gate"] = str(error)
            else:
                traces.append(trace)
                detail["trace_gate"] = "passed"
            details.append(detail)
        result = (
            reference._qualify(problem, row, config_hash, traces)
            if len(traces) == len(reference.DIVISORS)
            else {"status": "insufficient_evidence", "signed_winding": None}
        )
        outcomes[slot] = {**result, "attempts": details}
    charged = sum(attempt["status"] != "queued" for attempt in attempts)
    return {
        "allocation_sha256": _canonical_sha256(identity),
        "charged_jobs": charged,
        "historical_jobs": identity["historical_jobs"],
        "cumulative_jobs": identity["historical_jobs"] + charged,
        "provenance": "mechanism_explorer_only",
        "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
        "accepted_for_reconstruction": False,
        "controls": outcomes,
    }


def execute(repo: Path, destination: Path, *, launch: bool, runner=None) -> dict:
    """Audit existing slots or fill uncharged ones; a charged slot is never relaunched."""
    with (destination / "worker.lock").open("r") as lock:
        fcntl.flock(lock, (fcntl.LOCK_EX if launch else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        identity, schedule, settings = _load_allocation(repo, destination, live=launch)
        ledger_path = destination / "budget.json"
        ledger = _checkpoint(ledger_path, identity) if ledger_path.exists() else {"jobs": {}}
        charges = ledger["jobs"]
        slots = {
            str(index): (row, pilot._attempt_identity(identity, row, index))
            for index, row in enumerate(schedule, start=1)
        }
        if not charges.keys() <= slots.keys():
            raise StalePilotCheckpointError("Unscheduled charge in confirmation ledger")
        attempts = {}
        for number, (row, aid) in slots.items():
            path = _receipt_path(destination, row)
            if path.exists():
                record = _checkpoint(path, aid)
                if number not in charges or charges[number] not in ("started", record["status"]):
                    raise StalePilotCheckpointError(f"Receipt and charge disagree at {path}")
                attempts[number] = record
            elif number in charges and charges[number] != "started":
                raise StalePilotCheckpointError(f"Charged completion is missing at {path}")
        if (
            launch
            and runner is None
            and len(charges) < CAPS["jobs"]
            and not pilot._memory_limit_kib()
        ):
            raise ValueError("Sampled RSS ceiling is unavailable")
        if launch:
            for number, (row, aid) in slots.items():
                path = _receipt_path(destination, row)
                if number in charges:
                    if number not in attempts:
                        attempts[number] = {
                            "status": "interrupted",
                            "reason": "lost charged worker",
                        }
                        _write_checkpoint(path, kind=KIND, identity=aid, payload=attempts[number])
                    if charges[number] != attempts[number]["status"]:
                        charges[number] = attempts[number]["status"]
                        _write_checkpoint(ledger_path, kind=KIND, identity=identity, payload=ledger)
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                charges[number] = "started"
                _write_checkpoint(ledger_path, kind=KIND, identity=identity, payload=ledger)
                try:
                    result = (runner or pilot._case_job)(repo, row, path.parent, lock.fileno())
                except KeyboardInterrupt:
                    result = {"status": "interrupted"}
                _write_checkpoint(path, kind=KIND, identity=aid, payload=result)
                attempts[number] = result
                charges[number] = result["status"]
                _write_checkpoint(ledger_path, kind=KIND, identity=identity, payload=ledger)
                if result["status"] == "interrupted":
                    break
        report = _report(
            identity,
            schedule,
            [attempts.get(key, {"status": charges.get(key, "queued")}) for key in slots],
            settings,
        )
        if launch:
            pilot.write_summary(destination, report)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "status"))
    args = parser.parse_args()
    repo = Path.cwd().resolve()
    destination = repo / DESTINATION
    result = (
        freeze(repo, destination)
        if args.command == "freeze"
        else execute(repo, destination, launch=False)
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
