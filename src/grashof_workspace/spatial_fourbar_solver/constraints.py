"""Fast loop and genuinely independent body equations for standalone SF4.

The fast path evaluates a seven-coordinate body-local loop.  The independent
path evaluates joint geometry on three free rigid-body poses and never calls
the fast residual.  Their relationship is tested through explicit coordinate
and pose maps instead of by comparing unlike residual vectors.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from grashof_workspace.spatial4bar_explorer.geometry import JointKind

from .geometry import BodyPose
from .models import JointSpec, RigidTransform, SpatialFourBarGeometry

Array = NDArray[np.float64]
UniversalOrder = Literal["xy", "yx"]


@dataclass(frozen=True, slots=True)
class ClosureErrorReport:
    raw_translation: tuple[float, float, float]
    raw_translation_norm: float
    normalized_translation_norm: float
    rotation_vector: tuple[float, float, float]
    rotation_error_rad: float
    combined_residual_norm: float


@dataclass(frozen=True, slots=True)
class JointViolation:
    joint_id: str
    kind: str
    raw_translation_error: float
    normalized_translation_error: float
    angular_constraint_error: float
    revolute_orientation_margin: float | None


@dataclass(frozen=True, slots=True)
class IndependentErrorReport:
    joint_violations: tuple[JointViolation, ...]
    maximum_raw_translation_error: float
    maximum_normalized_translation_error: float
    maximum_angular_constraint_error: float
    maximum_quaternion_norm_error: float
    revolute_orientation_hemisphere_ok: bool
    residual_norm: float


@dataclass(frozen=True, slots=True)
class CoordinateExtraction:
    coordinates: tuple[float, float, float, float, float, float, float]
    chart_singular_joint_ids: tuple[str, ...]


def coordinate_slices(geometry: SpatialFourBarGeometry) -> tuple[slice, ...]:
    """Return the seven-coordinate slice belonging to each ordered joint."""

    slices: list[slice] = []
    start = 0
    for joint in geometry.joints:
        stop = start + len(joint.coordinates)
        slices.append(slice(start, stop))
        start = stop
    if start != 7:
        raise ValueError(f"expected seven coordinates, got {start}")
    return tuple(slices)


def joint_motion_rotation(
    kind: JointKind,
    coordinates: Array,
    *,
    universal_order: UniversalOrder = "xy",
) -> Array:
    """Return the declared R/U/S chart rotation.

    Production U joints use ``Rx(a) @ Ry(b)``.  ``yx`` is retained only as an
    explicit wrong-order regression control.
    """

    values = np.asarray(coordinates, dtype=float).reshape(-1)
    expected = {JointKind.R: 1, JointKind.U: 2, JointKind.S: 3}[kind]
    if values.size != expected:
        raise ValueError(f"{kind.value} requires {expected} coordinates")
    if universal_order not in ("xy", "yx"):
        raise ValueError(f"unsupported universal order: {universal_order}")
    if kind is JointKind.R:
        return _rotation_z(float(values[0]))
    if kind is JointKind.U:
        rx = _rotation_x(float(values[0]))
        ry = _rotation_y(float(values[1]))
        return rx @ ry if universal_order == "xy" else ry @ rx
    return (
        _rotation_x(float(values[0]))
        @ _rotation_y(float(values[1]))
        @ _rotation_z(float(values[2]))
    )


def joint_transition_matrix(
    joint: JointSpec,
    coordinates: Array,
    *,
    universal_order: UniversalOrder = "xy",
) -> Array:
    """Return the directed body transition ``A M(q) B^-1``."""

    motion = np.eye(4, dtype=float)
    motion[:3, :3] = joint_motion_rotation(
        joint.kind,
        coordinates,
        universal_order=universal_order,
    )
    return (
        _transform_matrix(joint.attachment_a)
        @ motion
        @ np.linalg.inv(_transform_matrix(joint.attachment_b))
    )


def fast_loop_transform(
    geometry: SpatialFourBarGeometry,
    coordinates: Array,
    *,
    universal_order: UniversalOrder = "xy",
) -> Array:
    """Evaluate the ordered body-local loop without the archival POE kernel."""

    q = np.asarray(coordinates, dtype=float).reshape(-1)
    if q.shape != (7,):
        raise ValueError(f"expected coordinate shape (7,), got {q.shape}")
    transform = np.eye(4, dtype=float)
    for joint, coordinate_slice in zip(
        geometry.joints,
        coordinate_slices(geometry),
        strict=True,
    ):
        transform = transform @ joint_transition_matrix(
            joint,
            q[coordinate_slice],
            universal_order=universal_order,
        )
    return transform


def fast_closure_residual(
    geometry: SpatialFourBarGeometry,
    coordinates: Array,
    *,
    universal_order: UniversalOrder = "xy",
) -> Array:
    transform = fast_loop_transform(
        geometry,
        coordinates,
        universal_order=universal_order,
    )
    translation = transform[:3, 3] / geometry.reference_length
    rotation_vector = _so3_log(transform[:3, :3])
    return np.concatenate((translation, rotation_vector)).astype(float)


def closure_error_report(
    geometry: SpatialFourBarGeometry,
    coordinates: Array,
    *,
    universal_order: UniversalOrder = "xy",
) -> ClosureErrorReport:
    transform = fast_loop_transform(
        geometry,
        coordinates,
        universal_order=universal_order,
    )
    translation = np.asarray(transform[:3, 3], dtype=float)
    rotation = _so3_log(transform[:3, :3])
    normalized_translation = translation / geometry.reference_length
    residual = np.concatenate((normalized_translation, rotation))
    return ClosureErrorReport(
        raw_translation=_tuple3(translation),
        raw_translation_norm=float(np.linalg.norm(translation)),
        normalized_translation_norm=float(np.linalg.norm(normalized_translation)),
        rotation_vector=_tuple3(rotation),
        rotation_error_rad=float(np.linalg.norm(rotation)),
        combined_residual_norm=float(np.linalg.norm(residual)),
    )


@dataclass(frozen=True, slots=True)
class FastLoopProblem:
    geometry: SpatialFourBarGeometry
    universal_order: UniversalOrder = "xy"

    @property
    def problem_id(self) -> str:
        suffix = "" if self.universal_order == "xy" else "_negative_yx"
        return f"sf4_fast_{self.geometry.geometry_id}{suffix}"

    @property
    def ambient_dimension(self) -> int:
        return 7

    @property
    def constraint_dimension(self) -> int:
        return 6

    @property
    def periodic_coordinates(self) -> tuple[bool, ...]:
        return tuple(
            coordinate.periodic
            for joint in self.geometry.joints
            for coordinate in joint.coordinates
        )

    def residual(self, coordinates: Array) -> Array:
        return fast_closure_residual(
            self.geometry,
            coordinates,
            universal_order=self.universal_order,
        )

    def jacobian(self, coordinates: Array, *, step: float = 1e-7) -> Array:
        from .derivatives import central_difference_jacobian

        return central_difference_jacobian(self.residual, coordinates, step=step)

    def error_report(self, coordinates: Array) -> ClosureErrorReport:
        return closure_error_report(
            self.geometry,
            coordinates,
            universal_order=self.universal_order,
        )

    def reconstruct_body_poses(
        self,
        coordinates: Array,
        *,
        cut_joint_id: str | None = None,
    ) -> tuple[BodyPose, BodyPose, BodyPose, BodyPose]:
        return reconstruct_body_poses(
            self.geometry,
            coordinates,
            cut_joint_id=cut_joint_id,
            universal_order=self.universal_order,
        )


def reconstruct_body_poses(
    geometry: SpatialFourBarGeometry,
    coordinates: Array,
    *,
    cut_joint_id: str | None = None,
    universal_order: UniversalOrder = "xy",
) -> tuple[BodyPose, BodyPose, BodyPose, BodyPose]:
    """Reconstruct poses on the tree formed by deleting one loop joint."""

    q = np.asarray(coordinates, dtype=float).reshape(-1)
    if q.shape != (7,):
        raise ValueError(f"expected coordinate shape (7,), got {q.shape}")
    cut = cut_joint_id or geometry.designated_joint_id
    if cut not in {joint.joint_id for joint in geometry.joints}:
        raise KeyError(cut)
    slices = coordinate_slices(geometry)
    transitions = {
        joint.joint_id: joint_transition_matrix(
            joint,
            q[coordinate_slice],
            universal_order=universal_order,
        )
        for joint, coordinate_slice in zip(geometry.joints, slices, strict=True)
    }
    poses: dict[str, Array] = {geometry.ground_body_id: np.eye(4, dtype=float)}
    while len(poses) < 4:
        changed = False
        for joint in geometry.joints:
            if joint.joint_id == cut:
                continue
            transition = transitions[joint.joint_id]
            if joint.body_a in poses and joint.body_b not in poses:
                poses[joint.body_b] = poses[joint.body_a] @ transition
                changed = True
            elif joint.body_b in poses and joint.body_a not in poses:
                poses[joint.body_a] = poses[joint.body_b] @ np.linalg.inv(transition)
                changed = True
        if not changed:
            missing = {body.body_id for body in geometry.bodies} - set(poses)
            raise ValueError(f"cut joint did not leave a tree: {sorted(missing)}")
    ordered = tuple(
        BodyPose(body.body_id, _rigid_transform_from_matrix(poses[body.body_id]))
        for body in geometry.bodies
    )
    return (ordered[0], ordered[1], ordered[2], ordered[3])


def pack_body_poses(
    geometry: SpatialFourBarGeometry,
    body_poses: tuple[BodyPose, BodyPose, BodyPose, BodyPose],
) -> Array:
    """Pack ground-normalized moving poses as three ``(t, quaternion)`` blocks."""

    pose_by_id = {pose.body_id: pose.world_from_body for pose in body_poses}
    expected = {body.body_id for body in geometry.bodies}
    if set(pose_by_id) != expected:
        raise ValueError("body poses must contain exactly the geometry bodies")
    ground_inverse = np.linalg.inv(_transform_matrix(pose_by_id[geometry.ground_body_id]))
    values: list[float] = []
    for body in geometry.bodies:
        if body.body_id == geometry.ground_body_id:
            continue
        normalized = ground_inverse @ _transform_matrix(pose_by_id[body.body_id])
        values.extend(float(value) for value in normalized[:3, 3])
        values.extend(float(value) for value in _quaternion_from_rotation(normalized[:3, :3]))
    packed = np.asarray(values, dtype=float)
    if packed.shape != (21,):
        raise AssertionError(f"expected 21 pose variables, got {packed.shape}")
    return packed


def unpack_body_pose_matrices(
    geometry: SpatialFourBarGeometry,
    pose_vector: Array,
) -> tuple[dict[str, Array], tuple[float, float, float]]:
    """Unpack body matrices while retaining the raw quaternion norms."""

    values = np.asarray(pose_vector, dtype=float).reshape(-1)
    if values.shape != (21,):
        raise ValueError(f"expected pose vector shape (21,), got {values.shape}")
    poses: dict[str, Array] = {geometry.ground_body_id: np.eye(4, dtype=float)}
    norms: list[float] = []
    cursor = 0
    for body in geometry.bodies:
        if body.body_id == geometry.ground_body_id:
            continue
        translation = values[cursor : cursor + 3]
        quaternion = values[cursor + 3 : cursor + 7]
        norm = float(np.linalg.norm(quaternion))
        if norm <= 1e-15:
            raise ValueError(f"body {body.body_id} has a zero quaternion")
        transform = np.eye(4, dtype=float)
        transform[:3, :3] = _rotation_from_quaternion(quaternion / norm)
        transform[:3, 3] = translation
        poses[body.body_id] = transform
        norms.append(norm)
        cursor += 7
    return poses, (norms[0], norms[1], norms[2])


@dataclass(frozen=True, slots=True)
class IndependentBodyProblem:
    """Independent body/joint equations in 21 pose variables."""

    geometry: SpatialFourBarGeometry
    universal_axis_convention: UniversalOrder = "xy"

    @property
    def problem_id(self) -> str:
        suffix = "" if self.universal_axis_convention == "xy" else "_negative_yx"
        return f"sf4_body_{self.geometry.geometry_id}{suffix}"

    @property
    def ambient_dimension(self) -> int:
        return 21

    @property
    def constraint_dimension(self) -> int:
        return 20

    @property
    def periodic_coordinates(self) -> tuple[bool, ...]:
        return (False,) * 21

    def residual(self, pose_vector: Array) -> Array:
        poses, quaternion_norms = unpack_body_pose_matrices(self.geometry, pose_vector)
        residuals: list[float] = []
        for joint in self.geometry.joints:
            world_a = _independent_world_attachment(poses[joint.body_a], joint.attachment_a)
            world_b = _independent_world_attachment(poses[joint.body_b], joint.attachment_b)
            center_delta = (world_b[:3, 3] - world_a[:3, 3]) / self.geometry.reference_length
            residuals.extend(float(value) for value in center_delta)
            rotation_a = world_a[:3, :3]
            rotation_b = world_b[:3, :3]
            if joint.kind is JointKind.R:
                z_b = rotation_b[:, 2]
                residuals.extend(
                    (
                        float(np.dot(rotation_a[:, 0], z_b)),
                        float(np.dot(rotation_a[:, 1], z_b)),
                    )
                )
            elif joint.kind is JointKind.U:
                if self.universal_axis_convention == "xy":
                    residuals.append(float(np.dot(rotation_a[:, 0], rotation_b[:, 1])))
                else:
                    residuals.append(float(np.dot(rotation_a[:, 1], rotation_b[:, 0])))
        residuals.extend(norm * norm - 1.0 for norm in quaternion_norms)
        result = np.asarray(residuals, dtype=float)
        if result.shape != (20,):
            raise AssertionError(f"expected 20 independent constraints, got {result.shape}")
        return result

    def jacobian(self, pose_vector: Array, *, step: float = 1e-7) -> Array:
        from .derivatives import central_difference_jacobian

        return central_difference_jacobian(self.residual, pose_vector, step=step)

    def pose_vector_from_coordinates(
        self,
        coordinates: Array,
        *,
        cut_joint_id: str | None = None,
    ) -> Array:
        poses = reconstruct_body_poses(
            self.geometry,
            coordinates,
            cut_joint_id=cut_joint_id,
        )
        return pack_body_poses(self.geometry, poses)

    def extract_coordinates(self, pose_vector: Array) -> CoordinateExtraction:
        return extract_joint_coordinates(self.geometry, pose_vector)

    def error_report(self, pose_vector: Array) -> IndependentErrorReport:
        poses, quaternion_norms = unpack_body_pose_matrices(self.geometry, pose_vector)
        violations = tuple(
            _joint_violation(
                joint,
                poses,
                reference_length=self.geometry.reference_length,
                universal_axis_convention=self.universal_axis_convention,
            )
            for joint in self.geometry.joints
        )
        quaternion_error = max(abs(norm * norm - 1.0) for norm in quaternion_norms)
        margins = tuple(
            item.revolute_orientation_margin
            for item in violations
            if item.revolute_orientation_margin is not None
        )
        return IndependentErrorReport(
            joint_violations=violations,
            maximum_raw_translation_error=max(
                item.raw_translation_error for item in violations
            ),
            maximum_normalized_translation_error=max(
                item.normalized_translation_error for item in violations
            ),
            maximum_angular_constraint_error=max(
                item.angular_constraint_error for item in violations
            ),
            maximum_quaternion_norm_error=quaternion_error,
            revolute_orientation_hemisphere_ok=all(margin > 0.0 for margin in margins),
            residual_norm=float(np.linalg.norm(self.residual(pose_vector))),
        )


def extract_joint_coordinates(
    geometry: SpatialFourBarGeometry,
    pose_vector: Array,
    *,
    singular_tolerance: float = 1e-7,
) -> CoordinateExtraction:
    """Numerically extract all seven joint coordinates from compatible poses.

    The map is independent of the spanning-tree lift.  Off the constraint
    manifold it provides a smooth local projection used only for derivative
    diagnostics.  S-chart seams are returned rather than hidden.
    """

    if singular_tolerance <= 0.0 or not math.isfinite(singular_tolerance):
        raise ValueError("singular_tolerance must be finite and positive")
    poses, _ = unpack_body_pose_matrices(geometry, pose_vector)
    values: list[float] = []
    singular: list[str] = []
    for joint in geometry.joints:
        world_a = _independent_world_attachment(poses[joint.body_a], joint.attachment_a)
        world_b = _independent_world_attachment(poses[joint.body_b], joint.attachment_b)
        relative = world_a[:3, :3].T @ world_b[:3, :3]
        if joint.kind is JointKind.R:
            values.append(math.atan2(float(relative[1, 0]), float(relative[0, 0])))
        elif joint.kind is JointKind.U:
            values.extend(
                (
                    math.atan2(float(relative[2, 1]), float(relative[1, 1])),
                    math.atan2(float(relative[0, 2]), float(relative[0, 0])),
                )
            )
        else:
            sy = float(np.clip(relative[0, 2], -1.0, 1.0))
            beta = math.asin(sy)
            cosine_beta = math.cos(beta)
            if abs(cosine_beta) <= singular_tolerance:
                singular.append(joint.joint_id)
                alpha = math.atan2(float(relative[2, 1]), float(relative[1, 1]))
                gamma = 0.0
            else:
                alpha = math.atan2(float(-relative[1, 2]), float(relative[2, 2]))
                gamma = math.atan2(float(-relative[0, 1]), float(relative[0, 0]))
            values.extend((alpha, beta, gamma))
    if len(values) != 7:
        raise AssertionError(f"expected seven extracted coordinates, got {len(values)}")
    coordinates = tuple(float(value) for value in values)
    return CoordinateExtraction(
        coordinates=(
            coordinates[0],
            coordinates[1],
            coordinates[2],
            coordinates[3],
            coordinates[4],
            coordinates[5],
            coordinates[6],
        ),
        chart_singular_joint_ids=tuple(singular),
    )


def _joint_violation(
    joint: JointSpec,
    poses: dict[str, Array],
    *,
    reference_length: float,
    universal_axis_convention: UniversalOrder,
) -> JointViolation:
    world_a = _independent_world_attachment(poses[joint.body_a], joint.attachment_a)
    world_b = _independent_world_attachment(poses[joint.body_b], joint.attachment_b)
    raw_translation = float(np.linalg.norm(world_b[:3, 3] - world_a[:3, 3]))
    rotation_a = world_a[:3, :3]
    rotation_b = world_b[:3, :3]
    orientation_margin: float | None = None
    if joint.kind is JointKind.R:
        z_b = rotation_b[:, 2]
        angular = float(
            np.linalg.norm(
                np.asarray(
                    (
                        np.dot(rotation_a[:, 0], z_b),
                        np.dot(rotation_a[:, 1], z_b),
                    ),
                    dtype=float,
                )
            )
        )
        orientation_margin = float(np.dot(rotation_a[:, 2], z_b))
    elif joint.kind is JointKind.U:
        if universal_axis_convention == "xy":
            angular = abs(float(np.dot(rotation_a[:, 0], rotation_b[:, 1])))
        else:
            angular = abs(float(np.dot(rotation_a[:, 1], rotation_b[:, 0])))
    else:
        angular = 0.0
    return JointViolation(
        joint_id=joint.joint_id,
        kind=joint.kind.value,
        raw_translation_error=raw_translation,
        normalized_translation_error=raw_translation / reference_length,
        angular_constraint_error=angular,
        revolute_orientation_margin=orientation_margin,
    )


def _independent_world_attachment(body_pose: Array, attachment: RigidTransform) -> Array:
    """Independent pose composition used only by the body equation path."""

    local_rotation = np.asarray(attachment.rotation, dtype=float)
    local_translation = np.asarray(attachment.translation, dtype=float)
    world = np.eye(4, dtype=float)
    world[:3, :3] = body_pose[:3, :3] @ local_rotation
    world[:3, 3] = body_pose[:3, :3] @ local_translation + body_pose[:3, 3]
    return world


def _transform_matrix(transform: RigidTransform) -> Array:
    matrix = np.eye(4, dtype=float)
    matrix[:3, :3] = np.asarray(transform.rotation, dtype=float)
    matrix[:3, 3] = np.asarray(transform.translation, dtype=float)
    return matrix


def _rigid_transform_from_matrix(matrix: Array) -> RigidTransform:
    rotation = np.asarray(matrix[:3, :3], dtype=float)
    u, _, vh = np.linalg.svd(rotation)
    projected = u @ vh
    if float(np.linalg.det(projected)) < 0.0:
        u[:, -1] *= -1.0
        projected = u @ vh
    rotation_tuple = (
        _tuple3(np.asarray(projected[0, :], dtype=float)),
        _tuple3(np.asarray(projected[1, :], dtype=float)),
        _tuple3(np.asarray(projected[2, :], dtype=float)),
    )
    return RigidTransform(
        rotation=(rotation_tuple[0], rotation_tuple[1], rotation_tuple[2]),
        translation=_tuple3(np.asarray(matrix[:3, 3], dtype=float)),
    )


def _rotation_x(angle: float) -> Array:
    sine, cosine = math.sin(angle), math.cos(angle)
    return np.asarray(
        ((1.0, 0.0, 0.0), (0.0, cosine, -sine), (0.0, sine, cosine)),
        dtype=float,
    )


def _rotation_y(angle: float) -> Array:
    sine, cosine = math.sin(angle), math.cos(angle)
    return np.asarray(
        ((cosine, 0.0, sine), (0.0, 1.0, 0.0), (-sine, 0.0, cosine)),
        dtype=float,
    )


def _rotation_z(angle: float) -> Array:
    sine, cosine = math.sin(angle), math.cos(angle)
    return np.asarray(
        ((cosine, -sine, 0.0), (sine, cosine, 0.0), (0.0, 0.0, 1.0)),
        dtype=float,
    )


def _so3_log(rotation: Array) -> Array:
    matrix = np.asarray(rotation, dtype=float).reshape(3, 3)
    cosine = float(np.clip(0.5 * (np.trace(matrix) - 1.0), -1.0, 1.0))
    angle = math.acos(cosine)
    vee = np.asarray(
        (
            matrix[2, 1] - matrix[1, 2],
            matrix[0, 2] - matrix[2, 0],
            matrix[1, 0] - matrix[0, 1],
        ),
        dtype=float,
    )
    if angle < 1e-9:
        return 0.5 * vee
    if abs(math.sin(angle)) < 1e-8:
        values, vectors = np.linalg.eig(matrix)
        index = int(np.argmin(np.abs(values - 1.0)))
        axis = np.real(vectors[:, index])
        axis /= float(np.linalg.norm(axis))
        return np.asarray(angle * axis, dtype=float)
    return np.asarray(angle * vee / (2.0 * math.sin(angle)), dtype=float)


def _quaternion_from_rotation(rotation: Array) -> Array:
    matrix = np.asarray(rotation, dtype=float).reshape(3, 3)
    trace = float(np.trace(matrix))
    if trace > 0.0:
        scale = math.sqrt(trace + 1.0) * 2.0
        quaternion = np.asarray(
            (
                0.25 * scale,
                (matrix[2, 1] - matrix[1, 2]) / scale,
                (matrix[0, 2] - matrix[2, 0]) / scale,
                (matrix[1, 0] - matrix[0, 1]) / scale,
            ),
            dtype=float,
        )
    else:
        index = int(np.argmax(np.diag(matrix)))
        if index == 0:
            scale = math.sqrt(
                max(0.0, 1.0 + matrix[0, 0] - matrix[1, 1] - matrix[2, 2])
            ) * 2.0
            quaternion = np.asarray(
                (
                    (matrix[2, 1] - matrix[1, 2]) / scale,
                    0.25 * scale,
                    (matrix[0, 1] + matrix[1, 0]) / scale,
                    (matrix[0, 2] + matrix[2, 0]) / scale,
                ),
                dtype=float,
            )
        elif index == 1:
            scale = math.sqrt(
                max(0.0, 1.0 + matrix[1, 1] - matrix[0, 0] - matrix[2, 2])
            ) * 2.0
            quaternion = np.asarray(
                (
                    (matrix[0, 2] - matrix[2, 0]) / scale,
                    (matrix[0, 1] + matrix[1, 0]) / scale,
                    0.25 * scale,
                    (matrix[1, 2] + matrix[2, 1]) / scale,
                ),
                dtype=float,
            )
        else:
            scale = math.sqrt(
                max(0.0, 1.0 + matrix[2, 2] - matrix[0, 0] - matrix[1, 1])
            ) * 2.0
            quaternion = np.asarray(
                (
                    (matrix[1, 0] - matrix[0, 1]) / scale,
                    (matrix[0, 2] + matrix[2, 0]) / scale,
                    (matrix[1, 2] + matrix[2, 1]) / scale,
                    0.25 * scale,
                ),
                dtype=float,
            )
    quaternion /= float(np.linalg.norm(quaternion))
    for value in quaternion:
        if abs(float(value)) > 1e-14:
            if float(value) < 0.0:
                quaternion = -quaternion
            break
    return quaternion


def _rotation_from_quaternion(quaternion: Array) -> Array:
    w, x, y, z = (float(value) for value in quaternion)
    return np.asarray(
        (
            (
                1.0 - 2.0 * (y * y + z * z),
                2.0 * (x * y - z * w),
                2.0 * (x * z + y * w),
            ),
            (
                2.0 * (x * y + z * w),
                1.0 - 2.0 * (x * x + z * z),
                2.0 * (y * z - x * w),
            ),
            (
                2.0 * (x * z - y * w),
                2.0 * (y * z + x * w),
                1.0 - 2.0 * (x * x + y * y),
            ),
        ),
        dtype=float,
    )


def _tuple3(values: Array) -> tuple[float, float, float]:
    array = np.asarray(values, dtype=float).reshape(3)
    return (float(array[0]), float(array[1]), float(array[2]))
