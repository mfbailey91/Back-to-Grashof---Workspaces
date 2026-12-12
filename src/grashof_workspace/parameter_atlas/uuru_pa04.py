"""The timed PA-04 worker. It receives a target capsule and only the other case's receipts."""

from __future__ import annotations

import base64
import gzip
import json
import math
import os
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from itertools import pairwise
from pathlib import Path
from typing import NotRequired, TypedDict, cast

import numpy as np

from ..spatial_experiments.branch_continuation import branch_tangent
from ..spatial_experiments.implicit_manifold import wrapped_delta
from ..spatial_fourbar_solver.behavior import _valid_returned_ray
from ..spatial_fourbar_solver.constraints import Array, FastLoopProblem, IndependentBodyProblem
from ..spatial_fourbar_solver.continuation import (
    EventKind,
    SeedStatus,
    SF4ComponentTrace,
    SF4ContinuationSettings,
    SF4RayTrace,
    _audit_passes,
    _independent_audit,
    _localize_seed_section,
    correct_arbitrary_seed,
    physical_state_distance,
    refinement_settings,
)
from ..spatial_fourbar_solver.models import SpatialFourBarGeometry
from ..spatial_fourbar_solver.pilot_checkpoint import (
    CHECKPOINT_SCHEMA_VERSION,
    _atomic_write_bytes,
    _canonical_sha256,
    write_deterministic_report,
)
from . import uuru_confirmation as confirmation
from . import uuru_frozen_worker as frozen
from . import uuru_pilot as pilot
from . import uuru_reference as reference
from . import uuru_warm_start as warm

ALLOCATION = "pa04-reciprocal-development-v1"
MAX_DISTANCE = 0.10
CONFIRMATION_RUN = "ea7b17e8d32c01b25216f8d8ea04cf98998f9868ffa06fe49ff9e927e7394cef"
CONTROL_POINTS = {
    "uru-0.68-0.14-0": (145, "03d4b27fd94286de3de374fa9a999b0790ce340416556f5c563e22e0ad20c853"),
    "uru-0.98-0.24-0": (265, "043af6b2b187da1af39c4740258f62b653ca0b48c0838d43bf469245e2199d34"),
}
SCHEDULE = (
    ("uru-0.68-0.14-0", "direct"),
    ("uru-0.68-0.14-0", "assisted"),
    ("uru-0.98-0.24-0", "assisted"),
    ("uru-0.98-0.24-0", "direct"),
)


class DonorMember(TypedDict):
    divisor: int
    sha256: str
    gzip_base64: str


class DonorPacket(TypedDict):
    case: str
    point_index: int
    coordinate_sha256: str
    receipts: list[DonorMember]


class _TraceInput(TypedDict):
    case_id: str
    geometry: Mapping[str, object]
    refinement_divisor: int


class PA04Input(_TraceInput):
    method: str
    protocol: NotRequired[str]
    donor: NotRequired[DonorPacket]


class _ArcPoint(TypedDict):
    arclength: float


class _TracePoint(_ArcPoint):
    lifted_coordinates: Sequence[float]
    independent_audit: Mapping[str, float]
    fast_residual_norm: float


class _SerializedRay(TypedDict):
    points: Sequence[_TracePoint]
    rejections: Sequence[object]


class _SerializedTrace(TypedDict):
    rays: Sequence[_SerializedRay]
    seed: Mapping[str, object]


class _DonorEvidence(TypedDict):
    case: _TraceInput
    trace: _SerializedTrace


class _DonorEnvelope(TypedDict):
    identity: Mapping[str, object]
    payload: Mapping[str, object]
    schema_version: str
    kind: str
    identity_sha256: str
    payload_sha256: str


class CountedFast(FastLoopProblem):
    counts: dict[str, int]

    def __init__(self, geometry: SpatialFourBarGeometry) -> None:
        super().__init__(geometry)
        object.__setattr__(self, "counts", {"fast_residual_calls": 0, "fast_jacobian_calls": 0})

    def residual(self, coordinates: Array) -> Array:
        self.counts["fast_residual_calls"] += 1
        return super().residual(coordinates)

    def jacobian(self, coordinates: Array, *, step: float = 1e-7) -> Array:
        self.counts["fast_jacobian_calls"] += 1
        return super().jacobian(coordinates, step=step)


def selected_point(points: Sequence[_ArcPoint]) -> int:
    if len(points) < 3:
        raise ValueError("Donor has no interior sample")
    quarter = points[-1]["arclength"] / 4
    return min(range(1, len(points) - 1), key=lambda i: (abs(points[i]["arclength"] - quarter), i))


