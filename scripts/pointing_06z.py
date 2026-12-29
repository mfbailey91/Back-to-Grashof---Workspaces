#!/usr/bin/env python3
"""A bounded, paired KUKA reachability-sphere pilot with pose witness readback."""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter

import numpy as np

from grashof_workspace.pointing_families.lwr06k import axial, free, mdh, model, screws
from grashof_workspace.pointing_families.lwr06k import benchmark06z as bench
from grashof_workspace.pointing_families.uru_02g2 import records

STAGE = "06Z"
PARENT = "5cbdf8d0d533f393a797219ccacc316a7595c27e"
METHODS = ("direction-circle-plus-roll", "independent-pose-reference")
NO,YES,OPEN = range(3)
CODES = {"NO":NO,"YES":YES,"OPEN":OPEN}
LOW,HIGH = np.asarray(model.STOPS_DEG).T


def parent_identity(path):
    body = records.read(path)
    if (body["stage"],body["head_commit"],body["next_suggested"]) != ("06K.2",PARENT,STAGE):
        raise ValueError("benchmark requires the verified composed-KUKA handoff")
    for member in body["evidence"]:
        if records.sha(records.member(path.parent,member["path"])) != member["sha256"]:
            raise ValueError("changed composed source evidence")
    return records.sha(path)


def _roll_candidates(poses, frames, *, tool, tip):
    grade = np.full(len(frames),OPEN,dtype=np.uint8)
    payload = np.zeros((len(frames),7))
    tested = 0
    for q in poses:
        uncovered = np.flatnonzero(grade!=YES)
        if not len(uncovered):
            break
        frame = mdh.forward([*q[:6],0],tool_mm=tool)
        if np.linalg.norm(frame.tip-tip)>1e-8:
            continue
        relative_x = frames[uncovered,:,0]@frame.rotation[:,:2]
        angle = np.rad2deg(np.arctan2(relative_x[:,1],relative_x[:,0]))
        legal = (LOW[-1]<=angle)&(angle<=HIGH[-1])
        tested += len(angle)
        covered = uncovered[legal]
        if len(covered):
            arr = np.column_stack((np.tile(q[:6],(len(covered),1)),angle[legal]))
            point,rotation = _screw_batch(arr,tool)
            exact = (np.max(np.abs(point-tip),axis=1)<=1e-8)&(
                np.max(np.abs(rotation-frames[covered]),axis=(1,2))<=1e-10)
            payload[covered[exact]] = arr[exact]
            grade[covered[exact]] = YES
    return grade,payload,tested


def _screw_batch(angles, tool):
    """Apply product of exponentials with independently signed home screw lines."""
    q = np.deg2rad(angles)
    count = len(q)
    rot = np.broadcast_to(np.eye(3),(count,3,3)).copy()
    origin = np.zeros((count,3))
    for i,(axis,line) in enumerate(zip(screws.HOME_AXES,screws.HOME_ORIGINS_MM,strict=True)):
        x,y,z = axis
        skew = np.array(((0,-z,y),(z,0,-x),(-y,x,0)))
        c = np.cos(q[:,i])[:,None,None]
        s = np.sin(q[:,i])[:,None,None]
        step = c*np.eye(3)+(1-c)*np.outer(axis,axis)+s*skew
        displacement = line-step@line
        origin += (rot@displacement[:,:,None])[:,:,0]
        rot = rot@step
    return origin+rot[:,:,2]*(790+tool),rot


def _mdh_batch(angles, tool):
    """Read back stored rotations using the signed modified-DH table."""
    q = np.deg2rad(angles)
    count = len(q)
    rotation = np.broadcast_to(np.eye(3),(count,3,3)).copy()
    position = np.zeros((count,3))
    for i,(angle,displacement) in enumerate(zip(model.TWISTS_DEG,model.AXIAL_MM,strict=True)):
        alpha = np.deg2rad(angle)
        ca,sa = np.cos(alpha),np.sin(alpha)
        c,s = np.cos(q[:,i]),np.sin(q[:,i])
        step = np.zeros((count,3,3))
        step[:,0,0],step[:,0,1] = c,-s
        step[:,1,0],step[:,1,1],step[:,1,2] = ca*s,ca*c,-sa
        step[:,2,0],step[:,2,1],step[:,2,2] = sa*s,sa*c,ca
        rotation = rotation@step
        position += displacement*rotation[:,:,2]
    return position+tool*rotation[:,:,2],rotation


