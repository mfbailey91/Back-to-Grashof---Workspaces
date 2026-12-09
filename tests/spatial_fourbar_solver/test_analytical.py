from __future__ import annotations

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.analytical import (
    CriterionDisposition,
    cyclic_loop_transform,
    equation_summary,
    family_criteria,
    length_only_equation_counterexample,
    proven_transformations,
    reversed_loop_transform,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    coordinate_slices,
    joint_transition_matrix,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.registry import SolverClass


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_all_six_equation_summaries_derive_actual_order_and_cut_dimensions(
    family: OrderedFamily,
) -> None:
    summary = equation_summary(family)

    assert "".join(summary.ordered_joint_kinds) == family.value
    assert summary.full_ambient_dimension == 7
    assert summary.full_constraint_dimension == 6
    assert len(summary.coordinate_names) == 7
    assert summary.coordinate_slices[0] == (0, 2)
    assert len(summary.loop_terms) == 4
    if family in (OrderedFamily.UUUR, OrderedFamily.UURU, OrderedFamily.URUU):
        assert summary.solver_class is SolverClass.THREE_U_ONE_R
        assert summary.cut_joint_index == 0
        assert summary.cut_joint_kind == "U"
        assert (summary.reduced_ambient_dimension, summary.reduced_constraint_dimension) == (
            5,
            4,
        )
    else:
        assert summary.solver_class is SolverClass.ONE_U_ONE_S_TWO_R
        assert summary.cut_joint_kind == "S"
        assert (summary.reduced_ambient_dimension, summary.reduced_constraint_dimension) == (
            4,
            3,
        )


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_cyclic_and_reversed_loop_identities_hold_for_actual_transitions(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    q = np.asarray((0.13, -0.21, 0.17, -0.09, 0.08, -0.12, 0.19), dtype=float)
    original = cyclic_loop_transform(geometry, q, 0)
    shifted = cyclic_loop_transform(geometry, q, 1)
    first = joint_transition_matrix(
        geometry.joints[0],
        q[coordinate_slices(geometry)[0]],
    )

    assert shifted == pytest.approx(np.linalg.inv(first) @ original @ first, abs=2e-12)
    assert reversed_loop_transform(geometry, q) == pytest.approx(
        np.linalg.inv(original),
        abs=2e-12,
    )
    zero = np.zeros(7, dtype=float)
    for start in range(4):
        assert cyclic_loop_transform(geometry, zero, start) == pytest.approx(
            np.eye(4),
            abs=2e-12,
        )


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_length_only_counterexample_changes_equations_not_claimed_behavior(
    family: OrderedFamily,
) -> None:
    record = length_only_equation_counterexample(family)
    payload = record.to_json_dict()

    assert record.base_geometry_sha256 != record.perturbed_geometry_sha256
    assert record.base_residual_norm < 2e-12
    assert record.perturbed_residual_norm > 1e-3
    assert record.residual_separation > 1e-3
    assert record.behavior_disposition is CriterionDisposition.UNRESOLVED
    assert payload["evidence_kind"] == (
        "deterministic_numerical_witness_in_original_residual"
    )
    assert payload["exact_invariant"] == (
        "rotation-only attachment perturbation preserves all four body attachment lengths"
    )
    assert payload["proved_disposition"] == {
        "criterion": "normalized link lengths determine the defining equations",
        "status": "DISPROVED",
    }
    behavior = payload["behavior_disposition"]
    assert isinstance(behavior, dict)
    assert behavior["status"] == "UNRESOLVED"


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_family_criteria_retain_proofs_counterexample_and_open_obligations(
    family: OrderedFamily,
) -> None:
    criteria = {item.criterion_id: item for item in family_criteria(family)}

    assert criteria["exact_body_local_defining_equations"].disposition is (
        CriterionDisposition.PROVED_WITHIN_SCOPE
    )
    assert criteria["length_ratios_determine_equations"].disposition is (
        CriterionDisposition.DISPROVED
    )
    for criterion_id in (
        "length_ratios_determine_behavior",
        "universal_spatial_grashof_inequality",
        "global_component_count_rule",
    ):
        item = criteria[criterion_id]
        assert item.disposition is CriterionDisposition.UNRESOLVED
        assert item.remaining_obligations
        assert not item.evidence_ids


def test_only_explicitly_proved_transformations_are_exported() -> None:
    records = proven_transformations()
    assert {item.transformation_id for item in records} == {
        "cyclic_loop_reading",
        "loop_reversal",
        "uniform_length_scale",
        "world_rigid_frame",
    }
    assert all(item.not_implied for item in records)
    world_frame = next(
        item for item in records if item.transformation_id == "world_rigid_frame"
    )
    assert "(W X_a)^-1 (W X_b) = X_a^-1 X_b" in world_frame.proof_identity
