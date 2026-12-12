"""Run, resume and inspect the eight-slot source-generated UURU pilot."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import platform
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Mapping, MutableMapping, Sequence
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypedDict, cast

from ..spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
    _load_checkpoint,
    _load_json_object,
    _write_checkpoint,
    write_deterministic_report,
)

if TYPE_CHECKING:
    from ..spatial_experiments.l5_reconstruction.uuru_leaf import ClosedUURULeafProblem
    from ..spatial_fourbar_solver.constraints import (
        Array,
        FastLoopProblem,
        IndependentBodyProblem,
        IndependentErrorReport,
    )
    from ..spatial_fourbar_solver.continuation import (
        SeedCorrection,
        SF4ComponentTrace,
        SF4ContinuationSettings,
    )

SCHEMA = "pa_uuru_development_pilot_v1"
CONFIG = Path("configs/sf4/solver_v1.json")
PARENT = Path("outputs/parameter_atlas/pa-uuru-pilot-budget")
CAPS = {"slots": 8, "initial": 8, "shared": 8, "total": 16, "per_case": 3, "seconds": 120}
KIND = "pa-uuru-pilot"
MODULE = "grashof_workspace.parameter_atlas.uuru_pilot"


class AttemptIdentity(TypedDict):
    run: str
    slot: str
    input: str
    attempt: int


class ChargedAttempt(AttemptIdentity):
    kind: str
    status: str


class WitnessAdmission(TypedDict):
    passed: bool
    fast_residual_norm: float | None


class PilotRunner(Protocol):
    def __call__(
        self, repo: Path, row: Mapping[str, object], attempt_dir: Path, lock_fd: int, /
    ) -> dict[str, object]: ...


def load_inputs(
    repo: Path, directory: Path, *, verify_live_producer: bool = True
) -> tuple[dict[str, object], list[dict[str, object]]]:
    manifest = _load_json_object(directory / "input_manifest.json")
    frozen = cast(Mapping[str, object], manifest["inputs"])
    manifest_digest = hashlib.sha256(
        json.dumps(frozen, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()
    if manifest["identity"] != manifest_digest:
        raise StalePilotCheckpointError("Input manifest identity mismatch")
    if verify_live_producer:
        for name, digest in cast(Mapping[str, str], frozen["source_hashes"]).items():
            path = (repo / name).resolve()
            if not path.is_relative_to(repo) or _file_sha(path) != digest:
                raise StalePilotCheckpointError(f"Input producer changed: {name}")
    witnesses_path = directory / "pilot_witnesses.ndjson"
    if _file_sha(witnesses_path) != frozen["pilot_witnesses_sha256"]:
        raise StalePilotCheckpointError("Pilot witness ledger differs from the frozen manifest")
    rows: list[dict[str, object]] = [
        json.loads(line) for line in witnesses_path.read_text().splitlines()
    ]
    queries = {
        item["case_id"]: item
        for item in cast(list[dict[str, object]], frozen["queries"])
        if item["pilot"]
    }
    if not 1 <= len(rows) <= CAPS["slots"] or {row["case_id"] for row in rows} != set(queries):
        raise ValueError(
            "Pilot witness ledger must contain the exact frozen development allocation"
        )
    if len(queries) != len(rows) or any(item["split"] != "train" for item in queries.values()):
        raise ValueError("Pilot allocation requires unique training cases")
    for row in rows:
        case_id = cast(str, row["case_id"])
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", case_id):
            raise ValueError(f"Invalid pilot case ID: {case_id}")
        planned = queries[case_id]
        if row["status"] == "witness_verified":
            capsule = cast(Mapping[str, object], row["geometry"])
            query = cast(Mapping[str, object], capsule["query"])
            if (
                query["parent_group"] != planned["parent_group"]
                or query["split"] != "train"
                or query["query_slot"] != int(case_id.rsplit("-", 1)[-1])
            ):
                raise ValueError(f"Generated query differs from frozen input: {case_id}")
        elif row["status"] != "generation_rejected":
            raise ValueError(f"Unknown witness disposition: {case_id}")
    return manifest, rows


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_identity(
    repo: Path, manifest: Mapping[str, object], rows: Sequence[Mapping[str, object]]
) -> dict[str, object]:
    package = repo / "src/grashof_workspace"
    roots = [
        package / part
        for part in (
            "parameter_atlas",
            "spatial_fourbar_solver",
            "spatial_experiments",
            "spatial4bar_explorer",
        )
    ]
    code_files = {
        str(path.relative_to(repo)): _file_sha(path)
        for root in roots
        for path in sorted(root.rglob("*.py"))
    }
    head = subprocess.check_output(("git", "rev-parse", "HEAD"), cwd=repo, text=True).strip()
    return {
        "schema": SCHEMA,
        "revision": head,
        "code_sha256": _canonical_sha256(code_files),
        "manifest": manifest["identity"],
        "case_inputs_sha256": _canonical_sha256(rows),
        "solver_config_sha256": _file_sha(repo / CONFIG),
        "runtime": {
            "python": platform.python_version(),
            "numpy": version("numpy"),
            "scipy": version("scipy"),
            "platform": platform.platform(),
        },
        "caps": CAPS,
    }


def _memory_limit_kib() -> int | None:
    """Half reclaimable memory (sampled at launch), capped at 4 GiB."""
    proc_mem = Path("/proc/meminfo")
    if proc_mem.is_file():
        match = re.search(r"^MemAvailable:\s+(\d+)\s+kB", proc_mem.read_text(), re.MULTILINE)
        return min(4 * 1024**2, int(match[1]) // 2) if match else None
    if sys.platform == "darwin":
        out = subprocess.check_output(("vm_stat",), text=True, timeout=2)
        page = re.search(r"page size of (\d+) bytes", out)
        counts = re.findall(r"^Pages (?:free|inactive|speculative):\s+(\d+)\.", out, re.MULTILINE)
        if page and len(counts) == 3:
            return min(4 * 1024**2, int(page[1]) * sum(map(int, counts)) // 2048)
    return None


def _case_job(
    repo: Path,
    row: Mapping[str, object],
    attempt_dir: Path,
    lock_fd: int,
    *,
    worker_command: tuple[str, ...] | None = None,
) -> dict[str, object]:
    start = time.monotonic()
    deadline = start + CAPS["seconds"]
    memory = _memory_limit_kib()
    if not memory and "refinement_divisor" in row:
        return {
            "status": "memory_budget_unavailable",
            "wall_seconds": time.monotonic() - start,
            "rss_samples": 0,
        }
    peak = 0
    samples = 0
    status = "worker_failed"
    manifest = attempt_dir / "worker-input.json"
    raw_result = attempt_dir / "worker-result.json"
    write_deterministic_report(manifest, row)
    environment = {
        **os.environ,
        "PA_JOB_DEADLINE": str(deadline),
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "VECLIB_MAXIMUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
    }
    if time.monotonic() >= deadline:
        return {
            "status": "time_budget_exhausted",
            "wall_seconds": time.monotonic() - start,
            "peak_sampled_rss_kib": None,
            "sampled_rss_cap_kib": memory,
            "rss_samples": 0,
        }
    with (
        (attempt_dir / "worker.log").open("w") as log,
        subprocess.Popen(
            (
                *(worker_command or (sys.executable, "-B", "-m", MODULE, "_worker")),
                str(manifest),
                str(raw_result),
            ),
            cwd=attempt_dir if row.get("protocol") == "pa04-reciprocal-development-v1" else repo,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            pass_fds=(lock_fd,),
        ) as job,
    ):
        try:
            while job.poll() is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    status = "time_budget_exhausted"
                    job.kill()
                    break
                reading = subprocess.run(
                    ("ps", "-o", "rss=", "-p", str(job.pid)),
                    capture_output=True,
                    text=True,
                    timeout=min(2, remaining),
                    check=False,
                )
                rss = reading.stdout.strip()
                if rss.isdigit():
                    samples += 1
                    peak = max(peak, int(rss))
                    if memory and peak >= memory:
                        status = "memory_budget_exhausted"
                        job.kill()
                        break
                elif worker_command and job.poll() is None:
                    status = "memory_monitor_unavailable"
                    job.kill()
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0 and job.poll() is None:
                    status = "time_budget_exhausted"
                    job.kill()
                    break
                try:
                    job.wait(timeout=max(0.0, min(0.25, remaining)))
                except subprocess.TimeoutExpired:
                    pass
        except KeyboardInterrupt:
            status = "interrupted"
            job.kill()
        except subprocess.TimeoutExpired:
            status = "time_budget_exhausted"
            job.kill()
        except OSError:
            if not worker_command:
                raise
            status = "memory_monitor_unavailable"
            job.kill()
        finally:
            job.wait(timeout=5)
    elapsed = time.monotonic() - start
    if elapsed > CAPS["seconds"] and status == "worker_failed":
        status = "time_budget_exhausted"
    result = (
        _load_json_object(raw_result)
        if job.returncode == 0 and raw_result.exists() and elapsed <= CAPS["seconds"]
        else {"status": status, "worker_exit_code": job.returncode}
    )
    observation_path = attempt_dir / "worker-observation.json"
    observation = (
        {
            "observed_producer": _load_json_object(observation_path)
            if observation_path.exists()
            else None
        }
        if worker_command
        else {}
    )
    return {
        "evidence": result,
        **observation,
        "status": result["status"],
        "wall_seconds": elapsed,
        "peak_sampled_rss_kib": peak if samples else None,
        "sampled_rss_cap_kib": memory,
        "rss_samples": samples,
    }


def _load_or_create(
    path: Path, identity: Mapping[str, object], payload: dict[str, object]
) -> dict[str, object]:
    if path.exists():
        return _load_checkpoint(path, expected_kind=KIND, expected_identity=identity)[0]
    _write_checkpoint(path, kind=KIND, identity=identity, payload=payload)
    return payload


def _attempt_identity(
    identity: Mapping[str, object], row: Mapping[str, object], index: int
) -> AttemptIdentity:
    return {
        "run": _canonical_sha256(identity),
        "slot": cast(str, row["case_id"]),
        "input": _canonical_sha256(row),
        "attempt": index,
    }


def execute(
    repo: Path,
    run_dir: Path,
    parent_dir: Path,
    manifest: Mapping[str, object],
    rows: Sequence[Mapping[str, object]],
    identity: Mapping[str, object],
    *,
    limit: int,
    retry_interrupted: bool,
    runner: PilotRunner = _case_job,
) -> dict[str, object]:
    """Charge before launch; checksum each immutable result; serialize all workers."""
    if not 0 <= limit <= CAPS["slots"]:
        raise ValueError("Per-invocation limit must be between zero and eight")
    parent_dir.mkdir(parents=True, exist_ok=True)
    with (parent_dir / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = parent_dir / "budget.json"
        budget_identity = {"schema": SCHEMA, "caps": CAPS}
        budget = _load_or_create(path, budget_identity, {"jobs": []})
        run_path = run_dir / "run.json"
        _load_or_create(run_path, identity, {"manifest_identity": manifest["identity"]})
        run_digest = _canonical_sha256(identity)
        layout = {row["case_id"]: row for row in rows}
        started = 0
        jobs = cast(list[ChargedAttempt], budget["jobs"])
        for job in jobs:
            if job["run"] != run_digest or job["status"] != "started":
                continue
            row = layout[job["slot"]]
            attempt = run_dir / cast(str, row["case_id"]) / str(job["attempt"])
            receipt = attempt / "receipt.json"
            aid = _attempt_identity(identity, row, job["attempt"])
            if not receipt.exists():
                _write_checkpoint(
                    receipt,
                    kind=KIND,
                    identity=aid,
                    payload={
                        "status": "interrupted",
                        "reason": "Charged attempt has no completed receipt",
                    },
                )
            stored, _ = _load_checkpoint(receipt, expected_kind=KIND, expected_identity=aid)
            job["status"] = cast(str, stored["status"])
        _write_checkpoint(path, kind=KIND, identity=budget_identity, payload=budget)
        summarize(run_dir, rows, identity, budget)
        for row in rows:
            if started >= limit or len(jobs) >= CAPS["total"]:
                break
            if row["status"] != "witness_verified":
                continue
            slot = cast(str, row["case_id"])
            previous = [item for item in jobs if item["slot"] == slot]
            current = [item for item in previous if item["run"] == run_digest]
            if current and current[-1]["status"] != "interrupted":
                continue
            if previous and (
                not retry_interrupted or (not current and previous[-1]["status"] != "interrupted")
            ):
                continue
            initial = not previous
            kind = "initial" if initial else "shared"
            if (
                len(previous) >= CAPS["per_case"]
                or sum(item["kind"] == kind for item in jobs) >= CAPS[kind]
            ):
                continue
            index = len(previous) + 1
            aid = _attempt_identity(identity, row, index)
            attempt = run_dir / slot / str(index)
            attempt.mkdir(parents=True, exist_ok=True)
            job = {**aid, "kind": kind, "status": "started"}
            jobs.append(job)
            _write_checkpoint(path, kind=KIND, identity=budget_identity, payload=budget)
            started += 1
            try:
                result = runner(repo, row, attempt, lock.fileno())
            except KeyboardInterrupt:
                result = {"status": "interrupted"}
            _write_checkpoint(attempt / "receipt.json", kind=KIND, identity=aid, payload=result)
            job["status"] = cast(str, result["status"])
            _write_checkpoint(path, kind=KIND, identity=budget_identity, payload=budget)
            print(f"{slot} attempt {index}: {result['status']}", flush=True)
            if result["status"] == "interrupted":
                break
        return budget


def summarize(
    run_dir: Path,
    rows: Sequence[Mapping[str, object]],
    identity: Mapping[str, object],
    budget: Mapping[str, object],
) -> dict[str, object]:
    run_digest = _canonical_sha256(identity)
    jobs = cast(list[ChargedAttempt], budget["jobs"])
    slots = []
    for row in rows:
        slot_id = cast(str, row["case_id"])
        attempts = []
        for job in jobs:
            if job["slot"] != slot_id or job["run"] != run_digest:
                continue
            path = run_dir / slot_id / str(job["attempt"]) / "receipt.json"
            record = (
                _load_checkpoint(
                    path,
                    expected_kind=KIND,
                    expected_identity=_attempt_identity(identity, row, job["attempt"]),
                )[0]
                if path.exists()
                else {"status": "started"}
            )
            if job["status"] != "started" and record["status"] != job["status"]:
                raise StalePilotCheckpointError(f"Budget ledger and receipt disagree: {slot_id}")
            evidence = cast(Mapping[str, object], record.get("evidence", {}))
            attempts.append(
                {
                    "attempt": job["attempt"],
                    "status": record["status"],
                    "receipt": str(path.relative_to(run_dir)),
                    "wall_seconds": record.get("wall_seconds"),
                    "peak_sampled_rss_kib": record.get("peak_sampled_rss_kib"),
                    "termination": evidence.get("termination"),
                    "motion_points": evidence.get("motion_points", 0),
                    "source_verification": evidence.get("source_verification"),
                }
            )
        status = (
            attempts[-1]["status"]
            if attempts
            else ("queued" if row["status"] == "witness_verified" else row["status"])
        )
        slots.append(
            {
                "case_id": slot_id,
                "status": status,
                "generation_status": row["status"],
                "generation_reason": row.get("reason"),
                "attempts": attempts,
            }
        )
    return {
        "run_sha256": run_digest,
        "identity": identity,
        "slots": slots,
        "status_counts": dict(Counter(item["status"] for item in slots)),
        "charged_jobs": len(jobs),
        "charged_by_allocation": dict(Counter(job["kind"] for job in jobs)),
    }


SOURCE_TOLERANCE = 1e-8
SOURCE_RESIDUALS = {
    "max_position_m": "position_residual_m",
    "max_orientation_rad": "orientation_residual_rad",
    "max_pointing_norm": "pointing_residual_norm",
}


def _source_verification(
    rays: Sequence[Sequence[Mapping[str, object]]], reference_length: float
) -> dict[str, object]:
    samples = [sample for ray in rays for sample in ray]
    maxima: dict[str, float | None] = {}
    for maximum, residual in SOURCE_RESIDUALS.items():
        values = [cast(float | None, sample[residual]) for sample in samples]
        maxima[maximum] = (
            max(cast(list[float], values))
            if values and all(value is not None for value in values)
            else None
        )
    position = maxima["max_position_m"]
    orientation = maxima["max_orientation_rad"]
    pointing = maxima["max_pointing_norm"]
    passed = (
        position is not None
        and orientation is not None
        and pointing is not None
        and position / reference_length <= SOURCE_TOLERANCE
        and orientation <= SOURCE_TOLERANCE
        and pointing <= SOURCE_TOLERANCE
    )
    return {
        "status": "not_evaluated" if not samples else "passed" if passed else "failed",
        "passed": passed,
        "sample_count": len(samples),
        **maxima,
    }


def _trace_status(trace: SF4ComponentTrace, source_verification: Mapping[str, object]) -> str:
    from ..spatial_fourbar_solver.continuation import SeedStatus

    if trace.seed.status is SeedStatus.PHYSICAL_SINGULAR:
        return "physical_singular_witness"
    if trace.seed.status is not SeedStatus.ACCEPTED:
        return "continuation_seed_rejected"
    if not source_verification["sample_count"]:
        return "empty_trace"
    if not source_verification["passed"]:
        return "source_verification_failed"
    if trace.returned:
        return "returned_numerical"
    if any(len(ray.points) > 1 for ray in trace.rays):
        return "partial_trace"
    return "verified_witness_only"


def _audit_witness(
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    seed: Array,
    settings: SF4ContinuationSettings,
) -> tuple[WitnessAdmission, IndependentErrorReport]:
    import numpy as np

    fast_residual = float(np.linalg.norm(fast.residual(seed)))
    audit = independent.error_report(independent.pose_vector_from_coordinates(seed))
    passed = (
        0 <= fast_residual <= settings.corrector_residual_tolerance
        and 0
        <= audit.maximum_normalized_translation_error
        <= settings.independent_translation_tolerance
        and 0 <= audit.maximum_angular_constraint_error <= settings.independent_angular_tolerance
        and audit.revolute_orientation_hemisphere_ok
    )
    return {
        "passed": passed,
        "fast_residual_norm": fast_residual if math.isfinite(fast_residual) else None,
    }, audit


def _worker(
    input_path: Path,
    output: Path,
    *,
    row: Mapping[str, object] | None = None,
    config_bytes: bytes | None = None,
    observed_producer: Mapping[str, object] | None = None,
) -> None:
    """One attempt: witness admission, trace and independent source-output check."""
    signal.alarm(CAPS["seconds"])
    import numpy as np

    from ..spatial_experiments.l5_behavior_atlas.models import MechanismGeometryRecord
    from ..spatial_experiments.l5_behavior_atlas.uuru_geometry import (
        UURU_GEOMETRY_SCHEMA_ID,
        reconstruct_uuru_problem,
    )
    from ..spatial_fourbar_solver.constraints import FastLoopProblem, IndependentBodyProblem
    from ..spatial_fourbar_solver.continuation import (
        SF4ContinuationSettings,
        refinement_settings,
    )
    from ..spatial_fourbar_solver.models import SpatialFourBarGeometry
    from ..spatial_fourbar_solver.source_uuru import FIXED_LAMBDA_MAP

    row = _load_json_object(input_path) if row is None else row
    capsule = cast(Mapping[str, object], row["geometry"])
    standalone = cast(Mapping[str, object], capsule["standalone"])
    geometry = SpatialFourBarGeometry.from_json_dict(
        cast(Mapping[str, object], standalone["geometry"])
    )
    if (
        geometry.geometry_sha256 != standalone["geometry_sha256"]
        or standalone.get("coordinate_map") != FIXED_LAMBDA_MAP
    ):
        raise ValueError("Standalone geometry or fixed-lambda map identity mismatch")
    if any(
        c.physical_limit is not None or not c.periodic or c.period != math.tau
        for j in geometry.joints
        for c in j.coordinates
    ):
        raise ValueError("Pilot accepts only unrestricted 2*pi-periodic coordinates")
    source_geometry = MechanismGeometryRecord.from_payload(
        geometry_schema_id=UURU_GEOMETRY_SCHEMA_ID,
        payload=cast(Mapping[str, object], capsule["source"]),
    )
    if source_geometry.geometry_sha256 != standalone["source_geometry_sha256"]:
        raise ValueError("Source geometry identity mismatch")
    source = reconstruct_uuru_problem(source_geometry)
    query = cast(Mapping[str, object], capsule["query"])
    if query["source_coordinates"] != standalone["source_coordinates"]:
        raise ValueError("Source query and planted coordinates disagree")
    if (
        query["chart_id"] != source.chart.chart_id
        or query["chart_sequence"] != source.chart.sequence
        or query["lambda_rad"] != source.lambda_fixed
        or tuple(cast(Sequence[float], query["target_m"])) != source.p_star
    ):
        raise ValueError("Source query and geometry disagree")
    local = np.asarray(cast(Sequence[float], query["tool_direction_local"]))
    expected_local = source.independent_chain.R0_array.T @ source.independent_chain.d0_array
    if np.linalg.norm(local - expected_local) > 1e-10:
        raise ValueError("Tool-local output map does not match source geometry")

    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    config_bytes = CONFIG.read_bytes() if config_bytes is None else config_bytes
    settings = SF4ContinuationSettings.from_solver_config(json.loads(config_bytes))
    observation = {} if observed_producer is None else {"observed_producer": observed_producer}
    divisor = row.get("refinement_divisor", 1)
    if type(divisor) is not int or divisor not in (1, 2, 4):
        raise ValueError("Pilot refinements use only h, h/2, and h/4")
    if divisor != 1:
        settings = refinement_settings(settings, divisor)
    seed = np.asarray(cast(Sequence[float], capsule["standalone_witness"]))
    result = _trace_evidence(
        row,
        seed,
        fast,
        independent,
        source,
        settings,
        hashlib.sha256(config_bytes).hexdigest(),
    )
    write_deterministic_report(output, {**result, **observation})


def _trace_evidence(
    row: Mapping[str, object],
    seed: Array,
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    source: ClosedUURULeafProblem,
    settings: SF4ContinuationSettings,
    config_hash: str,
    *,
    correction: SeedCorrection | None = None,
    timings: MutableMapping[str, float] | None = None,
) -> dict[str, object]:
    """Audit and trace the exact admitted seed and recheck every sampled output."""
    import numpy as np

    from ..spatial_fourbar_solver.behavior import (
        build_component_behavior,
        verify_component_behavior,
    )
    from ..spatial_fourbar_solver.continuation import _trace_corrected_component, trace_component
    from ..spatial_fourbar_solver.source_uuru import lift_fixed_lambda_coordinates

    geometry = fast.geometry
    capsule = cast(Mapping[str, object], row["geometry"])
    query = cast(Mapping[str, object], capsule["query"])
    local = np.asarray(cast(Sequence[float], query["tool_direction_local"]))
    admission, seed_audit = _audit_witness(fast, independent, seed, settings)
    if not admission["passed"]:
        return {
            "status": "invalid_witness",
            "witness_admission": admission,
            "seed_audit": asdict(seed_audit),
            "continuation_seed_status": None,
            "source_verification": _source_verification([], geometry.reference_length),
        }
    start = time.monotonic()
    trace = (
        trace_component(fast, independent, seed, settings)
        if correction is None
        else _trace_corrected_component(fast, independent, correction, settings)
    )
    if timings is not None:
        timings["continuation"] = time.monotonic() - start
    start = time.monotonic()
    sample_rays = []
    for ray in trace.rays:
        samples: list[dict[str, object]] = []
        for point in ray.points:
            lifted = lift_fixed_lambda_coordinates(
                cast(Sequence[float], query["source_coordinates"]), point.lifted_coordinates
            )
            world = source.independent_chain.evaluate(source.physical_q(lifted))
            orientation = source.virtual_R(lifted)
            position_error = float(np.linalg.norm(world.p - source.p_star))
            orientation_error = float(np.linalg.norm(source.residual(lifted)[3:]))
            pointing_error = float(np.linalg.norm(world.d - orientation @ local))
            samples.append(
                {
                    "pointing_world": [float(d) if math.isfinite(d) else None for d in world.d],
                    "source_x": lifted.tolist(),
                    "position_residual_m": position_error
                    if math.isfinite(position_error)
                    else None,
                    "orientation_residual_rad": (
                        orientation_error if math.isfinite(orientation_error) else None
                    ),
                    "pointing_residual_norm": pointing_error
                    if math.isfinite(pointing_error)
                    else None,
                    "designated": geometry.designated_readouts(point.lifted_coordinates),
                }
            )
        sample_rays.append(samples)
    points = [len(ray.points) for ray in trace.rays]
    source_verification = _source_verification(sample_rays, geometry.reference_length)
    if timings is not None:
        timings["source_sample_verification"] = time.monotonic() - start
    status = _trace_status(trace, source_verification)
    behavior = None
    behavior_status = "unavailable"
    trace_payload: object = asdict(trace)
    try:
        json.dumps(trace_payload, allow_nan=False)
    except ValueError:
        # SF4 uses infinity for a rejection whose residual was never evaluated.
        # Keep the exact categorical diagnostic while writing strict JSON.
        def encode_diagnostic(item: object) -> object:
            if isinstance(item, float) and not math.isfinite(item):
                return {"diagnostic_nonfinite": str(item)}
            if isinstance(item, dict):
                return {key: encode_diagnostic(value) for key, value in item.items()}
            if isinstance(item, (list, tuple)):
                return [encode_diagnostic(value) for value in item]
            return item

        trace_payload = encode_diagnostic(trace_payload)
        behavior_status = "unavailable_nonfinite_trace_diagnostic"
    if (
        status in {"returned_numerical", "partial_trace", "verified_witness_only"}
        and behavior_status == "unavailable"
        and all(points)
    ):
        behavior = build_component_behavior(
            fast,
            trace,
            solver_config_sha256=config_hash,
            component_id=cast(str, row["case_id"]) + ":seed",
        )
        verification = verify_component_behavior(
            behavior,
            expected_geometry_sha256=geometry.geometry_sha256,
            expected_solver_config_sha256=config_hash,
        )
        if not verification.valid:
            raise ValueError(f"Behavior record verification failed: {verification}")
        behavior_status = "numerical_record_verified"
    return {
        "status": status,
        "case": row,
        "trace": trace_payload,
        "witness_admission": admission,
        "seed_audit": asdict(seed_audit),
        "continuation_seed_status": trace.seed.status.value,
        "termination": [ray.termination.value for ray in trace.rays],
        "motion_points": sum(max(0, count - 1) for count in points),
        "source_verification": source_verification,
        "output_samples": sample_rays,
        "behavior": None if behavior is None else behavior.to_json_dict(),
        "behavior_status": behavior_status,
        "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
        "provenance": "mechanism_explorer_only",
        "accepted_for_reconstruction": False,
    }


def write_summary(run_dir: Path, report: Mapping[str, object]) -> Path:
    """Keep a separate immutable snapshot for each ledger state."""
    destination = run_dir / "summaries" / (_canonical_sha256(report) + ".json")
    write_deterministic_report(destination, report)
    return destination


def recorded_identity(
    run_dir: Path, manifest: Mapping[str, object], rows: Sequence[Mapping[str, object]]
) -> dict[str, object]:
    """Audit an older producer's evidence without making it executable."""
    checkpoint = run_dir / "run.json"
    identity = cast(dict[str, object], _load_json_object(checkpoint)["identity"])
    _load_checkpoint(checkpoint, expected_kind=KIND, expected_identity=identity)
    if (
        identity["schema"] != SCHEMA
        or identity["manifest"] != manifest["identity"]
        or identity["case_inputs_sha256"] != _canonical_sha256(rows)
    ):
        raise StalePilotCheckpointError("Frozen inputs do not match the recorded producer")
    return identity


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "status", "summarize", "_worker"))
    parser.add_argument("worker_paths", nargs="*")
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--retry-interrupted", action="store_true")
    parser.add_argument(
        "--recorded",
        action="store_true",
        help="audit stored producer identity without launching jobs",
    )
    args = parser.parse_args()
    if args.command == "_worker":
        _worker(*map(Path, args.worker_paths))
        return
    if args.inputs is None or args.run_dir is None:
        parser.error("--inputs and --run-dir are required")
    if args.recorded and args.command == "run":
        parser.error("--recorded is supported for status and summarize only")
    repo = Path.cwd().resolve()
    directory = args.run_dir.resolve()
    manifest, rows = load_inputs(repo, args.inputs, verify_live_producer=not args.recorded)
    identity = (
        recorded_identity(directory, manifest, rows)
        if args.recorded
        else run_identity(repo, manifest, rows)
    )
    if args.command == "run":
        budget = execute(
            repo,
            directory,
            repo / PARENT,
            manifest,
            rows,
            identity,
            limit=args.limit,
            retry_interrupted=args.retry_interrupted,
        )
    else:
        _load_checkpoint(directory / "run.json", expected_kind=KIND, expected_identity=identity)
        budget, _ = _load_checkpoint(
            repo / PARENT / "budget.json",
            expected_kind=KIND,
            expected_identity={"schema": SCHEMA, "caps": CAPS},
        )
    report = summarize(directory, rows, identity, budget)
    if args.command != "status":
        write_summary(directory, report)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
