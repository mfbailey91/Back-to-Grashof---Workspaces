"""Bounded numerical full-pose replay, independent of the pointing reducer."""

from dataclasses import dataclass
from importlib.metadata import version
from inspect import signature
from math import isfinite, pi, sqrt

import numpy as np
from scipy.optimize import least_squares

from ..uru_02g2 import records
from . import mdh, model, screws

SCHEMA = "pointing.06z.full-pose-ik.v1"
METHOD = "bounded-mdh-full-frame-trf"
TIP_TOLERANCE_MM = 1e-8
ROTATION_TOLERANCE = 1e-10
TERMINATIONS = {0:"EVALUATION_BUDGET", 1:"GRADIENT_TOLERANCE", 2:"COST_TOLERANCE",
                3:"STEP_TOLERANCE", 4:"COST_AND_STEP_TOLERANCE"}
LOW, HIGH = np.asarray(model.STOPS_DEG).T
DEG_RAD = pi/180
ROTATION_SCALE = 1/sqrt(2)
ITERATION_CALLBACK = "callback" in signature(least_squares).parameters


@dataclass(frozen=True)
class Start:
    source: str
    seed_id: str
    q_deg: tuple


@dataclass(frozen=True)
class ForwardBank:
    tool_mm: float
    seed: int
    q_deg: np.ndarray
    tips_mm: np.ndarray
    rotations: np.ndarray


def _target(tip_mm, rotation, tool_mm):
    tip = np.asarray(tip_mm, dtype=float)
    frame = np.asarray(rotation, dtype=float)
    tool = float(tool_mm)
    if tip.shape != (3,) or not np.isfinite(tip).all() or not isfinite(tool) or tool < 0:
        raise ValueError("target requires finite shoulder-frame tip and nonnegative inline tool")
    if (frame.shape != (3,3) or not np.isfinite(frame).all()
            or not np.allclose(frame@frame.T,np.eye(3),rtol=0,atol=5e-12)
            or abs(np.linalg.det(frame)-1) > 5e-12):
        raise ValueError("target full frame must be a proper rotation")
    return tip, frame, tool


def forward_seed_bank(tool_mm, seed, count=128):
    """Freeze forward configurations before looking at any solver outcomes."""
    _, _, tool = _target((0,0,0), np.eye(3), tool_mm)
    if count < 1:
        raise ValueError("forward seed bank requires at least one configuration")
    rng = np.random.Generator(np.random.PCG64(seed))
    joints = rng.uniform(LOW, HIGH, size=(count,7))
    poses = [mdh.forward(q,tool_mm=tool) for q in joints]
    return ForwardBank(tool, seed, joints, np.stack([p.tip for p in poses]),
                       np.stack([p.rotation for p in poses]))


def registered_starts(request_id, tip_mm, rotation, tool_mm, bank, *, nearby=3, uniform=3):
    """Select a fixed zero start, closest frozen forward poses and keyed uniform draws."""
    tip, frame, tool = _target(tip_mm, rotation, tool_mm)
    if tool != bank.tool_mm or not request_id or nearby < 0 or uniform < 0 or nearby > len(bank.q_deg):
        raise ValueError("pose request and forward seed bank are incompatible")
    dx = (bank.tips_mm-tip)/(sum(model.LENGTHS_MM)+tool)
    dr = (bank.rotations-frame)*ROTATION_SCALE
    distance = np.sum(dx*dx, axis=1)+np.sum(dr*dr, axis=(1,2))
    indices = np.argsort(distance,kind="stable")[:nearby]
    rows = [Start("JOINT_ZERO", "zero", (0.,)*7)]
    rows.extend(Start("NEARBY_FORWARD_BANK", f"bank-{bank.seed}-{index}", tuple(bank.q_deg[index]))
                for index in map(int,indices))
    seed_hex = records.digest({"domain":"06z.uniform-ordered-joints", "request_id":request_id,
                               "bank_seed":bank.seed, "tool_mm":tool})
    seed = int(seed_hex[:32], 16)
    rng = np.random.Generator(np.random.PCG64(seed))
    rows.extend(Start("UNIFORM_JOINT_DRAW",f"uniform-{seed:032x}-{index}",tuple(q))
                for index,q in enumerate(rng.uniform(LOW,HIGH,size=(uniform,7))))
    return tuple(rows)


def _start_body(start):
    q = np.asarray(start.q_deg,dtype=float)
    if (q.shape != (7,) or not np.isfinite(q).all() or not mdh.legal(q) or
            not start.source or not start.seed_id):
        raise ValueError("invalid or ordered initialization outside the closed physical stops")
    return {"source":start.source,"seed_id":start.seed_id,"q_deg":q.tolist()}