def case_key(tool,task,row):
    return records.digest({"physical_id":model.physical_id(),"tool_mm":tool,"task":task,"voxel":row})


def cases(frozen):
    for tool in bench.OFFSETS_MM:
        rows = frozen["tools"][str(tool)]["grid"]+frozen["auxiliary_centers"]
        for task in bench.REPLICATES:
            for row in rows:
                yield {"tool":tool,"task":task,"voxel":row,"case_id":case_key(tool,task,row)}


def _candidate_q(result):
    return [pose["q_deg"] for row in result["witnesses"] for pose in row["lift"]["lifts"]]


def case_solve(args):
    from pointing_06z_reference import reference_candidates

    case,rays = args
    started = perf_counter()
    tool,task,row = case["tool"],case["task"],case["voxel"]
    center = tuple(map(Q,row["center_mm"]))
    shape = (len(METHODS),len(rays),len(bench.ROLLS_DEG))
    grade = np.empty(shape,dtype=np.uint8)
    pose = np.zeros((*shape,7))
    heading = np.empty(shape[:2],dtype=np.uint8)
    times = np.zeros((len(METHODS),3))
    counts = np.zeros((len(METHODS),3),dtype=np.int64)
    holds = []
    for i,d in enumerate(rays):
        point = bench.surface_tip(center,d,task)
        frames = bench.pose_frames(d)
        tip = np.asarray(point,dtype=float)
        began = perf_counter()
        direct = free.solve(point,d,tool_mm=tool)
        directional = perf_counter()
        direct_q = _candidate_q(direct)
        g,p,trials = _roll_candidates(direct_q,frames,tool=tool,tip=tip)
        if direct["grade"] == "NO":
            g.fill(NO)
        direct_status = direct["grade"]
        if direct_status == "YES" and np.count_nonzero(g==YES)<11:
            holds.append({"direction_index":i,"reason":"reduced-roll-replay-gap", "source_grade":direct_status})
            direct_status = "OPEN"
        times[0] += (directional-began,perf_counter()-directional,0)
        counts[0] += (len(direct["candidates"]),len(direct_q),trials)
        heading[0,i] = CODES[direct_status]
        grade[0,i],pose[0,i] = g,p

        began = perf_counter()
        reference = reference_candidates(point,d,tool_mm=tool)
        ready = perf_counter()
        g,p,trials = _roll_candidates(reference["candidates"],frames,tool=tool,tip=tip)
        if reference["grade"] == "NO":
            g.fill(NO)
        reference_status = reference["grade"]
        if direct_status == "NO" and np.any(g==YES):
            holds.append({"direction_index":i,"reason":"reduction-exclusion-conflict", "source_grade":direct_status})
            heading[0,i] = OPEN
            grade[0,i].fill(OPEN)
        if reference_status == "NO" and np.any(grade[0,i]==YES):
            holds.append({"direction_index":i,"reason":"reference-exclusion-conflict", "source_grade":reference_status})
            reference_status = "OPEN"
            g.fill(OPEN)
        times[1] += (ready-began,perf_counter()-ready,0)
        counts[1] += (reference["attempts"],len(reference["candidates"]),trials)
        heading[1,i] = CODES[reference_status]
        grade[1,i],pose[1,i] = g,p
    return grade,pose,heading,counts,times,perf_counter()-started,holds


def prove_area(case):
    """Whole-sphere bounds from existing proofs and simple all-heading bounds."""
    p = tuple(map(Q,case["voxel"]["center_mm"]))
    c = case["tool"]+bench.SURFACE_MM*(case["task"]=="surface")
    if p[0]==p[1]==0 and p[2]>0 and axial.axis_grade(c,p[2])["status"]=="YES":
        return {"lower_sr":"4*pi","upper_sr":"4*pi","reason":"proved positive-axis construction"}
    r2 = sum(v*v for v in p)
    if (c*c<156100 and r2<156100 and Q(156100)-r2-c*c>0 and
            (Q(156100)-r2-c*c)**2>4*r2*c*c):
        return {"lower_sr":"0","upper_sr":"0","reason":"every wrist below elbow floor"}
    if r2>(790+c)**2:
        return {"lower_sr":"0","upper_sr":"0","reason":"every wrist beyond outer radius"}
    return {"lower_sr":"0","upper_sr":"4*pi","reason":"sampled sphere has no continuous area certificate"}


