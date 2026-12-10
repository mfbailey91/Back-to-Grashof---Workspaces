from collections import Counter
from dataclasses import replace
from math import tau
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.parameter_atlas.uuru import (
    WITNESSES,
    distance,
    features,
    generate,
    parent_designs,
    source_config,
)
from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import MechanismGeometryRecord
from grashof_workspace.spatial_experiments.l5_behavior_atlas.uuru_geometry import (
    UURU_GEOMETRY_SCHEMA_ID,
    reconstruct_uuru_problem,
)
from grashof_workspace.spatial_fourbar_solver.models import RigidTransform, SpatialFourBarGeometry
from grashof_workspace.spatial_fourbar_solver.source_uuru import adapt_source_uuru_problem


@pytest.fixture(scope="module")
def generated():
    parents = [parent for parent in parent_designs() if parent.split == "train"]
    config = source_config(Path("."))
    return [
        generate(parent, slot, config) for parent in parents[:2] for slot in range(len(WITNESSES))
    ]


def test_frozen_groups_and_extractor_integrity(generated):
    parents = parent_designs()
    assert len({parent.group for parent in parents}) == 24
    assert len({(parent.l2_ratio, parent.tool_ratio) for parent in parents}) == 24
    assert Counter(parent.split for parent in parents) == {
        "train": 12,
        "calibration": 6,
        "final": 6,
    }
    for row in generated:
        assert row["query"].split == "train"
        assert max(row["checks"].values()) < 1e-8
        assert row["standalone"]["source_component_identity"] == "UNRESOLVED_SOURCE_COMPONENT"
        assert row["standalone"]["accepted_for_reconstruction"] is False
        vector = row["features"]
        assert sum(map(len, vector.translations + vector.rotations + vector.periodic)) + 3 == 67


def test_rigid_local_frame_uniform_scale_and_periodic_gauges(generated):
    row = generated[0]
    original = SpatialFourBarGeometry.from_json_dict(row["standalone"]["geometry"])
    query = row["query"]
    rotation = Rotation.from_rotvec([0.3, -0.51, 0.12]).as_matrix()
    translation = np.array([1.6, 0.4, -0.9])

    def change_frame(transform):
        return RigidTransform(
            tuple(map(tuple, rotation @ transform.rotation)),
            tuple(rotation @ transform.translation + translation),
        )

    changed = replace(
        original,
        joints=tuple(
            replace(
                joint,
                attachment_a=change_frame(joint.attachment_a),
                attachment_b=change_frame(joint.attachment_b),
            )
            for joint in original.joints
        ),
    ).scaled(6.7)
    equivalent = replace(
        query,
        lambda_rad=query.lambda_rad - tau,
        source_coordinates=tuple(q + tau for q in query.source_coordinates),
    )
    assert distance(features(original, query), features(changed, equivalent)) == pytest.approx(
        0, abs=1e-12
    )


def test_role_changes_and_equal_lengths_with_different_directed_axes(generated):
    row = generated[0]
    original = SpatialFourBarGeometry.from_json_dict(row["standalone"]["geometry"])
    query = row["query"]
    first = features(original, query)
    assert distance(first, features(original.regrounded(original.bodies[0].body_id), query)) is None
    a, b = original.designated_axes
    reversed_axis = replace(original, designated_axes=(replace(a, sign=-a.sign), b))
    assert distance(first, features(reversed_axis, query)) is None
    joint = original.joints[1]
    tilted = Rotation.from_rotvec([0.2, -0.1, 0.05]).as_matrix() @ joint.attachment_a.rotation
    different = replace(
        original,
        joints=(
            original.joints[0],
            replace(
                joint, attachment_a=replace(joint.attachment_a, rotation=tuple(map(tuple, tilted)))
            ),
            *original.joints[2:],
        ),
    )
    assert different.body_attachment_lengths == original.body_attachment_lengths
    assert distance(first, features(different, query)) > 0.01


def test_period_must_match_a_full_physical_revolution(generated):
    row = generated[0]
    geometry = SpatialFourBarGeometry.from_json_dict(row["standalone"]["geometry"])
    joint = geometry.joints[1]
    incompatible = replace(
        joint, coordinates=(replace(joint.coordinates[0], period=tau / 2), joint.coordinates[1])
    )
    altered = replace(geometry, joints=(geometry.joints[0], incompatible, *geometry.joints[2:]))
    with pytest.raises(ValueError, match="periodic"):
        features(altered, row["query"])


def test_source_witness_is_part_of_retrieval_conditioning(generated):
    row = generated[0]
    geometry = SpatialFourBarGeometry.from_json_dict(row["standalone"]["geometry"])
    source = row["query"]
    different = replace(
        source,
        source_coordinates=(source.source_coordinates[0] + 0.2, *source.source_coordinates[1:]),
    )
    assert distance(features(geometry, source), features(geometry, different)) > 0


def test_source_world_transform_and_scale_preserve_intrinsic_query(generated):
    row = generated[0]
    record = MechanismGeometryRecord.from_payload(
        geometry_schema_id=UURU_GEOMETRY_SCHEMA_ID, payload=row["source"]
    )
    problem = reconstruct_uuru_problem(record)
    query = row["query"]
    x = np.asarray(query.source_coordinates)
    rotation = Rotation.from_rotvec([0.43, 0.2, -0.36]).as_matrix()
    offset = np.array([0.11, -1.08, 0.5])
    scale = 2.75

    def point(value):
        return tuple(scale * (rotation @ value) + offset)

    def transform(chain):
        return replace(
            chain,
            home_axes=tuple(
                AxisLine(point(axis.r), tuple(rotation @ axis.w)) for axis in chain.home_axes
            ),
            p0=point(chain.p0),
            d0=tuple(rotation @ chain.d0_array),
            R0=tuple(map(tuple, rotation @ chain.R0_array)),
        )

    moved = replace(
        problem,
        source=replace(problem.source, chain=transform(problem.source.chain)),
        independent_chain=transform(problem.independent_chain),
        chart=replace(
            problem.chart,
            basis=rotation @ problem.chart.basis,
            reference=rotation @ problem.chart.reference,
        ),
        p_star=point(problem.p_star),
    )
    transformed = adapt_source_uuru_problem(moved, x, fixed_lambda_map=True)
    original = SpatialFourBarGeometry.from_json_dict(row["standalone"]["geometry"])
    expected_d = rotation @ query.source_pointing_world
    transformed_d = moved.virtual_R(x) @ query.tool_direction_local
    assert transformed.source_residual_norm < 1e-8
    assert transformed_d == pytest.approx(expected_d, abs=1e-12)
    assert distance(
        features(original, query), features(transformed.geometry, query)
    ) == pytest.approx(0, abs=1e-12)