def _fk(q, tip, frame, tool):
    ordered = np.asarray(q,dtype=float)
    if ordered.shape != (7,) or not np.isfinite(ordered).all():
        raise ValueError("pose receipt requires seven finite joint coordinates")
    actual = screws.forward(ordered,tool_mm=tool)
    tip_error = float(np.linalg.norm(actual.tip-tip))
    direction_error = float(np.linalg.norm(actual.direction-frame[:,2]))
    rotation_error = float(np.linalg.norm(actual.rotation-frame)*ROTATION_SCALE)
    legal = mdh.legal(ordered)
    return {"tip_error_mm":tip_error, "direction_chord":direction_error,
            "rotation_chord":rotation_error, "strict_stops":legal,
            "least_stop_margin_deg":float(np.min(np.minimum(ordered-LOW,HIGH-ordered))),
            "matched":bool(legal and tip_error <= TIP_TOLERANCE_MM and rotation_error <= ROTATION_TOLERANCE)}


def _contacts(q):
    contacts = []
    for joint, (value, (lo, hi)) in enumerate(zip(q, model.STOPS_DEG, strict=True),1):
        if value == lo:
            contacts.append([joint,"LOWER"])
        if value == hi:
            contacts.append([joint,"UPPER"])
    return contacts


def _pose_terms(pose, tip, frame, scale):
    return np.concatenate(((pose.tip-tip)/scale, (pose.rotation-frame).ravel()*ROTATION_SCALE))


def _pose_jacobian(pose, scale):
    position = np.cross(pose.joint_axes,pose.tip-pose.joint_origins).T/scale
    frame_columns = np.cross(pose.joint_axes[:,None,:],pose.rotation.T[None,:,:])
    orientation = frame_columns.transpose(0,2,1).reshape(7,9).T*ROTATION_SCALE
    return np.concatenate((position,orientation),axis=0)*DEG_RAD


def _attempt(start, tip, frame, tool, max_nfev):
    initial = np.asarray(start["q_deg"])
    initial_fk = _fk(initial,tip,frame,tool)
    if initial_fk["matched"]:
        return {"start":start,"initial_fk":initial_fk,"q_deg":initial.tolist(),"fk":initial_fk,
                "status":"WITNESSED","termination":"INITIAL_FK_WITNESS","solver_status":None,
                "nfev":0,"njev":0,"iterations":0,"iteration_counter":"no optimization",
                "closed_contacts":_contacts(initial),"solver_active_mask":None}
    scale = sum(model.LENGTHS_MM)+tool
    cached_q = None
    cached_pose = None
    iterations = 0

    def evaluate(q):
        nonlocal cached_q, cached_pose
        if cached_q is None or not np.array_equal(cached_q,q):
            cached_q = q.copy()
            cached_pose = mdh.forward(q,tool_mm=tool)
        return cached_pose

    def objective(q):
        return _pose_terms(evaluate(q),tip,frame,scale)

    def derivative(q):
        return _pose_jacobian(evaluate(q),scale)

    def count_iteration(x):
        nonlocal iterations
        iterations += 1

    callback = {"callback":count_iteration} if ITERATION_CALLBACK else {}
    try:
        result = least_squares(objective,initial,jac=derivative,bounds=(LOW,HIGH),
                               method="trf",ftol=None,gtol=1e-15,xtol=1e-13,
                               x_scale=(HIGH-LOW)/2,max_nfev=max_nfev,**callback)
    except (FloatingPointError, np.linalg.LinAlgError) as error:
        return {"start":start,"initial_fk":initial_fk,"q_deg":initial.tolist(),"fk":initial_fk,
                "status":"OPEN","termination":type(error).__name__,"solver_status":None,
                "nfev":None,"njev":None,"iterations":iterations if ITERATION_CALLBACK else None,
                "iteration_counter":"TRF callback before error" if ITERATION_CALLBACK else "unavailable",
                "closed_contacts":_contacts(initial),"solver_active_mask":None}
    q = result.x.tolist()
    fk = _fk(q,tip,frame,tool)
    return {"start":start,"initial_fk":initial_fk,"q_deg":q,"fk":fk,
            "status":"WITNESSED" if fk["matched"] else "OPEN",
            "termination":TERMINATIONS[result.status],"solver_status":result.status,
            "nfev":result.nfev,"njev":result.njev,
            "iterations":iterations if ITERATION_CALLBACK else max(0,result.njev-1),
            "iteration_counter":"TRF callback" if ITERATION_CALLBACK else "accepted updates from Jacobian calls",
            "closed_contacts":_contacts(q),"solver_active_mask":result.active_mask.tolist()}


