from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from grashof_workspace.spatial4bar_explorer.geometry import JointKind, canonical_geometry
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
    coordinate_slices,
    joint_motion_rotation,
)
from grashof_workspace.spatial_fourbar_solver.derivatives import (
    null_tangent,
    pose_map_jacobian,
    rank_summary,
)
from grashof_workspace.spatial_fourbar_solver.geometry import (
    adapt_reference_geometry,
    compose,
    make_planted_reference,
)
from grashof_workspace.spatial_fourbar_solver.models import (
    RigidTransform,
    SpatialFourBarGeometry,
)


def test_declared_aligned_geometry_is_physical_rank_loss_in_both_formulations() -> None:
    reference = canonical_geometry(OrderedFamily.UUUR)
    centers = (
        (0.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        (1.0, 1.0, 0.0),
        (0.0, 1.0, 0.0),
    )
    frame = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    joints = tuple(
        replace(joint, center=centers[index], frame=frame)
        for index, joint in enumerate(reference.joints)
    )
    geometry = adapt_reference_geometry(replace(reference, joints=joints)).geometry
    fast = FastLoopProblem(geometry)
    body = IndependentBodyProblem(geometry)
    q = np.zeros(7)
    x = body.pose_vector_from_coordinates(q)

    assert np.linalg.norm(fast.residual(q)) < 2e-12
    assert np.linalg.norm(body.residual(x)) < 2e-12
    fast_rank = rank_summary(fast.jacobian(q, step=1e-6))
    body_rank = rank_summary(body.jacobian(x, step=1e-6))
    assert (fast_rank.rank, fast_rank.nullity) == (4, 3)
    assert (body_rank.rank, body_rank.nullity) == (18, 3)


@pytest.mark.parametrize(
    "family",
    (OrderedFamily.USRR, OrderedFamily.URSR, OrderedFamily.URRS),
)
def test_s_chart_seam_is_detected_separately_from_physical_body_rank(
    family: OrderedFamily,
) -> None:
    geometry, q, spherical_joint_id = _geometry_planted_at_s_pitch_seam(family)
    fast = FastLoopProblem(geometry)
    body = IndependentBodyProblem(geometry)
    x = body.pose_vector_from_coordinates(q)

    assert np.linalg.norm(fast.residual(q)) < 2e-12
    assert np.linalg.norm(body.residual(x)) < 2e-12
    assert rank_summary(body.jacobian(x, step=1e-6)).rank == 20
    extraction = body.extract_coordinates(x)
    assert extraction.chart_singular_joint_ids == (spherical_joint_id,)

    # At this seam the full-chart null vector is Euler gauge motion: it maps
    # to essentially no physical body displacement even though the body model
    # retains its regular one-dimensional physical tangent.
    chart_tangent = null_tangent(fast.jacobian(q, step=1e-6))
    physical_map = pose_map_jacobian(fast, body, q, step=1e-6)
    assert np.linalg.norm(physical_map @ chart_tangent) < 1e-7


def _geometry_planted_at_s_pitch_seam(
    family: OrderedFamily,
) -> tuple[SpatialFourBarGeometry, np.ndarray, str]:
    geometry = make_planted_reference(family).geometry
    spherical_index = next(
        index for index, joint in enumerate(geometry.joints) if joint.kind is JointKind.S
    )
    spherical_joint = geometry.joints[spherical_index]
    motion = joint_motion_rotation(
        JointKind.S,
        np.asarray((0.0, math.pi / 2.0, 0.0)),
    )
    motion_transform = RigidTransform(
        rotation=tuple(tuple(float(value) for value in row) for row in motion),  # type: ignore[arg-type]
        translation=(0.0, 0.0, 0.0),
    )
    modified_joint = replace(
        spherical_joint,
        attachment_b=compose(spherical_joint.attachment_b, motion_transform),
    )
    joints = list(geometry.joints)
    joints[spherical_index] = modified_joint
    modified_geometry = replace(
        geometry,
        joints=(joints[0], joints[1], joints[2], joints[3]),
    )
    q = np.zeros(7)
    spherical_slice = coordinate_slices(modified_geometry)[spherical_index]
    q[spherical_slice.start + 1] = math.pi / 2.0
    return modified_geometry, q, spherical_joint.joint_id
