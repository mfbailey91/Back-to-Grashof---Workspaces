"""Assembly discovery primitives and frozen SF4 global-control inputs."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

import numpy as np

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import (
    canonical_json_sha256,
    canonical_json_text,
)

from .backends.base import (
    DomainOutcome,
    GlobalAccountingRecord,
    verify_global_accounting,
)
from .constraints import (
    Array,
    IndependentBodyProblem,
    _quaternion_from_rotation,
    _rotation_x,
    _transform_matrix,
    coordinate_slices,
    reconstruct_body_poses,
)
from .corpus import CorpusSplit, generate_regular_case, physical_domain_payload
from .geometry import make_independent_link_geometry
from .models import SpatialFourBarGeometry
from .reduced import ReducedSphericalCenterProblem

GLOBAL_CONTROL_BANK_ID = "sf4_global_controls_v1"
GLOBAL_CONTROL_SCHEMA_VERSION = "sf4_global_control_bank_v1"
GLOBAL_CONTROL_CASE_SCHEMA_VERSION = "sf4_global_control_case_v1"
REGULAR_CONTROLS_PER_FAMILY = 12
EMPTY_CONTROLS_PER_FAMILY = 4
GLOBAL_CONTROLS_PER_FAMILY = REGULAR_CONTROLS_PER_FAMILY + EMPTY_CONTROLS_PER_FAMILY
PROGRAM_SEED = 20261208

# Exact dyadic inputs make the center-distance exclusion proof independently
# replayable with rational arithmetic.  They are intentionally negative controls,
# not members of the regular planted distribution.
EMPTY_LENGTH_PATTERNS: tuple[tuple[float, float, float, float], ...] = (
    (3.5, 1.0, 1.0, 1.0),
    (4.0, 1.25, 1.0, 0.75),
    (3.0, 0.75, 0.75, 0.75),
    (5.0, 1.5, 1.25, 1.0),
)


@dataclass(frozen=True, slots=True)
class ReducedUniversalLift:
    full_coordinates: tuple[float, float, float, float, float, float, float]
    universal_joint_id: str
    center_error_normalized: float
    compatibility_error: float


@dataclass(frozen=True, slots=True)
class ReducedUniversalCutProblem:
    """Five non-cut angles with the four physical constraints of a cut U."""

    geometry: SpatialFourBarGeometry
    universal_joint_index: int = field(init=False)
    universal_slice: slice = field(init=False)
    reduced_coordinate_indices: tuple[int, int, int, int, int] = field(init=False)

    def __post_init__(self) -> None:
        if sum(joint.kind is JointKind.U for joint in self.geometry.joints) != 3:
            raise ValueError("cut-U global equations require a three-U/one-R family")
        if any(joint.kind is JointKind.S for joint in self.geometry.joints):
            raise ValueError("cut-U global equations do not accept a spherical joint")
        joint_index = next(
            index
            for index, joint in enumerate(self.geometry.joints)
            if joint.joint_id == self.geometry.designated_joint_id
        )
        joint = self.geometry.joints[joint_index]
        if joint.kind is not JointKind.U:
            raise ValueError("designated cut joint must be universal")
        joint_slice = coordinate_slices(self.geometry)[joint_index]
        indices = tuple(
            index
            for index in range(7)
            if not (joint_slice.start <= index < joint_slice.stop)
        )
        if len(indices) != 5:
            raise AssertionError(f"expected five reduced coordinates, got {len(indices)}")
        object.__setattr__(self, "universal_joint_index", joint_index)
        object.__setattr__(self, "universal_slice", joint_slice)
        object.__setattr__(
            self,
            "reduced_coordinate_indices",
            (indices[0], indices[1], indices[2], indices[3], indices[4]),
        )

    @property
    def problem_id(self) -> str:
        return f"sf4_reduced_cut_u_{self.geometry.geometry_id}"

    @property
    def ambient_dimension(self) -> int:
        return 5

    @property
    def constraint_dimension(self) -> int:
        return 4

    @property
    def periodic_coordinates(self) -> tuple[bool, ...]:
        return (True, True, True, True, True)

    @property
    def universal_joint_id(self) -> str:
        return self.geometry.joints[self.universal_joint_index].joint_id

    def full_coordinates_with_zero_cut(self, reduced_coordinates: Array) -> Array:
        reduced = np.asarray(reduced_coordinates, dtype=float).reshape(-1)
        if reduced.shape != (5,):
            raise ValueError(f"expected reduced shape (5,), got {reduced.shape}")
        full = np.zeros(7, dtype=float)
        full[np.asarray(self.reduced_coordinate_indices, dtype=int)] = reduced
        return full

    def residual(self, reduced_coordinates: Array) -> Array:
        full = self.full_coordinates_with_zero_cut(reduced_coordinates)
        world_a, world_b = self._cut_attachment_matrices(full)
        center = (world_b[:3, 3] - world_a[:3, 3]) / self.geometry.reference_length
        compatibility = float(np.dot(world_a[:3, 0], world_b[:3, 1]))
        return np.asarray((*center, compatibility), dtype=float)

    def jacobian(self, reduced_coordinates: Array, *, step: float = 1e-7) -> Array:
        from .derivatives import central_difference_jacobian

        return central_difference_jacobian(self.residual, reduced_coordinates, step=step)

    def lift(self, reduced_coordinates: Array) -> ReducedUniversalLift:
        full = self.full_coordinates_with_zero_cut(reduced_coordinates)
        world_a, world_b = self._cut_attachment_matrices(full)
        relative = world_a[:3, :3].T @ world_b[:3, :3]
        alpha = math.atan2(float(relative[2, 1]), float(relative[1, 1]))
        beta = math.atan2(float(relative[0, 2]), float(relative[0, 0]))
        full[self.universal_slice] = np.asarray((alpha, beta), dtype=float)
        values = tuple(float(value) for value in full)
        center_error = float(
            np.linalg.norm(world_b[:3, 3] - world_a[:3, 3])
            / self.geometry.reference_length
        )
        compatibility = abs(float(np.dot(world_a[:3, 0], world_b[:3, 1])))
        return ReducedUniversalLift(
            full_coordinates=(
                values[0],
                values[1],
                values[2],
                values[3],
                values[4],
                values[5],
                values[6],
            ),
            universal_joint_id=self.universal_joint_id,
            center_error_normalized=center_error,
            compatibility_error=compatibility,
        )

    def _cut_attachment_matrices(self, full_coordinates: Array) -> tuple[Array, Array]:
        joint = self.geometry.joints[self.universal_joint_index]
        poses = reconstruct_body_poses(
            self.geometry,
            full_coordinates,
            cut_joint_id=joint.joint_id,
        )
        by_id = {pose.body_id: _transform_matrix(pose.world_from_body) for pose in poses}
        world_a = by_id[joint.body_a] @ _transform_matrix(joint.attachment_a)
        world_b = by_id[joint.body_b] @ _transform_matrix(joint.attachment_b)
        return world_a, world_b


ReducedProblem = ReducedUniversalCutProblem | ReducedSphericalCenterProblem


def reduced_global_problem(geometry: SpatialFourBarGeometry) -> ReducedProblem:
    if any(joint.kind is JointKind.S for joint in geometry.joints):
        return ReducedSphericalCenterProblem(geometry)
    return ReducedUniversalCutProblem(geometry)


def lift_reduced_coordinates(problem: ReducedProblem, coordinates: Array) -> tuple[float, ...]:
    lifted = problem.lift(coordinates)
    return lifted.full_coordinates


@dataclass(frozen=True, slots=True)
class UniversalPhaseState:
    """Physical Cardan-cross state retained in addition to adjacent body poses."""

    joint_id: str
    phase_vector: tuple[float, float, float, float]
    intermediate_quaternion: tuple[float, float, float, float]

    def __post_init__(self) -> None:
        if not self.joint_id.strip():
            raise ValueError("universal phase joint_id must be non-empty")
        values = (*self.phase_vector, *self.intermediate_quaternion)
        if any(not math.isfinite(value) for value in values):
            raise ValueError("universal phase state must be finite")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "joint_id": self.joint_id,
            "phase_vector": list(self.phase_vector),
            "intermediate_quaternion": list(self.intermediate_quaternion),
        }


@dataclass(frozen=True, slots=True)
class PhysicalState:
    normalized_pose_vector: tuple[float, ...]
    universal_phases: tuple[UniversalPhaseState, ...]
    state_sha256: str

    def __post_init__(self) -> None:
        if len(self.normalized_pose_vector) != 21:
            raise ValueError("physical state must contain three normalized body poses")
        if any(not math.isfinite(value) for value in self.normalized_pose_vector):
            raise ValueError("physical state values must be finite")
        if len({phase.joint_id for phase in self.universal_phases}) != len(
            self.universal_phases
        ):
            raise ValueError("physical state universal phases must have unique joint ids")
        if len(self.state_sha256) != 64:
            raise ValueError("physical state hash must be SHA-256")


@dataclass(frozen=True, slots=True)
class PhysicalStateDistance:
    maximum_translation_over_reference: float
    maximum_rotation_rad: float
    maximum_universal_phase_rad: float
    maximum_intermediate_rotation_rad: float


def physical_state(
    geometry: SpatialFourBarGeometry,
    coordinates: tuple[float, float, float, float, float, float, float] | Array,
) -> PhysicalState:
    q = np.asarray(coordinates, dtype=float).reshape(7)
    vector = IndependentBodyProblem(geometry).pose_vector_from_coordinates(q).copy()
    for start in (0, 7, 14):
        vector[start : start + 3] /= geometry.reference_length
    poses = reconstruct_body_poses(geometry, q)
    pose_by_id = {pose.body_id: _transform_matrix(pose.world_from_body) for pose in poses}
    phases: list[UniversalPhaseState] = []
    for joint, joint_slice in zip(geometry.joints, coordinate_slices(geometry), strict=True):
        if joint.kind is not JointKind.U:
            continue
        alpha = float(q[joint_slice.start])
        beta = float(q[joint_slice.start + 1])
        world_a = pose_by_id[joint.body_a] @ _transform_matrix(joint.attachment_a)
        intermediate = world_a[:3, :3] @ _rotation_x(alpha)
        quaternion = _quaternion_from_rotation(intermediate)
        phases.append(
            UniversalPhaseState(
                joint_id=joint.joint_id,
                phase_vector=(
                    math.cos(alpha),
                    math.sin(alpha),
                    math.cos(beta),
                    math.sin(beta),
                ),
                intermediate_quaternion=(
                    float(quaternion[0]),
                    float(quaternion[1]),
                    float(quaternion[2]),
                    float(quaternion[3]),
                ),
            )
        )
    rounded_poses = tuple(float(round(float(value), 14)) for value in vector)
    hash_payload = {
        "normalized_pose_vector": list(rounded_poses),
        "universal_phases": [
            {
                "joint_id": phase.joint_id,
                "phase_vector": [round(value, 14) for value in phase.phase_vector],
                "intermediate_quaternion": [
                    round(value, 14) for value in phase.intermediate_quaternion
                ],
            }
            for phase in phases
        ],
    }
    digest = canonical_json_sha256(hash_payload)
    return PhysicalState(
        normalized_pose_vector=tuple(float(value) for value in vector),
        universal_phases=tuple(phases),
        state_sha256=digest,
    )


def physical_state_distance(left: PhysicalState, right: PhysicalState) -> PhysicalStateDistance:
    a = np.asarray(left.normalized_pose_vector, dtype=float)
    b = np.asarray(right.normalized_pose_vector, dtype=float)
    translation_errors: list[float] = []
    rotation_errors: list[float] = []
    for start in (0, 7, 14):
        translation_errors.append(float(np.linalg.norm(a[start : start + 3] - b[start : start + 3])))
        qa = a[start + 3 : start + 7]
        qb = b[start + 3 : start + 7]
        qa /= float(np.linalg.norm(qa))
        qb /= float(np.linalg.norm(qb))
        cosine = float(np.clip(abs(np.dot(qa, qb)), 0.0, 1.0))
        rotation_errors.append(2.0 * math.acos(cosine))
    phases_a = {phase.joint_id: phase for phase in left.universal_phases}
    phases_b = {phase.joint_id: phase for phase in right.universal_phases}
    if set(phases_a) != set(phases_b):
        raise ValueError("physical states use different universal-joint identities")
    phase_errors: list[float] = []
    intermediate_errors: list[float] = []
    for joint_id in sorted(phases_a):
        left_phase = phases_a[joint_id]
        right_phase = phases_b[joint_id]
        for offset in (0, 2):
            cosine = (
                left_phase.phase_vector[offset] * right_phase.phase_vector[offset]
                + left_phase.phase_vector[offset + 1]
                * right_phase.phase_vector[offset + 1]
            )
            sine = (
                left_phase.phase_vector[offset] * right_phase.phase_vector[offset + 1]
                - left_phase.phase_vector[offset + 1]
                * right_phase.phase_vector[offset]
            )
            phase_errors.append(abs(math.atan2(sine, cosine)))
        qa = np.asarray(left_phase.intermediate_quaternion, dtype=float)
        qb = np.asarray(right_phase.intermediate_quaternion, dtype=float)
        qa /= float(np.linalg.norm(qa))
        qb /= float(np.linalg.norm(qb))
        quaternion_cosine = float(np.clip(abs(np.dot(qa, qb)), 0.0, 1.0))
        intermediate_errors.append(2.0 * math.acos(quaternion_cosine))
    return PhysicalStateDistance(
        maximum_translation_over_reference=max(translation_errors),
        maximum_rotation_rad=max(rotation_errors),
        maximum_universal_phase_rad=max(phase_errors, default=0.0),
        maximum_intermediate_rotation_rad=max(intermediate_errors, default=0.0),
    )


@dataclass(frozen=True, slots=True)
class DistanceBound:
    body_id: str
    lower: float
    upper: float

    def __post_init__(self) -> None:
        if self.lower < 0.0 or self.lower > self.upper:
            raise ValueError("invalid distance enclosure")

    def to_json_dict(self) -> dict[str, object]:
        return {"body_id": self.body_id, "lower": self.lower, "upper": self.upper}


@dataclass(frozen=True, slots=True)
class PolygonExclusionCertificate:
    geometry_sha256: str
    intrinsic_sha256: str
    distance_bounds: tuple[DistanceBound, DistanceBound, DistanceBound, DistanceBound]
    longest_body_id: str
    exclusion_margin_lower: float
    proof_kind: str = "exact_binary_rational_center_distance_polygon_inequality"

    def __post_init__(self) -> None:
        if self.exclusion_margin_lower <= 0.0 or not math.isfinite(self.exclusion_margin_lower):
            raise ValueError("polygon exclusion requires a positive finite lower margin")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "geometry_sha256": self.geometry_sha256,
            "intrinsic_sha256": self.intrinsic_sha256,
            "distance_bounds": [item.to_json_dict() for item in self.distance_bounds],
            "longest_body_id": self.longest_body_id,
            "exclusion_margin_lower": self.exclusion_margin_lower,
            "proof_kind": self.proof_kind,
            "claim_scope": "whole_declared_joint_domain",
        }

    @property
    def certificate_sha256(self) -> str:
        return canonical_json_sha256(self.to_json_dict())


def certify_polygon_exclusion(
    geometry: SpatialFourBarGeometry,
) -> PolygonExclusionCertificate | None:
    """Prove center-polygon impossibility using exact binary-rational bounds."""

    attachments: dict[str, list[tuple[float, float, float]]] = {
        body.body_id: [] for body in geometry.bodies
    }
    for joint in geometry.joints:
        attachments[joint.body_a].append(joint.attachment_a.translation)
        attachments[joint.body_b].append(joint.attachment_b.translation)
    bounds: list[DistanceBound] = []
    for body in geometry.bodies:
        points = attachments[body.body_id]
        if len(points) != 2:
            raise ValueError(f"body {body.body_id} must have two joint attachments")
        lower, upper = _exact_distance_enclosure(points[0], points[1])
        bounds.append(DistanceBound(body.body_id, lower, upper))
    for candidate in bounds:
        others_upper = sum(item.upper for item in bounds if item.body_id != candidate.body_id)
        margin = candidate.lower - others_upper
        if margin > 0.0:
            return PolygonExclusionCertificate(
                geometry_sha256=geometry.geometry_sha256,
                intrinsic_sha256=geometry.intrinsic_sha256,
                distance_bounds=(bounds[0], bounds[1], bounds[2], bounds[3]),
                longest_body_id=candidate.body_id,
                exclusion_margin_lower=margin,
            )
    return None


@dataclass(frozen=True, slots=True)
class GlobalControlCase:
    case_id: str
    family: OrderedFamily
    control_kind: str
    case_index: int
    geometry: SpatialFourBarGeometry
    physical_domain: dict[str, object]
    known_witness: tuple[float, float, float, float, float, float, float] | None
    exclusion_certificate: PolygonExclusionCertificate | None

    @property
    def domain_sha256(self) -> str:
        return canonical_json_sha256(self.physical_domain)

    def to_json_dict(self) -> dict[str, object]:
        return {
            "schema_version": GLOBAL_CONTROL_CASE_SCHEMA_VERSION,
            "bank_id": GLOBAL_CONTROL_BANK_ID,
            "case_id": self.case_id,
            "family": self.family.value,
            "control_kind": self.control_kind,
            "case_index": self.case_index,
            "geometry_sha256": self.geometry.geometry_sha256,
            "intrinsic_sha256": self.geometry.intrinsic_sha256,
            "domain_sha256": self.domain_sha256,
            "geometry": self.geometry.to_json_dict(),
            "physical_domain": self.physical_domain,
            "known_witness": None if self.known_witness is None else list(self.known_witness),
            "exclusion_certificate": (
                None
                if self.exclusion_certificate is None
                else self.exclusion_certificate.to_json_dict()
            ),
            "selection_used_behavior_outcomes": False,
            "provenance": "mechanism_explorer_only",
            "accepted_for_reconstruction": False,
        }


@dataclass(frozen=True, slots=True)
class GlobalControlSummary:
    case_count: int
    cases_per_family: int
    regular_per_family: int
    empty_per_family: int
    content_sha256: str


@dataclass(frozen=True, slots=True)
class GlobalQuotaReport:
    """Per-family release ledger with attempted and frozen-bank counts separated.

    ``attempted_unresolved`` counts supplied records that lack a specimen-domain
    certificate. ``unresolved`` retains the release denominator and therefore
    also includes controls that have not yet been attempted.
    """

    family: str
    attempted: int
    bank_denominator: int
    unattempted: int
    specimen_domain_certified: int
    attempted_unresolved: int
    feasible_full_periodic: int
    empty_full_periodic: int
    unresolved: int
    passes: bool
    reasons: tuple[str, ...]


def evaluate_family_global_quota(
    family: OrderedFamily,
    cases: tuple[GlobalControlCase, ...],
    records: tuple[GlobalAccountingRecord, ...],
) -> GlobalQuotaReport:
    """Count only verified, intrinsically distinct, predeclared controls."""

    family_cases = tuple(case for case in cases if case.family is family)
    if len(family_cases) != GLOBAL_CONTROLS_PER_FAMILY:
        raise ValueError(f"expected {GLOBAL_CONTROLS_PER_FAMILY} controls for {family.value}")
    intrinsic = {case.geometry.intrinsic_sha256 for case in family_cases}
    if len(intrinsic) != len(family_cases):
        raise ValueError("global quota cannot count duplicate intrinsic geometries")
    by_geometry = {record.geometry_sha256: record for record in records}
    if len(by_geometry) != len(records):
        raise ValueError("duplicate global accounting records")
    expected_geometry = {case.geometry.geometry_sha256 for case in family_cases}
    unexpected = sorted(set(by_geometry) - expected_geometry)
    if unexpected:
        raise ValueError(
            f"global accounting records are outside the {family.value} control bank: "
            f"{unexpected}"
        )
    attempted = len(by_geometry)
    certified = 0
    feasible = 0
    empty = 0
    reasons: list[str] = []
    for case in family_cases:
        record = by_geometry.get(case.geometry.geometry_sha256)
        if record is None:
            reasons.append(f"{case.case_id}: missing accounting record")
            continue
        verification = verify_global_accounting(
            record,
            expected_geometry_sha256=case.geometry.geometry_sha256,
            expected_intrinsic_sha256=case.geometry.intrinsic_sha256,
            expected_domain_sha256=case.domain_sha256,
        )
        if not verification.specimen_domain_certified:
            detail = "; ".join(verification.errors) or "not specimen-domain certified"
            reasons.append(f"{case.case_id}: {detail}")
            continue
        certified += 1
        if (
            case.control_kind == "regular_full_periodic_candidate"
            and record.outcome is DomainOutcome.FEASIBLE
        ):
            feasible += 1
        elif (
            case.control_kind == "polygon_excluded_full_periodic"
            and record.outcome is DomainOutcome.EMPTY
            and verification.no_assembly_supported
        ):
            empty += 1
        else:
            reasons.append(f"{case.case_id}: certified outcome does not match control scope")
    counted_empty = min(empty, 4)
    counted_total = feasible + counted_empty
    if feasible < 8:
        reasons.append(f"feasible full-periodic quota {feasible}/8")
    if empty < 2:
        reasons.append(f"empty/limit-excluded quota {empty}/2")
    if counted_total < 12:
        reasons.append(f"total distinct global quota {counted_total}/12")
    return GlobalQuotaReport(
        family=family.value,
        attempted=attempted,
        bank_denominator=len(family_cases),
        unattempted=len(family_cases) - attempted,
        specimen_domain_certified=certified,
        attempted_unresolved=attempted - certified,
        feasible_full_periodic=feasible,
        empty_full_periodic=empty,
        unresolved=len(family_cases) - certified,
        passes=feasible >= 8 and empty >= 2 and counted_total >= 12,
        reasons=tuple(reasons),
    )


def build_global_control_cases() -> tuple[GlobalControlCase, ...]:
    cases: list[GlobalControlCase] = []
    for family in OrderedFamily:
        for index in range(REGULAR_CONTROLS_PER_FAMILY):
            regular = generate_regular_case(family, CorpusSplit.CALIBRATION, index)
            cases.append(
                GlobalControlCase(
                    case_id=f"sf4-{family.value.lower()}-global-regular-{index:02d}",
                    family=family,
                    control_kind="regular_full_periodic_candidate",
                    case_index=index,
                    geometry=regular.geometry,
                    physical_domain=regular.physical_domain,
                    known_witness=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
                    exclusion_certificate=None,
                )
            )
        for index, lengths in enumerate(EMPTY_LENGTH_PATTERNS):
            geometry = make_independent_link_geometry(
                family,
                lengths,
                geometry_id=f"sf4-{family.value.lower()}-global-empty-{index:02d}",
            )
            certificate = certify_polygon_exclusion(geometry)
            if certificate is None:
                raise AssertionError("declared empty control lacks its polygon certificate")
            cases.append(
                GlobalControlCase(
                    case_id=geometry.geometry_id,
                    family=family,
                    control_kind="polygon_excluded_full_periodic",
                    case_index=index,
                    geometry=geometry,
                    physical_domain=physical_domain_payload(geometry),
                    known_witness=None,
                    exclusion_certificate=certificate,
                )
            )
    for family in OrderedFamily:
        family_cases = tuple(item for item in cases if item.family is family)
        identities = {item.geometry.intrinsic_sha256 for item in family_cases}
        if len(family_cases) != GLOBAL_CONTROLS_PER_FAMILY or len(identities) != len(family_cases):
            raise AssertionError(f"global controls are not intrinsically distinct for {family.value}")
    return tuple(cases)


def write_frozen_global_controls(repo_root: Path) -> GlobalControlSummary:
    root = repo_root.resolve()
    records: list[dict[str, object]] = []
    for case in build_global_control_cases():
        relative = (
            Path("configs/sf4/global_controls_v1")
            / case.family.value.lower()
            / f"{case.control_kind}_{case.case_index:02d}.json"
        )
        text = canonical_json_text(case.to_json_dict()) + "\n"
        _write_absent_or_identical(root / relative, text)
        records.append(
            {
                "case_id": case.case_id,
                "family": case.family.value,
                "control_kind": case.control_kind,
                "case_index": case.case_index,
                "path": relative.as_posix(),
                "file_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "geometry_sha256": case.geometry.geometry_sha256,
                "intrinsic_sha256": case.geometry.intrinsic_sha256,
                "domain_sha256": case.domain_sha256,
                "exclusion_certificate_sha256": (
                    None
                    if case.exclusion_certificate is None
                    else case.exclusion_certificate.certificate_sha256
                ),
            }
        )
    content_hash = canonical_json_sha256(records)
    manifest: dict[str, object] = {
        "schema_version": GLOBAL_CONTROL_SCHEMA_VERSION,
        "bank_id": GLOBAL_CONTROL_BANK_ID,
        "created_date": "2026-12-08",
        "program_seed": PROGRAM_SEED,
        "case_count": len(records),
        "cases_per_family": GLOBAL_CONTROLS_PER_FAMILY,
        "regular_candidates_per_family": REGULAR_CONTROLS_PER_FAMILY,
        "empty_controls_per_family": EMPTY_CONTROLS_PER_FAMILY,
        "content_sha256": content_hash,
        "selection_used_behavior_outcomes": False,
        "release_counting_contract": {
            "minimum_certified_total_per_family": 12,
            "minimum_feasible_full_periodic_per_family": 8,
            "maximum_empty_counted_per_family": 4,
            "all_control_attempts_retained": True,
        },
        "cases": records,
        "provenance": "mechanism_explorer_only",
        "accepted_for_reconstruction": False,
    }
    manifest_text = canonical_json_text(manifest) + "\n"
    _write_absent_or_identical(
        root / "configs/sf4/global_controls_v1/manifest.json",
        manifest_text,
    )
    return GlobalControlSummary(
        case_count=len(records),
        cases_per_family=GLOBAL_CONTROLS_PER_FAMILY,
        regular_per_family=REGULAR_CONTROLS_PER_FAMILY,
        empty_per_family=EMPTY_CONTROLS_PER_FAMILY,
        content_sha256=content_hash,
    )


def verify_frozen_global_controls(repo_root: Path) -> GlobalControlSummary:
    root = repo_root.resolve()
    manifest_path = root / "configs/sf4/global_controls_v1/manifest.json"
    manifest = _load_object(manifest_path)
    raw_cases = manifest.get("cases")
    if not isinstance(raw_cases, list) or len(raw_cases) != 6 * GLOBAL_CONTROLS_PER_FAMILY:
        raise ValueError("global control manifest must contain all 96 cases")
    records: list[dict[str, object]] = []
    intrinsic_by_family: dict[str, set[str]] = {family.value: set() for family in OrderedFamily}
    kinds_by_family: dict[str, list[str]] = {family.value: [] for family in OrderedFamily}
    for raw in raw_cases:
        if not isinstance(raw, dict):
            raise TypeError("global control manifest records must be objects")
        record = {str(key): value for key, value in raw.items()}
        path = _required_string(record, "path")
        text = (root / path).read_text(encoding="utf-8")
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != _required_string(
            record, "file_sha256"
        ):
            raise ValueError(f"global control file hash mismatch: {path}")
        payload = _load_object(root / path)
        raw_geometry = payload.get("geometry")
        if not isinstance(raw_geometry, dict):
            raise TypeError(f"global control geometry must be an object: {path}")
        geometry = SpatialFourBarGeometry.from_json_dict(
            {str(key): value for key, value in raw_geometry.items()}
        )
        if geometry.geometry_sha256 != _required_string(record, "geometry_sha256"):
            raise ValueError(f"global control geometry hash mismatch: {path}")
        raw_domain = payload.get("physical_domain")
        if not isinstance(raw_domain, dict):
            raise TypeError(f"global control domain must be an object: {path}")
        domain = {str(key): value for key, value in raw_domain.items()}
        if canonical_json_sha256(domain) != _required_string(record, "domain_sha256"):
            raise ValueError(f"global control domain hash mismatch: {path}")
        family = _required_string(record, "family")
        intrinsic = _required_string(record, "intrinsic_sha256")
        if intrinsic in intrinsic_by_family[family]:
            raise ValueError(f"duplicate intrinsic global control for {family}")
        intrinsic_by_family[family].add(intrinsic)
        kind = _required_string(record, "control_kind")
        if payload.get("control_kind") != kind:
            raise ValueError(f"global control kind mismatch: {path}")
        if payload.get("selection_used_behavior_outcomes") is not False:
            raise ValueError(f"global control selection-scope mismatch: {path}")
        if payload.get("provenance") != "mechanism_explorer_only":
            raise ValueError(f"global control provenance mismatch: {path}")
        if payload.get("accepted_for_reconstruction") is not False:
            raise ValueError(f"global control reconstruction scope mismatch: {path}")
        kinds_by_family[family].append(kind)
        if kind == "polygon_excluded_full_periodic":
            certificate = certify_polygon_exclusion(geometry)
            expected = record.get("exclusion_certificate_sha256")
            if certificate is None or certificate.certificate_sha256 != expected:
                raise ValueError(f"global exclusion certificate mismatch: {path}")
        records.append(record)
    for family in OrderedFamily:
        kinds = kinds_by_family[family.value]
        if kinds.count("regular_full_periodic_candidate") != REGULAR_CONTROLS_PER_FAMILY:
            raise ValueError(f"wrong regular-control count for {family.value}")
        if kinds.count("polygon_excluded_full_periodic") != EMPTY_CONTROLS_PER_FAMILY:
            raise ValueError(f"wrong empty-control count for {family.value}")
    content_hash = canonical_json_sha256(records)
    if content_hash != _required_string(manifest, "content_sha256"):
        raise ValueError("global control content hash mismatch")
    return GlobalControlSummary(
        case_count=len(records),
        cases_per_family=GLOBAL_CONTROLS_PER_FAMILY,
        regular_per_family=REGULAR_CONTROLS_PER_FAMILY,
        empty_per_family=EMPTY_CONTROLS_PER_FAMILY,
        content_sha256=content_hash,
    )


def _exact_distance_enclosure(
    first: tuple[float, float, float],
    second: tuple[float, float, float],
) -> tuple[float, float]:
    squared = sum(
        (Fraction.from_float(a) - Fraction.from_float(b)) ** 2
        for a, b in zip(first, second, strict=True)
    )
    if squared == 0:
        return 0.0, 0.0
    estimate = math.sqrt(float(squared))
    lower = max(0.0, math.nextafter(estimate, -math.inf))
    upper = math.nextafter(estimate, math.inf)
    while Fraction.from_float(lower) ** 2 > squared:
        lower = math.nextafter(lower, -math.inf)
    while Fraction.from_float(upper) ** 2 < squared:
        upper = math.nextafter(upper, math.inf)
    return lower, upper


def _write_absent_or_identical(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise FileExistsError(f"refusing to overwrite differing frozen control: {path}")
        return
    path.write_text(text, encoding="utf-8")


def _load_object(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"expected a JSON object: {path}")
    return {str(key): item for key, item in value.items()}


def _required_string(payload: dict[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string")
    return value


__all__ = [
    "EMPTY_CONTROLS_PER_FAMILY",
    "EMPTY_LENGTH_PATTERNS",
    "GLOBAL_CONTROLS_PER_FAMILY",
    "GLOBAL_CONTROL_BANK_ID",
    "REGULAR_CONTROLS_PER_FAMILY",
    "GlobalControlCase",
    "GlobalControlSummary",
    "GlobalQuotaReport",
    "PhysicalState",
    "PhysicalStateDistance",
    "PolygonExclusionCertificate",
    "ReducedProblem",
    "ReducedUniversalCutProblem",
    "ReducedUniversalLift",
    "UniversalPhaseState",
    "build_global_control_cases",
    "certify_polygon_exclusion",
    "evaluate_family_global_quota",
    "lift_reduced_coordinates",
    "physical_state",
    "physical_state_distance",
    "reduced_global_problem",
    "verify_frozen_global_controls",
    "write_frozen_global_controls",
]
