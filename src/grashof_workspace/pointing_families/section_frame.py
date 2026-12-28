"""Oriented section frames for virtual fixed-position closure.

The original closure chart in :mod:`leaves` is a world-meridian chart whose
orientation is encoded by a single longitude.  This module is the additive
generalization: a section owns an immutable, explicitly hashed orthonormal
frame.  A saved child therefore cannot silently reinterpret its virtual
coordinates in a different plane.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray

Array = NDArray[np.float64]
Vec3 = tuple[float, float, float]

FRAME_TOLERANCE = 1e-12
ROTATION_TOLERANCE = 1e-9
FRAME_SCHEMA = "pointing-section-frame-v1"

_X = np.array((1.0, 0.0, 0.0))
_Y = np.array((0.0, 1.0, 0.0))
_Z = np.array((0.0, 0.0, 1.0))


def _ry(angle: float) -> Array:
    cosine, sine = math.cos(angle), math.sin(angle)
    return np.array(((cosine, 0.0, sine), (0.0, 1.0, 0.0), (-sine, 0.0, cosine)))


def _rz(angle: float) -> Array:
    cosine, sine = math.cos(angle), math.sin(angle)
    return np.array(((cosine, -sine, 0.0), (sine, cosine, 0.0), (0.0, 0.0, 1.0)))


_TOOL_AXIS_CONVERSION = _ry(math.pi / 2.0)


def _vector(values: ArrayLike) -> Vec3:
    result = np.asarray(values, dtype=float)
    if result.shape != (3,) or not np.all(np.isfinite(result)):
        raise ValueError("Section-frame axes must be finite three-vectors")
    return float(result[0]), float(result[1]), float(result[2])


@dataclass(frozen=True, slots=True)
class SectionFrame:
    """A right-handed orthonormal basis stored as immutable column vectors."""

    x_axis: Vec3
    y_axis: Vec3
    z_axis: Vec3

    def __post_init__(self) -> None:
        object.__setattr__(self, "x_axis", _vector(self.x_axis))
        object.__setattr__(self, "y_axis", _vector(self.y_axis))
        object.__setattr__(self, "z_axis", _vector(self.z_axis))
        basis = self.matrix
        error = float(np.linalg.norm(basis.T @ basis - np.eye(3), ord=np.inf))
        determinant = float(np.linalg.det(basis))
        if error > FRAME_TOLERANCE or abs(determinant - 1.0) > FRAME_TOLERANCE:
            raise ValueError("Section frame must be right-handed and orthonormal")

    @classmethod
    def from_matrix(cls, matrix: Sequence[Sequence[float]] | Array) -> SectionFrame:
        basis = np.asarray(matrix, dtype=float)
        if basis.shape != (3, 3):
            raise ValueError("Section frame must be a 3-by-3 matrix")
        return cls(_vector(basis[:, 0]), _vector(basis[:, 1]), _vector(basis[:, 2]))

    @classmethod
    def world_meridian(cls, lam: float) -> SectionFrame:
        """Return ``[e_r, e_t, e_z]`` for the legacy longitude ``lam``."""

        if not math.isfinite(lam):
            raise ValueError("Section longitude must be finite")
        return cls.from_matrix(_rz(lam))

    @classmethod
    def family_b_equator(cls) -> SectionFrame:
        """Return the Work05 Family-B frame ``H=[e_y,e_z,e_x]``."""

        return cls.from_matrix(np.column_stack((_Y, _Z, _X)))

    @property
    def matrix(self) -> Array:
        """Return a fresh matrix whose columns are the three frame axes."""

        return np.column_stack((self.x_axis, self.y_axis, self.z_axis))

    @property
    def digest(self) -> str:
        """Canonical SHA-256 identity of the oriented basis.

        Hexadecimal floating-point tokens retain the exact stored binary
        values.  Signed zero is canonicalized because it does not change a
        frame geometrically.
        """

        def token(value: float) -> str:
            return float(0.0 if value == 0.0 else value).hex()

        payload = {
            "axes": [
                [token(value) for value in axis]
                for axis in (
                    self.x_axis,
                    self.y_axis,
                    self.z_axis,
                )
            ],
            "schema": FRAME_SCHEMA,
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    def rotation(self, beta: float, alpha: float) -> Array:
        """Virtual orientation ``F Ry(beta) Rz(alpha)``."""

        if not math.isfinite(beta) or not math.isfinite(alpha):
            raise ValueError("Virtual section angles must be finite")
        return np.asarray(self.matrix @ _ry(beta) @ _rz(alpha), dtype=float)

    def direction(self, beta: float) -> Array:
        """Unit pointing direction in this section."""

        if not math.isfinite(beta):
            raise ValueError("Virtual section angle must be finite")
        return np.asarray(self.matrix @ _ry(beta) @ _Z, dtype=float)

    def tool_rotation(self, beta: float, alpha: float) -> Array:
        """Physical tool frame with local ``+x`` along :meth:`direction`."""

        return np.asarray(self.rotation(beta, alpha) @ _TOOL_AXIS_CONVERSION.T, dtype=float)

    def roundtrip(self, tool_rotation: Sequence[Sequence[float]] | Array) -> FramedVirtualPose:
        """Recover the signed section angles from a physical tool frame."""

        return framed_virtual_pose(tool_rotation, self)


@dataclass(frozen=True, slots=True)
class FramedVirtualPose:
    """Virtual pose whose section identity is an explicit oriented frame."""

    frame: SectionFrame
    beta: float
    alpha: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.beta) or not math.isfinite(self.alpha):
            raise ValueError("Virtual section angles must be finite")

    @property
    def rotation(self) -> Array:
        return self.frame.rotation(self.beta, self.alpha)

    @property
    def tool_rotation(self) -> Array:
        return self.frame.tool_rotation(self.beta, self.alpha)

    @property
    def direction(self) -> Array:
        return self.frame.direction(self.beta)

    @property
    def normal(self) -> Array:
        return np.asarray(self.frame.y_axis, dtype=float)


def framed_virtual_pose(
    tool_rotation: Sequence[Sequence[float]] | Array, frame: SectionFrame
) -> FramedVirtualPose:
    """Lift one physical tool orientation onto an explicitly oriented section."""

    tool = np.asarray(tool_rotation, dtype=float)
    if tool.shape != (3, 3) or not np.all(np.isfinite(tool)):
        raise ValueError("Expected a finite 3-by-3 tool rotation")
    orthogonal_error = float(np.linalg.norm(tool.T @ tool - np.eye(3), ord=np.inf))
    if orthogonal_error > ROTATION_TOLERANCE or abs(float(np.linalg.det(tool)) - 1.0) > (
        ROTATION_TOLERANCE
    ):
        raise ValueError("Expected a proper tool rotation")

    orientation = tool @ _TOOL_AXIS_CONVERSION
    local_direction = frame.matrix.T @ orientation[:, 2]
    if abs(float(local_direction[1])) > ROTATION_TOLERANCE:
        raise ValueError("Source orientation lies off this oriented section")
    beta = math.atan2(float(local_direction[0]), float(local_direction[2]))
    roll = _ry(-beta) @ frame.matrix.T @ orientation
    alpha = math.atan2(float(roll[1, 0]), float(roll[0, 0]))
    result = FramedVirtualPose(frame, beta, alpha)
    if float(np.linalg.norm(result.tool_rotation - tool)) > 2.0 * ROTATION_TOLERANCE:
        raise ValueError("Oriented virtual closure does not recover the source tool frame")
    return result


FAMILY_B_EQUATOR_FRAME = SectionFrame.family_b_equator()
