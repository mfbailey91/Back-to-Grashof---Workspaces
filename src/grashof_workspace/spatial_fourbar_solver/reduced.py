"""Reduced spherical-center equations for USRR, URSR and URRS."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from grashof_workspace.spatial4bar_explorer.geometry import JointKind

from .constraints import (
    Array,
    _so3_log,
    _transform_matrix,
    coordinate_slices,
    joint_motion_rotation,
    reconstruct_body_poses,
)
from .models import JointSpec, SpatialFourBarGeometry


@dataclass(frozen=True, slots=True)
class ReducedLift:
    full_coordinates: tuple[float, float, float, float, float, float, float]
    spherical_joint_id: str
    chart_singular: bool
    orientation_reconstruction_error_rad: float


@dataclass(frozen=True, slots=True)
class ReducedSphericalCenterProblem:
    """Four U/R angles constrained by coincidence of the cut S center."""

    geometry: SpatialFourBarGeometry
    spherical_joint: JointSpec = field(init=False)
    spherical_slice: slice = field(init=False)
    reduced_coordinate_indices: tuple[int, int, int, int] = field(init=False)

    def __post_init__(self) -> None:
        spherical = tuple(joint for joint in self.geometry.joints if joint.kind is JointKind.S)
        if len(spherical) != 1:
            raise ValueError("reduced S-center equations require exactly one spherical joint")
        spherical_joint = spherical[0]
        joint_index = self.geometry.joints.index(spherical_joint)
        spherical_slice = coordinate_slices(self.geometry)[joint_index]
        indices = tuple(
            index
            for index in range(7)
            if not (spherical_slice.start <= index < spherical_slice.stop)
        )
        if len(indices) != 4:
            raise AssertionError(f"expected four reduced coordinates, got {len(indices)}")
        object.__setattr__(self, "spherical_joint", spherical_joint)
        object.__setattr__(self, "spherical_slice", spherical_slice)
        object.__setattr__(
            self,
            "reduced_coordinate_indices",
            (indices[0], indices[1], indices[2], indices[3]),
        )

    @property
    def problem_id(self) -> str:
        return f"sf4_reduced_s_center_{self.geometry.geometry_id}"

    @property
    def ambient_dimension(self) -> int:
        return 4

    @property
    def constraint_dimension(self) -> int:
        return 3

    @property
    def periodic_coordinates(self) -> tuple[bool, ...]:
        return (True, True, True, True)

    def full_coordinates_with_zero_s(self, reduced_coordinates: Array) -> Array:
        reduced = np.asarray(reduced_coordinates, dtype=float).reshape(-1)
        if reduced.shape != (4,):
            raise ValueError(f"expected reduced shape (4,), got {reduced.shape}")
        full = np.zeros(7, dtype=float)
        full[np.asarray(self.reduced_coordinate_indices, dtype=int)] = reduced
        return full

    def residual(self, reduced_coordinates: Array) -> Array:
        full = self.full_coordinates_with_zero_s(reduced_coordinates)
        poses = reconstruct_body_poses(
            self.geometry,
            full,
            cut_joint_id=self.spherical_joint.joint_id,
        )
        pose_by_id = {
            pose.body_id: _transform_matrix(pose.world_from_body) for pose in poses
        }
        world_a = pose_by_id[self.spherical_joint.body_a] @ _transform_matrix(
            self.spherical_joint.attachment_a
        )
        world_b = pose_by_id[self.spherical_joint.body_b] @ _transform_matrix(
            self.spherical_joint.attachment_b
        )
        return np.asarray(
            (world_b[:3, 3] - world_a[:3, 3]) / self.geometry.reference_length,
            dtype=float,
        )

    def jacobian(self, reduced_coordinates: Array, *, step: float = 1e-7) -> Array:
        from .derivatives import central_difference_jacobian

        return central_difference_jacobian(self.residual, reduced_coordinates, step=step)

    def lift(
        self,
        reduced_coordinates: Array,
        *,
        singular_tolerance: float = 1e-8,
    ) -> ReducedLift:
        if singular_tolerance <= 0.0 or not math.isfinite(singular_tolerance):
            raise ValueError("singular_tolerance must be finite and positive")
        full = self.full_coordinates_with_zero_s(reduced_coordinates)
        poses = reconstruct_body_poses(
            self.geometry,
            full,
            cut_joint_id=self.spherical_joint.joint_id,
        )
        pose_by_id = {
            pose.body_id: _transform_matrix(pose.world_from_body) for pose in poses
        }
        world_a = pose_by_id[self.spherical_joint.body_a] @ _transform_matrix(
            self.spherical_joint.attachment_a
        )
        world_b = pose_by_id[self.spherical_joint.body_b] @ _transform_matrix(
            self.spherical_joint.attachment_b
        )
        relative = world_a[:3, :3].T @ world_b[:3, :3]
        alpha, beta, gamma, singular = _decompose_rx_ry_rz(
            relative,
            singular_tolerance=singular_tolerance,
        )
        full[self.spherical_slice] = np.asarray((alpha, beta, gamma), dtype=float)
        reconstructed = joint_motion_rotation(
            JointKind.S,
            np.asarray((alpha, beta, gamma), dtype=float),
        )
        error = float(np.linalg.norm(_so3_log(reconstructed.T @ relative)))
        coordinates = tuple(float(value) for value in full)
        return ReducedLift(
            full_coordinates=(
                coordinates[0],
                coordinates[1],
                coordinates[2],
                coordinates[3],
                coordinates[4],
                coordinates[5],
                coordinates[6],
            ),
            spherical_joint_id=self.spherical_joint.joint_id,
            chart_singular=singular,
            orientation_reconstruction_error_rad=error,
        )


def _decompose_rx_ry_rz(
    rotation: Array,
    *,
    singular_tolerance: float,
) -> tuple[float, float, float, bool]:
    matrix = np.asarray(rotation, dtype=float).reshape(3, 3)
    sine_beta = float(np.clip(matrix[0, 2], -1.0, 1.0))
    beta = math.asin(sine_beta)
    cosine_beta = math.cos(beta)
    singular = abs(cosine_beta) <= singular_tolerance
    if singular:
        alpha = math.atan2(float(matrix[2, 1]), float(matrix[1, 1]))
        gamma = 0.0
    else:
        alpha = math.atan2(float(-matrix[1, 2]), float(matrix[2, 2]))
        gamma = math.atan2(float(-matrix[0, 1]), float(matrix[0, 0]))
    return alpha, beta, gamma, singular
