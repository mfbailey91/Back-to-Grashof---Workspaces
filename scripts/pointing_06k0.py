#!/usr/bin/env python3
"""Admit the sourced KUKA geometry using two independent forward models."""

import argparse
import json
from itertools import product
from math import degrees
from pathlib import Path
from random import Random

import numpy as np

from grashof_workspace.pointing_families.lwr06k import mdh, model, screws
from grashof_workspace.pointing_families.uru_02g2 import records

STAGE = "06K.0"
SEED = 6030015
COUNT = 4096
POSE_TOL_MM = 1e-8
DIRECTION_TOL = 1e-10


def state_difference(a, b):
    if not (np.isfinite(a.tip).all() and np.isfinite(b.tip).all()):
        raise ValueError("nonfinite modified or screw forward pose")
    joint_displacement = a.joint_origins-b.joint_origins
    line_distance = np.linalg.norm(np.cross(joint_displacement,a.joint_axes),axis=1)
    return np.array((
        np.linalg.norm(a.tip-b.tip),
        np.linalg.norm(a.direction-b.direction),
        np.max(np.abs(a.rotation-b.rotation)),
        np.max(np.linalg.norm(a.joint_axes-b.joint_axes,axis=1)),
        np.max(line_distance),
        np.max(np.abs(a.jacobian()[:3]-b.jacobian()[:3])),
        np.max(np.abs(a.jacobian()[3:]-b.jacobian()[3:])),
        np.max(np.abs(a.rotation.T@a.rotation-np.eye(3))),
    ))


def authored_configurations():
    zero = [0]*7
    yield "home", zero
    for joint,side in product(range(7),(-1,1)):
        q = zero.copy()
        q[joint] = side*37
        yield f"J{joint+1}-motion-{side}",q
        q = zero.copy()
        q[joint] = model.STOPS_DEG[joint][int(side>0)]
        yield f"J{joint+1}-stop-{side}",q
    yield "straight-elbow", [71,-33,74,0,-153,-40,112]
    yield "unbent-wrist", [-86,-47,155,105,-60,0,111]
    yield "straight-elbow-and-wrist", [69,-56,-158,0,169,0,-156]
    yield "combined-closed-stops", [bounds[i%2] for i,bounds in enumerate(model.STOPS_DEG)]


def sample_states():
    random = Random(SEED)
    admitted = attempts = 0
    while admitted < COUNT:
        attempts += 1
        q = [random.uniform(lo,hi) for lo,hi in model.STOPS_DEG]
        if abs(q[3])<=.05 or abs(q[5])<=.05:
            continue
        admitted += 1
        yield attempts,q


def numerical_jacobian(state, q, **tool):
    step = 1e-6
    def reading(q_point):
        pose = mdh.forward(q_point,**tool)
        return np.concatenate((pose.tip,pose.direction))
    measured = []
    for i in range(7):
        offset = np.zeros(7)
        offset[i] = degrees(step)
        measured.append((reading(q+offset)-reading(q-offset))/(2*step))
    return float(np.max(np.abs(np.asarray(measured).T-state.jacobian())))


def invariance():
    q = np.array([71.,-33.,74.,92.,-153.,-40.,0.])
    reference = mdh.forward(q)
    moved = q.copy()
    moved[-1] = model.STOPS_DEG[-1][1]
    ends = q.copy()
    ends[-1] = model.STOPS_DEG[-1][0]
    roll, roll_left = mdh.forward(moved),mdh.forward(ends)
    if np.linalg.norm(roll.tip-roll_left.tip)>POSE_TOL_MM or np.linalg.norm(roll.direction-roll_left.direction)>DIRECTION_TOL:
        raise ValueError("nominal terminal rotation changed the pointing task")
    cases = {}
    for name, controls in (("inline",{}),("lateral_only",{"lateral_mm":2}),("tilt_only",{"tilt_deg":9})):
        a,b = mdh.forward(q,**controls),mdh.forward(moved,**controls)
        witness = screws.forward(q,**controls)
        delta = state_difference(a,witness)
        if delta[0]>POSE_TOL_MM or delta[1]>DIRECTION_TOL:
            raise ValueError("negative-control tool geometry differs in its independent model")
        point = float(np.linalg.norm(b.tip-a.tip))
        axis = float(np.linalg.norm(b.direction-a.direction))
        tip_column = float(np.linalg.norm(a.jacobian()[:3,-1]))
        axis_column = float(np.linalg.norm(a.jacobian()[3:,-1]))
        cases[name] = {"tcp_change_mm":point,"axis_chord_change":axis,
                       "tcp_j7_column_mm_per_rad":tip_column,"direction_j7_column_per_rad":axis_column,
                       "max_jacobian_fd_error":numerical_jacobian(a,q,**controls)}
    if (cases["lateral_only"]["tcp_change_mm"]<=1 or cases["lateral_only"]["axis_chord_change"]>DIRECTION_TOL
            or cases["tilt_only"]["tcp_change_mm"]>POSE_TOL_MM or cases["tilt_only"]["axis_chord_change"]<=.1
            or np.linalg.norm(reference.rotation-roll.rotation)<=1):
        raise ValueError("independent lateral and tilt controls failed to discriminate axial pointing from roll")
    return cases


