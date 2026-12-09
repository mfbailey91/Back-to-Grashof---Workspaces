from __future__ import annotations

import json
import math
from dataclasses import replace
from typing import Any

import pytest

from grashof_workspace.spatial4bar_explorer.geometry import canonical_geometry
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.geometry import (
    PlantedAssembly,
    _rotation_angle,
    adapt_reference_geometry,
    center_distance_exclusion,
    make_no_assembly_fixture,
    make_planted_reference,
)
from grashof_workspace.spatial_fourbar_solver.models import (
    DesignatedAxisName,
    NumericalSearchBox,
    RigidTransform,
    SpatialFourBarGeometry,
    StandaloneJointRole,
)
from grashof_workspace.spatial_fourbar_solver.registry import (
    FAMILY_DEFINITIONS,
    SolverClass,
)


def test_registry_preserves_all_six_ordered_families_and_standalone_roles() -> None:
    assert set(FAMILY_DEFINITIONS) == set(OrderedFamily)
    for family, definition in FAMILY_DEFINITIONS.items():
        assert "".join(kind.value for kind in definition.joint_kinds) == family.value
        assert definition.coordinate_count == 7
        assert definition.standalone_roles[0] is StandaloneJointRole.DESIGNATED_OBSERVATION
        assert all(
            role is StandaloneJointRole.PHYSICAL for role in definition.standalone_roles[1:]
        )
        assert definition.registry_correspondence[0] == "U_v"
        assert definition.solver_class is (
            SolverClass.THREE_U_ONE_R
            if family in (OrderedFamily.UUUR, OrderedFamily.UURU, OrderedFamily.URUU)
            else SolverClass.ONE_U_ONE_S_TWO_R
        )


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_body_local_roundtrip_ground_and_designated_axes(family: OrderedFamily) -> None:
    planted = make_planted_reference(family)
    geometry = planted.geometry
    payload = json.loads(geometry.canonical_json())
    restored = SpatialFourBarGeometry.from_json_dict(payload)

    assert restored == geometry
    assert restored.geometry_sha256 == geometry.geometry_sha256
    assert restored.provenance == "mechanism_explorer_only"
    assert restored.accepted_for_reconstruction is False
    assert restored.physical_scope == "ideal_rigid_joints_without_collision_or_compliance"
    assert geometry.ground_body_id == "B3"
    assert tuple(axis.axis for axis in geometry.designated_axes) == (
        DesignatedAxisName.A,
        DesignatedAxisName.B,
    )
    assert geometry.designated_readouts((0.25, -0.5, 0.0, 0.0, 0.0, 0.0, 0.0)) == {
        "a": 0.25,
        "b": -0.5,
    }
    assert all(
        joint.body_b == geometry.joints[(index + 1) % 4].body_a
        for index, joint in enumerate(geometry.joints)
    )


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_planted_adapter_has_grounded_exact_witness_and_scale_identity(
    family: OrderedFamily,
) -> None:
    planted = make_planted_reference(family)
    assert planted.q == (0.0,) * 7
    assert max(error.translation_error for error in planted.attachment_errors()) < 1e-12
    assert max(error.rotation_error for error in planted.attachment_errors()) < 1e-12
    assert planted.ground_pose.translation == pytest.approx((0.0, 0.0, 0.0), abs=1e-14)
    assert tuple(value for row in planted.ground_pose.rotation for value in row) == pytest.approx(
        (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0),
        abs=1e-14,
    )

    scaled = planted.scaled(2.5)
    assert scaled.geometry.reference_length == pytest.approx(
        2.5 * planted.geometry.reference_length
    )
    assert scaled.geometry.intrinsic_sha256 == planted.geometry.intrinsic_sha256
    assert scaled.geometry.body_attachment_lengths == pytest.approx(
        tuple(2.5 * value for value in planted.geometry.body_attachment_lengths)
    )