def donor_bank(
    packet: DonorPacket,
    target: warm.Case,
    base_settings: SF4ContinuationSettings,
    config_sha: str,
) -> tuple[warm.Donor]:
    """Validate embedded donor receipts and return a single eligible proposal."""
    case_id = packet["case"]
    if case_id not in CONTROL_POINTS or case_id == target.case_id:
        raise ValueError("Unscheduled donor or target leakage")
    index_expected, fine_digest = CONTROL_POINTS[case_id]
    traces: list[SF4ComponentTrace] = []
    donor = None
    for divisor, member in zip(reference.DIVISORS, packet["receipts"], strict=True):
        if divisor != member["divisor"]:
            raise ValueError("Donor resolution changed")
        raw = gzip.decompress(base64.b64decode(member["gzip_base64"], validate=True))
        envelope = cast(_DonorEnvelope, json.loads(raw))
        receipt_id, payload = envelope["identity"], envelope["payload"]
        evidence = cast(_DonorEvidence, payload["evidence"])
        row = evidence["case"]
        if (
            frozen._sha(raw) != member["sha256"]
            or envelope["schema_version"] != CHECKPOINT_SCHEMA_VERSION
            or envelope["kind"] != confirmation.KIND
            or _canonical_sha256(receipt_id) != envelope["identity_sha256"]
            or _canonical_sha256(payload) != envelope["payload_sha256"]
            or receipt_id["input"] != _canonical_sha256(row)
            or row["refinement_divisor"] != divisor
            or row["case_id"] != case_id
            or receipt_id["slot"] != case_id
            or receipt_id["run"] != CONFIRMATION_RUN
            or confirmation._worker_mismatch(payload, payload["expected_producer"])
        ):
            raise ValueError("Donor receipt binding or worker identity changed")
        if donor is None:
            donor = warm.Case.from_capsule(case_id, row["geometry"])
            problem = FastLoopProblem(donor.geometry)
        if (
            warm._witness_query(cast(Mapping[str, object], row["geometry"]["query"]))
            != donor.query
        ):
            raise ValueError("Donor query changed across refinement")
        traces.append(
            reference._validated_trace(
                problem, payload, row, refinement_settings(base_settings, divisor), config_sha
            )
        )
    if reference._qualify(problem, row, config_sha, traces)["status"] != "qualified_numerical":
        raise ValueError("Donor winding is not qualified")
    points = evidence["trace"]["rays"][0]["points"]
    index = selected_point(points)
    coordinates = points[index]["lifted_coordinates"]
    if (
        member["sha256"] != fine_digest
        or index != index_expected
        or index != packet["point_index"]
        or _canonical_sha256(coordinates) != packet["coordinate_sha256"]
    ):
        raise ValueError("Frozen interior donor sample changed")
    # The fixed nonempty refinement sequence initializes the donor.
    assert donor is not None
    if donor.query.split != "train" or donor.query.parent_group == target.query.parent_group:
        raise ValueError("Donor is outside the eligible parent partition")
    return (warm.Donor(donor, tuple(coordinates), True),)


def _local_crossing(
    anchor: Array,
    lift_left: Array,
    lift_right: Array,
    tangent: Array,
    tolerance: float,
    max_step: float,
) -> tuple[Array, float, tuple[float, float], Array] | None:
    chord = lift_right - lift_left
    span = float(np.linalg.norm(chord))
    if not 0 < span <= 2 * max_step:
        return None
    left, right = lift_left - anchor, lift_right - anchor
    # Require two accepted points from the same local neighbourhood. This also
    # removes section sign flips caused by wrapping onto another revolution.
    if max(np.linalg.norm(left), np.linalg.norm(right)) > 2 * span:
        return None
    sections = float(tangent @ left), float(tangent @ right)
    if sections[0] * sections[1] > 0 or abs(sections[1] - sections[0]) <= tolerance:
        return None
    fraction = -sections[0] / (sections[1] - sections[0])
    return chord, span, sections, lift_left + fraction * chord


def _local_displacement(
    left: Array, chord: Array, span: float, guess: Array, localized: Array, tolerance: float
) -> tuple[bool, float, float]:
    along = float((localized - left) @ chord / span**2)
    displacement = float(np.linalg.norm(localized - guess))
    # Stay within the accepted segment along its chord and within half a
    # measured step of its secant crossing. This is a locality gate, not a
    # solver tolerance or an assertion of a bracket-preserving Newton method.
    return (
        (-tolerance / span <= along <= 1 + tolerance / span and displacement <= span / 2),
        along,
        displacement,
    )


