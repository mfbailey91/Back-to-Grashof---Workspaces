"""Run the one-authorized, direct, six-parent fixed-lambda transect."""

from __future__ import annotations

import argparse
import fcntl
import json
import math
import subprocess
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import NotRequired, Protocol, TextIO, TypedDict, cast

import numpy as np
from numpy.typing import NDArray

from ..spatial_experiments.l5_reconstruction.models import L5PositiveControlGeometry
from ..spatial_experiments.l5_reconstruction.positive_control import (
    direction_oracle,
    point_completeness_oracle,
)
from ..spatial_fourbar_solver.constraints import FastLoopProblem
from ..spatial_fourbar_solver.continuation import (
    SF4ComponentTrace,
    SF4ContinuationSettings,
    refinement_settings,
)
from ..spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _atomic_write_bytes,
    _canonical_sha256,
    _load_checkpoint,
    _load_json_object,
    _write_checkpoint,
)
from . import uuru, uuru_manifest
from . import uuru_confirmation as confirmation
from . import uuru_frozen_worker as frozen
from . import uuru_pa04_run as pa04
from . import uuru_pilot as pilot
from . import uuru_reference as reference
from . import uuru_warm_start as warm

ALLOCATION = "pa-direct-transect-20261211-v1"
DESTINATION = reference.ROOT / "pa-direct-transect-20261211"
PROPOSAL = Path("docs/methods/parameter_atlas/PA_04_DIRECT_TRANSECT_PROPOSAL.md")
PARENTS = (
    (0.68, 0.1600, "complete_sphere_full_circle"),
    (0.68, 0.1665, "partial_sphere_full_circle"),
    (0.68, 0.1730, "partial_sphere_partial_circle"),
    (0.98, 0.1940, "complete_sphere_full_circle"),
    (0.98, 0.2010, "partial_sphere_full_circle"),
    (0.98, 0.2080, "partial_sphere_partial_circle"),
)
CAPS = {
    "jobs": 18,
    "seconds": 120,
    "sampled_rss_kib": 4 * 1024**2,
    "workers": 1,
    "automatic_retries": 0,
}


class _Authority(TypedDict):
    allocation: str
    caps: dict[str, int]


AUTHORITY_ID: _Authority = {"allocation": ALLOCATION, "caps": CAPS}
REPORT_TOL_RAD = 0.02
ORACLE_TOL_M = 1e-10
ARTIFACTS = (
    "worker-input.json",
    "worker-result.json",
    frozen.OBSERVATION,
    "worker.log",
)


class _Scope(TypedDict):
    provenance: str
    source_component_identity: str
    accepted_for_reconstruction: bool


SCOPE: _Scope = {
    "provenance": "mechanism_explorer_only",
    "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
    "accepted_for_reconstruction": False,
}


_Intervals = list[list[float]]


class _Query(TypedDict):
    target_m: list[float]
    lambda_rad: float
    source_coordinates: list[float]
    parent_group: str


class _Parent(TypedDict):
    architecture_id: str
    L1: float
    L2: float
    tool_offset: float
    r_min: float
    r_max: float
    home_pointing: list[float]
    home_wrist_center: list[float]
    home_tool_point: list[float]
    parent_family: str
    parent_joint_roles: list[str]
    natural_child_family: str
    natural_child_joint_roles: list[str]
    joint_limits: str


class _Closure(TypedDict):
    basis: list[list[float]]
    reference: list[list[float]]


class _Capsule(TypedDict):
    parent: _Parent
    query: _Query
    source: Mapping[str, object]


class _Analytical(TypedDict):
    sphere: str
    circle: str
    sphere_margins_m: list[float]
    circle_margins_m: list[float]
    arc_rad: float
    beta_intervals_mod_tau: _Intervals
    beta_endpoints: list[float]


class _Group(TypedDict):
    r: float
    t: float
    region: str
    analytical: _Analytical


class _ScheduledCase(TypedDict):
    case_id: str
    method: str
    protocol: str
    status: str
    geometry: _Capsule
    refinement_divisor: int


class _Plan(TypedDict):
    groups: dict[str, _Group]
    schedule: list[_ScheduledCase]
    q0_rad: list[float]
    analytical_bound_m: float
    comparison_tolerance_rad: float
    proposal_sha256: str
    source_config_sha256: str


