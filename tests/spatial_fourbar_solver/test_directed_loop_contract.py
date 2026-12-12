from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry


def test_reversing_only_the_r_edge_is_rejected_before_fast_closure() -> None:
    geometry = make_planted_reference(OrderedFamily.UURU).geometry
    revolute = geometry.joints[2]
    reversed_joint = replace(
        revolute,
        body_a=revolute.body_b,
        body_b=revolute.body_a,
        attachment_a=revolute.attachment_b,
        attachment_b=revolute.attachment_a,
    )

    # Swapping the R edge's two bodies and attachments preserves its physical
    # zero-angle assembly.  It does not preserve the ordered transform product
    # expected by the fast solver; the old validator accepted this input.
    with pytest.raises(ValueError, match="ordered joints must form a directed four-cycle"):
        replace(
            geometry,
            joints=(geometry.joints[0], geometry.joints[1], reversed_joint, geometry.joints[3]),
        )


def test_import_rejects_a_reversed_edge_without_rewriting_axis_roles() -> None:
    geometry = make_planted_reference(OrderedFamily.UURU).geometry
    payload: dict[str, Any] = geometry.to_json_dict()
    revolute = payload["joints"][2]
    revolute["body_a"], revolute["body_b"] = revolute["body_b"], revolute["body_a"]
    revolute["attachment_a"], revolute["attachment_b"] = (
        revolute["attachment_b"],
        revolute["attachment_a"],
    )
    original_axes = payload["designated_axes"]

    with pytest.raises(ValueError, match="ordered joints must form a directed four-cycle"):
        SpatialFourBarGeometry.from_json_dict(payload)

    assert payload["designated_axes"] == original_axes
    assert payload["joints"][2]["body_a"] == geometry.joints[2].body_b


def test_reordering_same_kind_joints_is_rejected_even_when_family_word_matches() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    joints = geometry.joints

    # Both swapped joints are physical U joints, so the family string, roles,
    # undirected incidence, and attachment lengths all remain valid.
    with pytest.raises(ValueError, match="ordered joints must form a directed four-cycle"):
        replace(geometry, joints=(joints[0], joints[2], joints[1], joints[3]))


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_valid_all_six_adapters_retain_roundtrip_and_ground_independence(
    family: OrderedFamily,
) -> None:
    geometry = make_planted_reference(family).geometry
    restored = SpatialFourBarGeometry.from_json_dict(geometry.to_json_dict())
    assert restored == geometry
    assert restored.geometry_sha256 == geometry.geometry_sha256

    for body in geometry.bodies:
        regrounded = restored.regrounded(body.body_id)
        assert regrounded.joints == geometry.joints
        assert regrounded.coordinate_names == geometry.coordinate_names
        assert regrounded.designated_axes == geometry.designated_axes
        q = np.zeros(7)
        fast = FastLoopProblem(regrounded)
        independent = IndependentBodyProblem(regrounded)
        assert np.linalg.norm(fast.residual(q)) < 2e-12
        assert np.linalg.norm(
            independent.residual(independent.pose_vector_from_coordinates(q))
        ) < 2e-12