def anchor_encounter(
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    target: warm.Case,
    ray: SF4RayTrace,
    settings: SF4ContinuationSettings,
) -> dict[str, object]:
    """Look for a local encounter on an accepted, regular, returned target ray."""
    bad = {
        EventKind.SINGULAR_BRACKET,
        EventKind.S_CHART_TRANSITION_REQUIRED,
        EventKind.PHYSICAL_DOMAIN_REJECTED,
        EventKind.JOINT_LIMIT,
    }
    if any(event.kind in bad for event in ray.events):
        return {"status": "component_ambiguous", "reason": "unresolved event on the return ray"}
    anchor = np.asarray(target.witness)
    canonical = branch_tangent(fast, anchor)
    if canonical[np.argmax(np.abs(canonical))] < 0:
        canonical = -canonical
    periodic = fast.periodic_coordinates
    tolerance = settings.section_localization_tolerance
    rejections = []
    for index, (a, b) in enumerate(pairwise(ray.points)):
        if b.arclength <= a.arclength:
            continue
        left, right = np.asarray(a.lifted_coordinates), np.asarray(b.lifted_coordinates)
        anchor_lift = left - cast(Array, wrapped_delta(np.asarray(a.coordinates), anchor, periodic))
        if (
            np.linalg.norm(
                right - anchor_lift - wrapped_delta(np.asarray(b.coordinates), anchor, periodic)
            )
            > tolerance
        ):
            continue
        crossing = _local_crossing(
            anchor_lift, left, right, canonical, tolerance, settings.maximum_step
        )
        if crossing is None:
            continue
        chord, span, sections, guess = crossing
        endpoint_dots = [abs(float(np.asarray(p.tangent) @ chord / span)) for p in (a, b)]
        diagnostic: dict[str, object] = {
            "segment_indices": [index, index + 1],
            "segment_arclength": [a.arclength, b.arclength],
            "section_values": list(sections),
            "anchor_lift": anchor_lift.tolist(),
            "segment_lifts": [left.tolist(), right.tolist()],
            "segment_length": span,
            "endpoint_chord_tangent_dots": endpoint_dots,
        }
        rejections.append(diagnostic)
        if min(endpoint_dots) < settings.return_minimum_abs_tangent_dot:
            diagnostic["reason"] = "segment endpoint tangent mismatch"
            continue
        try:
            localized = _localize_seed_section(fast, guess, anchor, canonical, settings)
            localized_lift = guess + cast(Array, wrapped_delta(localized, guess, periodic))
            local, fraction, displacement = _local_displacement(
                left, chord, span, guess, localized_lift, tolerance
            )
            diagnostic.update(
                localized_lift=localized_lift.tolist(),
                localization_displacement=displacement,
                segment_fraction=fraction,
            )
            if not local:
                diagnostic["reason"] = "localization_left_segment"
                continue
            direction = branch_tangent(fast, localized, previous=chord / span)
        except ValueError as error:
            diagnostic["reason"] = str(error)
            continue
        physical = physical_state_distance(fast, anchor, localized).maximum
        alignment = float(canonical @ direction)
        chord_dot = float(direction @ chord / span)
        section = abs(float(canonical @ (localized_lift - anchor_lift)))
        residual = float(np.linalg.norm(fast.residual(localized)))
        body = _independent_audit(independent, localized)
        source = warm._source_passes(target, localized_lift)
        diagnostic.update(
            physical_distance=physical,
            tangent_dot=alignment,
            chord_tangent_dot=chord_dot,
            section_residual=section,
            fast_residual=residual,
            body_audit=asdict(body),
            source_verified=source,
            canonical_tangent=canonical.tolist(),
        )
        if (
            physical <= settings.physical_return_tolerance
            and abs(alignment) >= settings.return_minimum_abs_tangent_dot
            and chord_dot >= settings.return_minimum_abs_tangent_dot
            and section <= tolerance
            and residual <= settings.corrector_residual_tolerance
            and _audit_passes(body, settings)
            and source
        ):
            return {
                "status": "numerical_anchor_encounter",
                **diagnostic,
                "orientation_sign": 1 if alignment > 0 else -1,
            }
        diagnostic["reason"] = "failed physical, tangent or closure gate"
    return {"status": "component_ambiguous", "candidate_segments": rejections}


def _check_time(deadline: float) -> None:
    if time.monotonic() >= deadline:
        raise TimeoutError("The shared method deadline expired")