def _settings(max_nfev):
    if type(max_nfev) is not int or max_nfev < 1:
        raise ValueError("positive optimizer evaluation cap is required")
    return {"method":METHOD,"scipy":version("scipy"),"max_nfev_per_start":max_nfev,
            "tip_tolerance_mm":TIP_TOLERANCE_MM,"rotation_chord_tolerance":ROTATION_TOLERANCE,
            "solver_model":"Craig modified DH, full 3x3 frame", "replay_model":"independent space screws"}


def _target_body(tip,frame,tool):
    return {"physical_id":model.physical_id(),"tip_mm":tip.tolist(),"rotation":frame.tolist(),"tool_mm":tool}


def _start_roster(starts):
    roster = [_start_body(s) for s in starts]
    if not roster or len({s["seed_id"] for s in roster}) != len(roster):
        raise ValueError("require distinct registered start IDs")
    return roster


def full_pose_ik(tip_mm, rotation, tool_mm, starts, *, max_nfev=80):
    """Try every legal registered start. A miss remains OPEN."""
    tip, frame, tool = _target(tip_mm,rotation,tool_mm)
    settings = _settings(max_nfev)
    target = _target_body(tip,frame,tool)
    attempts = [_attempt(s,tip,frame,tool,max_nfev) for s in _start_roster(starts)]
    return {"schema":SCHEMA,"target":target,"target_id":records.digest(target),
            "settings":settings,"attempts":attempts,
            "status":"WITNESSED" if any(a["status"] == "WITNESSED" for a in attempts) else "OPEN"}


def reopen_pose_ik(saved, tip_mm, rotation, tool_mm, starts):
    """Reconstruct strict legal FK grades from raw final and initial joints."""
    tip, frame, tool = _target(tip_mm,rotation,tool_mm)
    target = _target_body(tip,frame,tool)
    if saved["schema"] != SCHEMA or saved["target"] != target or saved["target_id"] != records.digest(target):
        raise ValueError("full-pose target identity changed")
    cap = saved["settings"]["max_nfev_per_start"]
    if saved["settings"] != _settings(cap):
        raise ValueError("full-pose method or gate changed")
    expected_starts = _start_roster(starts)
    attempts = saved["attempts"]
    if [a["start"] for a in attempts] != expected_starts:
        raise ValueError("full-pose start roster changed")
    any_match = False
    for attempt in attempts:
        q = attempt["q_deg"]
        fk = _fk(q,tip,frame,tool)
        initial_fk = _fk(attempt["start"]["q_deg"],tip,frame,tool)
        if (attempt["initial_fk"] != initial_fk or attempt["fk"] != fk or attempt["closed_contacts"] != _contacts(q)
                or attempt["status"] != ("WITNESSED" if fk["matched"] else "OPEN")):
            raise ValueError("independent physical readback rejected the full-pose attempt")
        if not fk["strict_stops"]:
            raise ValueError("bounded full-pose optimizer returned joints outside the physical box")
        if initial_fk["matched"]:
            if attempt != _attempt(attempt["start"],tip,frame,tool,cap):
                raise ValueError("changed already-witnessed initialization")
        elif attempt["solver_status"] is not None:
            nfev,njev,iterations = (attempt[name] for name in ("nfev","njev","iterations"))
            if (attempt["termination"] != TERMINATIONS.get(attempt["solver_status"]) or
                    type(nfev) is not int or type(njev) is not int or type(iterations) is not int or
                    not (0 <= iterations <= nfev <= cap and 1 <= njev <= nfev) or
                    attempt["solver_active_mask"] is None or
                    len(attempt["solver_active_mask"]) != 7 or
                    any(v not in (-1,0,1) for v in attempt["solver_active_mask"])):
                raise ValueError("invalid full-pose attempt budget or termination")
        elif (attempt["termination"] not in ("FloatingPointError","LinAlgError")
              or attempt["nfev"] is not None or attempt["njev"] is not None
              or q != attempt["start"]["q_deg"]):
            raise ValueError("invalid reported numerical failure")
        any_match |= fk["matched"]
    if saved["status"] != ("WITNESSED" if any_match else "OPEN"):
        raise ValueError("full-pose summary changed")
    return saved