def build(staging, parent, workers):
    frozen = bench.roster()
    records.write(staging/"requests.json",frozen)
    items = list(cases(frozen))
    rays = tuple(tuple(map(Q,d)) for d in frozen["inward_exact_unit_directions"])
    started = perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(case_solve,((item,rays) for item in items),chunksize=1))
    grades,poses,headings,attempt_counts,phase_times,elapsed,holds = zip(*results,strict=True)
    grade,pose,head,counts,times = map(np.array,(grades,poses,headings,attempt_counts,phase_times))
    quarantine = [{"case_id":item["case_id"],**row} for item, rows in zip(items,holds,strict=True) for row in rows]
    np.savez_compressed(staging/"tensor.npz",grade=grade,pose_deg=pose,heading=head)
    records.write(staging/"science.json",records.sealed({
        "stage":STAGE,"schema":"pointing.06z.paired-pilot.v1","physical_id":model.physical_id(),
        "parent_sha256":parent,"requests_sha256":frozen["sha256"],
        "tensor_sha256":records.sha(staging/"tensor.npz"),"methods":list(METHODS),
        "grade_codes":CODES,"cases":items,"solid_angle_bounds":[prove_area(item) for item in items],"held":quarantine,
    }))
    records.write(staging/"timing.json",{
        "workers":workers,"wall_s":perf_counter()-started,"queries":len(items)*len(rays),
        "case_solve_s":list(elapsed),"worker_phase_seconds":times.tolist(),"counts":counts.tolist(),
        "phases":["candidate_or_interval_work","roll_projection_and_FK","reserved"],
        "count_fields":["geometric_candidates_or_reference_attempts","proposed_upstream_poses","roll_attempts"],
    })


def _verify_heading_grades(args):
    from pointing_06k2_readback import exact_minimum

    item,rays,excluded,witnessed = args
    negatives = 0
    for d,rejected,found in zip(rays,excluded,witnessed,strict=True):
        if not (rejected or found):
            continue
        p = bench.surface_tip(item["voxel"]["center_mm"],d,item["task"])
        result = exact_minimum({"tip_mm":list(map(str,p)),"direction":list(map(str,d)),"tool_mm":item["tool"]})
        if rejected and result["grade"] != "NO":
            raise ValueError("independent Cartesian extremum does not verify saved exclusion")
        if found and result["grade"] == "NO":
            raise ValueError("independent Cartesian extremum contradicts a numerical witness")
        negatives += int(rejected)
    return negatives