def evidence(parent_sha, primary_sha):
    metrics = np.zeros(8)
    transformed = np.zeros(8)
    worst = 0.
    pose_rows = []
    def compare(q, **options):
        if not mdh.legal(q):
            raise ValueError("out-of-stop trial in the admitted roster")
        return mdh.forward(q,**options),screws.forward(q,**options)
    for name,q in authored_configurations():
        state, reference = compare(q)
        metrics = np.maximum(metrics,state_difference(state,reference))
        pose_rows.append({"id":name,"q_deg":q,"tip_mm":state.tip.tolist(),"direction":state.direction.tolist(),
                          "axes":state.joint_axes.tolist(),"axis_origins_mm":state.joint_origins.tolist(),
                          "jacobian":state.jacobian().tolist()})
    for attempts,q in sample_states():
        state,reference = compare(q)
        metrics = np.maximum(metrics,state_difference(state,reference))
        worst = max(worst,float(np.max(np.abs(state.jacobian()[:,-1]))))
    for prefix in (0,37,-170,170):
        q = [prefix,-47,155,105,-60,52,111]
        base_r = mdh.rotation_z(31)@mdh.rotation_x(-23)
        base_t = np.array([61.,-72.,209.])
        state, reference = compare(q,base_rotation=base_r,base_translation=base_t)
        transformed = np.maximum(transformed,state_difference(state,reference))
        expected = mdh.rotation_z(prefix)
        zero = mdh.forward([0,*q[1:]])
        if np.linalg.norm(state.tip-(base_r@expected@zero.tip+base_t))>POSE_TOL_MM:
            raise ValueError("grounding J1 changes more than its rigid shoulder transform")
        if np.linalg.norm(state.direction-base_r@expected@zero.direction)>DIRECTION_TOL:
            raise ValueError("grounded direction transformation failed")
    combined = np.maximum(metrics,transformed)
    if (combined[0]>POSE_TOL_MM or combined[1]>DIRECTION_TOL or combined[4]>POSE_TOL_MM
            or combined[3]>DIRECTION_TOL or combined[5]>POSE_TOL_MM or combined[6]>DIRECTION_TOL
            or combined[7]>DIRECTION_TOL or worst>POSE_TOL_MM):
        raise ValueError(f"independent forward model difference exceeds gate {combined.tolist()}")
    names = ("tip_mm","direction_chord","rotation_max_component","axis_direction_chord",
             "axis_line_distance_mm","position_jacobian_max_mm_per_rad","direction_jacobian_max_per_rad",
             "orthogonality_max_component")
    return records.sealed({
        "stage":STAGE,"parent_sha256":parent_sha,"primary_pdf_sha256":primary_sha,"physical_id":model.physical_id(),
        "status":"ACCEPT","scope":"static forward kinematics matched to Table B.2, Figure B.2 and Eq B.5",
        "reference_configurations":pose_rows,"seed":SEED,"random_legal_nonsingular":COUNT,"random_draws":attempts,
        "numeric_max":dict(zip(names,metrics.tolist(),strict=True)),
        "transformed_prefix_max":dict(zip(names,transformed.tolist(),strict=True)),
        "j7_max_task_jacobian_component_sampled":worst,"negative_controls":invariance(),
        "j7_exact_argument":"TCP is on the terminal rotation line and the marked axis is parallel to it for every preceding configuration.",
    })


def identify_input(path):
    prior = records.read(path)
    if (prior["stage"],prior["branch"],prior["head_commit"]) != (
        "02H.5","codex/pointing-02h-5","ad4ec4174555133c8103a1a785c3f1a01993aeed",
    ):
        raise ValueError("06K.0 requires the verified research-sheet handoff")
    for item in prior["evidence"]:
        if records.sha(records.member(path.parent,item["path"]))!=item["sha256"]:
            raise ValueError("prior research evidence changed")
    return records.sha(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("build","verify"))
    parser.add_argument("--stage",choices=(STAGE,),required=True)
    parser.add_argument("--parent-receipt",type=Path,required=True)
    parser.add_argument("--primary-pdf",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    primary_sha=records.sha(args.primary_pdf)
    if primary_sha!=model.PAPER_SHA256:
        raise ValueError("source PDF differs from the examined copy")
    packet=evidence(identify_input(args.parent_receipt),primary_sha)
    card=records.sealed({"stage":STAGE,"physical":model.physical_card(),"physical_id":model.physical_id(),
                         "tool_registrations":[model.admitted_tool(c) for c in model.TOOL_OFFSETS_MM],
                         "admission":"ACCEPT","fk_receipt_sha256":packet["sha256"]})
    artifacts={"models/kuka-source.json":card,"results/kuka-fk.json":packet}
    for name,body in artifacts.items():
        path=args.output/name
        if args.operation=="build":
            with path.open("xb") as f:
                f.write(records.encoded(body))
        elif path.read_bytes()!=records.encoded(body):
            raise ValueError(f"forward readback differs at {name}")
    print(json.dumps({k:packet[k] for k in ("physical_id","status","random_legal_nonsingular","numeric_max")}))


if __name__=="__main__":
    main()
