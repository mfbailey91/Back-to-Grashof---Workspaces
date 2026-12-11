"""Freeze, execute and audit the four authorized reciprocal PA-04 jobs."""

from __future__ import annotations

import argparse
import base64
import fcntl
import gzip
import json
import math
import sys
from contextlib import contextmanager
from pathlib import Path

from ..spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
    _load_checkpoint,
    _load_json_object,
    _write_checkpoint,
)
from . import uuru_confirmation as confirmation
from . import uuru_frozen_worker as frozen
from . import uuru_pa04 as experiment
from . import uuru_pilot as pilot
from . import uuru_warm_start as warm

ROOT = Path("outputs/parameter_atlas/pa04-20261210")
DESTINATION = ROOT / "run"
KIND = "pa-uuru-pa04"
CAPS = {"jobs": 4, "seconds": 120, "workers": 1, "automatic_retries": 0}
AUTHORITY_ID = {"allocation": experiment.ALLOCATION, "caps": CAPS}
CONFIG_SHA = "ee6cbc1bad905619e01bb47a84590f4585cc932450a7b7717f9ff57edbeec4ab"


def _checkpoint(path, identity):
    return _load_checkpoint(path, expected_kind=KIND, expected_identity=identity)[0]


def _authority(repo):
    return confirmation._authority(repo).parent / experiment.ALLOCATION


