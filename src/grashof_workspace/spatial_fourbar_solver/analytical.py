"""Exact equation identities and bounded analytical investigations for SF4.

This module records results at their actual scope.  It proves algebraic loop
identities, constructs counterexamples to length-only *equation* claims, and
keeps behavior inequalities unresolved until independent component behavior is
available.  It does not infer a universal spatial Grashof criterion.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import Enum

import numpy as np

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily

from .constraints import (
    FastLoopProblem,
    coordinate_slices,
    joint_transition_matrix,
)
from .geometry import compose, make_planted_reference
from .models import Mat3, RigidTransform, SpatialFourBarGeometry
from .registry import SolverClass, definition_for


class CriterionDisposition(str, Enum):
    PROVED_WITHIN_SCOPE = "PROVED_WITHIN_SCOPE"
    DISPROVED = "DISPROVED"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True, slots=True)
class CriterionRecord:
    criterion_id: str
    disposition: CriterionDisposition
    statement: str
    scope: str
    evidence_ids: tuple[str, ...]
    remaining_obligations: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.criterion_id.strip() or not self.statement.strip() or not self.scope.strip():
            raise ValueError("criterion identity, statement and scope must be non-empty")
        if self.disposition is CriterionDisposition.UNRESOLVED:
            if not self.remaining_obligations:
                raise ValueError("an unresolved criterion requires a remaining obligation")
        elif not self.evidence_ids:
            raise ValueError("a proved or disproved criterion requires evidence")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "criterion_id": self.criterion_id,
            "disposition": self.disposition.value,
            "statement": self.statement,
            "scope": self.scope,
            "evidence_ids": list(self.evidence_ids),
            "remaining_obligations": list(self.remaining_obligations),
        }


@dataclass(frozen=True, slots=True)
class EquationSummary:
    family: OrderedFamily
    solver_class: SolverClass
    ordered_joint_kinds: tuple[str, str, str, str]
    coordinate_names: tuple[str, ...]
    coordinate_slices: tuple[tuple[int, int], ...]
    loop_terms: tuple[str, str, str, str]
    full_ambient_dimension: int
    full_constraint_dimension: int
    cut_joint_index: int
    cut_joint_kind: str
    reduced_ambient_dimension: int
    reduced_constraint_dimension: int
    reduced_constraints: tuple[str, ...]

    def to_json_dict(self) -> dict[str, object]:
        return {
            "family": self.family.value,
            "solver_class": self.solver_class.value,
            "ordered_joint_kinds": list(self.ordered_joint_kinds),
            "coordinate_names": list(self.coordinate_names),
            "coordinate_slices": [list(item) for item in self.coordinate_slices],
            "defining_loop": "Π_i [A_i M_i(q_i) B_i^-1] = I_SE(3)",
            "loop_terms": list(self.loop_terms),
            "full_ambient_dimension": self.full_ambient_dimension,
            "full_constraint_dimension": self.full_constraint_dimension,
            "cut_joint_index": self.cut_joint_index,
            "cut_joint_kind": self.cut_joint_kind,
            "reduced_ambient_dimension": self.reduced_ambient_dimension,
            "reduced_constraint_dimension": self.reduced_constraint_dimension,
            "reduced_constraints": list(self.reduced_constraints),
        }


@dataclass(frozen=True, slots=True)
class TransformationRecord:
    transformation_id: str
    statement: str
    proof_identity: str
    preserved: tuple[str, ...]
    not_implied: tuple[str, ...]

    def to_json_dict(self) -> dict[str, object]:
        return {
            "transformation_id": self.transformation_id,
            "disposition": CriterionDisposition.PROVED_WITHIN_SCOPE.value,
            "statement": self.statement,
            "proof_identity": self.proof_identity,
            "preserved": list(self.preserved),
            "not_implied": list(self.not_implied),
        }


@dataclass(frozen=True, slots=True)
class LengthOnlyEquationCounterexample:
    family: OrderedFamily
    base_geometry_sha256: str
    perturbed_geometry_sha256: str
    normalized_body_lengths: tuple[float, float, float, float]
    attachment_rotation_perturbation_rad: float
    witness_coordinates: tuple[float, float, float, float, float, float, float]
    base_residual_norm: float
    perturbed_residual_norm: float
    residual_separation: float
    behavior_disposition: CriterionDisposition = CriterionDisposition.UNRESOLVED

    def __post_init__(self) -> None:
        if self.base_geometry_sha256 == self.perturbed_geometry_sha256:
            raise ValueError("counterexample geometries must have distinct identities")
        if self.residual_separation <= 1e-8:
            raise ValueError("counterexample must change the defining equation")
        if self.behavior_disposition is not CriterionDisposition.UNRESOLVED:
            raise ValueError("this record does not establish a behavior counterexample")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "counterexample_id": f"{self.family.value.lower()}_length_only_equation_v1",
            "evidence_kind": "deterministic_numerical_witness_in_original_residual",
            "exact_invariant": (
                "rotation-only attachment perturbation preserves all four body "
                "attachment lengths"
            ),
            "family": self.family.value,
            "base_geometry_sha256": self.base_geometry_sha256,
            "perturbed_geometry_sha256": self.perturbed_geometry_sha256,
            "normalized_body_lengths": list(self.normalized_body_lengths),
            "attachment_rotation_perturbation_rad": (
                self.attachment_rotation_perturbation_rad
            ),
            "witness_coordinates": list(self.witness_coordinates),
            "base_residual_norm": self.base_residual_norm,
            "perturbed_residual_norm": self.perturbed_residual_norm,
            "residual_separation": self.residual_separation,
            "proved_disposition": {
                "criterion": "normalized link lengths determine the defining equations",
                "status": CriterionDisposition.DISPROVED.value,
            },
            "behavior_disposition": {
                "criterion": "normalized link lengths determine component behavior",
                "status": self.behavior_disposition.value,
                "remaining_obligation": (
                    "Trace and independently validate complete component behavior for both "
                    "geometries; unequal equations alone do not prove unequal behavior."
                ),
            },
        }


def equation_summary(family: OrderedFamily) -> EquationSummary:
    geometry = make_planted_reference(family).geometry
    definition = definition_for(family)
    slices = coordinate_slices(geometry)
    kinds = tuple(joint.kind.value for joint in geometry.joints)
    reduced_constraints: tuple[str, ...]
    if definition.solver_class is SolverClass.THREE_U_ONE_R:
        cut_index = 0
        reduced_ambient = 5
        reduced_constraints = (
            "cut U center coincidence x",
            "cut U center coincidence y",
            "cut U center coincidence z",
            "cut U compatibility x_A·y_B=0",
        )
    else:
        cut_index = next(
            index for index, joint in enumerate(geometry.joints) if joint.kind is JointKind.S
        )
        reduced_ambient = 4
        reduced_constraints = (
            "cut S center coincidence x",
            "cut S center coincidence y",
            "cut S center coincidence z",
        )
    return EquationSummary(
        family=family,
        solver_class=definition.solver_class,
        ordered_joint_kinds=(kinds[0], kinds[1], kinds[2], kinds[3]),
        coordinate_names=geometry.coordinate_names,
        coordinate_slices=tuple((item.start, item.stop) for item in slices),
        loop_terms=tuple(
            f"A_{index} M_{joint.kind.value}(q[{item.start}:{item.stop}]) B_{index}^-1"
            for index, (joint, item) in enumerate(zip(geometry.joints, slices, strict=True))
        ),  # type: ignore[arg-type]
        full_ambient_dimension=7,
        full_constraint_dimension=6,
        cut_joint_index=cut_index,
        cut_joint_kind=geometry.joints[cut_index].kind.value,
        reduced_ambient_dimension=reduced_ambient,
        reduced_constraint_dimension=len(reduced_constraints),
        reduced_constraints=reduced_constraints,
    )


def proven_transformations() -> tuple[TransformationRecord, ...]:
    return (
        TransformationRecord(
            transformation_id="cyclic_loop_reading",
            statement="Changing the starting joint cyclically preserves loop closure.",
            proof_identity="T1 T2 T3 T0 = T0^-1 (T0 T1 T2 T3) T0",
            preserved=("closure feasibility", "physical rank under invertible coordinate maps"),
            not_implied=("designated-axis role equivalence", "family-order equivalence"),
        ),
        TransformationRecord(
            transformation_id="loop_reversal",
            statement="Reversing loop traversal and inverting every transition preserves closure.",
            proof_identity="T3^-1 T2^-1 T1^-1 T0^-1 = (T0 T1 T2 T3)^-1",
            preserved=("closure feasibility",),
            not_implied=("coordinate signs", "A/B role identity", "monotone driveability"),
        ),
        TransformationRecord(
            transformation_id="uniform_length_scale",
            statement="Uniform positive scaling preserves the normalized loop equations.",
            proof_identity="t -> s t and L -> s L leaves t/L invariant; rotations are unchanged",
            preserved=("normalized closure", "joint-axis constraints"),
            not_implied=("raw translation error", "collision or compliance behavior"),
        ),
        TransformationRecord(
            transformation_id="world_rigid_frame",
            statement="A common proper world-frame transform preserves physical constraints.",
            proof_identity=(
                "(W X_a)^-1 (W X_b) = X_a^-1 X_b; body-local A_i,B_i stay fixed"
            ),
            preserved=("body-local geometry", "physical closure", "designated roles"),
            not_implied=("equivalence between different attachment geometries",),
        ),
    )


def length_only_equation_counterexample(
    family: OrderedFamily,
    *,
    perturbation_rad: float = 0.37,
) -> LengthOnlyEquationCounterexample:
    if not math.isfinite(perturbation_rad) or abs(perturbation_rad) <= 1e-3:
        raise ValueError("perturbation_rad must be finite and materially nonzero")
    base = make_planted_reference(family).geometry
    rotation = RigidTransform(
        rotation=_rotation_z(perturbation_rad),
        translation=(0.0, 0.0, 0.0),
    )
    designated = base.joints[0]
    modified_joint = replace(
        designated,
        attachment_b=compose(designated.attachment_b, rotation),
    )
    joints = list(base.joints)
    joints[0] = modified_joint
    perturbed = replace(
        base,
        geometry_id=f"{base.geometry_id}_axis_perturbed",
        joints=(joints[0], joints[1], joints[2], joints[3]),
    )
    q = np.zeros(7, dtype=float)
    base_residual = FastLoopProblem(base).residual(q)
    perturbed_residual = FastLoopProblem(perturbed).residual(q)
    lengths = tuple(value / base.reference_length for value in base.body_attachment_lengths)
    perturbed_lengths = tuple(
        value / perturbed.reference_length for value in perturbed.body_attachment_lengths
    )
    if not np.array_equal(np.asarray(lengths), np.asarray(perturbed_lengths)):
        raise AssertionError("attachment-axis perturbation changed normalized link lengths")
    return LengthOnlyEquationCounterexample(
        family=family,
        base_geometry_sha256=base.geometry_sha256,
        perturbed_geometry_sha256=perturbed.geometry_sha256,
        normalized_body_lengths=(lengths[0], lengths[1], lengths[2], lengths[3]),
        attachment_rotation_perturbation_rad=perturbation_rad,
        witness_coordinates=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        base_residual_norm=float(np.linalg.norm(base_residual)),
        perturbed_residual_norm=float(np.linalg.norm(perturbed_residual)),
        residual_separation=float(np.linalg.norm(perturbed_residual - base_residual)),
    )


def family_criteria(family: OrderedFamily) -> tuple[CriterionRecord, ...]:
    counterexample_id = f"{family.value.lower()}_length_only_equation_v1"
    return (
        CriterionRecord(
            criterion_id="exact_body_local_defining_equations",
            disposition=CriterionDisposition.PROVED_WITHIN_SCOPE,
            statement="The ordered body-local SE(3) loop and reduced cut equations are explicit.",
            scope=f"standalone ideal-joint {family.value} specimens in the declared charts",
            evidence_ids=(f"{family.value.lower()}_equation_summary_v1",),
            remaining_obligations=(),
        ),
        CriterionRecord(
            criterion_id="length_ratios_determine_equations",
            disposition=CriterionDisposition.DISPROVED,
            statement="Normalized body attachment lengths alone do not determine closure equations.",
            scope="the bounded SF4 body-local geometry schema",
            evidence_ids=(counterexample_id,),
            remaining_obligations=(),
        ),
        CriterionRecord(
            criterion_id="length_ratios_determine_behavior",
            disposition=CriterionDisposition.UNRESOLVED,
            statement="No length-only behavior classification is established.",
            scope=f"standalone {family.value} component behavior",
            evidence_ids=(),
            remaining_obligations=(
                (
                    "Produce a pair with identical normalized lengths, complete independent "
                    "component accounting, and unequal validated A/B behavior, or prove a "
                    "restricted theorem."
                ),
            ),
        ),
        CriterionRecord(
            criterion_id="universal_spatial_grashof_inequality",
            disposition=CriterionDisposition.UNRESOLVED,
            statement="No universal necessary-and-sufficient Grashof inequality is claimed.",
            scope=f"the full declared {family.value} body-local parameter domain",
            evidence_ids=(),
            remaining_obligations=(
                (
                    "Eliminate the full attachment geometry with denominator and singular sets "
                    "retained, then prove both necessity and sufficiency or provide a minimal "
                    "counterexample."
                ),
            ),
        ),
        CriterionRecord(
            criterion_id="global_component_count_rule",
            disposition=CriterionDisposition.UNRESOLVED,
            statement="The defining equations do not yet imply a closed-form component count.",
            scope=f"unrestricted periodic {family.value} configuration domains",
            evidence_ids=(),
            remaining_obligations=(
                (
                    "Complete the independent global ledger, including singular connections and "
                    "periodic seams, before attempting an algebraic component-count rule."
                ),
            ),
        ),
    )


def cyclic_loop_transform(
    geometry: SpatialFourBarGeometry,
    coordinates: np.ndarray,
    start: int,
) -> np.ndarray:
    if start not in (0, 1, 2, 3):
        raise ValueError("start must be a joint index from 0 to 3")
    q = np.asarray(coordinates, dtype=float).reshape(7)
    slices = coordinate_slices(geometry)
    transitions = [
        joint_transition_matrix(joint, q[item])
        for joint, item in zip(geometry.joints, slices, strict=True)
    ]
    product = np.eye(4, dtype=float)
    for offset in range(4):
        product = product @ transitions[(start + offset) % 4]
    return product


def reversed_loop_transform(
    geometry: SpatialFourBarGeometry,
    coordinates: np.ndarray,
) -> np.ndarray:
    q = np.asarray(coordinates, dtype=float).reshape(7)
    slices = coordinate_slices(geometry)
    transitions = [
        joint_transition_matrix(joint, q[item])
        for joint, item in zip(geometry.joints, slices, strict=True)
    ]
    product = np.eye(4, dtype=float)
    for transition in reversed(transitions):
        product = product @ np.linalg.inv(transition)
    return product


def _rotation_z(angle: float) -> Mat3:
    sine, cosine = math.sin(angle), math.cos(angle)
    return (
        (cosine, -sine, 0.0),
        (sine, cosine, 0.0),
        (0.0, 0.0, 1.0),
    )


__all__ = [
    "CriterionDisposition",
    "CriterionRecord",
    "EquationSummary",
    "LengthOnlyEquationCounterexample",
    "TransformationRecord",
    "cyclic_loop_transform",
    "equation_summary",
    "family_criteria",
    "length_only_equation_counterexample",
    "proven_transformations",
    "reversed_loop_transform",
]
