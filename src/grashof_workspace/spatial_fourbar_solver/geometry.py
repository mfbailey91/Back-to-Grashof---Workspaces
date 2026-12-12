"""Construction, planted witnesses and exclusions for body-local SF4 geometry."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from grashof_workspace.spatial4bar_explorer.geometry import (
    Frame3,
    canonical_geometry,
)
from grashof_workspace.spatial4bar_explorer.geometry import (
    SpatialFourBarGeometry as ReferenceGeometry,
)
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily

from .models import (
    BodySpec,
    DesignatedAxisName,
    DesignatedAxisSpec,
    JointSpec,
    Mat3,
    RigidTransform,
    SpatialFourBarGeometry,
    Vec3,
)
from .registry import coordinate_specs_for_joint, definition_for

Coordinates7 = tuple[float, float, float, float, float, float, float]


@dataclass(frozen=True, slots=True)
class BodyPose:
    body_id: str
    world_from_body: RigidTransform

    def __post_init__(self) -> None:
        if not self.body_id.strip():
            raise ValueError("body pose body_id must be non-empty")


@dataclass(frozen=True, slots=True)
class AttachmentError:
    joint_id: str
    translation_error: float
    rotation_error: float


@dataclass(frozen=True, slots=True)
class PlantedAssembly:
    """A separate assembly witness; geometry itself remains unassembled."""

    geometry: SpatialFourBarGeometry
    body_poses: tuple[BodyPose, BodyPose, BodyPose, BodyPose]
    coordinates: Coordinates7 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    def __post_init__(self) -> None:
        expected = {body.body_id for body in self.geometry.bodies}
        actual = {pose.body_id for pose in self.body_poses}
        if actual != expected or len(actual) != 4:
            raise ValueError("planted assembly must provide one pose for every body")
        if any(not math.isfinite(value) for value in self.coordinates):
            raise ValueError("planted coordinates must be finite")
        errors = self.attachment_errors()
        max_translation = max(error.translation_error for error in errors)
        max_rotation = max(error.rotation_error for error in errors)
        if max_translation > 1e-8 * self.geometry.reference_length or max_rotation > 1e-8:
            raise ValueError(
                "planted witness does not assemble at its declared coordinates: "
                f"translation={max_translation:.3e}, rotation={max_rotation:.3e}"
            )

    @property
    def q(self) -> Coordinates7:
        return self.coordinates

    def pose(self, body_id: str) -> RigidTransform:
        for body_pose in self.body_poses:
            if body_pose.body_id == body_id:
                return body_pose.world_from_body
        raise KeyError(body_id)

    @property
    def ground_pose(self) -> RigidTransform:
        return self.pose(self.geometry.ground_body_id)

    def attachment_errors(self) -> tuple[AttachmentError, ...]:
        errors: list[AttachmentError] = []
        for joint in self.geometry.joints:
            world_a = compose(self.pose(joint.body_a), joint.attachment_a)
            world_b = compose(self.pose(joint.body_b), joint.attachment_b)
            translation_error = _norm(_subtract(world_a.translation, world_b.translation))
            relative_rotation = _matmul(_transpose(world_a.rotation), world_b.rotation)
            errors.append(
                AttachmentError(
                    joint_id=joint.joint_id,
                    translation_error=translation_error,
                    rotation_error=_rotation_angle(relative_rotation),
                )
            )
        return tuple(errors)

    def rigidly_transformed(self, world_transform: RigidTransform) -> PlantedAssembly:
        poses = tuple(
            BodyPose(pose.body_id, compose(world_transform, pose.world_from_body))
            for pose in self.body_poses
        )
        return PlantedAssembly(
            geometry=self.geometry,
            body_poses=(poses[0], poses[1], poses[2], poses[3]),
            coordinates=self.coordinates,
        )

    def ground_normalized(self) -> PlantedAssembly:
        return self.rigidly_transformed(inverse(self.ground_pose))

    def scaled(self, factor: float) -> PlantedAssembly:
        if not math.isfinite(factor) or factor <= 0.0:
            raise ValueError("scale factor must be finite and positive")
        poses = tuple(
            BodyPose(
                pose.body_id,
                replace(
                    pose.world_from_body,
                    translation=(
                        factor * pose.world_from_body.translation[0],
                        factor * pose.world_from_body.translation[1],
                        factor * pose.world_from_body.translation[2],
                    ),
                ),
            )
            for pose in self.body_poses
        )
        return PlantedAssembly(
            geometry=self.geometry.scaled(factor),
            body_poses=(poses[0], poses[1], poses[2], poses[3]),
            coordinates=self.coordinates,
        )


@dataclass(frozen=True, slots=True)
class CenterDistanceExclusion:
    """Polygon-inequality proof that the four joint centers cannot close."""

    geometry_id: str
    longest_body_id: str
    longest_distance: float
    other_distance_sum: float
    exclusion_margin: float
    proof_scope: str = "global_center_distance_necessary_condition"

    def __post_init__(self) -> None:
        if self.exclusion_margin <= 0.0:
            raise ValueError("an exclusion certificate requires a positive margin")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "geometry_id": self.geometry_id,
            "longest_body_id": self.longest_body_id,
            "longest_distance": self.longest_distance,
            "other_distance_sum": self.other_distance_sum,
            "exclusion_margin": self.exclusion_margin,
            "proof_scope": self.proof_scope,
        }


def adapt_reference_geometry(
    reference: ReferenceGeometry,
    *,
    geometry_id: str | None = None,
) -> PlantedAssembly:
    """Convert the old q=0 world assembly into body-local data plus a witness."""

    errors = reference.validation_errors()
    if errors:
        raise ValueError(f"invalid reference geometry: {errors}")
    if reference.tool_joint != 0:
        raise ValueError("SF4 standalone convention requires tool_joint=0")

    ordered_edges = ((0, 1), (1, 2), (2, 3), (3, 0))
    link_by_edge = {
        tuple(sorted((link.joint_a, link.joint_b))): (index, link)
        for index, link in enumerate(reference.links)
    }
    if set(link_by_edge) != {tuple(sorted(edge)) for edge in ordered_edges}:
        raise ValueError("reference links do not form the expected ordered four-cycle")

    bodies: list[BodySpec] = []
    raw_poses: list[RigidTransform] = []
    ground_index: int | None = None
    for body_index, edge in enumerate(ordered_edges):
        old_link_index, old_link = link_by_edge[tuple(sorted(edge))]
        bodies.append(BodySpec(body_id=f"B{body_index}", name=old_link.name))
        first_joint = reference.joints[edge[0]]
        second_joint = reference.joints[edge[1]]
        raw_poses.append(
            _body_frame_from_world_attachments(
                first_joint.center,
                second_joint.center,
                first_joint.frame,
            )
        )
        if old_link_index == reference.ground_link:
            ground_index = body_index
    if ground_index is None:
        raise ValueError("reference ground_link does not identify a cycle body")

    ground_inverse = inverse(raw_poses[ground_index])
    poses = tuple(compose(ground_inverse, pose) for pose in raw_poses)
    world_joints = tuple(
        compose(
            ground_inverse,
            RigidTransform(
                rotation=_rotation_from_frame(joint.frame),
                translation=joint.center,
            ),
        )
        for joint in reference.joints
    )
    definition = definition_for(reference.family)
    joints: list[JointSpec] = []
    for joint_index, (kind, world_joint) in enumerate(
        zip(definition.joint_kinds, world_joints, strict=True)
    ):
        body_a_index = (joint_index - 1) % 4
        body_b_index = joint_index
        joints.append(
            JointSpec(
                joint_id=f"J{joint_index}",
                name=reference.joints[joint_index].name,
                kind=kind,
                body_a=f"B{body_a_index}",
                body_b=f"B{body_b_index}",
                attachment_a=compose(inverse(poses[body_a_index]), world_joint),
                attachment_b=compose(inverse(poses[body_b_index]), world_joint),
                coordinates=coordinate_specs_for_joint(kind, joint_index),
                standalone_role=definition.standalone_roles[joint_index],
                registry_correspondence=definition.registry_correspondence[joint_index],
            )
        )
    lengths = tuple(
        _norm(_subtract(reference.joints[edge[1]].center, reference.joints[edge[0]].center))
        for edge in ordered_edges
    )
    geometry = SpatialFourBarGeometry(
        geometry_id=geometry_id or f"reference_{reference.family.value.lower()}",
        family=reference.family,
        bodies=(bodies[0], bodies[1], bodies[2], bodies[3]),
        joints=(joints[0], joints[1], joints[2], joints[3]),
        ground_body_id=f"B{ground_index}",
        designated_joint_id="J0",
        designated_axes=_designated_axes(),
        reference_length=sum(lengths) / 4.0,
    )
    return PlantedAssembly(
        geometry=geometry,
        body_poses=(
            BodyPose("B0", poses[0]),
            BodyPose("B1", poses[1]),
            BodyPose("B2", poses[2]),
            BodyPose("B3", poses[3]),
        ),
    )


def make_planted_reference(
    family: OrderedFamily,
    *,
    geometry_id: str | None = None,
) -> PlantedAssembly:
    return adapt_reference_geometry(canonical_geometry(family), geometry_id=geometry_id)


def make_independent_link_geometry(
    family: OrderedFamily,
    link_lengths: tuple[float, float, float, float],
    *,
    geometry_id: str,
    ground_body_id: str = "B3",
) -> SpatialFourBarGeometry:
    """Build body-local link data without first constructing an assembly."""

    if any(not math.isfinite(length) or length <= 0.0 for length in link_lengths):
        raise ValueError("independent link lengths must be finite and positive")
    if ground_body_id not in {"B0", "B1", "B2", "B3"}:
        raise ValueError("ground_body_id must be one of B0, B1, B2, B3")
    definition = definition_for(family)
    bodies = tuple(BodySpec(body_id=f"B{index}", name=f"link_{index}") for index in range(4))
    joints: list[JointSpec] = []
    for joint_index, kind in enumerate(definition.joint_kinds):
        body_a_index = (joint_index - 1) % 4
        body_b_index = joint_index
        joints.append(
            JointSpec(
                joint_id=f"J{joint_index}",
                name=f"joint_{joint_index}",
                kind=kind,
                body_a=f"B{body_a_index}",
                body_b=f"B{body_b_index}",
                attachment_a=RigidTransform(
                    rotation=_euler_rotation(
                        0.11 * (joint_index + 1),
                        -0.07 * (joint_index + 2),
                        0.09 * (joint_index + 3),
                    ),
                    translation=(link_lengths[body_a_index], 0.0, 0.0),
                ),
                attachment_b=RigidTransform(
                    rotation=_euler_rotation(
                        -0.08 * (joint_index + 2),
                        0.13 * (joint_index + 1),
                        -0.05 * (joint_index + 4),
                    ),
                    translation=(0.0, 0.0, 0.0),
                ),
                coordinates=coordinate_specs_for_joint(kind, joint_index),
                standalone_role=definition.standalone_roles[joint_index],
                registry_correspondence=definition.registry_correspondence[joint_index],
            )
        )
    return SpatialFourBarGeometry(
        geometry_id=geometry_id,
        family=family,
        bodies=(bodies[0], bodies[1], bodies[2], bodies[3]),
        joints=(joints[0], joints[1], joints[2], joints[3]),
        ground_body_id=ground_body_id,
        designated_joint_id="J0",
        designated_axes=_designated_axes(),
        reference_length=sum(link_lengths) / 4.0,
    )


def make_no_assembly_fixture(family: OrderedFamily) -> SpatialFourBarGeometry:
    return make_independent_link_geometry(
        family,
        (3.5, 1.0, 1.0, 1.0),
        geometry_id=f"polygon_excluded_{family.value.lower()}",
    )


def center_distance_exclusion(
    geometry: SpatialFourBarGeometry,
    *,
    tolerance: float = 1e-12,
) -> CenterDistanceExclusion | None:
    """Certify no assembly when one fixed center distance exceeds the other three."""

    if tolerance < 0.0 or not math.isfinite(tolerance):
        raise ValueError("tolerance must be finite and nonnegative")
    lengths = geometry.body_attachment_lengths
    longest_index = max(range(4), key=lengths.__getitem__)
    longest = lengths[longest_index]
    other_sum = sum(lengths) - longest
    margin = longest - other_sum
    if margin <= tolerance * geometry.reference_length:
        return None
    return CenterDistanceExclusion(
        geometry_id=geometry.geometry_id,
        longest_body_id=geometry.bodies[longest_index].body_id,
        longest_distance=longest,
        other_distance_sum=other_sum,
        exclusion_margin=margin,
    )


def compose(left: RigidTransform, right: RigidTransform) -> RigidTransform:
    return RigidTransform(
        rotation=_matmul(left.rotation, right.rotation),
        translation=_add(_matvec(left.rotation, right.translation), left.translation),
    )


def inverse(transform: RigidTransform) -> RigidTransform:
    rotation = _transpose(transform.rotation)
    translated = _matvec(rotation, transform.translation)
    return RigidTransform(
        rotation=rotation,
        translation=(-translated[0], -translated[1], -translated[2]),
    )


def _designated_axes() -> tuple[DesignatedAxisSpec, DesignatedAxisSpec]:
    return (
        DesignatedAxisSpec(
            axis=DesignatedAxisName.A,
            joint_id="J0",
            coordinate_name="tool_a",
            local_axis_index=0,
            sign=1,
        ),
        DesignatedAxisSpec(
            axis=DesignatedAxisName.B,
            joint_id="J0",
            coordinate_name="tool_b",
            local_axis_index=1,
            sign=1,
        ),
    )


def _body_frame_from_world_attachments(
    first: Vec3,
    second: Vec3,
    first_joint_frame: Frame3,
) -> RigidTransform:
    x_axis = _normalize(_subtract(second, first))
    y_axis: Vec3 | None = None
    for candidate in first_joint_frame:
        rejection = _subtract(candidate, _scale(x_axis, _dot(candidate, x_axis)))
        if _norm(rejection) > 1e-8:
            y_axis = _normalize(rejection)
            break
    if y_axis is None:
        raise ValueError("cannot construct a covariant body frame")
    z_axis = _normalize(_cross(x_axis, y_axis))
    y_axis = _normalize(_cross(z_axis, x_axis))
    return RigidTransform(
        rotation=_rotation_from_frame((x_axis, y_axis, z_axis)),
        translation=first,
    )


def _rotation_from_frame(frame: Frame3) -> Mat3:
    """Convert a tuple of world-space basis columns into a row-major matrix."""

    x_axis, y_axis, z_axis = frame
    return (
        (x_axis[0], y_axis[0], z_axis[0]),
        (x_axis[1], y_axis[1], z_axis[1]),
        (x_axis[2], y_axis[2], z_axis[2]),
    )


def _euler_rotation(rx: float, ry: float, rz: float) -> Mat3:
    sx, cx = math.sin(rx), math.cos(rx)
    sy, cy = math.sin(ry), math.cos(ry)
    sz, cz = math.sin(rz), math.cos(rz)
    return (
        (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
        (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
        (-sy, cy * sx, cy * cx),
    )


def _matmul(left: Mat3, right: Mat3) -> Mat3:
    right_t = _transpose(right)
    rows = tuple(tuple(_dot(row, column) for column in right_t) for row in left)
    return (
        (rows[0][0], rows[0][1], rows[0][2]),
        (rows[1][0], rows[1][1], rows[1][2]),
        (rows[2][0], rows[2][1], rows[2][2]),
    )


def _transpose(matrix: Mat3) -> Mat3:
    return (
        (matrix[0][0], matrix[1][0], matrix[2][0]),
        (matrix[0][1], matrix[1][1], matrix[2][1]),
        (matrix[0][2], matrix[1][2], matrix[2][2]),
    )


def _matvec(matrix: Mat3, vector: Vec3) -> Vec3:
    return (_dot(matrix[0], vector), _dot(matrix[1], vector), _dot(matrix[2], vector))


def _add(left: Vec3, right: Vec3) -> Vec3:
    return (left[0] + right[0], left[1] + right[1], left[2] + right[2])


def _subtract(left: Vec3, right: Vec3) -> Vec3:
    return (left[0] - right[0], left[1] - right[1], left[2] - right[2])


def _scale(vector: Vec3, factor: float) -> Vec3:
    return (factor * vector[0], factor * vector[1], factor * vector[2])


def _dot(left: Vec3, right: Vec3) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def _cross(left: Vec3, right: Vec3) -> Vec3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _norm(vector: Vec3) -> float:
    return math.sqrt(_dot(vector, vector))


def _normalize(vector: Vec3) -> Vec3:
    length = _norm(vector)
    if length <= 1e-15:
        raise ValueError("cannot normalize a zero vector")
    return _scale(vector, 1.0 / length)


def _rotation_angle(rotation: Mat3) -> float:
    trace = rotation[0][0] + rotation[1][1] + rotation[2][2]
    cosine = min(1.0, max(-1.0, 0.5 * (trace - 1.0)))
    skew_vee = (
        rotation[2][1] - rotation[1][2],
        rotation[0][2] - rotation[2][0],
        rotation[1][0] - rotation[0][1],
    )
    sine_magnitude = 0.5 * _norm(skew_vee)
    return math.atan2(sine_magnitude, cosine)