@contextmanager
def _locked(repo, destination):
    if destination.resolve() != (repo / DESTINATION).resolve():
        raise ValueError("Execution requires the canonical PA-04 destination")
    authority = _authority(repo)
    authority.mkdir(parents=True, exist_ok=True)
    with (authority / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield authority / "authorization.json", lock


def _check_historical(repo):
    """Audit protected inputs and recorded confirmations without launching workers."""
    status = confirmation.status(repo, repo / confirmation.DESTINATION)
    if (
        status["allocation_sha256"] != experiment.CONFIRMATION_RUN
        or status["historical_jobs"] != 12
        or status["charged_jobs"] != 6
        or status["cumulative_jobs"] != 18
    ):
        raise StalePilotCheckpointError("The confirmed 18-job lineage does not match")
    return status


def _inputs(repo, status):
    source = repo / confirmation.DESTINATION
    parent = confirmation._version(source, experiment.CONFIRMATION_RUN)
    confirmed = _load_json_object(parent / "manifest.json")["identity"]
    schedule = confirmation._checkpoint(parent / "manifest.json", confirmed)["schedule"]
    prior_audit = _load_json_object(
        repo / "outputs/parameter_atlas/pa-confirmation-20261210/confirmation-audit.json"
    )
    if prior_audit["producer_run_sha256"] != experiment.CONFIRMATION_RUN:
        raise StalePilotCheckpointError("The signed confirmation audit belongs to another producer")
    expected = {
        (item["case_id"], item["divisor"]): item["receipt_sha256"] for item in prior_audit["jobs"]
    }
    packets, cases, scoring = {}, {}, {}
    for slot, (expected_index, expected_h4) in experiment.CONTROL_POINTS.items():
        control = status["controls"][slot]
        if control["status"] != "qualified_numerical":
            raise ValueError("Both reciprocal controls must have qualified numerical references")
        receipts = []
        for divisor in (1, 2, 4):
            raw = (source / slot / str(divisor) / "receipt.json").read_bytes()
            digest = frozen._sha(raw)
            if digest != expected[slot, divisor]:
                raise StalePilotCheckpointError(f"Confirmation receipt {slot}/{divisor} changed")
            receipts.append(
                {
                    "divisor": divisor,
                    "sha256": digest,
                    "gzip_base64": base64.b64encode(gzip.compress(raw, mtime=0)).decode(),
                }
            )
        if digest != expected_h4:
            raise StalePilotCheckpointError("The prescribed donor receipt changed")
        points = json.loads(raw)["payload"]["evidence"]["trace"]["rays"][0]["points"]
        index = experiment.selected_point(points)
        if index != expected_index:
            raise StalePilotCheckpointError("The prescribed donor sample changed")
        capsule = next(
            r["geometry"] for r in schedule if r["case_id"] == slot and r["refinement_divisor"] == 4
        )
        cases[slot] = warm.Case.from_capsule(slot, capsule)
        if cases[slot].query.split != "train" or cases[slot].query.chart_id != "ZYZ_WORLD":
            raise ValueError("Unexpected split or output chart")
        packets[slot] = {
            "case": slot,
            "point_index": index,
            "coordinate_sha256": _canonical_sha256(points[index]["lifted_coordinates"]),
            "receipts": receipts,
        }
        scoring[slot] = {"signed_a_winding": control["signed_winding"], "h4_receipt_sha256": digest}
    first, second = cases.values()
    if first.query.parent_group == second.query.parent_group:
        raise ValueError("Development donors must be parent-disjoint from their targets")
    metric = warm.distance(
        warm.features(first.geometry, first.query), warm.features(second.geometry, second.query)
    )
    if metric is None or not (
        0 <= metric <= experiment.MAX_DISTANCE
        and math.isclose(metric, 0.08921920318538133, abs_tol=1e-12, rel_tol=0)
    ):
        raise ValueError("The reciprocal donor no longer passes the frozen distance gate")
    rows = []
    for slot, method in experiment.SCHEDULE:
        capsule = next(r["geometry"] for r in schedule if r["case_id"] == slot)
        row = {
            "case_id": slot,
            "geometry": capsule,
            "method": method,
            "refinement_divisor": 2,
            "protocol": experiment.ALLOCATION,
        }
        if method == "assisted":
            other = second.case_id if slot == first.case_id else first.case_id
            row["donor"] = packets[other]
        rows.append(row)
    return {
        "schedule": rows,
        "scoring_only": scoring,
        "distance": metric,
        "index": {"k": 1, "max_distance": experiment.MAX_DISTANCE, "tie": "case_id"},
        "selection": "h/4 positive accepted interior sample nearest one-quarter final arclength",
        "winding": "SF4 A / source beta increment, aligned at nominated target anchor",
    }


def freeze(repo, destination):
    with _locked(repo, destination) as (authority, _lock):
        manifest_path = destination / "manifest.json"
        if (
            authority.exists()
            or manifest_path.exists()
            or (destination / "authorization.json").exists()
        ):
            if authority.exists() and manifest_path.exists():
                identity, _, state = _load_run(repo, destination, live=True)
                if state["destination"] == str(destination.resolve()):
                    return identity
            raise StalePilotCheckpointError(
                "An existing PA-04 authorization requires audit, not a new allocation"
            )
        baseline = _check_historical(repo)
        protocol = _inputs(repo, baseline)
        rows = protocol["schedule"]
        config = (repo / pilot.CONFIG).read_bytes()
        source = frozen.source_bytes(repo)
        producer = pilot.run_identity(repo, {"identity": experiment.CONFIRMATION_RUN}, rows)
        if (
            frozen._sha(config) != CONFIG_SHA
            or producer["solver_config_sha256"] != CONFIG_SHA
            or source != frozen.source_bytes(repo)
            or producer != pilot.run_identity(repo, {"identity": experiment.CONFIRMATION_RUN}, rows)
        ):
            raise StalePilotCheckpointError("Producer or unchanged solver config failed capture")
        identity = {
            **AUTHORITY_ID,
            "historical_jobs": 18,
            "confirmation_run": experiment.CONFIRMATION_RUN,
            "protocol_sha256": _canonical_sha256(protocol),
            "producer": producer,
            "frozen_worker": frozen.identity(source),
        }
        frozen.preserve(destination / "producer" / frozen.CONFIG, config)
        frozen.preserve(destination / "producer" / frozen.SOURCE, source)
        _write_checkpoint(manifest_path, kind=KIND, identity=identity, payload=protocol)
        state = {
            "destination": str(destination.resolve()),
            "run": _canonical_sha256(identity),
            "jobs": {},
        }
        _save_state(authority, destination, state)
        return identity


def _save_state(authority, destination, state):
    for path in (authority, destination / "authorization.json"):
        _write_checkpoint(path, kind=KIND, identity=AUTHORITY_ID, payload=state)


def _load_run(repo, destination, *, live):
    manifest = destination / "manifest.json"
    identity = _load_json_object(manifest)["identity"]
    protocol = _checkpoint(manifest, identity)
    rows = protocol["schedule"]
    stage = destination / "producer"
    if (
        any(identity.get(key) != value for key, value in AUTHORITY_ID.items())
        or identity["confirmation_run"] != experiment.CONFIRMATION_RUN
        or _canonical_sha256(protocol) != identity["protocol_sha256"]
        or [(row["case_id"], row["method"]) for row in rows] != list(experiment.SCHEDULE)
        or _canonical_sha256(rows) != identity["producer"]["case_inputs_sha256"]
        or pilot._file_sha(stage / frozen.CONFIG) != CONFIG_SHA
        or pilot._file_sha(stage / frozen.SOURCE) != identity["frozen_worker"]["source_sha256"]
    ):
        raise StalePilotCheckpointError("Frozen PA-04 protocol or producer bytes changed")
    authority = _authority(repo) / "authorization.json"
    if live:
        state = _checkpoint(authority, AUTHORITY_ID)
        if (
            state["destination"] != str(destination.resolve())
            or frozen.identity(frozen.source_bytes(repo)) != identity["frozen_worker"]
            or pilot.run_identity(repo, {"identity": experiment.CONFIRMATION_RUN}, rows)
            != identity["producer"]
        ):
            raise StalePilotCheckpointError(
                "This checkout or live producer does not own the frozen authorization"
            )
    else:
        state = _checkpoint(destination / "authorization.json", AUTHORITY_ID)
        if authority.exists():
            actual = _checkpoint(authority, AUTHORITY_ID)
            if actual["destination"] == str(destination.resolve()):
                state = actual
    if state["run"] != _canonical_sha256(identity) or not state["jobs"].keys() <= {
        "1",
        "2",
        "3",
        "4",
    }:
        raise StalePilotCheckpointError("PA-04 authorization does not match the frozen schedule")
    return identity, protocol, state


def _read_attempts(identity, rows, state, destination):
    attempts = {}
    for number, row in enumerate(rows, start=1):
        key = str(number)
        path = destination / key / "receipt.json"
        charge = state["jobs"].get(key)
        if path.exists():
            if charge is None:
                raise StalePilotCheckpointError("Found an uncharged PA-04 receipt")
            aid = pilot._attempt_identity(identity, row, number)
            record = _checkpoint(path, aid)
            expected = frozen.expected(identity, aid["input"])
            if (
                record["expected_producer"] != expected
                or charge not in ("started", record["status"])
                or (
                    record["status"] != "producer_mismatch"
                    and confirmation._worker_mismatch(record, expected)
                )
            ):
                raise StalePilotCheckpointError(
                    "PA-04 receipt disagrees with charge or producer observation"
                )
            for name, digest in record.get("artifacts", {}).items():
                if pilot._file_sha(path.with_name(name)) != digest:
                    raise StalePilotCheckpointError(f"PA-04 attempt artifact changed: {name}")
            attempts[key] = record
        elif charge not in (None, "started"):
            raise StalePilotCheckpointError("A completed PA-04 receipt is missing")
    return attempts


def _report(identity, protocol, state, attempts):
    scoring = protocol["scoring_only"]
    rows = []
    completed_count = 0
    for number, row in enumerate(protocol["schedule"], start=1):
        key = str(number)
        record = attempts.get(key, {"status": state["jobs"].get(key, "queued")})
        evidence = record.get("evidence", {})
        progress = record.get("worker_progress", {}).get("outcome", {})
        outcome = evidence.get("outcome") or progress
        final = evidence.get("final_evidence") or {}
        result = (evidence.get("outcome") or {}).get("result", {})
        completed = (
            record["status"]
            == evidence.get("status")
            == final.get("status")
            == "returned_numerical"
            and final.get("behavior_status") == "numerical_record_verified"
            and final.get("witness_admission", {}).get("passed") is True
            and final.get("source_verification", {}).get("passed") is True
        )
        completed_count += int(completed)
        winding = result.get("aligned_a_winding")
        if (
            not completed
            or result.get("status") not in ("direct_anchor", "numerical_anchor_encounter")
            or type(winding) is not int
        ):
            winding = None
        truth = scoring[row["case_id"]]["signed_a_winding"]
        rows.append(
            {
                "slot": number,
                "case_id": row["case_id"],
                "method": row["method"],
                "status": record["status"],
                "cost": {
                    k: record.get(k)
                    for k in (
                        "wall_seconds",
                        "peak_sampled_rss_kib",
                        "sampled_rss_cap_kib",
                        "rss_samples",
                    )
                },
                "outcome": outcome,
                "reference_signed_a_winding": truth,
                "aligned_a_winding": winding,
                "agrees_with_reference": None if winding is None else winding == truth,
                "observed_producer": record.get("observed_producer"),
                "receipt": f"{number}/receipt.json" if key in attempts else None,
            }
        )
        partial_result = result or progress.get("result")
        if winding is None and partial_result:
            rows[-1]["partial_result"] = partial_result
    return {
        "allocation": experiment.ALLOCATION,
        "run_sha256": _canonical_sha256(identity),
        "historical_jobs": identity["historical_jobs"],
        "new_charges": len(state["jobs"]),
        "cumulative_jobs": identity["historical_jobs"] + len(state["jobs"]),
        "attempt_counts": {
            "attempted": len(state["jobs"]),
            "completed": completed_count,
            "scored": sum(row["aligned_a_winding"] is not None for row in rows),
        },
        "slots": rows,
        "provenance": "mechanism_explorer_only",
        "accepted_for_reconstruction": False,
        "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
    }


def _dispatch(repo, row, directory, lock, *, expected, producer):
    return pilot._case_job(
        repo, row, directory, lock, worker_command=frozen.command(producer, expected)
    )


def execute(repo, destination, *, launch, runner=None):
    if not launch:
        identity, protocol, state = _load_run(repo, destination, live=False)
        return _report(
            identity,
            protocol,
            state,
            _read_attempts(identity, protocol["schedule"], state, destination),
        )
    with _locked(repo, destination) as (authority, lock):
        identity, protocol, state = _load_run(repo, destination, live=True)
        _check_historical(repo)
        rows = protocol["schedule"]
        attempts = _read_attempts(identity, rows, state, destination)
        jobs = state["jobs"]
        if len(jobs) < CAPS["jobs"] and not pilot._memory_limit_kib():
            raise ValueError("Sampled RSS ceiling is unavailable")
        for number, row in enumerate(rows, start=1):
            key = str(number)
            directory = destination / key
            path = directory / "receipt.json"
            aid = pilot._attempt_identity(identity, row, number)
            expected = frozen.expected(identity, aid["input"])
            if key in jobs:
                if key not in attempts:
                    lost = {
                        "status": "interrupted",
                        "reason": "lost charged PA-04 worker",
                        "expected_producer": expected,
                    }
                    _write_checkpoint(path, kind=KIND, identity=aid, payload=lost)
                    attempts[key] = lost
                if jobs[key] != attempts[key]["status"]:
                    jobs[key] = attempts[key]["status"]
                    _save_state(authority, destination, state)
                continue
            producer = destination / "producer"
            if (
                pilot._file_sha(producer / frozen.SOURCE) != expected["source_sha256"]
                or pilot._file_sha(producer / frozen.CONFIG) != expected["solver_config_sha256"]
            ):
                raise StalePilotCheckpointError("Producer changed before dispatch")
            jobs[key] = "started"
            _save_state(authority, destination, state)
            directory.mkdir(parents=True, exist_ok=True)
            try:
                raw = (runner or _dispatch)(
                    repo, row, directory, lock.fileno(), expected=expected, producer=producer
                )
            except KeyboardInterrupt:
                raw = {"status": "interrupted"}
            record = confirmation._observed_attempt(raw, expected)
            record["artifacts"] = {
                name: pilot._file_sha(directory / name)
                for name in (
                    "worker-progress.json",
                    "candidate-evidence.json",
                    "worker-result.json",
                    frozen.OBSERVATION,
                )
                if (directory / name).exists()
            }
            if (directory / "worker-progress.json").exists():
                record["worker_progress"] = _load_json_object(directory / "worker-progress.json")
            _write_checkpoint(path, kind=KIND, identity=aid, payload=record)
            attempts[key] = record
            jobs[key] = record["status"]
            _save_state(authority, destination, state)
            print(
                f"PA-04 slot {key}, {row['method']}: {record['status']}",
                file=sys.stderr,
                flush=True,
            )
            if record["status"] in (
                "interrupted",
                "producer_mismatch",
                "memory_monitor_unavailable",
            ):
                break
        report = _report(identity, protocol, state, attempts)
        pilot.write_summary(destination, report)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "run", "status"))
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