class _PriorRunSlot(TypedDict):
    aligned_a_winding: int | None
    agrees_with_reference: bool | None
    receipt: str


class _PriorRunReport(TypedDict):
    historical_jobs: int
    new_charges: int
    cumulative_jobs: int
    run_sha256: str
    slots: list[_PriorRunSlot]


class _History(TypedDict):
    initial: int
    confirmation: int
    reciprocal: int
    previous_total: int
    pa04_run_sha256: str
    confirmation_sha256: dict[str, str]
    pa04_sha256: dict[str, str]


class _Identity(_Authority):
    history: _History
    plan_sha256: str
    producer: dict[str, object]
    frozen_worker: dict[str, str]


class _Ledger(TypedDict):
    run: str
    destination: str
    charged: list[str]


class _Span(TypedDict):
    unwrapped_a_extrema_rad: list[float]
    unwrapped_a_span_rad: float
    beta_intervals_mod_tau: _Intervals
    largest_saved_gap_rad: float
    minimum_wrist_margin_m: float
    sample_count: int
    missing_rad: NotRequired[float]
    excess_rad: NotRequired[float]


class _Comparison(TypedDict):
    status: str
    fine_refinement_delta_rad: NotRequired[float]
    h4_discrepancy_rad: NotRequired[float]


class _GroupReport(_Group, _Scope):
    signed_a_winding: int | None
    issues: list[str]
    spans: dict[str, _Span]
    comparison: _Comparison


class _Runner(Protocol):
    def __call__(
        self,
        repo: Path,
        row: _ScheduledCase,
        directory: Path,
        lock_fd: int,
        /,
        *,
        producer_dir: Path,
        expected: Mapping[str, object],
    ) -> dict[str, object]: ...


def _parent_id(r: float, t: float) -> str:
    return f"transect-{r:.2f}-{t:.4f}"


def _read(path: Path, kind: str, identity: Mapping[str, object]) -> dict[str, object]:
    return _load_checkpoint(
        path, expected_kind=f"{ALLOCATION}-{kind}", expected_identity=identity
    )[0]


def _write(
    path: Path, kind: str, identity: Mapping[str, object], payload: Mapping[str, object]
) -> str:
    return _write_checkpoint(
        path, kind=f"{ALLOCATION}-{kind}", identity=identity, payload=payload
    )


def _authority() -> Path:
    return confirmation._authority(None).parent / ALLOCATION


