"""Space-screw forward kinematics from the KUKA LWR home joint lines."""

from dataclasses import dataclass
from math import cos, radians, sin

import numpy as np
from numpy.typing import NDArray

# The signed joint lines come from the home drawing in Zacharias Figure B.2.
# J3 is marked at the shoulder and J5 at the elbow, along their own axes.
HOME_AXES = (
    (0, 0, 1), (0, -1, 0), (0, 0, 1), (0, 1, 0),
    (0, 0, 1), (0, -1, 0), (0, 0, 1),
)
HOME_ORIGINS_MM = (
    (0, 0, 0), (0, 0, 0), (0, 0, 0), (0, 0, 400),
    (0, 0, 400), (0, 0, 790), (0, 0, 790),
)


@dataclass(frozen=True)
class ScrewPose:
    """World geometry with one origin/direction pair per ordered joint."""

    tip: NDArray[np.float64]
    rotation: NDArray[np.float64]
    direction: NDArray[np.float64]
    joint_axes: NDArray[np.float64]
    joint_origins: NDArray[np.float64]

    @property
    def shoulder(self) -> NDArray[np.float64]:
        return self.joint_origins[0]

    @property
    def elbow(self) -> NDArray[np.float64]:
        return self.joint_origins[3]

    @property
    def wrist(self) -> NDArray[np.float64]:
        return self.joint_origins[5]

    @property
    def position_jacobian(self) -> NDArray[np.float64]:
        """Tip derivatives in millimetres per radian."""
        return np.cross(self.joint_axes, self.tip - self.joint_origins).T

    @property
    def direction_jacobian(self) -> NDArray[np.float64]:
        """Marked unit-direction derivatives per radian."""
        return np.cross(self.joint_axes, self.direction).T

    def jacobian(self) -> NDArray[np.float64]:
        """Stack the tip and marked-direction derivatives in a 6×7 matrix."""
        return np.vstack((self.position_jacobian, self.direction_jacobian))


def _about(axis: NDArray[np.float64], angle: float) -> NDArray[np.float64]:
    x, y, z = axis
    cross = np.array(((0, -z, y), (z, 0, -x), (-y, x, 0)))
    c = cos(angle)
    return c*np.eye(3) + (1-c)*np.outer(axis, axis) + sin(angle)*cross


def forward(q_deg, *, tool_mm=118, lateral_mm=0, tilt_deg=0, base_rotation=None,
            base_translation=None) -> ScrewPose:
    """Evaluate the rigid geometry in degrees and millimetres.

    Physical travel checks belong to the caller. The TCP offset is measured
    along final +Z. A lateral perturbation adds final +X displacement. A
    tilt changes the marked local direction toward +X about +Y, independently
    of the tip and final flange orientation.
    """
    q = np.asarray(q_deg, dtype=float)
    if q.shape != (7,) or not np.isfinite(q).all():
        raise ValueError("screw FK requires seven finite joint angles")
    rotation = np.eye(3) if base_rotation is None else np.asarray(base_rotation, dtype=float).copy()
    origin = np.zeros(3) if base_translation is None else np.asarray(base_translation, dtype=float).copy()
    if (rotation.shape != (3, 3) or not np.isfinite(rotation).all()
            or not np.allclose(rotation.T @ rotation, np.eye(3), atol=5e-13, rtol=0)
            or not np.isclose(np.linalg.det(rotation), 1, atol=5e-13, rtol=0)):
        raise ValueError("base frame requires a proper orthonormal rotation")
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("base frame requires three finite translation coordinates")
    tool = np.asarray((tool_mm, lateral_mm, tilt_deg), dtype=float)
    if tool.shape != (3,) or not np.isfinite(tool).all():
        raise ValueError("tool offset and tilt must be finite scalars")
    axial, lateral, marked_degrees = tool

    axes = np.empty((7, 3))
    origins = np.empty((7, 3))
    for i, (angle, unit, center) in enumerate(zip(np.deg2rad(q), HOME_AXES, HOME_ORIGINS_MM, strict=True)):
        w = np.asarray(unit, dtype=float)
        r = np.asarray(center, dtype=float)
        axes[i] = rotation @ w
        origins[i] = origin + rotation @ r
        step = _about(w, angle)
        origin += rotation @ (r - step @ r)
        rotation = rotation @ step

    tip = origin + rotation @ (lateral, 0, 790 + axial)
    marked = radians(marked_degrees)
    direction = rotation @ (sin(marked), 0, cos(marked))
    return ScrewPose(tip, rotation, direction, axes, origins)