def test_world_frame_transform_changes_witness_not_body_local_geometry() -> None:
    planted = make_planted_reference(OrderedFamily.UURU)
    world_transform = RigidTransform(
        rotation=((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
        translation=(2.0, -3.0, 0.75),
    )
    moved = planted.rigidly_transformed(world_transform)

    assert moved.geometry.geometry_sha256 == planted.geometry.geometry_sha256
    assert moved.ground_pose.translation == pytest.approx(world_transform.translation)
    assert max(error.translation_error for error in moved.attachment_errors()) < 1e-12
    normalized = moved.ground_normalized()
    assert normalized.ground_pose.translation == pytest.approx((0.0, 0.0, 0.0), abs=1e-13)


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_reference_adapter_is_covariant_under_frame_and_scale(
    family: OrderedFamily,
) -> None:
    reference = canonical_geometry(family)
    rotation = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))

    def transform_point(point: tuple[float, float, float]) -> tuple[float, float, float]:
        rotated = _matvec(rotation, point)
        return (2.5 * rotated[0] + 1.0, 2.5 * rotated[1] - 2.0, 2.5 * rotated[2] + 0.3)

    transformed_joints = tuple(
        replace(
            joint,
            center=transform_point(joint.center),
            frame=tuple(_matvec(rotation, axis) for axis in joint.frame),
        )
        for joint in reference.joints
    )
    transformed = replace(reference, joints=transformed_joints)
    original_geometry = adapt_reference_geometry(reference).geometry
    transformed_geometry = adapt_reference_geometry(transformed).geometry

    assert transformed_geometry.intrinsic_sha256 == original_geometry.intrinsic_sha256


@pytest.mark.parametrize("family", list(OrderedFamily))
def test_independent_polygon_fixture_is_valid_input_but_globally_unassemblable(
    family: OrderedFamily,
) -> None:
    geometry = make_no_assembly_fixture(family)
    certificate = center_distance_exclusion(geometry)

    assert geometry.body_attachment_lengths == pytest.approx((3.5, 1.0, 1.0, 1.0))
    assert certificate is not None
    assert certificate.longest_body_id == "B0"
    assert certificate.exclusion_margin == pytest.approx(0.5)
    assert certificate.proof_scope == "global_center_distance_necessary_condition"
    assert center_distance_exclusion(make_planted_reference(family).geometry) is None


def test_physical_limits_and_numerical_search_box_are_distinct_records() -> None:
    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    box = NumericalSearchBox.for_geometry(geometry, half_width=0.75)

    assert all(
        coordinate.physical_limit is None
        for joint in geometry.joints
        for coordinate in joint.coordinates
    )
    assert "numerical_search_box" not in geometry.to_json_dict()
    assert box.coordinate_names == geometry.coordinate_names
    assert box.to_json_dict()["record_kind"] == "numerical_search_box_not_physical_domain"


def test_malformed_rotations_and_geometry_payloads_are_rejected() -> None:
    with pytest.raises(ValueError, match="proper right-handed"):
        RigidTransform(
            rotation=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
            translation=(0.0, 0.0, 0.0),
        )

    geometry = make_planted_reference(OrderedFamily.UUUR).geometry
    bad_family: dict[str, Any] = geometry.to_json_dict()
    bad_family["family"] = "UURU"
    with pytest.raises(ValueError, match="family/joint mismatch"):
        SpatialFourBarGeometry.from_json_dict(bad_family)

    bad_ground: dict[str, Any] = geometry.to_json_dict()
    bad_ground["ground_body_id"] = "missing"
    with pytest.raises(ValueError, match="actual body"):
        SpatialFourBarGeometry.from_json_dict(bad_ground)

    nonfinite: dict[str, Any] = geometry.to_json_dict()
    nonfinite["reference_length"] = math.inf
    with pytest.raises(ValueError, match="finite"):
        SpatialFourBarGeometry.from_json_dict(nonfinite)


def test_planted_record_rejects_a_false_pose_witness() -> None:
    planted = make_planted_reference(OrderedFamily.USRR)
    first = planted.body_poses[0]
    shifted = replace(
        first,
        world_from_body=replace(first.world_from_body, translation=(0.1, 0.0, 0.0)),
    )
    with pytest.raises(ValueError, match="does not assemble"):
        PlantedAssembly(
            geometry=planted.geometry,
            body_poses=(shifted, *planted.body_poses[1:]),
            coordinates=planted.coordinates,
        )


def test_rotation_error_is_stable_for_roundoff_near_identity() -> None:
    # Products of independently normalized proper rotations can have a trace a
    # few ulps below three even when their relative skew is exactly zero.
    # acos(trace) turns that harmless defect into a false O(1e-8) angle.
    roundoff_identity = (
        (1.0 - 2.0e-16, 0.0, 0.0),
        (0.0, 1.0 - 2.0e-16, 0.0),
        (0.0, 0.0, 1.0 - 2.0e-16),
    )
    assert _rotation_angle(roundoff_identity) == 0.0


def _matvec(
    matrix: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
    vector: tuple[float, float, float],
) -> tuple[float, float, float]:
    return tuple(
        sum(row[index] * vector[index] for index in range(3)) for row in matrix
    )  # type: ignore[return-value]