@contextmanager
def _locked() -> Iterator[tuple[Path, TextIO]]:
    authority = _authority()
    authority.mkdir(parents=True, exist_ok=True)
    with (authority / "worker.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield authority / "authorization.json", lock


def _history(repo: Path) -> _History:
    pa04._check_historical(repo)
    result = cast(
        _PriorRunReport, pa04.execute(repo, repo / pa04.DESTINATION, launch=False)
    )
    if (
        (result["historical_jobs"], result["new_charges"], result["cumulative_jobs"])
        != (18, 4, 22)
        or [slot["aligned_a_winding"] for slot in result["slots"]] != [-1, -1, 0, 0]
        or any(slot["agrees_with_reference"] is not True for slot in result["slots"])
    ):
        raise StalePilotCheckpointError(
            "Unexpected prior PA-04 ledger or qualified outcomes"
        )
    history: _History = {
        "initial": 12,
        "confirmation": 6,
        "reciprocal": 4,
        "previous_total": 22,
        "pa04_run_sha256": result["run_sha256"],
        "confirmation_sha256": {
            str(path.relative_to(repo)): pilot._file_sha(path)
            for path in sorted(
                (repo / confirmation.DESTINATION).glob("*/*/receipt.json")
            )
        },
        "pa04_sha256": {
            slot["receipt"]: pilot._file_sha(repo / pa04.DESTINATION / slot["receipt"])
            for slot in result["slots"]
        },
    }
    if len(history["confirmation_sha256"]) != 6:
        raise StalePilotCheckpointError("Expected six protected confirmation receipts")
    return history


def _intervals(low: float, high: float) -> _Intervals:
    """Project a contiguous unwrapped span onto [0, 2*pi] without a phase fit."""
    width = high - low
    if width >= math.tau:
        return [[0.0, math.tau]]
    start = low % math.tau
    stop = start + width
    if stop <= math.tau:
        return [[start, stop]]
    return [[0.0, stop - math.tau], [start, math.tau]]


def _arc_difference(left: _Intervals, right: _Intervals) -> tuple[float, float]:
    """Return the angular lengths unique to the left and right sets."""
    common = sum(max(0.0, min(b, d) - max(a, c)) for a, b in left for c, d in right)
    missing, excess = (
        max(0.0, sum(b - a for a, b in parts) - common) for parts in (left, right)
    )
    return missing, excess


def _direction(beta: float | NDArray[np.float64], lam: float) -> NDArray[np.float64]:
    return np.stack(
        (np.sin(beta) * math.cos(lam), np.sin(beta) * math.sin(lam), np.cos(beta)),
        axis=-1,
    )


def _analytical(capsule: _Capsule) -> _Analytical:
    parent_data = capsule["parent"]
    geometry = L5PositiveControlGeometry(
        architecture_id=parent_data["architecture_id"],
        L1=parent_data["L1"],
        L2=parent_data["L2"],
        tool_offset=parent_data["tool_offset"],
        r_min=parent_data["r_min"],
        r_max=parent_data["r_max"],
        home_pointing=cast(
            tuple[float, float, float], tuple(parent_data["home_pointing"])
        ),
        home_wrist_center=cast(
            tuple[float, float, float], tuple(parent_data["home_wrist_center"])
        ),
        home_tool_point=cast(
            tuple[float, float, float], tuple(parent_data["home_tool_point"])
        ),
        parent_family=parent_data["parent_family"],
        parent_joint_roles=tuple(parent_data["parent_joint_roles"]),
        natural_child_family=parent_data["natural_child_family"],
        natural_child_joint_roles=tuple(parent_data["natural_child_joint_roles"]),
        joint_limits=parent_data["joint_limits"],
    )
    query = capsule["query"]
    pos = np.array(query["target_m"])
    lam = query["lambda_rad"]
    t = geometry.tool_offset
    along = float(pos[0] * math.cos(lam) + pos[1] * math.sin(lam))
    amplitude = math.hypot(along, pos[2])
    rho_squared = float(pos @ pos)
    parent = point_completeness_oracle(geometry, pos, margin_tol_m=ORACLE_TOL_M)
    inner = (
        math.sqrt(max(0.0, rho_squared + t * t - 2 * t * amplitude)) - geometry.r_min
    )
    outer = geometry.r_max - math.sqrt(rho_squared + t * t + 2 * t * amplitude)
    if inner <= ORACLE_TOL_M or abs(outer) <= ORACLE_TOL_M:
        raise ValueError(
            "Transect point is outside the proposed strict inner and outer regimes"
        )
    full_circle = outer > 0
    beta_endpoints: list[float]
    if full_circle:
        intervals = [[0.0, math.tau]]
        beta_endpoints = []
    else:
        threshold = (rho_squared + t * t - geometry.r_max**2) / (2 * t * amplitude)
        if not -1 < threshold < 1:
            raise ValueError("Expected a single partial outer-limited pointing arc")
        center = math.atan2(along, pos[2])
        half = math.acos(threshold)
        beta_endpoints = [center - half, center + half]
        for end in beta_endpoints:
            value = direction_oracle(
                geometry, pos, _direction(end, lam), margin_tol_m=ORACLE_TOL_M
            )
            if value.feasibility.value != "BOUNDARY":
                raise ValueError("Computed circle endpoint fails the direction oracle")
        intervals = _intervals(*beta_endpoints)
    return {
        "sphere": parent.label.value,
        "circle": "FULL" if full_circle else "PARTIAL",
        "sphere_margins_m": [parent.inner_margin_m, parent.outer_margin_m],
        "circle_margins_m": [inner, outer],
        "arc_rad": sum(b - a for a, b in intervals),
        "beta_intervals_mod_tau": intervals,
        "beta_endpoints": beta_endpoints,
    }


def _plan(repo: Path) -> _Plan:
    config = uuru.source_config(repo)
    corpus = {(p.l2_ratio, p.tool_ratio) for p in uuru.parent_designs()}
    groups: dict[str, _Group] = {}
    rows: list[_ScheduledCase] = []
    for r, t, region in PARENTS:
        group = _parent_id(r, t)
        if (r, t) in corpus or group in groups:
            raise ValueError("Transect unexpectedly overlaps frozen corpus")
        parent = uuru.ParentDesign(group, r, t, "train")
        capsule = cast(
            _Capsule,
            json.loads(
                uuru_manifest._encode(uuru._generate_capsule(parent, 0, config))
            ),
        )
        case_id = f"{group}-0"
        case = warm.Case.from_capsule(case_id, capsule)
        closure = cast(_Closure, capsule["source"]["virtual_closure"])
        if not (
            case.query.chart_id == "ZYZ_WORLD"
            and case.query.chart_sequence == "ZYZ"
            and abs(case.query.lambda_rad - 0.8343065114048661) < 1e-12
            and case.query.tool_direction_local == (0.0, 0.0, 1.0)
            and np.array_equal(closure["basis"], np.eye(3))
            and np.array_equal(closure["reference"], np.eye(3))
        ):
            raise ValueError(
                "Source witness does not use the proposed chart and tool convention"
            )
        analytic = _analytical(capsule)
        expected = (
            f"{analytic['sphere'].lower()}_sphere_{analytic['circle'].lower()}_circle"
        )
        if expected != region:
            raise ValueError(f"Expected analytical {region}, observed {expected}")
        groups[group] = {"r": r, "t": t, "region": region, "analytical": analytic}
        rows.extend(
            {
                "case_id": case_id,
                "method": "direct",
                "protocol": ALLOCATION,
                "status": "witness_verified",
                "geometry": capsule,
                "refinement_divisor": divisor,
            }
            for divisor in reference.DIVISORS
        )
    return {
        "groups": groups,
        "schedule": rows,
        "q0_rad": list(uuru.WITNESSES[0]),
        "analytical_bound_m": ORACLE_TOL_M,
        "comparison_tolerance_rad": REPORT_TOL_RAD,
        "proposal_sha256": pilot._file_sha(repo / PROPOSAL),
        "source_config_sha256": pilot._file_sha(repo / uuru.SOURCE_CONFIG),
    }


def _producer(repo: Path, plan: _Plan) -> dict[str, object]:
    return pilot.run_identity(
        repo, {"identity": _canonical_sha256(plan)}, plan["schedule"]
    )


def _load(repo: Path, *, live: bool) -> tuple[_Identity, _Plan, _Ledger]:
    dest = repo / DESTINATION
    manifest = dest / "manifest.json"
    identity = cast(_Identity, _load_json_object(manifest)["identity"])
    plan = cast(_Plan, _read(manifest, "manifest", identity))
    run_sha = _canonical_sha256(identity)
    authority = _authority() / "authorization.json"
    state_path = (
        authority if live or authority.is_file() else dest / "authorization.json"
    )
    state = cast(_Ledger, _read(state_path, "ledger", AUTHORITY_ID))
    rows = plan["schedule"]
    expected_schedule = [
        (f"{_parent_id(r, t)}-0", divisor, "direct")
        for r, t, _ in PARENTS
        for divisor in reference.DIVISORS
    ]
    if (
        any(identity.get(key) != value for key, value in AUTHORITY_ID.items())
        or identity["plan_sha256"] != _canonical_sha256(plan)
        or identity["producer"]["case_inputs_sha256"] != _canonical_sha256(rows)
        or [(r["case_id"], r["refinement_divisor"], r["method"]) for r in rows]
        != expected_schedule
        or state["run"] != run_sha
        or state["charged"] != [str(i) for i in range(1, len(state["charged"]) + 1)]
        or len(state["charged"]) > CAPS["jobs"]
        or pilot._file_sha(dest / "producer" / frozen.CONFIG) != pa04.CONFIG_SHA
        or pilot._file_sha(dest / "producer" / frozen.SOURCE)
        != identity["frozen_worker"]["source_sha256"]
    ):
        raise StalePilotCheckpointError(
            "Frozen transect plan, producer or charge ledger changed"
        )
    if live and (
        state["destination"] != str(dest.resolve())
        or _producer(repo, plan) != identity["producer"]
        or frozen.identity(frozen.source_bytes(repo)) != identity["frozen_worker"]
        or _history(repo) != identity["history"]
    ):
        raise StalePilotCheckpointError(
            "Live transect checkout or historical evidence changed"
        )
    return identity, plan, state


def freeze(repo: Path) -> _Identity:
    dest = repo / DESTINATION
    with _locked() as (authority, _lock):
        if authority.exists():
            return _load(repo, live=True)[0]
        if dest.exists():
            raise StalePilotCheckpointError("Unbound transect output exists")
        history = _history(repo)
        plan = _plan(repo)
        source = frozen.source_bytes(repo)
        config = (repo / pilot.CONFIG).read_bytes()
        producer = _producer(repo, plan)
        if (
            frozen._sha(config) != pa04.CONFIG_SHA
            or producer["solver_config_sha256"] != pa04.CONFIG_SHA
            or source != frozen.source_bytes(repo)
        ):
            raise StalePilotCheckpointError(
                "Transect producer or config changed during capture"
            )
        identity: _Identity = {
            **AUTHORITY_ID,
            "history": history,
            "plan_sha256": _canonical_sha256(plan),
            "producer": producer,
            "frozen_worker": frozen.identity(source),
        }
        frozen.preserve(dest / "producer" / frozen.CONFIG, config)
        frozen.preserve(dest / "producer" / frozen.SOURCE, source)
        _write(dest / "manifest.json", "manifest", identity, plan)
        state: _Ledger = {
            "run": _canonical_sha256(identity),
            "destination": str(dest.resolve()),
            "charged": [],
        }
        _save_ledger(authority, dest, state)
        return identity


def _save_ledger(authority: Path, dest: Path, state: _Ledger) -> None:
    _write(authority, "ledger", AUTHORITY_ID, state)
    _atomic_write_bytes(dest / "authorization.json", authority.read_bytes())


def _read_attempts(
    dest: Path, identity: _Identity, rows: list[_ScheduledCase], state: _Ledger
) -> dict[str, dict[str, object]]:
    attempts: dict[str, dict[str, object]] = {}
    charged = state["charged"]
    for number, row in enumerate(rows, 1):
        key = str(number)
        receipt = dest / key / "receipt.json"
        if receipt.is_file():
            aid = pilot._attempt_identity(identity, row, number)
            result = _read(receipt, "attempt", aid)
            expected = frozen.expected(identity, aid["input"])
            if (
                key not in charged
                or result["expected_producer"] != expected
                or (
                    result["status"] != "producer_mismatch"
                    and confirmation._worker_mismatch(result, expected)
                )
                or any(
                    name not in ARTIFACTS
                    or pilot._file_sha(receipt.with_name(name)) != digest
                    for name, digest in cast(
                        Mapping[str, str], result["artifacts"]
                    ).items()
                )
            ):
                raise StalePilotCheckpointError(
                    f"Transect receipt or evidence differs: {key}"
                )
            attempts[key] = result
    return attempts


def _span(
    problem: FastLoopProblem,
    row: _ScheduledCase,
    trace: SF4ComponentTrace,
    evidence: Mapping[str, object],
) -> _Span:
    query = row["geometry"]["query"]
    parent = row["geometry"]["parent"]
    beta_anchor = query["source_coordinates"][1]
    ray = trace.rays[0]
    angles = beta_anchor + np.array(
        [
            problem.geometry.designated_readouts(point.lifted_coordinates)["a"]
            for point in ray.points
        ]
    )
    samples = cast(list[list[Mapping[str, object]]], evidence["output_samples"])
    actual = np.asarray([point["pointing_world"] for point in samples[0]])
    expected = _direction(angles, query["lambda_rad"])
    if (
        not np.isfinite(actual).all()
        or np.max(np.linalg.norm(actual - expected, axis=1))
        > 2 * pilot.SOURCE_TOLERANCE
    ):
        raise ValueError("Pointing samples fail the fixed-lambda map check")
    radius = np.linalg.norm(
        np.array(query["target_m"]) - parent["tool_offset"] * actual, axis=1
    )
    margin = float(np.minimum(radius - parent["r_min"], parent["r_max"] - radius).min())
    if margin < -ORACLE_TOL_M:
        raise ValueError("A saved pointing sample fails the analytical wrist shell")
    low, high = float(angles.min()), float(angles.max())
    if high - low >= math.tau:
        points = np.sort(angles % math.tau)
        points = np.r_[points, points[0] + math.tau]
    else:
        points = np.sort(angles)
    return {
        "unwrapped_a_extrema_rad": [low - beta_anchor, high - beta_anchor],
        "unwrapped_a_span_rad": high - low,
        "beta_intervals_mod_tau": _intervals(low, high),
        "largest_saved_gap_rad": float(np.diff(points).max(initial=0)),
        "minimum_wrist_margin_m": margin,
        "sample_count": len(actual),
    }


def _group_report(
    group: _Group,
    numbered_rows: list[tuple[int, _ScheduledCase]],
    attempts: Mapping[str, dict[str, object]],
    settings: SF4ContinuationSettings,
) -> _GroupReport:
    analytical = group["analytical"]
    case = warm.Case.from_capsule(
        numbered_rows[0][1]["case_id"], numbered_rows[0][1]["geometry"]
    )
    problem = FastLoopProblem(case.geometry)
    issues: list[str] = []
    spans: dict[str, _Span] = {}
    traces: list[SF4ComponentTrace] = []
    for number, row in numbered_rows:
        divisor = row["refinement_divisor"]
        record = attempts.get(str(number))
        if record is None:
            issues.append(f"h/{divisor}: no completed receipt")
            continue
        try:
            trace = reference._validated_trace(
                problem,
                record,
                row,
                refinement_settings(settings, divisor) if divisor != 1 else settings,
                pa04.CONFIG_SHA,
            )
        except (ValueError, KeyError, TypeError) as error:
            issues.append(f"h/{divisor}: {error}")
            continue
        traces.append(trace)
        try:
            spans[str(divisor)] = _span(
                problem, row, trace, cast(Mapping[str, object], record["evidence"])
            )
        except ValueError as error:
            issues.append(f"h/{divisor}: {error}")
    winding = None
    if len(traces) == 3:
        qualification = reference._qualify(
            problem, numbered_rows[0][1], pa04.CONFIG_SHA, traces
        )
        winding = cast(int | None, qualification["signed_winding"])
        issues.extend(cast(list[str], qualification["issues"]))
    comparison: _Comparison = {"status": "unresolved"}
    for span in spans.values():
        missing, excess = _arc_difference(
            analytical["beta_intervals_mod_tau"], span["beta_intervals_mod_tau"]
        )
        span.update({"missing_rad": missing, "excess_rad": excess})
    if "2" in spans and "4" in spans:
        fine = spans["4"]
        delta = sum(
            _arc_difference(
                spans["2"]["beta_intervals_mod_tau"], fine["beta_intervals_mod_tau"]
            )
        )
        difference = fine["missing_rad"] + fine["excess_rad"]
        comparison.update(
            {"fine_refinement_delta_rad": delta, "h4_discrepancy_rad": difference}
        )
        if delta > REPORT_TOL_RAD:
            issues.append(
                "h/2 and h/4 span proxies exceed the comparison stability tolerance"
            )
        elif winding is not None and len(spans) == len(reference.DIVISORS):
            comparison["status"] = (
                "agrees" if difference <= REPORT_TOL_RAD else "mismatch"
            )
    return {
        **group,
        "signed_a_winding": winding,
        "issues": issues,
        "spans": spans,
        "comparison": comparison,
        **SCOPE,
    }


def _report(
    dest: Path, identity: _Identity, plan: _Plan, state: _Ledger
) -> dict[str, object]:
    rows = plan["schedule"]
    attempts = _read_attempts(dest, identity, rows, state)
    settings = SF4ContinuationSettings.from_solver_config(
        _load_json_object(dest / "producer" / frozen.CONFIG)
    )
    slots: list[dict[str, object]] = []
    groups: dict[str, _GroupReport] = {}
    for number, row in enumerate(rows, 1):
        key = str(number)
        record = attempts.get(key, {})
        evidence = cast(Mapping[str, object], record.get("evidence", {}))
        slots.append(
            {
                "slot": number,
                "case_id": row["case_id"],
                "divisor": row["refinement_divisor"],
                "charged": key in state["charged"],
                "status": record.get(
                    "status", "charged_pending" if key in state["charged"] else "queued"
                ),
                "receipt": f"{key}/receipt.json" if record else None,
                "wall_seconds": record.get("wall_seconds"),
                "peak_sampled_rss_kib": record.get("peak_sampled_rss_kib"),
                "rss_samples": record.get("rss_samples"),
                "termination": evidence.get("termination"),
                "source_verification": evidence.get("source_verification"),
                "diagnostic": record.get("reason") or record.get("diagnostic"),
            }
        )
    for group, data in plan["groups"].items():
        selected = [
            (i, row)
            for i, row in enumerate(rows, 1)
            if row["geometry"]["query"]["parent_group"] == group
        ]
        groups[group] = _group_report(data, selected, attempts, settings)
    verdicts = {group["comparison"]["status"] for group in groups.values()}
    return {
        "allocation": ALLOCATION,
        "run_sha256": _canonical_sha256(identity),
        "caps": CAPS,
        "prior_charges": identity["history"]["previous_total"],
        "new_charges": len(state["charged"]),
        "cumulative_charges": identity["history"]["previous_total"]
        + len(state["charged"]),
        "dispositions": len(attempts),
        "slots": slots,
        "groups": groups,
        "prediction": "counterexample"
        if "mismatch" in verdicts
        else "supported_on_six_controls"
        if verdicts == {"agrees"}
        else "unresolved",
        **SCOPE,
    }


def _dispatch(
    repo: Path,
    row: _ScheduledCase,
    directory: Path,
    lock_fd: int,
    *,
    producer_dir: Path,
    expected: Mapping[str, object],
) -> dict[str, object]:
    return pilot._case_job(
        repo,
        row,
        directory,
        lock_fd,
        worker_command=frozen.command(producer_dir, expected),
    )


def execute(
    repo: Path, *, launch: bool, runner: _Runner | None = None
) -> dict[str, object]:
    dest = repo / DESTINATION
    if not launch:
        return _report(dest, *_load(repo, live=False))
    with _locked() as (authority, lock):
        identity, plan, state = _load(repo, live=True)
        rows = plan["schedule"]
        attempts = _read_attempts(dest, identity, rows, state)
        if len(state["charged"]) < CAPS["jobs"] and not pilot._memory_limit_kib():
            raise ValueError("Sampled RSS ceiling unavailable")
        for number, row in enumerate(rows, 1):
            key = str(number)
            directory = dest / key
            aid = pilot._attempt_identity(identity, row, number)
            expected = frozen.expected(identity, aid["input"])
            if key in attempts:
                continue
            previously_charged = key in state["charged"]
            raw: dict[str, object]
            if previously_charged:
                raw = {
                    "status": "interrupted",
                    "reason": "Previously charged worker has no receipt",
                }
            else:
                if directory.exists():
                    raise StalePilotCheckpointError(
                        f"Uncharged transect slot already has files: {key}"
                    )
                state["charged"].append(key)
                _save_ledger(authority, dest, state)
                directory.mkdir(parents=True)
                try:
                    raw = (runner or _dispatch)(
                        repo,
                        row,
                        directory,
                        lock.fileno(),
                        producer_dir=dest / "producer",
                        expected=expected,
                    )
                except (OSError, subprocess.SubprocessError) as error:
                    raw = {"status": "worker_failed", "reason": str(error)}
                except KeyboardInterrupt:
                    raw = {"status": "interrupted", "reason": "Worker interrupted"}
            if raw["status"] == "returned_numerical" and not raw.get("rss_samples"):
                raw = {
                    **raw,
                    "status": "memory_monitor_unavailable",
                    "reason": "Returned worker had no RSS observations",
                }
            record = confirmation._observed_attempt(raw, expected)
            record["artifacts"] = {
                name: pilot._file_sha(directory / name)
                for name in ARTIFACTS
                if (directory / name).is_file()
            }
            _write(directory / "receipt.json", "attempt", aid, record)
            print(
                f"{key:>2}/18  {row['case_id']}  h/{row['refinement_divisor']}  {record['status']}",
                file=sys.stderr,
                flush=True,
            )
            if record["status"] in {
                "producer_mismatch",
                "memory_monitor_unavailable",
                "memory_budget_unavailable",
            } or (record["status"] == "interrupted" and not previously_charged):
                break
        _save_ledger(authority, dest, state)
        report = _report(dest, identity, plan, state)
        pilot.write_summary(dest, report)
        return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("freeze", "run", "status"))
    args = parser.parse_args()
    repo = Path.cwd().resolve()
    result = (
        freeze(repo)
        if args.command == "freeze"
        else execute(repo, launch=args.command == "run")
    )
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
