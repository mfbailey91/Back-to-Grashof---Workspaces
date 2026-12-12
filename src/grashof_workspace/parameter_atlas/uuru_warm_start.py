"""Conservative PA-04 proposals in the fixed-lambda, witness-relative UURU chart."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from time import monotonic
from typing import NotRequired, TypedDict, cast

import numpy as np
from numpy.typing import NDArray

from ..spatial_experiments.implicit_manifold import wrapped_delta
from ..spatial_experiments.l5_behavior_atlas.models import MechanismGeometryRecord
from ..spatial_experiments.l5_behavior_atlas.uuru_geometry import (
    UURU_GEOMETRY_SCHEMA_ID,
    reconstruct_uuru_problem,
)
from ..spatial_experiments.l5_reconstruction.uuru_leaf import ClosedUURULeafProblem
from ..spatial_fourbar_solver.constraints import FastLoopProblem, IndependentBodyProblem
from ..spatial_fourbar_solver.continuation import (
    SeedStatus,
    SF4ContinuationSettings,
    _rotation_distance,
    correct_arbitrary_seed,
    physical_state_distance,
)
from ..spatial_fourbar_solver.models import SpatialFourBarGeometry
from ..spatial_fourbar_solver.source_uuru import (
    FIXED_LAMBDA_MAP,
    adapt_source_uuru_problem,
    lift_fixed_lambda_coordinates,
)
from .uuru import Split, WitnessQuery, distance, features
from .uuru_pilot import SOURCE_TOLERANCE, _audit_witness

_STANDALONE_CONVENTIONS = (
    "record_kind",
    "coordinate_map",
    "source_joint_role_sequence",
    "ordered_joint_source_map",
    "designated_axis_source_map",
    "source_chart_singular",
    "source_component_identity",
    "provenance",
    "accepted_for_reconstruction",
    "workspace_equivalence",
)


class _QueryArguments(TypedDict):
    parent_group: str
    split: Split
    query_slot: int
    chart_id: str
    chart_sequence: str
    target_m: tuple[float, ...]
    lambda_rad: float
    source_coordinates: tuple[float, ...]
    tool_direction_local: tuple[float, ...]
    source_pointing_world: tuple[float, ...]
    component_identity: NotRequired[str]
    contract: NotRequired[str]
    protocol: NotRequired[str]


def _witness_query(query: Mapping[str, object]) -> WitnessQuery:
    # Capsules carry lists for vector fields. Preserve the constructor's
    # field names and defaults when lifting those fields to tuples.
    values = {
        key: tuple(value) if isinstance(value, list) else value for key, value in query.items()
    }
    return WitnessQuery(**cast(_QueryArguments, values))


@dataclass(frozen=True, slots=True)
class Case:
    case_id: str
    geometry: SpatialFourBarGeometry
    query: WitnessQuery
    source: ClosedUURULeafProblem
    witness: tuple[float, ...]
    coordinate_map: str

    @classmethod
    def from_capsule(cls, case_id: str, capsule: Mapping[str, object]) -> Case:
        standalone = cast(Mapping[str, object], capsule["standalone"])
        geometry = SpatialFourBarGeometry.from_json_dict(
            cast(Mapping[str, object], standalone["geometry"])
        )
        record = MechanismGeometryRecord.from_payload(
            geometry_schema_id=UURU_GEOMETRY_SCHEMA_ID, payload=capsule["source"]
        )
        query = cast(WitnessQuery | dict[str, object], capsule["query"])
        if isinstance(query, dict):
            query = _witness_query(query)
        if (
            geometry.geometry_sha256 != standalone["geometry_sha256"]
            or record.geometry_sha256 != standalone["source_geometry_sha256"]
            or query.source_coordinates
            != tuple(cast(Sequence[float], standalone["source_coordinates"]))
        ):
            raise ValueError("Source geometry, standalone geometry or witness identity changed")
        witness = tuple(cast(Sequence[float], capsule["standalone_witness"]))
        if len(witness) != 7 or not all(math.isfinite(value) for value in witness):
            raise ValueError("A planted witness requires seven finite coordinates")
        case = cls(
            case_id,
            geometry,
            query,
            reconstruct_uuru_problem(record),
            witness,
            cast(str, standalone["coordinate_map"]),
        )
        _admit_anchor(case, SF4ContinuationSettings(), serialized=standalone)
        return case


@dataclass(frozen=True, slots=True)
class Donor:
    case: Case
    coordinates: tuple[float, ...]
    qualified_reference: bool


@dataclass(frozen=True, slots=True)
class Proposal:
    seed: tuple[float, ...] | None
    donor_id: str | None
    distance: float | None
    disposition: str
    correction_attempts: int
    remaining_seconds: float


def _nearest(
    target: Case, donors: Sequence[Donor], maximum_distance: float
) -> tuple[float, str, Donor] | None:
    target_features = features(target.geometry, target.query)
    candidates = []
    for donor in donors:
        case = donor.case
        if (
            not donor.qualified_reference
            or case.query.split != "train"
            or case.query.parent_group == target.query.parent_group
            or case.coordinate_map != FIXED_LAMBDA_MAP
        ):
            continue
        try:
            separation = distance(target_features, features(case.geometry, case.query))
        except ValueError:
            continue
        if separation is not None and separation <= maximum_distance:
            candidates.append((separation, case.case_id, donor))
    return min(candidates, key=lambda item: item[:2], default=None)


def _transfer(
    donor: Donor, target: Case, seam_tolerance: float
) -> NDArray[np.float64]:
    coordinates = np.asarray(donor.coordinates)
    if coordinates.shape != (7,) or not np.all(np.isfinite(coordinates)):
        raise ValueError("Donor coordinates must contain seven finite angles")
    # Choose offsets relative to the nominated donor witness. A half-turn has
    # no unique nearest lift. The current transfer policy declines that case.
    delta = wrapped_delta(coordinates, np.asarray(donor.case.witness), (True,) * 7)
    if np.any(np.abs(np.abs(delta) - math.pi) <= seam_tolerance):
        raise ValueError("Donor offset lies at a half-turn seam")
    # The shared signed permutation is its own inverse. Apply it first into
    # donor source increments and then into the target standalone chart.
    source_offset = lift_fixed_lambda_coordinates(np.zeros(7), delta)
    return lift_fixed_lambda_coordinates(target.witness, source_offset)


def _source_passes(
    target: Case, coordinates: Sequence[float] | NDArray[np.floating]
) -> bool:
    source, query = target.source, target.query
    local = source.independent_chain.R0_array.T @ source.independent_chain.d0_array
    if (
        source.p_star != query.target_m
        or source.lambda_fixed != query.lambda_rad
        or source.chart.chart_id != query.chart_id
        or source.chart.sequence != query.chart_sequence
        or not np.linalg.norm(local - query.tool_direction_local) <= 1e-10
    ):
        return False
    x = lift_fixed_lambda_coordinates(query.source_coordinates, coordinates)
    physical = source.independent_chain.evaluate(source.physical_q(x))
    errors = (
        np.linalg.norm(physical.p - source.p_star) / target.geometry.reference_length,
        np.linalg.norm(source.residual(x)[3:]),
        np.linalg.norm(physical.d - source.virtual_R(x) @ query.tool_direction_local),
    )
    return all(math.isfinite(error) and error <= SOURCE_TOLERANCE for error in errors)


def _corresponds_to_source(
    stored: SpatialFourBarGeometry,
    regenerated: SpatialFourBarGeometry,
    settings: SF4ContinuationSettings,
) -> bool:
    """Compare exact declarations and numerically reconstructed attachment frames."""
    if (
        replace(stored, joints=regenerated.joints, reference_length=regenerated.reference_length)
        != regenerated
    ):
        return False
    scale = stored.reference_length
    # Use the SF4 independent physical bounds, capped at the model's 1e-9
    # rotation-validation scale even if a caller chooses looser solver settings.
    linear_tolerance = min(1e-9, settings.independent_translation_tolerance) * scale
    angular_tolerance = min(1e-9, settings.independent_angular_tolerance)
    if abs(regenerated.reference_length - scale) > linear_tolerance:
        return False
    for left, right in zip(stored.joints, regenerated.joints, strict=True):
        if replace(left, attachment_a=right.attachment_a, attachment_b=right.attachment_b) != right:
            return False
        for a, b in (
            (left.attachment_a, right.attachment_a),
            (left.attachment_b, right.attachment_b),
        ):
            if (
                math.dist(a.translation, b.translation) > linear_tolerance
                or _rotation_distance(np.asarray(a.rotation), np.asarray(b.rotation))
                > angular_tolerance
            ):
                return False
    return True


def _admit_anchor(
    target: Case,
    settings: SF4ContinuationSettings,
    *,
    fast: FastLoopProblem | None = None,
    independent: IndependentBodyProblem | None = None,
    serialized: Mapping[str, object] | None = None,
) -> tuple[FastLoopProblem, IndependentBodyProblem]:
    if target.coordinate_map != FIXED_LAMBDA_MAP or target.witness != (0.0,) * 7:
        raise ValueError("Fixed-lambda capsule must retain its nominated zero anchor")
    fast = fast or FastLoopProblem(target.geometry)
    independent = independent or IndependentBodyProblem(target.geometry)
    admission, _ = _audit_witness(fast, independent, np.asarray(target.witness), settings)
    if not admission["passed"] or not _source_passes(target, target.witness):
        raise ValueError("Nominated witness failed standalone or source admission")
    expected = adapt_source_uuru_problem(
        target.source,
        np.asarray(target.query.source_coordinates),
        geometry_id=target.geometry.geometry_id,
        fixed_lambda_map=True,
    )
    if not _corresponds_to_source(target.geometry, expected.geometry, settings):
        raise ValueError("Standalone geometry does not match the nominated source anchor")
    if serialized is not None:
        conventions = expected.to_json_dict()
        if any(serialized.get(key) != conventions[key] for key in _STANDALONE_CONVENTIONS):
            raise ValueError("Standalone conventions do not match the nominated source anchor")
    return fast, independent


def propose(
    target: Case,
    donors: tuple[Donor, ...],
    settings: SF4ContinuationSettings,
    *,
    maximum_distance: float,
    deadline: float,
) -> Proposal:
    """Select and audit one proposal and leave fallback inside the same deadline."""
    if not math.isfinite(maximum_distance) or maximum_distance < 0:
        raise ValueError("Retrieval requires a finite nonnegative maximum distance")
    if not math.isfinite(deadline):
        raise ValueError("A finite shared deadline is required")
    if target.query.split != "train" or target.coordinate_map != FIXED_LAMBDA_MAP:
        raise ValueError("Warm-start development requires a training fixed-lambda target")
    selected = None
    attempts = 0

    def outcome(disposition: str) -> Proposal:
        remaining = max(0.0, deadline - monotonic())
        return Proposal(
            target.witness if remaining else None,
            None if selected is None else selected[1],
            None if selected is None else selected[0],
            disposition if remaining else "time_budget_exhausted",
            attempts,
            remaining,
        )

    if deadline <= monotonic():
        return outcome("time_budget_exhausted")
    fast, independent = _admit_anchor(target, settings)
    selected = _nearest(target, donors, maximum_distance)
    if selected is None:
        return outcome("no_compatible_neighbor")
    try:
        guess = _transfer(selected[2], target, settings.event_localization_tolerance)
    except ValueError:
        return outcome("transfer_rejected")
    if deadline <= monotonic():
        return outcome("time_budget_exhausted")
    attempts += 1
    corrected = correct_arbitrary_seed(fast, independent, guess, settings)
    if corrected.status is not SeedStatus.ACCEPTED:
        return outcome("correction_rejected")
    # Accepted corrections always carry a coordinate vector.
    coordinates = cast(tuple[float, ...], corrected.coordinates)
    if not _source_passes(target, coordinates):
        return outcome("source_verification_failed")
    if physical_state_distance(fast, target.witness, coordinates).maximum > (
        settings.physical_return_tolerance
    ):
        return outcome("unresolved_component_correspondence")
    # Even a successful correction to the nominated state only supplies the
    # same start already available to the direct baseline.
    return outcome("identity_transfer")
