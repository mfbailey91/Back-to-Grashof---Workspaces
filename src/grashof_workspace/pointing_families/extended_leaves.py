"""Fixed-position URSR and URRS source lifts and the regular axial-tool roll."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np

from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry, Vec3

from .leaves import (
    AXIS_TOLERANCE,
    POSITION_TOLERANCE,
    Array,
    LiftAudit,
    VirtualPose,
    _angles,
    _near,
    _rx,
    _ry,
    _rz,
    _vec3,
    _xyz_angles,
    _zyz_angles,
    source_leaf_geometry,
    virtual_pose,
)
from .source import ARCHITECTURES, fk, task_jacobian

ExtendedFamily = Literal["F", "G"]
RANK_TOLERANCE = 1e-8
_G_SEED = (0.0, 0.0, math.atan2(2.0, 1.0), -math.asin(2.0 / 3.0), 0.0)
_G_LENGTHS = (1.0, 0.6, 0.3)
_G_TARGET = (1.7, 0.2, 0.2)


def _native_zyx_angles(rotation: Array, hint: Array) -> Array:
    """Physical F middle-joint angles with a nearby representative at a gimbal pole."""
    cos_y = math.hypot(rotation[0, 0], rotation[1, 0])
    y = math.atan2(-rotation[2, 0], cos_y)
    if cos_y <= AXIS_TOLERANCE:
        z = float(hint[0])
        x_rotation = _ry(-y) @ _rz(-z) @ rotation
        x = math.atan2(x_rotation[2, 1], x_rotation[1, 1])
        return _near(np.array((z, y, x)), hint)
    z = math.atan2(rotation[1, 0], rotation[0, 0])
    x = math.atan2(rotation[2, 1], rotation[2, 2])
    candidates = (
        _near(np.array((z, y, x)), hint),
        _near(np.array((z + math.pi, math.pi - y, x + math.pi)), hint),
    )
    return min(candidates, key=lambda q: float(np.linalg.norm(q - hint)))


def _spherical_slice(family: ExtendedFamily) -> slice:
    return slice(1, 4) if family == "F" else slice(2, 5)


def _spherical_rotation(family: ExtendedFamily, q: Array) -> Array:
    z, y, x = q[_spherical_slice(family)]
    return _rz(z) @ _ry(y) @ (_rx(x) if family == "F" else _rz(x))


def _spherical_seed_frame(family: ExtendedFamily, seed_q: Array) -> Array:
    upstream = _rz(seed_q[0])
    if family == "G":
        upstream = upstream @ _ry(seed_q[1])
    return upstream @ _spherical_rotation(family, seed_q)


@dataclass(frozen=True, slots=True)
class SourceRanks:
    position_rank: int
    task_rank: int
    fixed_section_rank: int
    physical_spherical_rank: int
    position_sigma_min: float
    fixed_section_sigma_min: float
    physical_spherical_sigma_min: float
    fixed_position_pointing_rank: int


@dataclass(frozen=True, slots=True)
class ExtendedFixedPositionParent:
    """Exact source position constraint and virtual tool orientation lift."""

    family: ExtendedFamily
    lengths: Vec3
    target: Vec3

    def __post_init__(self) -> None:
        if self.family not in ("F", "G"):
            raise ValueError("Expected a Family F or G parent")
        a, b, c = _vec3(self.lengths)
        _vec3(self.target)
        if a < 0.0 or b <= 0.0 or c < 0.0:
            raise ValueError("Require a,c >= 0 and b > 0")

    @property
    def kind(self) -> str:
        return ARCHITECTURES[self.family].parent

    @property
    def scale(self) -> float:
        return sum(self.lengths)

    def lift(self, q: Sequence[float] | Array, lam: float | None = None) -> VirtualPose:
        pose = fk(self.family, self.lengths, _angles(q, 5))
        if np.linalg.norm(pose.position - self.target) > self.scale * POSITION_TOLERANCE:
            raise ValueError("Source coordinates do not reach this fixed target")
        return virtual_pose(pose.rotation, lam)

    def ranks(self, q: Sequence[float] | Array, lam: float) -> SourceRanks:
        pose = fk(self.family, self.lengths, _angles(q, 5))
        task = task_jacobian(pose)
        task[:3] /= self.scale
        normal = np.array((-math.sin(lam), math.cos(lam), 0.0))
        section = np.vstack((task[:3], normal @ task[3:]))
        sp = np.linalg.svd(task[:3], compute_uv=False)
        st = np.linalg.svd(task, compute_uv=False)
        ss = np.linalg.svd(section, compute_uv=False)
        sn = np.linalg.svd(pose.axes[_spherical_slice(self.family)], compute_uv=False)
        position_rank = int(np.count_nonzero(sp > RANK_TOLERANCE))
        task_rank = int(np.count_nonzero(st > RANK_TOLERANCE))
        return SourceRanks(
            position_rank,
            task_rank,
            int(np.count_nonzero(ss > RANK_TOLERANCE)),
            int(np.count_nonzero(sn > RANK_TOLERANCE)),
            float(sp[-1]),
            float(ss[-1]),
            float(sn[-1]),
            task_rank - position_rank,
        )

    def position_singular_values(self, q: Sequence[float] | Array) -> Array:
        pose = fk(self.family, self.lengths, _angles(q, 5))
        jp = task_jacobian(pose)[:3] / self.scale
        return np.asarray(np.linalg.svd(jp, compute_uv=False), dtype=float)

    def freeze(self, q: Sequence[float] | Array, lam: float | None = None) -> ExtendedFrozenChild:
        source = _angles(q, 5)
        active = self.lift(source, lam)
        rank = self.ranks(source, active.lam)
        if rank.position_rank != 3 or rank.fixed_section_rank != 4:
            raise ValueError("Position or frozen section is singular in the physical source")
        if rank.physical_spherical_rank != 3:
            raise ValueError("Physical S Euler chain is at rank loss")
        child_kind = ARCHITECTURES[self.family].child
        geometry = source_leaf_geometry(
            self.family,
            self.lengths,
            self.target,
            source,
            active,
            geometry_id=f"pl_abcdfg_{self.family.lower()}_{child_kind.lower()}_source_leaf",
            spherical_frame=_spherical_seed_frame(self.family, source),
        )
        return ExtendedFrozenChild(self, geometry, tuple(float(v) for v in source), active)


@dataclass(frozen=True, slots=True)
class ExtendedFrozenChild:
    """Immutable geometry with relative S chart in the downstream seed frame."""

    parent: ExtendedFixedPositionParent
    geometry: SpatialFourBarGeometry
    seed_q: tuple[float, ...]
    seed_virtual: VirtualPose

    @property
    def problem(self) -> FastLoopProblem:
        return FastLoopProblem(self.geometry)

    def virtual_coordinates(self, x: Sequence[float] | Array) -> VirtualPose:
        angles = _angles(x, 7)
        return VirtualPose(
            self.seed_virtual.lam,
            self.seed_virtual.beta - angles[1],
            self.seed_virtual.alpha - angles[0],
        )

    def coordinates_from_source(self, q: Sequence[float] | Array) -> Array:
        source = _angles(q, 5)
        active = self.parent.lift(source, self.seed_virtual.lam)
        seed = np.asarray(self.seed_q)
        family = self.parent.family
        physical = source - seed
        relative = _spherical_rotation(family, seed).T @ _spherical_rotation(family, source)
        physical[_spherical_slice(family)] = _xyz_angles(relative)
        return np.concatenate((
            (self.seed_virtual.alpha - active.alpha, self.seed_virtual.beta - active.beta),
            physical,
        ))

    def physical_coordinates(
        self, x: Sequence[float] | Array, hint: Sequence[float] | Array | None = None
    ) -> Array:
        coords = _angles(x, 7)[2:]
        seed = np.asarray(self.seed_q)
        reference = seed if hint is None else _angles(hint, 5)
        family = self.parent.family
        slot = _spherical_slice(family)
        x_angle, y_angle, z_angle = coords[slot]
        relative = _rx(x_angle) @ _ry(y_angle) @ _rz(z_angle)
        physical_rot = _spherical_rotation(family, seed) @ relative
        physical = _near(seed + coords, reference)
        native = _native_zyx_angles if family == "F" else _zyz_angles
        physical[slot] = native(physical_rot, reference[slot])
        return physical

    def audit_lift(self, x: Sequence[float] | Array, q: Sequence[float] | Array) -> LiftAudit:
        virtual = self.virtual_coordinates(x)
        actual = fk(self.parent.family, self.parent.lengths, _angles(q, 5))
        return LiftAudit(
            float(np.linalg.norm(actual.position - self.parent.target) / self.parent.scale),
            float(np.linalg.norm(actual.direction - virtual.direction)),
            float(np.linalg.norm(actual.rotation - virtual.tool_rotation)),
        )


def regular_g_leaf() -> ExtendedFrozenChild:
    return ExtendedFixedPositionParent("G", _G_LENGTHS, _G_TARGET).freeze(_G_SEED)


def regular_g_roll_coordinates(s: float) -> Array:
    """Exact closure circuit in the G-REGULAR downstream-seed S chart.

    Physical tool roll Q0 Rx(s) gives virtual orientation Rv0 Rz(s), so tool_a
    decreases by s while the designated tool_b stays fixed.
    """
    return np.array((-s, 0., 0., 0., s, 0., 0.), dtype=float)
