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
    "F": Architecture(("R", "S", "R"), ("z", "z", "y", "x", "y"), (0, 1, 1, 1, 2),
                      "SRSR", "URSR"),
    "G": Architecture(("R", "R", "S"), ("z", "y", "z", "y", "z"), (0, 1, 2, 2, 2),
                      "SRRS", "URRS"),
}

_AXIS_INDEX: Final = {"x": 0, "y": 1, "z": 2}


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
    if axis == "x":
        return np.array([[1., 0., 0.], [0., c, -s], [0., s, c]])
    if axis == "y":
        return np.array([[c, 0., s], [0., 1., 0.], [-s, 0., c]])
    return np.array([[c, -s, 0.], [s, c, 0.], [0., 0., 1.]])


def _validate_lengths(family: str, lengths: Lengths) -> None:
    a, b, c = lengths
    if (not np.isfinite(lengths).all() or b <= 0 or c < 0 or a < 0
            or (a == 0 and family not in ("F", "G"))):
        raise ValueError("Require a,b > 0 and c >= 0, with a = 0 supported for F and G")


def fk(family: str, lengths: Lengths, q: ArrayLike) -> Pose:
    """Evaluate the ordered physical chain with one transform per R joint."""
    spec = ARCHITECTURES[family]
    _validate_lengths(family, lengths)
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
        return self.family in ("B", "C", "F", "G")


def query(family: str, lengths: Lengths, target: ArrayLike) -> Query:
    """Normalize by physical perimeter plus virtual ground length.

    B/C/F/G retain signed height and perpendicular radius. A/D retain only
    task-relevant radius. The resulting descriptor classifies ideal pointing
    capability, while child geometry still needs the original target/frame.
    """
    spec = ARCHITECTURES[family]
    _validate_lengths(family, lengths)
    p = np.asarray(target, dtype=float)
    if p.shape != (3,) or not np.isfinite(p).all():
        raise ValueError("Expected a finite Cartesian target")
    r = float(np.hypot(p[0], p[1]))
    z = float(p[2])
    rho = float(np.hypot(r, z))
    scale = sum(lengths) + rho
    if not np.isfinite(scale):
        raise ValueError("Normalization scale overflow")
    dimensional = (*lengths, r, z) if family in ("B", "C", "F", "G") else (*lengths, rho)
    return Query(family, tuple(x / scale for x in dimensional), scale,
                 float(np.arctan2(p[1], p[0])) if r else 0., spec.axes, spec.slots, rho == 0.)
