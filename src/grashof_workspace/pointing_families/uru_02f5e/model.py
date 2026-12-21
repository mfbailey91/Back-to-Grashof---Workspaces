"""Compare project FK, an independent R-chain, and serialized glTF articulation."""
from fractions import Fraction as Q
from hashlib import sha256
import json
from math import cos, radians, sin
from pathlib import Path
from struct import unpack_from

import numpy as np

from ..source import fk
from .registry import AXES, REST, choose_pose, legal, stop_components


def axis_rotation(axis, angle):
    angle=radians(float(angle))
    c,s=cos(angle),sin(angle)
    if axis=="X":
        return np.array([[1,0,0],[0,c,-s],[0,s,c]])
    if axis=="Y":
        return np.array([[c,0,s],[0,1,0],[-s,0,c]])
    if axis=="Z":
        return np.array([[c,-s,0],[s,c,0],[0,0,1]])
    raise ValueError("unexpected local joint axis")


def quaternion_rotation(qx,qy,qz,qw):
    v=np.array((qx,qy,qz))
    skew=np.array([[0,-qz,qy],[qz,0,-qx],[-qy,qx,0]])
    return np.eye(3)+2*(qw*skew+skew@skew)


def solve_chain(abc, angles, translations=None, rotations=None):
    a,b,c=map(lambda v:float(Q(v)),abc)
    ordinary=((0,0,0),(0,0,0),(a,0,0),(b,0,0),(0,0,0),(c,0,0))
    shifts=ordinary if translations is None else translations
    r=np.eye(3)
    origin=np.zeros(3)
    pivots=[]
    for i,(axis,angle,translation) in enumerate(zip(AXES,angles,shifts,strict=True)):
        origin=origin+r@translation
        pivots.append(origin)
        r=r@(axis_rotation(axis,angle) if rotations is None else rotations[i])
    return np.array(pivots),r[:,0]


def read_model(path,abc):
    raw=Path(path).read_bytes()
    magic,version,length,json_length,json_type=unpack_from("<5I",raw)
    if (magic,version,length,json_type)!=(0x46546c67,2,len(raw),0x4e4f534a):
        raise ValueError("invalid articulated GLB header")
    data=json.loads(raw[20:20+json_length])
    right=20+json_length
    size,binary_type=unpack_from("<2I",raw,right)
    if binary_type!=0x004e4942 or right+8+size!=len(raw) or data["buffers"][0]["byteLength"]>size:
        raise ValueError("invalid articulated GLB binary buffer")
    nodes=data["nodes"]
    top=data["scenes"][data["scene"]]["nodes"]
    if len(top)!=1:
        raise ValueError("ambiguous glTF shoulder root")
    root=nodes[top[0]]
    if not np.allclose(quaternion_rotation(*root["rotation"]),axis_rotation("X",-90),atol=1e-12,rtol=0):
        raise ValueError("wrong Z-up conversion")
    if not np.allclose(list(map(lambda v:float(Q(v)),root["extras"]["abc"])),
                       list(map(lambda v:float(Q(v)),abc)),atol=1e-14,rtol=0):
        raise ValueError("model physical lengths differ")
    joint_roster=[next((i for i,node in enumerate(nodes) if node["name"]==f"J{j}"),-1) for j in range(1,7)]
    if any(index<0 for index in joint_roster):
        raise ValueError("incomplete serialized six-axis joint roster")
    for current,child in zip([root]+[nodes[i] for i in joint_roster[:-1]],joint_roster,strict=True):
        if child not in current["children"]:
            raise ValueError("serialized joint order changed")
    joints=[nodes[index] for index in joint_roster]
    if [joint["extras"]["axis"] for joint in joints]!=list(AXES):
        raise ValueError("serialized joint axes differ")
    a,b,c=map(lambda v:float(Q(v)),abc)
    shifts=[joint["translation"] for joint in joints]
    if not np.allclose(shifts,((0,0,0),(0,0,0),(a,0,0),(b,0,0),(0,0,0),(c,0,0)),atol=1e-14,rtol=0):
        raise ValueError("serialized joint locations differ")
    rotations=[quaternion_rotation(*joint["rotation"]) for joint in joints]
    if any(not np.allclose(r,axis_rotation(axis,q),atol=1e-13,rtol=0)
           for r,axis,q in zip(rotations,AXES,REST,strict=True)):
        raise ValueError("serialized initial local rotation differs")
    return shifts,root["rotation"],sha256(raw).hexdigest()


def pose_receipt(physical, angles, serialized=None):
    lengths=physical["abc"]
    limits=physical["stops_deg"]
    if not legal(limits,angles):
        raise ValueError("joint pose exceeds a closed physical stop component")
    xyz,heading=solve_chain(lengths,angles)
    reference=fk("A",tuple(float(Q(v)) for v in lengths),np.deg2rad(angles[:5]))
    centers=np.vstack((reference.axis_points,reference.position))
    compared=[(xyz,heading)]
    if serialized:
        translations, root_quat, _=serialized
        # Import in Y-up, set absolute local quaternions, then return to the shoulder frame.
        quat=[]
        for axis,q in zip(AXES,angles,strict=True):
            v=[0.,0.,0.,cos(radians(q)/2)]
            v["XYZ".index(axis)]=sin(radians(q)/2)
            quat.append(quaternion_rotation(*v))
        local,directed=solve_chain(lengths,angles,translations,quat)
        to_y=quaternion_rotation(*root_quat)
        from_y=axis_rotation("X",90)
        compared.append((local@to_y.T@from_y.T,from_y@to_y@directed))
    pivot=max(float(np.linalg.norm(points-centers,axis=1).max()) for points,_ in compared)
    error=max(float(np.linalg.norm(direction-reference.direction)) for _,direction in compared)
    if max(pivot,error)>1e-6:
        raise ValueError("model pose or pointing axis failed source FK readback")
    margins=[min(float(Q(q)-Q(lo)),float(Q(hi)-Q(q))) for q, stop in zip(angles,limits,strict=True)
             for lo,hi in stop_components(stop) if Q(lo)<=Q(q)<=Q(hi)]
    return {"q_deg":list(angles),"pivots":xyz.tolist(),"tool_axis":heading.tolist(),"tip":xyz[-1].tolist(),
            "pivot_error":pivot,"tool_error":error,"stop_margin_deg":margins}


def registry_models(registry, models):
    assets={arm:read_model(models/(arm+".glb"),entry["abc"]) for arm,entry in registry["arms"].items()}
    rows={}
    for member in registry["members"]:
        limits=member["physical"]["stops_deg"]
        reference=choose_pose(limits)
        displaced=(7,-56,130,29,-44,37)
        angles=(reference,tuple(-v for v in reference),displaced,tuple(-v for v in displaced))
        rows[member["case"]]=[pose_receipt(member["physical"],q,assets[member["arm"]]) for q in angles]
    return {"schema":"uru.02f5e.model-readback.v1","rows":rows,
            "models":{arm:value[2] for arm,value in assets.items()}}
