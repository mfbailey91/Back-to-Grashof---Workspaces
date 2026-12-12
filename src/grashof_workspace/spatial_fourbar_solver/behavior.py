"""Conservative SF4 component-behavior evidence.

This module deliberately issues only local or numerical-cycle records.  It
keeps angle image, winding, local driveability, monotone driveability, and
covering degree separate, and it never upgrades a returned trace into global
component completeness.  Certified behavior remains gated on both SF4-04
whole-domain accounting and validated derivative bounds.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from enum import Enum
from itertools import pairwise

from .backends.base import GlobalAccountingRecord, verify_global_accounting
from .constraints import FastLoopProblem
from .continuation import (
    EventKind,
    RefinementEvidence,
    SeedStatus,
    SF4BranchPoint,
    SF4ComponentTrace,
    SF4RayTrace,
    TerminationReason,
)
from .models import DesignatedAxisName, DesignatedAxisSpec

SCHEMA_VERSION = "sf4_component_behavior_v1"
SPECIMEN_SCHEMA_VERSION = "sf4_specimen_behavior_summary_v1"
TWO_PI = 2.0 * math.pi


class Verdict(str, Enum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class IntegerStatus(str, Enum):
    KNOWN = "KNOWN"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class VerificationMode(str, Enum):
    NUMERICAL_REFINEMENT = "NUMERICAL_REFINEMENT"
    CERTIFIED = "CERTIFIED"


class BehaviorEvidenceScope(str, Enum):
    LOCAL_TRACE = "LOCAL_TRACE"
    RETURNED_CYCLE_NUMERICAL = "RETURNED_CYCLE_NUMERICAL"
    GLOBALLY_ACCOUNTED_SPECIMEN = "GLOBALLY_ACCOUNTED_SPECIMEN"


@dataclass(frozen=True, slots=True)
class BooleanClaim:
    verdict: Verdict
    reason: str
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("a behavior claim requires a reason")
        if self.verdict in (Verdict.TRUE, Verdict.FALSE) and not self.evidence_ids:
            raise ValueError("a definitive behavior claim requires evidence")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "verdict": self.verdict.value,
            "reason": self.reason,
            "evidence_ids": list(self.evidence_ids),
        }


@dataclass(frozen=True, slots=True)
class IntegerClaim:
    status: IntegerStatus
    value: int | None
    candidate_value: int | None
    reason: str
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("an integer behavior claim requires a reason")
        if self.status is IntegerStatus.KNOWN:
            if self.value is None or not self.evidence_ids:
                raise ValueError("a known integer claim requires a value and evidence")
        elif self.value is not None:
            raise ValueError("an unknown/not-applicable integer claim cannot carry a value")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "status": self.status.value,
            "value": self.value,
            "candidate_value": self.candidate_value,
            "reason": self.reason,
            "evidence_ids": list(self.evidence_ids),
        }


@dataclass(frozen=True, slots=True)
class CircularInterval:
    lower: float
    upper: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.lower) or not math.isfinite(self.upper):
            raise ValueError("circular interval endpoints must be finite")
        if self.lower < -math.pi or self.upper > math.pi or self.lower > self.upper:
            raise ValueError("circular intervals must be ordered within [-pi, pi]")

    def to_json_dict(self) -> dict[str, float]:
        return {"lower": self.lower, "upper": self.upper}


@dataclass(frozen=True, slots=True)
class AngleImageEvidence:
    observed_intervals: tuple[CircularInterval, ...]
    observed_unwrapped_min: float
    observed_unwrapped_max: float
    observed_span_rad: float
    maximum_sample_increment_rad: float
    sample_count: int
    complete_returned_path: bool
    refinement_spans_rad: tuple[float, ...]
    interpretation: str = "numerical inner image with sampled-step uncertainty"

    def __post_init__(self) -> None:
        values = (
            self.observed_unwrapped_min,
            self.observed_unwrapped_max,
            self.observed_span_rad,
            self.maximum_sample_increment_rad,
            *self.refinement_spans_rad,
        )
        if any(not math.isfinite(value) or value < 0.0 for value in values[2:]):
            raise ValueError("angle-image metrics must be finite and nonnegative")
        if any(not math.isfinite(value) for value in values[:2]):
            raise ValueError("angle-image extrema must be finite")
        if self.observed_unwrapped_min > self.observed_unwrapped_max:
            raise ValueError("angle-image extrema are reversed")
        if self.sample_count < 0:
            raise ValueError("sample_count must be nonnegative")
        if not self.interpretation.strip():
            raise ValueError("angle-image interpretation must be non-empty")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "observed_intervals": [item.to_json_dict() for item in self.observed_intervals],
            "observed_unwrapped_min": self.observed_unwrapped_min,
            "observed_unwrapped_max": self.observed_unwrapped_max,
            "observed_span_rad": self.observed_span_rad,
            "maximum_sample_increment_rad": self.maximum_sample_increment_rad,
            "sample_count": self.sample_count,
            "complete_returned_path": self.complete_returned_path,
            "refinement_spans_rad": list(self.refinement_spans_rad),
            "interpretation": self.interpretation,
        }


@dataclass(frozen=True, slots=True)
class TurningEventEvidence:
    event_kind: str
    arclength: float
    coordinates: tuple[float, ...]
    localization: str

    def __post_init__(self) -> None:
        if not self.event_kind.strip() or not self.localization.strip():
            raise ValueError("turning-event identity/localization must be non-empty")
        if not math.isfinite(self.arclength) or self.arclength < 0.0:
            raise ValueError("turning-event arclength must be finite and nonnegative")
        if len(self.coordinates) != 7 or any(
            not math.isfinite(value) for value in self.coordinates
        ):
            raise ValueError("turning-event coordinates must be seven finite values")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "event_kind": self.event_kind,
            "arclength": self.arclength,
            "coordinates": list(self.coordinates),
            "localization": self.localization,
        }


@dataclass(frozen=True, slots=True)
class RefinementAxisEvidence:
    divisors: tuple[int, ...]
    winding_values: tuple[int | None, ...]
    observed_spans_rad: tuple[float, ...]
    maximum_sample_increments_rad: tuple[float, ...]
    minimum_abs_derivatives: tuple[float | None, ...]
    derivative_signs: tuple[int | None, ...]
    return_labels_stable: bool
    termination_labels_stable: bool

    def __post_init__(self) -> None:
        if len(self.divisors) != len(self.winding_values):
            raise ValueError("refinement winding denominator mismatch")
        if len(self.divisors) != len(self.observed_spans_rad):
            raise ValueError("refinement span denominator mismatch")
        if len(self.divisors) != len(self.maximum_sample_increments_rad):
            raise ValueError("refinement increment denominator mismatch")
        if len(self.divisors) != len(self.minimum_abs_derivatives):
            raise ValueError("refinement derivative denominator mismatch")
        if len(self.divisors) != len(self.derivative_signs):
            raise ValueError("refinement sign denominator mismatch")
        if any(value <= 0 for value in self.divisors):
            raise ValueError("refinement divisors must be positive")
        numeric: tuple[float | None, ...] = (
            *self.observed_spans_rad,
            *self.maximum_sample_increments_rad,
            *self.minimum_abs_derivatives,
        )
        if any(value is not None and (not math.isfinite(value) or value < 0.0) for value in numeric):
            raise ValueError("refinement metrics must be finite and nonnegative")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "divisors": list(self.divisors),
            "winding_values": list(self.winding_values),
            "observed_spans_rad": list(self.observed_spans_rad),
            "maximum_sample_increments_rad": list(
                self.maximum_sample_increments_rad
            ),
            "minimum_abs_derivatives": list(self.minimum_abs_derivatives),
            "derivative_signs": list(self.derivative_signs),
            "return_labels_stable": self.return_labels_stable,
            "termination_labels_stable": self.termination_labels_stable,
        }


@dataclass(frozen=True, slots=True)
class AxisBehaviorRecord:
    axis: DesignatedAxisName
    coordinate_name: str
    coordinate_index: int
    sign: int
    angle_image: AngleImageEvidence
    covers_full_circle: BooleanClaim
    winding: IntegerClaim
    local_driveable: BooleanClaim
    monotone_driveable: BooleanClaim
    input_covering_degree: IntegerClaim
    turning_events: tuple[TurningEventEvidence, ...]
    joint_limit_admissible: BooleanClaim
    refinement: RefinementAxisEvidence | None
    evidence_scope: BehaviorEvidenceScope
    verification_mode: VerificationMode
    source_trace_sha256: str

    def __post_init__(self) -> None:
        if not self.coordinate_name.strip() or self.coordinate_index < 0:
            raise ValueError("axis coordinate identity is invalid")
        if self.sign not in (-1, 1):
            raise ValueError("axis sign must be -1 or +1")
        _validate_sha256(self.source_trace_sha256, field="source_trace_sha256")
        if self.verification_mode is VerificationMode.CERTIFIED:
            raise ValueError(
                "the numerical SF4-05 builder cannot issue certified axis records"
            )

    def to_json_dict(self) -> dict[str, object]:
        return {
            "axis": self.axis.value,
            "coordinate_name": self.coordinate_name,
            "coordinate_index": self.coordinate_index,
            "sign": self.sign,
            "angle_image": self.angle_image.to_json_dict(),
            "covers_full_circle": self.covers_full_circle.to_json_dict(),
            "winding": self.winding.to_json_dict(),
            "local_driveable": self.local_driveable.to_json_dict(),
            "monotone_driveable": self.monotone_driveable.to_json_dict(),
            "input_covering_degree": self.input_covering_degree.to_json_dict(),
            "turning_events": [item.to_json_dict() for item in self.turning_events],
            "joint_limit_admissible": self.joint_limit_admissible.to_json_dict(),
            "refinement": None if self.refinement is None else self.refinement.to_json_dict(),
            "evidence_scope": self.evidence_scope.value,
            "verification_mode": self.verification_mode.value,
            "source_trace_sha256": self.source_trace_sha256,
        }


@dataclass(frozen=True, slots=True)
class ComponentBehaviorRecord:
    component_id: str
    problem_id: str
    geometry_sha256: str
    solver_config_sha256: str
    source_trace_sha256: str
    refinement_sha256: str | None
    axes: tuple[AxisBehaviorRecord, AxisBehaviorRecord]
    unresolved_obligations: tuple[str, ...]
    provenance: str = "mechanism_explorer_only"
    accepted_for_reconstruction: bool = False
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not self.component_id.strip() or not self.problem_id.strip():
            raise ValueError("component/problem identity must be non-empty")
        _validate_sha256(self.geometry_sha256, field="geometry_sha256")
        _validate_sha256(self.solver_config_sha256, field="solver_config_sha256")
        _validate_sha256(self.source_trace_sha256, field="source_trace_sha256")
        if self.refinement_sha256 is not None:
            _validate_sha256(self.refinement_sha256, field="refinement_sha256")
        if tuple(item.axis for item in self.axes) != (
            DesignatedAxisName.A,
            DesignatedAxisName.B,
        ):
            raise ValueError("component behavior must contain ordered A/B records")
        if any(item.source_trace_sha256 != self.source_trace_sha256 for item in self.axes):
            raise ValueError("A/B records must derive from the same component trace")
        if any(not item.strip() for item in self.unresolved_obligations):
            raise ValueError("unresolved obligations must be non-empty strings")
        if self.provenance != "mechanism_explorer_only" or self.accepted_for_reconstruction:
            raise ValueError("SF4 behavior must preserve ADR-064 standalone scope")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("unsupported component-behavior schema")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "component_id": self.component_id,
            "problem_id": self.problem_id,
            "geometry_sha256": self.geometry_sha256,
            "solver_config_sha256": self.solver_config_sha256,
            "source_trace_sha256": self.source_trace_sha256,
            "refinement_sha256": self.refinement_sha256,
            "axes": [item.to_json_dict() for item in self.axes],
            "unresolved_obligations": list(self.unresolved_obligations),
            "provenance": self.provenance,
            "accepted_for_reconstruction": self.accepted_for_reconstruction,
        }


@dataclass(frozen=True, slots=True)
class AxisAggregate:
    axis: DesignatedAxisName
    any_component_covers_full_circle: BooleanClaim
    any_component_monotone_driveable: BooleanClaim

    def to_json_dict(self) -> dict[str, object]:
        return {
            "axis": self.axis.value,
            "any_component_covers_full_circle": (
                self.any_component_covers_full_circle.to_json_dict()
            ),
            "any_component_monotone_driveable": (
                self.any_component_monotone_driveable.to_json_dict()
            ),
        }


@dataclass(frozen=True, slots=True)
class SpecimenBehaviorSummary:
    geometry_sha256: str
    components_observed: int
    certified_component_count: IntegerClaim
    all_components_accounted: BooleanClaim
    no_assembly: BooleanClaim
    axes: tuple[AxisAggregate, AxisAggregate]
    certified_behavior_available: BooleanClaim
    evidence_scope: BehaviorEvidenceScope
    schema_version: str = SPECIMEN_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _validate_sha256(self.geometry_sha256, field="geometry_sha256")
        if self.components_observed < 0:
            raise ValueError("components_observed must be nonnegative")
        if tuple(item.axis for item in self.axes) != (
            DesignatedAxisName.A,
            DesignatedAxisName.B,
        ):
            raise ValueError("specimen summary must contain ordered A/B aggregates")
        if self.schema_version != SPECIMEN_SCHEMA_VERSION:
            raise ValueError("unsupported specimen-behavior schema")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "geometry_sha256": self.geometry_sha256,
            "components_observed": self.components_observed,
            "certified_component_count": self.certified_component_count.to_json_dict(),
            "all_components_accounted": self.all_components_accounted.to_json_dict(),
            "no_assembly": self.no_assembly.to_json_dict(),
            "axes": [item.to_json_dict() for item in self.axes],
            "certified_behavior_available": (
                self.certified_behavior_available.to_json_dict()
            ),
            "evidence_scope": self.evidence_scope.value,
        }


@dataclass(frozen=True, slots=True)
class BehaviorVerification:
    valid: bool
    errors: tuple[str, ...]


def build_component_behavior(
    problem: FastLoopProblem,
    trace: SF4ComponentTrace,
    *,
    solver_config_sha256: str,
    component_id: str,
    refinement: RefinementEvidence | None = None,
    verification_mode: VerificationMode = VerificationMode.NUMERICAL_REFINEMENT,
    derivative_zero_tolerance: float = 1e-6,
    winding_closure_tolerance: float = 1e-5,
) -> ComponentBehaviorRecord:
    """Build both designated-axis records from one physical component trace."""

    if verification_mode is VerificationMode.CERTIFIED:
        raise ValueError(
            "certified behavior requires SF4-04 specimen-domain accounting plus "
            "validated full-cycle derivative bounds; use numerical mode here"
        )
    _validate_sha256(solver_config_sha256, field="solver_config_sha256")
    if trace.geometry_sha256 != problem.geometry.geometry_sha256:
        raise ValueError("trace geometry is stale or belongs to another problem")
    if trace.problem_id != problem.problem_id:
        raise ValueError("trace problem identity is stale or mismatched")
    if not math.isfinite(derivative_zero_tolerance) or derivative_zero_tolerance <= 0.0:
        raise ValueError("derivative_zero_tolerance must be finite and positive")
    if not math.isfinite(winding_closure_tolerance) or winding_closure_tolerance <= 0.0:
        raise ValueError("winding_closure_tolerance must be finite and positive")
    _validate_trace(problem, trace)
    if refinement is not None:
        for refined in refinement.traces:
            if refined.geometry_sha256 != trace.geometry_sha256:
                raise ValueError("refinement contains a stale geometry")
            _validate_trace(problem, refined)

    trace_sha = trace_sha256(trace)
    refinement_sha = None if refinement is None else refinement_sha256(refinement)
    evidence_ids: tuple[str, ...] = (f"trace:{trace_sha}",)
    if refinement_sha is not None:
        evidence_ids += (f"refinement:{refinement_sha}",)
    axes = tuple(
        _build_axis_behavior(
            problem,
            trace,
            axis,
            trace_sha=trace_sha,
            evidence_ids=evidence_ids,
            refinement=refinement,
            derivative_zero_tolerance=derivative_zero_tolerance,
            winding_closure_tolerance=winding_closure_tolerance,
        )
        for axis in problem.geometry.designated_axes
    )
    obligations = [
        "Global component completeness remains gated on SF4-04 whole-domain accounting.",
        "Certified monotone driveability requires validated derivative bounds excluding zero.",
    ]
    if refinement is None or tuple(refinement.divisors) != (1, 2, 4):
        obligations.append("Run the frozen h/h2/h4 refinement schedule for cycle labels.")
    return ComponentBehaviorRecord(
        component_id=component_id,
        problem_id=problem.problem_id,
        geometry_sha256=problem.geometry.geometry_sha256,
        solver_config_sha256=solver_config_sha256,
        source_trace_sha256=trace_sha,
        refinement_sha256=refinement_sha,
        axes=(axes[0], axes[1]),
        unresolved_obligations=tuple(obligations),
    )


def aggregate_specimen_behavior(
    geometry_sha256: str,
    components: tuple[ComponentBehaviorRecord, ...],
    *,
    accounting: GlobalAccountingRecord | None = None,
) -> SpecimenBehaviorSummary:
    """Aggregate only claims justified by component/global evidence.

    A positive existential component claim may survive incomplete accounting,
    but absence, component count, and negative specimen-wide claims do not.
    """

    _validate_sha256(geometry_sha256, field="geometry_sha256")
    if any(item.geometry_sha256 != geometry_sha256 for item in components):
        raise ValueError("component behavior contains a stale geometry")
    accounting_id: str | None = None
    global_complete = False
    no_assembly_supported = False
    certified_count: int | None = None
    if accounting is not None:
        verification = verify_global_accounting(
            accounting,
            expected_geometry_sha256=geometry_sha256,
        )
        if not verification.valid:
            raise ValueError(f"invalid global accounting: {verification.errors}")
        accounting_id = _sha256_json(accounting.to_json_dict())
        domain_component_graph_complete = (
            verification.specimen_domain_certified
            and accounting.component_graph_complete
            and accounting.certified_component_count is not None
        )
        no_assembly_supported = verification.no_assembly_supported
        # A matching number of numerical traces could still duplicate one
        # component and omit another.  Until records carry a certified mapping
        # to global component-graph nodes, only the empty-domain case has an
        # unambiguous (vacuous) mapping.
        global_complete = domain_component_graph_complete and no_assembly_supported
        certified_count = accounting.certified_component_count if global_complete else None
        if no_assembly_supported and components:
            raise ValueError("certified empty accounting cannot have component behavior records")
        if certified_count is not None and certified_count != len(components):
            raise ValueError("observed component denominator does not match certified count")

    accounting_evidence = () if accounting_id is None else (f"global:{accounting_id}",)
    if global_complete:
        all_accounted = BooleanClaim(
            Verdict.TRUE,
            "The specimen-domain ledger and component graph are complete.",
            accounting_evidence,
        )
        component_count = IntegerClaim(
            IntegerStatus.KNOWN,
            certified_count,
            certified_count,
            "Certified component graph count.",
            accounting_evidence,
        )
    else:
        all_accounted = BooleanClaim(
            Verdict.UNKNOWN,
            "No complete specimen-domain component graph is available.",
            accounting_evidence,
        )
        component_count = IntegerClaim(
            IntegerStatus.UNKNOWN,
            None,
            len(components) if components else None,
            "Observed traces are not a certified global component count.",
            accounting_evidence,
        )

    if no_assembly_supported:
        no_assembly = BooleanClaim(
            Verdict.TRUE,
            "Every declared-domain region is rigorously excluded.",
            accounting_evidence,
        )
    elif components:
        no_assembly = BooleanClaim(
            Verdict.FALSE,
            "At least one independently checked component trace supplies an assembly witness.",
            tuple(f"trace:{item.source_trace_sha256}" for item in components),
        )
    else:
        no_assembly = BooleanClaim(
            Verdict.UNKNOWN,
            "No component record is not an empty-domain certificate.",
            accounting_evidence,
        )

    aggregates = tuple(
        _axis_aggregate(axis, components, global_complete, no_assembly_supported)
        for axis in (DesignatedAxisName.A, DesignatedAxisName.B)
    )
    if no_assembly_supported:
        certified_behavior = BooleanClaim(
            Verdict.NOT_APPLICABLE,
            "An empty assembly domain has no component behavior.",
            accounting_evidence,
        )
    else:
        certified_behavior = BooleanClaim(
            Verdict.FALSE if global_complete else Verdict.UNKNOWN,
            (
                "Component accounting is global, but behavior records remain numerical and "
                "lack validated derivative bounds."
                if global_complete
                else "Certified behavior requires global component accounting and derivative bounds."
            ),
            accounting_evidence if global_complete else (),
        )
    scope = (
        BehaviorEvidenceScope.GLOBALLY_ACCOUNTED_SPECIMEN
        if global_complete
        else BehaviorEvidenceScope.LOCAL_TRACE
    )
    return SpecimenBehaviorSummary(
        geometry_sha256=geometry_sha256,
        components_observed=len(components),
        certified_component_count=component_count,
        all_components_accounted=all_accounted,
        no_assembly=no_assembly,
        axes=(aggregates[0], aggregates[1]),
        certified_behavior_available=certified_behavior,
        evidence_scope=scope,
    )


def verify_component_behavior(
    record: ComponentBehaviorRecord,
    *,
    expected_geometry_sha256: str | None = None,
    expected_solver_config_sha256: str | None = None,
) -> BehaviorVerification:
    errors: list[str] = []
    if expected_geometry_sha256 is not None and record.geometry_sha256 != expected_geometry_sha256:
        errors.append("stale or mismatched geometry hash")
    if (
        expected_solver_config_sha256 is not None
        and record.solver_config_sha256 != expected_solver_config_sha256
    ):
        errors.append("stale or mismatched solver-config hash")
    if any(item.source_trace_sha256 != record.source_trace_sha256 for item in record.axes):
        errors.append("A/B records do not share the source trace")
    if any(item.verification_mode is VerificationMode.CERTIFIED for item in record.axes):
        errors.append("numerical builder record cannot claim certified mode")
    return BehaviorVerification(valid=not errors, errors=tuple(errors))


def trace_sha256(trace: SF4ComponentTrace) -> str:
    return _sha256_json(_trace_payload(trace))


def refinement_sha256(refinement: RefinementEvidence) -> str:
    return _sha256_json(
        {
            "divisors": list(refinement.divisors),
            "return_labels_stable": refinement.return_labels_stable,
            "termination_labels_stable": refinement.termination_labels_stable,
            "traces": [_trace_payload(item) for item in refinement.traces],
        }
    )


def _build_axis_behavior(
    problem: FastLoopProblem,
    trace: SF4ComponentTrace,
    axis: DesignatedAxisSpec,
    *,
    trace_sha: str,
    evidence_ids: tuple[str, ...],
    refinement: RefinementEvidence | None,
    derivative_zero_tolerance: float,
    winding_closure_tolerance: float,
) -> AxisBehaviorRecord:
    index = problem.geometry.coordinate_names.index(axis.coordinate_name)
    points, complete_path = _axis_path(trace)
    values = [axis.sign * float(point.lifted_coordinates[index]) for point in points]
    image = _angle_image(values, complete_path, refinement, index, axis.sign)
    refinement_axis = _refinement_axis_evidence(
        refinement,
        index,
        axis.sign,
        derivative_zero_tolerance,
        winding_closure_tolerance,
    )
    winding = _winding_claim(
        trace,
        refinement_axis,
        index,
        axis.sign,
        evidence_ids,
        winding_closure_tolerance,
    )
    covers = _full_circle_claim(image, winding, refinement_axis, evidence_ids)
    turning = _turning_events(trace, axis.axis)
    local = _local_driveability_claim(
        trace,
        index,
        axis.sign,
        derivative_zero_tolerance,
        turning,
        evidence_ids,
    )
    limits = _limit_claim(problem, trace, evidence_ids)
    monotone = _monotone_claim(
        winding,
        refinement_axis,
        turning,
        limits,
        evidence_ids,
        derivative_zero_tolerance,
    )
    if winding.status is IntegerStatus.KNOWN and winding.value is not None:
        degree = IntegerClaim(
            IntegerStatus.KNOWN,
            abs(winding.value),
            abs(winding.value),
            "Absolute input winding of the numerically verified returned cycle.",
            evidence_ids,
        )
    else:
        degree = IntegerClaim(
            IntegerStatus.UNKNOWN,
            None,
            abs(winding.candidate_value) if winding.candidate_value is not None else None,
            "A complete returned cycle winding has not been established.",
            evidence_ids,
        )
    scope = (
        BehaviorEvidenceScope.RETURNED_CYCLE_NUMERICAL
        if complete_path
        else BehaviorEvidenceScope.LOCAL_TRACE
    )
    return AxisBehaviorRecord(
        axis=axis.axis,
        coordinate_name=axis.coordinate_name,
        coordinate_index=index,
        sign=axis.sign,
        angle_image=image,
        covers_full_circle=covers,
        winding=winding,
        local_driveable=local,
        monotone_driveable=monotone,
        input_covering_degree=degree,
        turning_events=turning,
        joint_limit_admissible=limits,
        refinement=refinement_axis,
        evidence_scope=scope,
        verification_mode=VerificationMode.NUMERICAL_REFINEMENT,
        source_trace_sha256=trace_sha,
    )


def _angle_image(
    values: list[float],
    complete_path: bool,
    refinement: RefinementEvidence | None,
    index: int,
    sign: int,
) -> AngleImageEvidence:
    if not values:
        return AngleImageEvidence((), 0.0, 0.0, 0.0, 0.0, 0, False, ())
    lower = min(values)
    upper = max(values)
    span = upper - lower
    increment = max((abs(right - left) for left, right in pairwise(values)), default=0.0)
    refinement_spans: tuple[float, ...] = ()
    if refinement is not None:
        refinement_spans = tuple(
            _span_for_trace(item, index, sign)[0] for item in refinement.traces
        )
    return AngleImageEvidence(
        observed_intervals=_circular_intervals(lower, upper),
        observed_unwrapped_min=lower,
        observed_unwrapped_max=upper,
        observed_span_rad=span,
        maximum_sample_increment_rad=increment,
        sample_count=len(values),
        complete_returned_path=complete_path,
        refinement_spans_rad=refinement_spans,
    )


def _refinement_axis_evidence(
    refinement: RefinementEvidence | None,
    index: int,
    sign: int,
    derivative_zero_tolerance: float,
    winding_closure_tolerance: float,
) -> RefinementAxisEvidence | None:
    if refinement is None:
        return None
    windings: list[int | None] = []
    spans: list[float] = []
    increments: list[float] = []
    minima: list[float | None] = []
    signs: list[int | None] = []
    for trace in refinement.traces:
        candidate = _candidate_winding(trace, index, sign, winding_closure_tolerance)
        windings.append(None if candidate is None else candidate[0])
        span, increment = _span_for_trace(trace, index, sign)
        spans.append(span)
        increments.append(increment)
        derivative = _cycle_derivative_evidence(
            trace,
            index,
            sign,
            derivative_zero_tolerance,
        )
        if derivative is None:
            minima.append(None)
            signs.append(None)
        else:
            minima.append(derivative[0])
            signs.append(derivative[1])
    return RefinementAxisEvidence(
        divisors=refinement.divisors,
        winding_values=tuple(windings),
        observed_spans_rad=tuple(spans),
        maximum_sample_increments_rad=tuple(increments),
        minimum_abs_derivatives=tuple(minima),
        derivative_signs=tuple(signs),
        return_labels_stable=refinement.return_labels_stable,
        termination_labels_stable=refinement.termination_labels_stable,
    )


def _winding_claim(
    trace: SF4ComponentTrace,
    refinement: RefinementAxisEvidence | None,
    index: int,
    sign: int,
    evidence_ids: tuple[str, ...],
    tolerance: float,
) -> IntegerClaim:
    candidate = _candidate_winding(trace, index, sign, tolerance)
    candidate_value = None if candidate is None else candidate[0]
    if refinement is None or refinement.divisors != (1, 2, 4):
        return IntegerClaim(
            IntegerStatus.UNKNOWN,
            None,
            candidate_value,
            "Winding awaits the frozen h/h2/h4 returned-cycle schedule.",
            evidence_ids,
        )
    values = refinement.winding_values
    if (
        refinement.return_labels_stable
        and refinement.termination_labels_stable
        and all(value is not None for value in values)
        and len(set(values)) == 1
        and (candidate_value is None or candidate_value == values[0])
    ):
        value = values[0]
        assert value is not None
        return IntegerClaim(
            IntegerStatus.KNOWN,
            value,
            value,
            "Integer endpoint winding is stable under h/h2/h4 refinement.",
            evidence_ids,
        )
    return IntegerClaim(
        IntegerStatus.UNKNOWN,
        None,
        candidate_value,
        "Returned-cycle winding is absent or unstable under refinement.",
        evidence_ids,
    )


def _full_circle_claim(
    image: AngleImageEvidence,
    winding: IntegerClaim,
    refinement: RefinementAxisEvidence | None,
    evidence_ids: tuple[str, ...],
) -> BooleanClaim:
    if winding.status is IntegerStatus.KNOWN and winding.value not in (None, 0):
        return BooleanClaim(
            Verdict.TRUE,
            "Nonzero winding of a continuous returned cycle covers S1.",
            evidence_ids,
        )
    if refinement is None or refinement.divisors != (1, 2, 4):
        return BooleanClaim(
            Verdict.UNKNOWN,
            "Full-circle coverage awaits complete returned-cycle refinement evidence.",
            evidence_ids,
        )
    returned_at_all_scales = all(value is not None for value in refinement.winding_values)
    if returned_at_all_scales and all(
        span >= TWO_PI - 1e-5 for span in refinement.observed_spans_rad
    ):
        return BooleanClaim(
            Verdict.TRUE,
            "Each refined continuous returned path observes an unwrapped span of at least 2pi.",
            evidence_ids,
        )
    return BooleanClaim(
        Verdict.UNKNOWN,
        (
            "Sampled numerical images do not prove a full circle; a negative claim "
            "requires validated inter-sample image bounds."
        ),
        evidence_ids,
    )


def _local_driveability_claim(
    trace: SF4ComponentTrace,
    index: int,
    sign: int,
    tolerance: float,
    turning: tuple[TurningEventEvidence, ...],
    evidence_ids: tuple[str, ...],
) -> BooleanClaim:
    if trace.seed_tangent is None or len(trace.seed_tangent) != 7:
        return BooleanClaim(
            Verdict.UNKNOWN,
            "No regular seed tangent is available.",
            evidence_ids,
        )
    derivative = sign * float(trace.seed_tangent[index])
    if not math.isfinite(derivative):
        raise ValueError("seed tangent contains a non-finite designated derivative")
    if abs(derivative) > tolerance:
        return BooleanClaim(
            Verdict.TRUE,
            "The designated derivative is nonzero at the independently audited regular seed.",
            evidence_ids,
        )
    if any(item.arclength <= trace.settings.event_localization_tolerance for item in turning):
        return BooleanClaim(
            Verdict.FALSE,
            "A localized turning event occurs at the seed.",
            evidence_ids,
        )
    return BooleanClaim(
        Verdict.UNKNOWN,
        "The sampled seed derivative is too close to zero for a local-chart claim.",
        evidence_ids,
    )


def _limit_claim(
    problem: FastLoopProblem,
    trace: SF4ComponentTrace,
    evidence_ids: tuple[str, ...],
) -> BooleanClaim:
    if any(event.kind is EventKind.JOINT_LIMIT for ray in trace.rays for event in ray.events):
        return BooleanClaim(
            Verdict.FALSE,
            "A physical joint limit terminates the claimed component cycle.",
            evidence_ids,
        )
    coordinates = tuple(
        coordinate
        for joint in problem.geometry.joints
        for coordinate in joint.coordinates
    )
    for ray in trace.rays:
        for point in ray.points:
            for index, coordinate in enumerate(coordinates):
                limit = coordinate.physical_limit
                if limit is None:
                    continue
                value = float(point.lifted_coordinates[index])
                tolerance = trace.settings.event_localization_tolerance
                if value < limit.lower - tolerance or value > limit.upper + tolerance:
                    return BooleanClaim(
                        Verdict.FALSE,
                        "An accepted point lies outside a declared physical joint limit.",
                        evidence_ids,
                    )
    if _valid_returned_ray(trace, preferred_direction=1) is not None:
        return BooleanClaim(
            Verdict.TRUE,
            "The verified returned cycle contains no physical-limit crossing.",
            evidence_ids,
        )
    return BooleanClaim(
        Verdict.UNKNOWN,
        "An open local trace cannot establish full-component limit admissibility.",
        evidence_ids,
    )


def _monotone_claim(
    winding: IntegerClaim,
    refinement: RefinementAxisEvidence | None,
    turning: tuple[TurningEventEvidence, ...],
    limits: BooleanClaim,
    evidence_ids: tuple[str, ...],
    tolerance: float,
) -> BooleanClaim:
    if winding.status is not IntegerStatus.KNOWN:
        return BooleanClaim(
            Verdict.UNKNOWN,
            "Monotone driveability requires a stable returned-cycle winding.",
            evidence_ids,
        )
    if winding.value == 0:
        return BooleanClaim(
            Verdict.FALSE,
            "Zero cycle winding fails the monotone-driveability definition; it does not imply rocker.",
            evidence_ids,
        )
    if limits.verdict is Verdict.FALSE:
        return BooleanClaim(
            Verdict.FALSE,
            "A physical joint limit prevents the claimed full monotone cycle.",
            evidence_ids,
        )
    if limits.verdict is not Verdict.TRUE or refinement is None:
        return BooleanClaim(
            Verdict.UNKNOWN,
            "Full-cycle limit and refinement evidence are incomplete.",
            evidence_ids,
        )
    if turning:
        return BooleanClaim(
            Verdict.FALSE,
            "The returned cycle contains a designated-coordinate turning event.",
            evidence_ids,
        )
    minima = refinement.minimum_abs_derivatives
    signs = refinement.derivative_signs
    if (
        all(value is not None and value > tolerance for value in minima)
        and all(value in (-1, 1) for value in signs)
        and len(set(signs)) == 1
    ):
        return BooleanClaim(
            Verdict.TRUE,
            "Nonzero signed derivatives and winding persist numerically at h/h2/h4.",
            evidence_ids,
        )
    if any(value == 0 for value in signs) or len({value for value in signs if value is not None}) > 1:
        return BooleanClaim(
            Verdict.FALSE,
            "Refinement detects a zero or sign-changing designated derivative.",
            evidence_ids,
        )
    return BooleanClaim(
        Verdict.UNKNOWN,
        "Sampled derivatives do not provide a stable nonzero full-cycle bound.",
        evidence_ids,
    )


def _axis_aggregate(
    axis: DesignatedAxisName,
    components: tuple[ComponentBehaviorRecord, ...],
    global_complete: bool,
    no_assembly: bool,
) -> AxisAggregate:
    records = tuple(
        next(item for item in component.axes if item.axis is axis)
        for component in components
    )
    if no_assembly:
        not_applicable = BooleanClaim(
            Verdict.NOT_APPLICABLE,
            "The certified assembly domain is empty.",
        )
        return AxisAggregate(axis, not_applicable, not_applicable)
    return AxisAggregate(
        axis,
        _existential_aggregate(
            tuple(item.covers_full_circle for item in records),
            global_complete,
            "full-circle component",
        ),
        _existential_aggregate(
            tuple(item.monotone_driveable for item in records),
            global_complete,
            "monotone-driveable component",
        ),
    )


def _existential_aggregate(
    claims: tuple[BooleanClaim, ...],
    global_complete: bool,
    label: str,
) -> BooleanClaim:
    true_claims = tuple(item for item in claims if item.verdict is Verdict.TRUE)
    if true_claims:
        return BooleanClaim(
            Verdict.TRUE,
            f"At least one observed component is a {label}.",
            tuple(evidence for item in true_claims for evidence in item.evidence_ids),
        )
    if global_complete and claims and all(item.verdict is Verdict.FALSE for item in claims):
        return BooleanClaim(
            Verdict.FALSE,
            f"Every globally accounted component rejects the {label} claim.",
            tuple(evidence for item in claims for evidence in item.evidence_ids),
        )
    return BooleanClaim(
        Verdict.UNKNOWN,
        f"Missing or unresolved components prevent a negative specimen-wide {label} claim.",
    )


def _axis_path(trace: SF4ComponentTrace) -> tuple[tuple[SF4BranchPoint, ...], bool]:
    returned = _valid_returned_ray(trace, preferred_direction=1)
    if returned is not None:
        return returned.points, True
    negative = tuple(reversed(trace.rays[1].points))
    positive = trace.rays[0].points
    if negative and positive and negative[-1].coordinates == positive[0].coordinates:
        return negative + positive[1:], False
    return negative + positive, False


def _valid_returned_ray(
    trace: SF4ComponentTrace,
    *,
    preferred_direction: int,
) -> SF4RayTrace | None:
    ordered = tuple(
        sorted(trace.rays, key=lambda item: item.direction != preferred_direction)
    )
    for ray in ordered:
        if not ray.returned or ray.termination is not TerminationReason.RETURNED_PHYSICAL:
            continue
        if ray.accepted_arclength < trace.settings.return_minimum_arclength:
            continue
        events = tuple(event for event in ray.events if event.kind is EventKind.PHYSICAL_RETURN)
        if not events or len(ray.points) < 2:
            continue
        details = dict(events[-1].details)
        try:
            physical = float(details["physical_distance"])
            cross = float(details["u_cross_distance"])
            tangent = float(details["tangent_dot"])
            section = float(details["section"])
        except (KeyError, ValueError):
            continue
        if not all(math.isfinite(value) for value in (physical, cross, tangent, section)):
            continue
        if physical > trace.settings.physical_return_tolerance:
            continue
        if cross > trace.settings.physical_return_tolerance:
            continue
        if tangent < trace.settings.return_minimum_abs_tangent_dot:
            continue
        if abs(section) > trace.settings.section_localization_tolerance:
            continue
        last = ray.points[-1]
        if last.fast_residual_norm > trace.settings.corrector_residual_tolerance:
            continue
        audit = last.independent_audit
        if (
            audit.maximum_normalized_translation_error
            > trace.settings.independent_translation_tolerance
            or audit.maximum_angular_constraint_error
            > trace.settings.independent_angular_tolerance
            or audit.maximum_quaternion_norm_error
            > trace.settings.independent_angular_tolerance
            or not audit.revolute_orientation_hemisphere_ok
        ):
            continue
        return ray
    return None


def _candidate_winding(
    trace: SF4ComponentTrace,
    index: int,
    sign: int,
    tolerance: float,
) -> tuple[int, float, int] | None:
    ray = _valid_returned_ray(trace, preferred_direction=1)
    if ray is None:
        return None
    delta = sign * (
        float(ray.points[-1].lifted_coordinates[index])
        - float(ray.points[0].lifted_coordinates[index])
    )
    nearest = round(delta / TWO_PI)
    error = abs(delta - nearest * TWO_PI)
    if error > tolerance:
        return None
    return nearest, error, ray.direction


def _span_for_trace(trace: SF4ComponentTrace, index: int, sign: int) -> tuple[float, float]:
    points, _ = _axis_path(trace)
    values = [sign * float(item.lifted_coordinates[index]) for item in points]
    if not values:
        return 0.0, 0.0
    increment = max((abs(right - left) for left, right in pairwise(values)), default=0.0)
    return max(values) - min(values), increment


def _cycle_derivative_evidence(
    trace: SF4ComponentTrace,
    index: int,
    sign: int,
    tolerance: float,
) -> tuple[float, int] | None:
    ray = _valid_returned_ray(trace, preferred_direction=1)
    if ray is None:
        return None
    values = tuple(sign * float(point.tangent[index]) for point in ray.points)
    if not values or any(not math.isfinite(value) for value in values):
        return None
    minimum = min(abs(value) for value in values)
    if minimum <= tolerance:
        return minimum, 0
    signs = {1 if value > 0.0 else -1 for value in values}
    return minimum, next(iter(signs)) if len(signs) == 1 else 0


def _turning_events(
    trace: SF4ComponentTrace,
    axis: DesignatedAxisName,
) -> tuple[TurningEventEvidence, ...]:
    kind = EventKind.TURNING_A if axis is DesignatedAxisName.A else EventKind.TURNING_B
    result: list[TurningEventEvidence] = []
    seen: set[tuple[float, tuple[float, ...]]] = set()
    for ray in trace.rays:
        for event in ray.events:
            if event.kind is not kind:
                continue
            key = (round(event.arclength, 10), tuple(round(value, 10) for value in event.coordinates))
            if key in seen:
                continue
            seen.add(key)
            details = dict(event.details)
            result.append(
                TurningEventEvidence(
                    event_kind=kind.value,
                    arclength=event.arclength,
                    coordinates=event.coordinates,
                    localization=details.get("localization", "unresolved_bracket"),
                )
            )
    return tuple(result)


def _circular_intervals(lower: float, upper: float) -> tuple[CircularInterval, ...]:
    span = upper - lower
    if span >= TWO_PI - 1e-12:
        return (CircularInterval(-math.pi, math.pi),)
    start = ((lower + math.pi) % TWO_PI) - math.pi
    end = start + span
    if end <= math.pi:
        return (CircularInterval(start, end),)
    return (
        CircularInterval(-math.pi, end - TWO_PI),
        CircularInterval(start, math.pi),
    )


def _validate_trace(problem: FastLoopProblem, trace: SF4ComponentTrace) -> None:
    if trace.problem_id != problem.problem_id:
        raise ValueError("component trace has a stale problem identity")
    if trace.geometry_sha256 != problem.geometry.geometry_sha256:
        raise ValueError("component trace has a stale geometry identity")
    if trace.seed.status is not SeedStatus.ACCEPTED:
        raise ValueError("component behavior requires an accepted assembly seed")
    if tuple(ray.direction for ray in trace.rays) != (1, -1):
        raise ValueError("component trace must retain both signed rays")
    if any(not ray.points for ray in trace.rays):
        raise ValueError("component behavior requires nonempty ray evidence")
    values: list[float] = [
        trace.seed.initial_residual_norm,
        trace.seed.final_residual_norm,
    ]
    if trace.seed.coordinates is not None:
        values.extend(trace.seed.coordinates)
    if trace.seed_tangent is not None:
        values.extend(trace.seed_tangent)
    for ray in trace.rays:
        previous_arclength = -math.inf
        for point in ray.points:
            if point.arclength < previous_arclength:
                raise ValueError("component ray arclength is not monotone")
            previous_arclength = point.arclength
            if point.fast_residual_norm > trace.settings.corrector_residual_tolerance:
                raise ValueError("component trace contains an unclosed accepted point")
            audit = point.independent_audit
            if (
                audit.maximum_normalized_translation_error
                > trace.settings.independent_translation_tolerance
                or audit.maximum_angular_constraint_error
                > trace.settings.independent_angular_tolerance
                or audit.maximum_quaternion_norm_error
                > trace.settings.independent_angular_tolerance
                or not audit.revolute_orientation_hemisphere_ok
            ):
                raise ValueError("component trace contains a failed independent audit")
            values.extend(
                (
                    point.arclength,
                    *point.coordinates,
                    *point.lifted_coordinates,
                    *point.tangent,
                    point.step_size,
                    point.fast_residual_norm,
                    point.smallest_singular_value,
                    point.independent_audit.maximum_normalized_translation_error,
                    point.independent_audit.maximum_angular_constraint_error,
                    point.independent_audit.maximum_quaternion_norm_error,
                    point.independent_audit.residual_norm,
                )
            )
        for event in ray.events:
            values.extend((event.arclength, *event.coordinates))
    if any(not math.isfinite(value) for value in values):
        raise ValueError("component trace contains a non-finite metric")


def _trace_payload(trace: SF4ComponentTrace) -> dict[str, object]:
    return {
        "problem_id": trace.problem_id,
        "geometry_sha256": trace.geometry_sha256,
        "seed": asdict(trace.seed),
        "seed_tangent": trace.seed_tangent,
        "settings": asdict(trace.settings),
        "rays": [
            {
                "direction": ray.direction,
                "termination": ray.termination.value,
                "returned": ray.returned,
                "points": [asdict(point) for point in ray.points],
                "rejections": [asdict(item) for item in ray.rejections],
                "events": [
                    {
                        "kind": event.kind.value,
                        "arclength": event.arclength,
                        "coordinates": event.coordinates,
                        "details": event.details,
                    }
                    for event in ray.events
                ],
            }
            for ray in trace.rays
        ],
    }


def _sha256_json(payload: dict[str, object]) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validate_sha256(value: str, *, field: str) -> None:
    if len(value) != 64:
        raise ValueError(f"{field} must be a 64-character SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{field} must be hexadecimal") from exc


__all__ = [
    "AngleImageEvidence",
    "AxisAggregate",
    "AxisBehaviorRecord",
    "BehaviorEvidenceScope",
    "BehaviorVerification",
    "BooleanClaim",
    "CircularInterval",
    "ComponentBehaviorRecord",
    "IntegerClaim",
    "IntegerStatus",
    "RefinementAxisEvidence",
    "SpecimenBehaviorSummary",
    "TurningEventEvidence",
    "Verdict",
    "VerificationMode",
    "aggregate_specimen_behavior",
    "build_component_behavior",
    "refinement_sha256",
    "trace_sha256",
    "verify_component_behavior",
]