class _AxisWinding(TypedDict):
    candidate_value: int | None


class _BehaviorAxis(TypedDict):
    axis: str
    winding: _AxisWinding


class _SerializedBehavior(TypedDict):
    axes: Sequence[_BehaviorAxis]


def _compare_winding(
    evidence: Mapping[str, object],
    fast: FastLoopProblem,
    independent: IndependentBodyProblem,
    target: warm.Case,
    settings: SF4ContinuationSettings,
    *,
    provisional: bool,
) -> dict[str, object]:
    if evidence["status"] != "returned_numerical" or not evidence.get("behavior"):
        return {"status": "unresolved_return"}
    trace = reference._trace_from_json(cast(dict[str, object], evidence["trace"]))
    ray = _valid_returned_ray(trace, preferred_direction=1)
    if ray is None:
        return {"status": "unresolved_return"}
    match = (
        anchor_encounter(fast, independent, target, ray, settings)
        if provisional
        else {
            "status": "direct_anchor",
            "orientation_sign": ray.direction,
        }
    )
    behavior = cast(_SerializedBehavior, evidence["behavior"])
    axis = next(axis for axis in behavior["axes"] if axis["axis"] == "a")
    raw = axis["winding"]["candidate_value"]
    sign = cast(int | None, match.get("orientation_sign"))
    first, last = (
        fast.geometry.designated_readouts(p.lifted_coordinates)["a"]
        for p in (ray.points[0], ray.points[-1])
    )
    return {
        **match,
        "raw_signed_a_turns": (last - first) / math.tau,
        "raw_a_winding": raw,
        "aligned_a_winding": None if raw is None or sign is None else sign * raw,
        "ray_direction": ray.direction,
    }


def _summarize_trace(evidence: Mapping[str, object]) -> dict[str, object]:
    trace = cast(_SerializedTrace | None, evidence.get("trace"))
    if trace is None:
        return {
            "status": evidence["status"],
            "accepted_steps_by_ray": [],
            "rejected_steps_by_ray": [],
        }
    rays = trace["rays"]
    points = [p for ray in rays for p in ray["points"]]
    metrics = {
        key: max((point["independent_audit"][key] for point in points), default=None)
        for key in ("maximum_normalized_translation_error", "maximum_angular_constraint_error")
    }
    return {
        "status": evidence["status"],
        "termination": evidence["termination"],
        "accepted_steps_by_ray": [
            max(0, len({p["arclength"] for p in ray["points"]}) - 1) for ray in rays
        ],
        "rejected_steps_by_ray": [len(ray["rejections"]) for ray in rays],
        "seed_correction_iterations": trace["seed"]["iterations"],
        "source_verification": evidence["source_verification"],
        "max_fast_residual": max((p["fast_residual_norm"] for p in points), default=None),
        "independent": metrics,
    }


