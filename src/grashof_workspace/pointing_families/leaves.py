"""Fixed-position closure and source-derived SF4 children for B, C and D."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.models import (
    BodySpec,
    DesignatedAxisName,
    DesignatedAxisSpec,
    JointSpec,
    RigidTransform,
    SpatialFourBarGeometry,
    Vec3,
)
from grashof_workspace.spatial_fourbar_solver.registry import (
    coordinate_specs_for_joint,
    definition_for,
)

from .section_frame import FramedVirtualPose, SectionFrame, framed_virtual_pose
from .source import ARCHITECTURES, fk

Array = NDArray[np.float64]
Family = Literal["B", "C", "D"]
AXIS_TOLERANCE = 1e-12
POSITION_TOLERANCE = 1e-9
ROTATION_TOLERANCE = 1e-9
CHILD_KINDS = {
    family: OrderedFamily(ARCHITECTURES[family].child) for family in ("B", "C", "D")
}
_X = np.array((1.0, 0.0, 0.0))
_Y = np.array((0.0, 1.0, 0.0))
_Z = np.array((0.0, 0.0, 1.0))


def _vec3(values: Sequence[float] | Array) -> Vec3:
    x, y, z = (float(value) for value in values)
    if not all(math.isfinite(value) for value in (x, y, z)):
        raise ValueError("Expected finite three-dimensional coordinates")
    return x, y, z


def _angles(values: Sequence[float] | Array, count: int) -> Array:
    result = np.asarray(values, dtype=float)
    if result.shape != (count,) or not np.all(np.isfinite(result)):
        raise ValueError(f"Expected {count} finite angles")
    return result


def _rx(angle: float) -> Array:
    c, s = math.cos(angle), math.sin(angle)
    return np.array(((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c)))


def _ry(angle: float) -> Array:
    c, s = math.cos(angle), math.sin(angle)
    return np.array(((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)))


def _rz(angle: float) -> Array:
    c, s = math.cos(angle), math.sin(angle)
    return np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))


_TOOL_AXIS_CONVERSION = _ry(math.pi / 2.0)


def _shoulder_rotation(q: Array) -> Array:
    return _rz(q[0]) @ _ry(q[1]) @ _rz(q[2])


def _xyz_angles(rotation: Array) -> Array:
    cos_y = math.hypot(rotation[0, 0], rotation[0, 1])
    y = math.atan2(rotation[0, 2], cos_y)
    if cos_y <= AXIS_TOLERANCE:
        return np.array((math.atan2(rotation[2, 1], rotation[1, 1]), y, 0.0))
    return np.array(
        (
            math.atan2(-rotation[1, 2], rotation[2, 2]),
            y,
            math.atan2(-rotation[0, 1], rotation[0, 0]),
        )
    )


def _near(angles: Array, hint: Array) -> Array:
    return np.asarray(hint + (angles - hint + math.pi) % math.tau - math.pi, dtype=float)


def _zyz_angles(rotation: Array, hint: Array) -> Array:
    """Lift a D shoulder orientation, with equivalent Euler sheets near the hint."""
    sin_y = math.hypot(rotation[0, 2], rotation[1, 2])
    y = math.atan2(sin_y, rotation[2, 2])
    if sin_y <= AXIS_TOLERANCE:
        x = float(hint[0])
        z_rotation = _ry(-y) @ _rz(-x) @ rotation
        z = math.atan2(z_rotation[1, 0], z_rotation[0, 0])
        return _near(np.array((x, y, z)), hint)
    x = math.atan2(rotation[1, 2], rotation[0, 2])
    z = math.atan2(rotation[2, 1], -rotation[2, 0])
    candidates = (
        _near(np.array((x, y, z)), hint),
        _near(np.array((x + math.pi, -y, z + math.pi)), hint),
    )
    return min(candidates, key=lambda angles: float(np.linalg.norm(angles - hint)))


@dataclass(frozen=True, slots=True)
class VirtualPose:
    lam: float
    beta: float
    alpha: float

    @property
    def rotation(self) -> Array:
        """Virtual orientation with local +z along physical tool +x."""
        return _rz(self.lam) @ _ry(self.beta) @ _rz(self.alpha)

    @property
    def tool_rotation(self) -> Array:
        return self.rotation @ _TOOL_AXIS_CONVERSION.T

    @property
    def direction(self) -> Array:
        return np.asarray(_rz(self.lam) @ _ry(self.beta) @ _Z, dtype=float)

    @property
    def normal(self) -> Array:
        """Fixed normal of the legacy world-meridian section."""

        return np.asarray(_rz(self.lam) @ _Y, dtype=float)


def virtual_pose(tool_rotation: Array, lam: float | None = None) -> VirtualPose:
    """Lift one SO(3) orientation, optionally on a prescribed meridional leaf."""
    orientation = tool_rotation @ _TOOL_AXIS_CONVERSION
    direction = orientation[:, 2]
    if lam is None:
        lam = (
            0.0
            if math.hypot(direction[0], direction[1]) <= AXIS_TOLERANCE
            else math.atan2(direction[1], direction[0])
        )
    if not math.isfinite(lam):
        raise ValueError("Frozen virtual lambda must be finite")
    # Express the source d in the frozen meridional frame. Signed beta covers
    # both semicircles, and alpha recovers spin even at the two pointing poles.
    local = _rz(-lam) @ direction
    if abs(local[1]) > ROTATION_TOLERANCE:
        raise ValueError("Source orientation lies off this fixed-lambda section")
    beta = math.atan2(local[0], local[2])
    roll = _ry(-beta) @ _rz(-lam) @ orientation
    alpha = math.atan2(roll[1, 0], roll[0, 0])
    result = VirtualPose(lam, beta, alpha)
    if float(np.linalg.norm(result.tool_rotation - tool_rotation)) > 2 * ROTATION_TOLERANCE:
        raise ValueError("Virtual closure rotation does not recover the source tool frame")
    return result


@dataclass(frozen=True, slots=True)
class FixedPositionParent:
    family: Family
    lengths: Vec3
    target: Vec3

    def __post_init__(self) -> None:
        if self.family not in CHILD_KINDS:
            raise ValueError("Expected a Family B, C or D parent")
        a, b, c = _vec3(self.lengths)
        _vec3(self.target)
        if min(a, b) <= 0.0 or c < 0.0:
            raise ValueError("Require positive a,b and nonnegative c")

    @property
    def kind(self) -> str:
        return ARCHITECTURES[self.family].parent

    @property
    def scale(self) -> float:
        return sum(self.lengths)

    def lift(self, q: Sequence[float] | Array, lam: float | None = None) -> VirtualPose:
        state = fk(self.family, self.lengths, _angles(q, 5))
        if np.linalg.norm(state.position - self.target) > self.scale * POSITION_TOLERANCE:
            raise ValueError("Source coordinates do not reach this fixed target")
        return virtual_pose(state.rotation, lam)

    def lift_in_frame(
        self, q: Sequence[float] | Array, frame: SectionFrame
    ) -> FramedVirtualPose:
        """Lift source coordinates onto a named oriented section."""

        state = fk(self.family, self.lengths, _angles(q, 5))
        if np.linalg.norm(state.position - self.target) > self.scale * POSITION_TOLERANCE:
            raise ValueError("Source coordinates do not reach this fixed target")
        return framed_virtual_pose(state.rotation, frame)

    def position_singular_values(self, q: Sequence[float] | Array) -> Array:
        state = fk(self.family, self.lengths, _angles(q, 5))
        jacobian = np.cross(state.axes, state.position - state.axis_points).T / self.scale
        return np.asarray(np.linalg.svd(jacobian, compute_uv=False), dtype=float)

    def freeze(self, q: Sequence[float] | Array, lam: float | None = None) -> FrozenChild:
        source = _angles(q, 5)
        return _freeze(self, source, self.lift(source, lam))

    def freeze_in_frame(
        self, q: Sequence[float] | Array, frame: SectionFrame
    ) -> FrozenChild:
        """Freeze a new child whose geometry identity binds the section frame."""

        source = _angles(q, 5)
        return _freeze_in_frame(self, source, self.lift_in_frame(source, frame))


@dataclass(frozen=True, slots=True)
class LiftAudit:
    normalized_position_error: float
    pointing_error: float
    rotation_matrix_error: float


@dataclass(frozen=True, slots=True)
class FrozenChild:
    """Immutable SF4 geometry plus its external source lift and observation map."""

    parent: FixedPositionParent
    geometry: SpatialFourBarGeometry
    seed_q: tuple[float, ...]
    seed_virtual: VirtualPose | FramedVirtualPose

    @property
    def problem(self) -> FastLoopProblem:
        return FastLoopProblem(self.geometry)

    def virtual_coordinates(
        self, x: Sequence[float] | Array
    ) -> VirtualPose | FramedVirtualPose:
        angles = _angles(x, 7)
        if isinstance(self.seed_virtual, FramedVirtualPose):
            return FramedVirtualPose(
                self.seed_virtual.frame,
                self.seed_virtual.beta - angles[1],
                self.seed_virtual.alpha - angles[0],
            )
        return VirtualPose(
            self.seed_virtual.lam,
            self.seed_virtual.beta - angles[1],
            self.seed_virtual.alpha - angles[0],
        )

    def coordinates_from_source(self, q: Sequence[float] | Array) -> Array:
        source = _angles(q, 5)
        if isinstance(self.seed_virtual, FramedVirtualPose):
            virtual: VirtualPose | FramedVirtualPose = self.parent.lift_in_frame(
                source, self.seed_virtual.frame
            )
        else:
            virtual = self.parent.lift(source, self.seed_virtual.lam)
        reference_q = np.asarray(self.seed_q)
        physical = source - reference_q
        if self.parent.family == "D":
            physical[:3] = _xyz_angles(
                _shoulder_rotation(source) @ _shoulder_rotation(reference_q).T
            )
        return np.concatenate(
            (
                (self.seed_virtual.alpha - virtual.alpha, self.seed_virtual.beta - virtual.beta),
                physical,
            )
        )

    def physical_coordinates(
        self, x: Sequence[float] | Array, hint: Sequence[float] | Array | None = None
    ) -> Array:
        coordinates = _angles(x, 7)
        seed = np.asarray(self.seed_q)
        physical = seed + coordinates[2:]
        if self.parent.family == "D":
            d = coordinates[2:5]
            shoulder = _rx(d[0]) @ _ry(d[1]) @ _rz(d[2]) @ _shoulder_rotation(seed)
            hint_q = seed if hint is None else _angles(hint, 5)
            physical[:3] = _zyz_angles(shoulder, hint_q[:3])
        return physical

    def audit_lift(self, x: Sequence[float] | Array, q: Sequence[float] | Array) -> LiftAudit:
        virtual = self.virtual_coordinates(x)
        state = fk(self.parent.family, self.parent.lengths, _angles(q, 5))
        return LiftAudit(
            float(np.linalg.norm(state.position - self.parent.target) / self.parent.scale),
            float(np.linalg.norm(state.direction - virtual.direction)),
            float(np.linalg.norm(state.rotation - virtual.tool_rotation)),
        )


def _joint_frame(kind: JointKind, axes: Array) -> Array:
    if kind is JointKind.S:
        # Local XYZ orientation chart of the full spherical joint in world
        # coordinates at the seed. Physical shoulder remains source ZYZ.
        return np.eye(3, dtype=float)
    if kind is JointKind.U:
        x, y = axes[0], axes[1]
        if abs(float(np.dot(x, y))) > AXIS_TOLERANCE:
            raise ValueError("Expected orthogonal axes in source U joint")
        return np.column_stack((x, y, np.cross(x, y)))
    z = axes[0]
    reference = min((_X, _Y, _Z), key=lambda axis: abs(float(np.dot(axis, z))))
    x = np.cross(reference, z)
    x /= np.linalg.norm(x)
    return np.column_stack((x, np.cross(z, x), z))


def _rigid_attachment(frame: Array, point: Array) -> RigidTransform:
    return RigidTransform((_vec3(frame[0]), _vec3(frame[1]), _vec3(frame[2])), _vec3(point))


def _freeze(parent: FixedPositionParent, q: Array, virtual: VirtualPose) -> FrozenChild:
    geometry = source_leaf_geometry(
        parent.family, parent.lengths, parent.target, q, virtual,
        geometry_id=f"pl_abcd_{parent.family.lower()}_source_leaf",
    )
    return FrozenChild(parent, geometry, tuple(float(value) for value in q), virtual)


def _freeze_in_frame(
    parent: FixedPositionParent, q: Array, virtual: FramedVirtualPose
) -> FrozenChild:
    geometry = source_leaf_geometry(
        parent.family,
        parent.lengths,
        parent.target,
        q,
        virtual,
        geometry_id=(
            f"pl_abcd_{parent.family.lower()}_source_leaf_frame_{virtual.frame.digest}"
        ),
    )
    return FrozenChild(parent, geometry, tuple(float(value) for value in q), virtual)


def source_leaf_geometry(
    family: str,
    lengths: Vec3,
    target: Vec3,
    q: Array,
    virtual: VirtualPose | FramedVirtualPose,
    *,
    geometry_id: str,
    spherical_frame: Array | None = None,
) -> SpatialFourBarGeometry:
    """Build body-local SF4 joints at a verified source witness.

    The optional spherical frame is the world orientation of the solver chart
    in the seed pose. It changes the orientation coordinates, never the S
    joint's center or its allowed relative rotations.
    """
    state = fk(family, lengths, q)
    definition = definition_for(ARCHITECTURES[family].child)
    points = [np.asarray(target)]
    axes = [np.array((virtual.direction, virtual.normal))]
    architecture = ARCHITECTURES[family]
    for slot in range(len(architecture.groups)):
        indices = [index for index, source_slot in enumerate(architecture.slots) if source_slot == slot]
        center = state.axis_points[indices[0]]
        if np.max(np.abs(state.axis_points[indices] - center)) > sum(lengths) * AXIS_TOLERANCE:
            raise ValueError("Physical source group does not share a joint center")
        points.append(center)
        axes.append(state.axes[indices])

    # Traverse tool -> fixed ground through the reversed virtual joint, then
    # follow proximal -> distal through the three physical groups. Each body
    # uses its seed world frame as a coordinate gauge; the relative transforms
    # are identity at the independent source witness, not wherever traced.
    joints: list[JointSpec] = []
    body_lengths: list[float] = []
    for index, kind in enumerate(definition.joint_kinds):
        center = points[index]
        frame = (
            spherical_frame if kind is JointKind.S and spherical_frame is not None
            else _joint_frame(kind, axes[index])
        )
        attachment = _rigid_attachment(frame, center)
        joints.append(
            JointSpec(
                joint_id=f"J{index}",
                name=f"{kind.value}_{'v_reversed' if not index else index}",
                kind=kind,
                body_a=f"B{(index - 1) % 4}",
                body_b=f"B{index}",
                attachment_a=attachment,
                attachment_b=attachment,
                coordinates=coordinate_specs_for_joint(kind, index),
                standalone_role=definition.standalone_roles[index],
                registry_correspondence=definition.registry_correspondence[index],
            )
        )
        body_lengths.append(float(np.linalg.norm(center - points[(index + 1) % 4])))

    body_names = ("fixed virtual ground", "upper arm", "forearm", "terminal link")
    bodies = tuple(
        BodySpec(f"B{index}", name, length <= 1e-12)
        for index, (name, length) in enumerate(zip(body_names, body_lengths, strict=True))
    )
    designated = (
        DesignatedAxisSpec(DesignatedAxisName.A, "J0", "tool_a", 0, -1),
        DesignatedAxisSpec(DesignatedAxisName.B, "J0", "tool_b", 1, -1),
    )
    return SpatialFourBarGeometry(
        geometry_id=geometry_id,
        family=definition.family,
        bodies=(bodies[0], bodies[1], bodies[2], bodies[3]),
        joints=(joints[0], joints[1], joints[2], joints[3]),
        ground_body_id="B0",
        designated_joint_id="J0",
        designated_axes=designated,
        reference_length=sum(body_lengths) / 4.0,
        length_unit="source_length",
    )
