"""Craig modified-DH forward kinematics in shoulder-frame millimetres."""

from dataclasses import dataclass
from math import cos, radians, sin

import numpy as np

from .model import AXIAL_MM, NOMINAL_TOOL_MM, STOPS_DEG, TWISTS_DEG


def rotation_x(angle):
    c, s = cos(radians(angle)), sin(radians(angle))
    return np.array(((1,0,0),(0,c,-s),(0,s,c)))


def rotation_y(angle):
    c, s = cos(radians(angle)), sin(radians(angle))
    return np.array(((c,0,s),(0,1,0),(-s,0,c)))


def rotation_z(angle):
    c, s = cos(radians(angle)), sin(radians(angle))
    return np.array(((c,-s,0),(s,c,0),(0,0,1)))


def legal(q_deg):
    """No wrap or angular slack in the physical stop decision."""
    return len(q_deg)==len(STOPS_DEG) and all(
        low<=angle<=high for angle,(low,high) in zip(q_deg,STOPS_DEG,strict=True)
    )


@dataclass(frozen=True)
class Forward:
    tip: np.ndarray
    rotation: np.ndarray
    direction: np.ndarray
    joint_axes: np.ndarray
    joint_origins: np.ndarray
    shoulder: np.ndarray
    elbow: np.ndarray
    wrist: np.ndarray

    def jacobian(self):
        """Return tip and unit-axis derivatives per radian at each column."""
        position = np.cross(self.joint_axes,self.tip-self.joint_origins)
        direction = np.cross(self.joint_axes,self.direction)
        return np.concatenate((position,direction),axis=1).T


def forward(q_deg, *, tool_mm=NOMINAL_TOOL_MM, lateral_mm=0, tilt_deg=0,
            base_rotation=None, base_translation=None):
    """Return flange orientation and separately allow a tilted marked axis."""
    q=np.asarray(q_deg,dtype=float)
    if q.shape!=(7,) or not np.all(np.isfinite(q)) or not np.all(np.isfinite((tool_mm,lateral_mm,tilt_deg))):
        raise ValueError("need seven finite ordered joint coordinates and a finite tool transform")
    frame=np.eye(3) if base_rotation is None else np.array(base_rotation,dtype=float)
    origin=np.zeros(3) if base_translation is None else np.array(base_translation,dtype=float)
    if (frame.shape!=(3,3) or origin.shape!=(3,) or not np.all(np.isfinite(origin))
            or not np.allclose(frame@frame.T,np.eye(3),rtol=0,atol=1e-12) or np.linalg.det(frame)<0):
        raise ValueError("base transformation must be proper rigid")
    shoulder = origin.copy()
    joint_axes, joint_origins = [], []
    elbow, wrist = None, None
    for i, (alpha, displacement, angle) in enumerate(zip(TWISTS_DEG,AXIAL_MM,q,strict=True)):
        frame=frame@rotation_x(alpha)
        joint_axes.append(frame[:,2].copy())
        joint_origins.append(origin.copy())
        frame=frame@rotation_z(angle)
        origin=origin+displacement*frame[:,2]
        if i==2:
            elbow=origin.copy()
        if i==4:
            wrist=origin.copy()
    tcp=origin+float(tool_mm)*frame[:,2]+float(lateral_mm)*frame[:,0]
    direction=frame@rotation_y(tilt_deg)[:,2]
    return Forward(tcp,frame,direction,np.asarray(joint_axes),np.asarray(joint_origins),
                   shoulder,elbow,wrist)