def worker(
    _input_path: Path | None,
    output: Path,
    *,
    row: PA04Input,
    config_bytes: bytes,
    observed_producer: Mapping[str, object],
) -> None:
    """Run a method under the supervisor's single absolute deadline."""
    deadline = float(os.environ["PA_JOB_DEADLINE"])
    stages: dict[str, float] = {}
    outcome: dict[str, object] = {"fallback_reason": None, "candidate": None}
    fast = None
    progress = output.with_name("worker-progress.json")

    def checkpoint(phase: str) -> None:
        data = {
            "phase": phase,
            "stage_seconds": stages,
            "outcome": outcome,
            "counters": {} if fast is None else fast.counts,
        }
        _atomic_write_bytes(progress, json.dumps(data, sort_keys=True, allow_nan=False).encode())

    @contextmanager
    def measure(phase: str) -> Iterator[None]:
        _check_time(deadline)
        checkpoint(phase)
        start = time.monotonic()
        try:
            yield
        finally:
            stages[phase] = time.monotonic() - start

    digest = frozen._sha(config_bytes)
    base = SF4ContinuationSettings.from_solver_config(json.loads(config_bytes))
    policy = refinement_settings(base, 2)
    target_row: _TraceInput = {
        "case_id": row["case_id"],
        "geometry": row["geometry"],
        "refinement_divisor": row["refinement_divisor"],
    }
    final = None
    trace_timings: dict[str, dict[str, float]] = {}
    outcome["trace_stage_seconds"] = trace_timings
    try:
        with measure("target_anchor_admission"):
            target = warm.Case.from_capsule(row["case_id"], row["geometry"])
            fast = CountedFast(target.geometry)
            independent = IndependentBodyProblem(target.geometry)
            warm._admit_anchor(target, policy, fast=fast, independent=independent)
        if row["method"] == "assisted":
            try:
                with measure("donor_receipt_validation_and_index"):
                    donors = donor_bank(row["donor"], target, base, digest)
                with measure("retrieval_and_transport"):
                    picked = warm._nearest(target, donors, MAX_DISTANCE)
                    if picked is None:
                        raise ValueError("no_compatible_neighbor")
                    separation, donor_id, donor = picked
                    outcome["retrieval"] = {
                        "donor": donor_id,
                        "distance": separation,
                        "point_index": row["donor"]["point_index"],
                    }
                    guess = warm._transfer(donor, target, policy.event_localization_tolerance)
                with measure("target_correction"):
                    correction = correct_arbitrary_seed(fast, independent, guess, policy)
                    outcome["correction"] = {
                        "status": correction.status.value,
                        "iterations": correction.iterations,
                        "initial_fast_residual": correction.initial_residual_norm
                        if math.isfinite(correction.initial_residual_norm)
                        else None,
                        "final_fast_residual": correction.final_residual_norm
                        if math.isfinite(correction.final_residual_norm)
                        else None,
                    }
                    if correction.status != SeedStatus.ACCEPTED:
                        raise ValueError("correction_rejected")
                    seed = np.asarray(correction.coordinates)
                    admission, audit = pilot._audit_witness(fast, independent, seed, policy)
                    source_ok = warm._source_passes(target, seed)
                    outcome["provisional_admission"] = {
                        "seed": seed.tolist(),
                        "fast": admission,
                        "body": asdict(audit),
                        "source": source_ok,
                    }
                    if not (admission["passed"] and source_ok):
                        raise ValueError("provisional_target_audit_failed")
                    if (
                        physical_state_distance(fast, target.witness, seed).maximum
                        <= policy.physical_return_tolerance
                    ):
                        raise ValueError("identity_transfer")
                with measure("provisional_trace_and_source_audit"):
                    evidence = pilot._trace_evidence(
                        target_row,
                        seed,
                        fast,
                        independent,
                        target.source,
                        policy,
                        digest,
                        correction=correction,
                        timings=trace_timings.setdefault("provisional", {}),
                    )
                    candidate_file = output.with_name("candidate-evidence.json")
                    write_deterministic_report(candidate_file, evidence)
                    candidate = {
                        **_summarize_trace(evidence),
                        "sha256": pilot._file_sha(candidate_file),
                    }
                    outcome["candidate"] = candidate
                with measure("target_anchor_correspondence"):
                    match = _compare_winding(
                        evidence, fast, independent, target, policy, provisional=True
                    )
                    candidate["correspondence"] = match
                    if (
                        match["status"] != "numerical_anchor_encounter"
                        or match["aligned_a_winding"] is None
                    ):
                        raise ValueError(match["status"])
                    final = evidence
                    outcome["result"] = match
            except ValueError as error:
                outcome["fallback_reason"] = str(error)
                outcome["fallback_remaining_seconds"] = max(0.0, deadline - time.monotonic())
        if final is None:
            with measure(
                "fallback_trace_and_source_audit"
                if row["method"] == "assisted"
                else "direct_trace_and_source_audit"
            ):
                final = pilot._trace_evidence(
                    target_row,
                    np.asarray(target.witness),
                    fast,
                    independent,
                    target.source,
                    policy,
                    digest,
                    timings=trace_timings.setdefault(
                        "fallback" if row["method"] == "assisted" else "direct", {}
                    ),
                )
            with measure("direct_result_validation"):
                outcome["result"] = _compare_winding(
                    final, fast, independent, target, policy, provisional=False
                )
        _check_time(deadline)
        status = final["status"]
    except TimeoutError:
        status = "time_budget_exhausted"
    except ValueError as error:
        status = "invalid_target"
        outcome["reason"] = str(error)
    outcome["final_trace"] = None if final is None else _summarize_trace(final)
    if fast is not None:
        outcome["counters"] = fast.counts
    outcome["stage_seconds"] = stages
    outcome["remaining_seconds"] = max(0.0, deadline - time.monotonic())
    checkpoint("complete")
    write_deterministic_report(
        output,
        {
            "status": status,
            "observed_producer": observed_producer,
            "method": row["method"],
            "case_id": row["case_id"],
            "outcome": outcome,
            "final_evidence": final,
            "provenance": "mechanism_explorer_only",
            "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
            "accepted_for_reconstruction": False,
        },
    )
