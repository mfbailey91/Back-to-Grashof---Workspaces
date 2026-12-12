"""Explicit five-revolute source chains in the right-handed world frame.

Lengths are in a common unit, angles are in radians, and the home tool is +x.
The three physical link attachments translate along local +x between joint
groups. The returned axes are the instantaneous positive physical R axes.
"""

from dataclasses import dataclass
from typing import Final, cast

import numpy as np
from numpy.typing import ArrayLike, NDArray

Vector = NDArray[np.float64]
Lengths = tuple[float, float, float]


@dataclass(frozen=True)
class Architecture:
    groups: tuple[str, str, str]
    axes: tuple[str, str, str, str, str]
    slots: tuple[int, int, int, int, int]
    parent: str
    child: str


ARCHITECTURES: Final = {
    "A": Architecture(("U", "R", "U"), ("z", "y", "y", "z", "y"), (0, 0, 1, 2, 2),
                      "SURU", "UURU"),
    "B": Architecture(("R", "U", "U"), ("z", "z", "y", "z", "y"), (0, 1, 1, 2, 2),
                      "SRUU", "URUU"),
    "C": Architecture(("U", "U", "R"), ("z", "y", "z", "y", "y"), (0, 0, 1, 1, 2),
                      "SUUR", "UUUR"),
    "D": Architecture(("S", "R", "R"), ("z", "y", "z", "y", "y"), (0, 0, 0, 1, 2),
                      "SSRR", "USRR"),
}

_AXIS_INDEX: Final = {"y": 1, "z": 2}


@dataclass(frozen=True)
class Pose:
    centers: Vector
    axes: Vector
    axis_points: Vector
    rotation: Vector

    @property
    def position(self) -> Vector:
        return cast(Vector, self.centers[-1])

    @property
    def direction(self) -> Vector:
        return self.rotation[:, 0]


def _rotation(axis: str, angle: float) -> Vector:
    c, s = np.cos(angle), np.sin(angle)
    if axis == "y":
        return np.array([[c, 0., s], [0., 1., 0.], [-s, 0., c]])
    return np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])


def fk(family: str, lengths: Lengths, q: ArrayLike) -> Pose:
    """Evaluate the ordered physical chain with one transform per R joint."""
    spec = ARCHITECTURES[family]
    a, b, c = lengths
    if not np.isfinite(lengths).all() or min(a, b) <= 0 or c < 0:
        raise ValueError("Require finite positive proximal lengths and nonnegative tool offset")
    angles = np.asarray(q, dtype=float)
    if angles.shape != (5,) or not np.isfinite(angles).all():
        raise ValueError("Expected five finite physical angles")
    position = np.zeros(3)
    rotation = np.eye(3)
    centers, axes, axis_points = [position], [], []
    joint = 0
    for slot, length in enumerate(lengths):
        while joint < 5 and spec.slots[joint] == slot:
            axis = spec.axes[joint]
            axes.append(rotation[:, _AXIS_INDEX[axis]])
            axis_points.append(position)
            rotation = rotation @ _rotation(axis, angles[joint])
            joint += 1
        position = position + length * rotation[:, 0]
        centers.append(position)
    return Pose(np.stack(centers), np.stack(axes), np.stack(axis_points), rotation)


def task_jacobian(pose: Pose) -> Vector:
    """Stack d(position)/dq and d(unit tool direction)/dq, in world coordinates."""
    linear = np.cross(pose.axes, pose.position - pose.axis_points)
    angular = np.cross(pose.axes, pose.direction)
    return np.asarray(np.concatenate((linear.T, angular.T)), dtype=np.float64)


@dataclass(frozen=True)
class Query:
    family: str
    coordinates: tuple[float, ...]
    scale: float
    azimuth: float
    axis_signature: tuple[str, ...]
    joint_center_slots: tuple[int, ...]
    ground_zero: bool

    @property
    def meridional(self) -> bool:
        return self.family in ("B", "C")


def query(family: str, lengths: Lengths, target: ArrayLike) -> Query:
    """Normalize by physical perimeter plus virtual ground length.

    B/C retain signed height and perpendicular radius. A/D retain only
    task-relevant radius. The resulting descriptor classifies ideal pointing
    capability, while child geometry still needs the original target/frame.
    """
    spec = ARCHITECTURES[family]
    a, b, c = lengths
    if not np.isfinite(lengths).all() or min(a, b) <= 0 or c < 0:
        raise ValueError("Require finite positive proximal lengths and nonnegative tool offset")
    p = np.asarray(target, dtype=float)
    if p.shape != (3,) or not np.isfinite(p).all():
        raise ValueError("Expected a finite Cartesian target")
    r = float(np.hypot(p[0], p[1]))
    z = float(p[2])
    rho = float(np.hypot(r, z))
    scale = a + b + c + rho
    if not np.isfinite(scale):
        raise ValueError("Normalization scale overflow")
    dimensional = (*lengths, r, z) if family in ("B", "C") else (*lengths, rho)
    return Query(family, tuple(x / scale for x in dimensional), scale,
                 float(np.arctan2(p[1], p[0])) if r else 0., spec.axes, spec.slots, rho == 0.)