def verify(directory, parent, *, workers=4):
    frozen = records.read(directory/"requests.json")
    if frozen != bench.roster():
        raise ValueError("voxel, heading, phase, offset or roll registration changed")
    science = records.unseal(records.read(directory/"science.json"))
    items = list(cases(frozen))
    expected = {"stage":STAGE,"schema":"pointing.06z.paired-pilot.v1","physical_id":model.physical_id(),
                "parent_sha256":parent,"requests_sha256":frozen["sha256"],
                "tensor_sha256":records.sha(directory/"tensor.npz"),"methods":list(METHODS),
                "grade_codes":CODES,"cases":items,"solid_angle_bounds":[prove_area(item) for item in items],"held":science["held"]}
    if science != expected:
        raise ValueError("tensor identity or analytical scope changed")
    with np.load(directory/"tensor.npz",allow_pickle=False) as tensor:
        grade,pose,head = (tensor[k] for k in ("grade","pose_deg","heading"))
        rays = tuple(tuple(map(Q,d)) for d in frozen["inward_exact_unit_directions"])
        shape = (len(items),len(METHODS),len(rays),len(bench.ROLLS_DEG))
        if set(tensor.files)!={"grade","pose_deg","heading"} or grade.shape!=shape or pose.shape!=(*shape,7) or head.shape!=shape[:-1]:
            raise ValueError("pose tensor shape differs")
    if (not np.isin(grade,(YES,NO,OPEN)).all() or not np.isin(head,(YES,NO,OPEN)).all()
            or not np.isfinite(pose).all() or np.any(pose[grade!=YES]!=0)):
        raise ValueError("pose tensor contains invalid grades, witnesses or sentinels")
    if np.any((grade==NO)!=(head[...,None]==NO)):
        raise ValueError("pose exclusions do not inherit a full-direction exclusion")
    if np.any(np.sum(grade[:,0]==YES,axis=-1)[head[:,0]==YES]<11):
        raise ValueError("reduction misses the independently guaranteed roll minimum")
    if np.any((head[:,0]==NO)&np.any(grade[:,1]==YES,axis=-1)):
        raise ValueError("a reference witness contradicts a reduction exclusion")
    index = {case["case_id"]:i for i,case in enumerate(items)}
    for held in science["held"]:
        i,j = index[held["case_id"]],held["direction_index"]
        reason = held["reason"]
        if reason not in {"reduced-roll-replay-gap","reduction-exclusion-conflict","reference-exclusion-conflict"}:
            raise ValueError("invalid held scope")
        method = int(reason=="reference-exclusion-conflict")
        if head[i,method,j]!=OPEN or held["source_grade"] not in {"YES","NO"}:
            raise ValueError("held attempt was published as decisive")
    extrema = np.zeros((len(METHODS),2))
    frame_set = np.asarray([bench.pose_frames(d) for d in rays])
    for count,(item,flags,joints) in enumerate(zip(items,grade,pose,strict=True)):
        points = np.asarray([bench.surface_tip(item["voxel"]["center_mm"],d,item["task"]) for d in rays],dtype=float)
        for j in range(len(METHODS)):
            k,l = np.where(flags[j]==YES)
            if not len(k):
                continue
            selected = joints[j,k,l]
            if np.any(selected<LOW) or np.any(selected>HIGH):
                raise ValueError(f"literal signed stop violation in tensor case {count}")
            p,r = _mdh_batch(selected,item["tool"])
            pos = np.max(np.abs(p-points[k]))
            angle = np.max(np.abs(r-frame_set[k,l]))
            if pos>1e-8 or angle>1e-10:
                raise ValueError(f"pose FK mismatch in tensor case {count}")
            extrema[j] = np.maximum(extrema[j],(pos,angle))
    negative_heading = np.any(head==NO,axis=1)
    witnessed_heading = np.any(grade==YES,axis=(1,3))
    replay = ((item,rays,no,yes) for item,no,yes in zip(items,negative_heading,witnessed_heading,strict=True))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        negatives = sum(pool.map(_verify_heading_grades,replay,chunksize=1))
    return {"cases":len(items),"requests":int(np.prod(shape)//len(METHODS)),"witnesses":int(np.sum(grade==YES)),
            "independently_checked_excluded_headings":negatives,"held":len(science["held"]),
            "max_point_and_rotation_residuals":extrema.tolist(),"tensor_sha256":science["tensor_sha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build","verify","resume"))
    parser.add_argument("--stage", choices=(STAGE,), required=True)
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers",type=int,default=4,choices=range(1,7))
    args = parser.parse_args()
    out = args.output
    parent = parent_identity(args.parent_receipt)
    if args.operation=="verify" or (args.operation=="resume" and out.is_dir()):
        print(records.encoded(verify(out,parent,workers=args.workers)).decode().strip())
        return
    out.parent.mkdir(parents=True,exist_ok=True)
    attempts = out.parent/"attempts"
    attempts.mkdir(exist_ok=True)
    with records.exclusive_run(out.parent):
        if out.exists():
            raise ValueError("paired pilot output already exists")
        staging = Path(mkdtemp(prefix="06z-",dir=attempts))
        build(staging,parent,args.workers)
        result = verify(staging,parent,workers=args.workers)
        os.rename(staging,out)
    print(records.encoded(result).decode().strip())


if __name__=="__main__":
    main()
