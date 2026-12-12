from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_behavior_atlas.uuru_geometry import (
    geometry_record_from_uuru_problem,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.models import (
    load_campaign_config,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.positive_control import (
    build_positive_control_arm,
    fixture_seed_for_probe,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.spherical_chart import (
    charts_from_config,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.uuru_leaf import (
    problem_from_source_seed,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.derivatives import compare_equation_paths
from grashof_workspace.spatial_fourbar_solver.source_uuru import (
    SOURCE_UURU_ROLE_SEQUENCE,
    adapt_source_uuru_problem,
)

CONFIG = Path("configs/l5_positive_control_v1.json")


def _real_source_control():
    config = load_campaign_config(CONFIG)
    probe = config.probe("P1_DEEP_COMPLETE")
    arm = build_positive_control_arm(config.geometry)
    chart = charts_from_config(config.charts)[0]
    q = fixture_seed_for_probe(
        arm,
        probe,
        position_tol_m=config.tolerances.position_residual_m,
        pointing_tol_rad=config.tolerances.pointing_geodesic_rad,
    )
    built = problem_from_source_seed(
        arm,
        chart,
        q,
        probe.p_star,
        leaf_id="SF4_SOURCE_UURU_CONTROL",
    )
    assert built is not None
    return built


def test_real_source_uuru_becomes_a_standalone_body_local_control() -> None:
    problem, x_source = _real_source_control()
    control = adapt_source_uuru_problem(problem, x_source)
    geometry = control.geometry

    assert geometry.family is OrderedFamily.UURU
    assert geometry.ground_body_id == "B3"
    assert geometry.provenance == "mechanism_explorer_only"
    assert geometry.accepted_for_reconstruction is False
    assert control.accepted_for_reconstruction is False
    assert control.workspace_equivalence is False
    assert control.source_component_identity == "UNRESOLVED_SOURCE_COMPONENT"
    assert control.source_joint_role_sequence == SOURCE_UURU_ROLE_SEQUENCE
    assert control.ordered_joint_source_map == (
        "virtual_U",
        "physical_wrist_U_reversed",
        "physical_elbow_R_reversed",
        "physical_shoulder_U_reversed",
    )
    assert control.designated_axis_source_map == (
        ("a", "virtual_alpha"),
        ("b", "virtual_beta"),
    )
    assert geometry.body_attachment_lengths == pytest.approx((0.2, 0.8, 1.0, 1.0))
    assert control.source_residual_norm <= 1e-12
    assert max(
        error.translation_error for error in control.assembly.attachment_errors()
    ) <= 1e-12
    assert max(error.rotation_error for error in control.assembly.attachment_errors()) <= 1e-12


def test_source_geometry_authority_and_adapter_identity_are_deterministic() -> None:
    problem, x_source = _real_source_control()
    first = adapt_source_uuru_problem(problem, x_source)
    second = adapt_source_uuru_problem(problem, x_source)
    source_record = geometry_record_from_uuru_problem(problem)

    assert first.source_geometry_sha256 == source_record.geometry_sha256
    assert second.source_geometry_sha256 == source_record.geometry_sha256
    assert first.geometry.geometry_sha256 == second.geometry.geometry_sha256
    payload = first.to_json_dict()
    assert payload["source_geometry_sha256"] == source_record.geometry_sha256
    assert payload["workspace_equivalence"] is False
    assert payload["accepted_for_reconstruction"] is False
    assert "does not reinterpret" in str(payload["authority_note"])


def test_source_control_passes_both_sf4_equation_paths_at_the_mapped_witness() -> None:
    problem, x_source = _real_source_control()
    control = adapt_source_uuru_problem(problem, x_source)
    fast = FastLoopProblem(control.geometry)
    independent = IndependentBodyProblem(control.geometry)
    q_sf4 = np.zeros(7, dtype=float)
    pose_vector = independent.pose_vector_from_coordinates(q_sf4)
    comparison = compare_equation_paths(fast, independent, q_sf4)

    assert np.linalg.norm(fast.residual(q_sf4)) <= 1e-12
    assert np.linalg.norm(independent.residual(pose_vector)) <= 1e-12
    assert comparison.fast_rank == 6
    assert comparison.fast_nullity == 1
    assert comparison.body_rank == 20
    assert comparison.body_nullity == 1
    assert comparison.mapped_tangent_angle_rad <= 1e-6
    assert comparison.chain_rule_tangent_residual <= 1e-8
    assert comparison.composed_jacobian_relative_error <= 1e-6
    assert comparison.chart_singular_joint_ids == ()


def test_adapter_rejects_an_off_manifold_source_seed() -> None:
    problem, x_source = _real_source_control()
    perturbed = np.asarray(x_source, dtype=float).copy()
    perturbed[2] += 0.1

    with pytest.raises(ValueError, match="does not satisfy"):
        adapt_source_uuru_problem(problem, perturbed)
