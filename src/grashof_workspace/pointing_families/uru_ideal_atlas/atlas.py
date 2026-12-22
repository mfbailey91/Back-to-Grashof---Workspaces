"""Public ideal Family A atlas operations."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .arm import elbow, lift_arm, pitch, yaw
from .circular import AngleSet, AngularPrecisionError
from .model import Inputs, Lift, Query, validate_lift
from .motion import Path, axis_path, elbow_path
from .pitch_connectivity import classify_pitch_connectivity
from .pitch_sweep import pitch_sweep
from .pitch_turn import pitch_path
from .wrist import (
    lift_wrist,
    wrist_lifts,
    wrist_lifts_from_contact,
    wrist_pair,
    wrist_pitch,
    wrist_region,
    wrist_yaw,
)
from .wrist_motion import wrist_pitch_path
from .yaw_turn import classify_yaw_turn, yaw_path

JOINTS = ("Shoulder yaw","Shoulder pitch","Elbow","Wrist yaw","Wrist pitch")
FORMULAS = (
    "Projected four-bar closure at the selected physical yaw",
    "Closed distance sweep between aligned-yaw extrema",
    "Intersection of the two wrist diagonal intervals",
    "Signed diameters through the feasible disk, strip and ellipse",
    "Closed radial range of the coupled wrist region",
)
_IMAGES: tuple[Callable[[Query],AngleSet], ...] = (yaw,pitch,elbow,wrist_yaw,wrist_pitch)


def angle_image(query: Query, joint: int) -> AngleSet:
    if not 1 <= joint <= 5:
        raise ValueError("joint number must be 1 through 5")
    return _IMAGES[joint-1](query)


def lift(query: Query, joint: int, angle: float, branch_hint: str | None = None) -> tuple[Lift, ...]:
    """Representatives for one joint. Chart APIs enumerate finite branches separately."""
    if not 1 <= joint <= 5:
        raise ValueError("joint number must be 1 through 5")
    if not angle_image(query,joint).contains(angle):
        return ()
    candidates = lift_arm(query,joint,angle) if joint <= 3 else lift_wrist(query,joint,angle)
    result = tuple(candidate for candidate in candidates
                   if validate_lift(query,candidate,joint=joint,angle=angle) is not None)
    return tuple(sorted(result,key=lambda item:(item.branch != branch_hint,item.branch))) if branch_hint else result


def tool_label(query: Query) -> str:
    return "EMPTY" if not query.reachable else "FULL" if query.tool_full else "PARTIAL"


def trace_any(query: Query, joint: int) -> Path | None:
    """Construct a turn on an available assembly without choosing a start pose."""
    if angle_image(query,joint).kind != "FULL":
        return None
    if joint == 1:
        return yaw_path(query)
    if joint == 2:
        return pitch_path(query)
    if joint == 3:
        return elbow_path(query)
    if joint == 4:
        pole = bool(query.exact_lengths[2])
        candidates = wrist_lifts(query,0.,math.pi/2 if pole else 0.)
        return axis_path(query,candidates[0],4,pole=pole) if candidates else None
    if joint == 5:
        return wrist_pitch_path(query)
    return None


def trace_from_pose(query: Query, joint: int, seed: Lift) -> Path | None:
    """Return a turn only when its initial physical configuration is the selected pose."""
    if not query.reachable or angle_image(query, joint).kind != "FULL":
        return None
    if validate_lift(query, seed) is None:
        raise ValueError("selected start does not pin the query target")
    if joint == 1 and not query.r2_exact:
        return axis_path(query, seed, joint)
    if joint in (4, 5) and not query.exact_lengths[2]:
        return axis_path(query, seed, joint)
    if joint == 4 and abs(math.remainder(seed.angles[4], math.pi)) == math.pi/2:
        w, v = seed.angles[3:]
        if wrist_pair(query, w, v) is not True:
            return None
        if seed.wrist_contact is None:
            candidates = wrist_lifts(query, w, v)
        else:
            try:
                candidates = wrist_lifts_from_contact(query, w, v, seed.wrist_contact)
            except ValueError:
                return None
        # The signed source event establishes pole feasibility. Compare every
        # constrained coordinate of the chosen pose, including its base sheet.
        if not any(4 in candidate.free and all(
            i+1 in candidate.free or abs(math.remainder(value-reference,math.tau))<=1e-12
            for i,(value,reference) in enumerate(zip(seed.angles,candidate.angles,strict=True))
        ) for candidate in candidates):
            return None
        return axis_path(query, seed, joint, pole=True)
    path = trace_any(query, joint)
    if path is None:
        return None
    start = path.at(0.)
    turns = tuple(math.tau * round((a-b)/math.tau) for a, b in
                  zip(seed.angles, start, strict=True))
    if any(a != b + offset for a, b, offset in zip(seed.angles, start, turns, strict=True)):
        return None

    def at(parameter: float) -> tuple[float, float, float, float, float]:
        a, b, c, d, e = path.at(parameter)
        return a+turns[0], b+turns[1], c+turns[2], d+turns[3], e+turns[4]

    return replace(path, at=at)


def trace(query: Query, joint: int, seed: Lift | None = None) -> Path | None:
    """Compatibility entry point with an explicit selected-start interpretation."""
    return trace_any(query, joint) if seed is None else trace_from_pose(query, joint, seed)


def motion_labels(query: Query, joint: int, kind: str) -> dict[str, str]:
    answer = "UNKNOWN" if kind in {"FULL","OPEN"} else "NOT_APPLICABLE" if kind == "EMPTY" else "NO"
    reason = ("The angular image excludes a sector or has only isolated values"
              if answer == "NO" else "No pose exists" if answer == "NOT_APPLICABLE"
              else "Component and winding data are unresolved")
    proof, regular = "", "UNKNOWN"
    separator, sweep_proof = "", ""
    category = "OPEN" if answer == "UNKNOWN" else "EMPTY" if kind == "EMPTY" else "INCOMPLETE"
    if kind == "FULL":
        if joint == 3 and query.rho and query.c:
            proof = "M-elbow-fold" if query.exact_lengths[0] == query.exact_lengths[1] else "M-elbow"
        elif joint in (4,5) and not query.exact_lengths[2]:
            proof = "M-zero-offset"
        elif joint == 4:
            proof = "M-wrist-pole"
            a,b,c = query.exact_lengths
            center = (query.rho2_exact+a*a-b*b-c*c)/2
            if query.r2_exact and center**2 < a*a*query.rho2_exact:
                regular = "YES"
                reason = "A small nonpolar disk also supplies a regular turn"
        elif joint == 5:
            proof = "M-wrist-rim"
    if proof:
        answer, reason = "YES", "Explicit continuous lift with one driven turn"
        category = "CLOSED_TURN"
    component = answer
    sweep = answer
    if joint == 1:
        decision = classify_yaw_turn(query)
        component = sweep = answer = decision.status
        proof,reason = "C-yaw-diagonal",decision.reason
        category = "CLOSED_TURN" if answer == "YES" else category
    elif joint == 2:
        decision_pitch = classify_pitch_connectivity(query)
        component, answer = decision_pitch.component_full, decision_pitch.closed_turn
        proof, reason = decision_pitch.proof, decision_pitch.reason
        separator = decision_pitch.separator or ""
        category = {"closed":"CLOSED_TURN","sweep-only":"OPEN_SWEEP_ONLY","separated":"SEPARATED",
                    "empty":"EMPTY","incomplete":"INCOMPLETE","open":"OPEN"}[decision_pitch.category]
        sweep = "YES" if decision_pitch.category in {"closed","sweep-only"} else component
        if decision_pitch.category == "sweep-only":
            sweep_proof = "S-open-pitch"
    regular = ("NO" if answer == "NO" else "NOT_APPLICABLE" if answer == "NOT_APPLICABLE"
               else regular)
    scope = ("one unrestricted assembly admits an open sweep, with closed winding excluded"
             if category == "OPEN_SWEEP_ONLY" else
             "unrestricted physical joints with singular configurations and pauses allowed")
    return {
        "component":component,"closed_winding":answer,"one_turn":answer,"monotone":answer,
        "component_full":component,"monotone_sweep":sweep,"nonzero_winding":answer,
        "monotone_turn":answer,"regular_turn":regular,
        "from_selected_pose":"NOT_APPLICABLE" if answer == "NOT_APPLICABLE" else "UNKNOWN",
        "full_image":"YES" if kind=="FULL" else "UNKNOWN" if kind=="OPEN"
        else "NOT_APPLICABLE" if kind=="EMPTY" else "NO",
        "regular":regular,"category":category,"separator":separator,
        "reason":reason,"proof":proof,"sweep_proof":sweep_proof or proof if sweep=="YES" else "",
        "status":answer,"scope":scope,
        "replay":"not attached to this analytical query",
    }


def image_record(query: Query, joint: int) -> dict[str, Any]:
    try:
        image = angle_image(query,joint)
    except AngularPrecisionError as exc:
        return {"joint":joint,"label":JOINTS[joint-1],"kind":"OPEN","arcs":[],"pieces":None,
                "measure":None,"reason":str(exc),"evidence":"open",
                "motion":motion_labels(query,joint,"OPEN")}
    return {
        "joint":joint,"label":JOINTS[joint-1],"kind": image.kind,"arcs":image.arcs,
        "pieces":image.pieces,"measure":image.measure,"reason":FORMULAS[joint-1],
        "closure":[[x.left_closed,x.right_closed] for x in image.intervals],
        "evidence":"analytic","motion":motion_labels(query,joint,image.kind),
    }


def analyze(lengths: Inputs, p: Inputs) -> dict[str, Any]:
    return analyze_query(Query(lengths,p))


def analyze_query(query: Query) -> dict[str, Any]:
    result: dict[str, Any] = {
        "query_id":query.identity,"lengths":query.lengths,"target":query.target,
        "exact_lengths":query.length_strings,"exact_target":query.target_strings,
        "dimensions":query.dimensions,"uvw":query.coordinates,"elevation":query.elevation,
        "tool":tool_label(query),"images":[image_record(query,i) for i in range(1,6)],
        "wrist":wrist_region(query),
    }
    if query.target_semantics:
        radius,elevation,azimuth=query.target_semantics
        result["target_semantics"]={"kind":"radius_elevation","radius":radius,"elevation_deg":elevation,
                                    "azimuth_rad":azimuth,"r2":str(query.r2_exact),"z2":str(query.z2_exact)}
    else:
        result["target_semantics"]={"kind":"decimal_xyz"}
    return result


__all__ = ["analyze","analyze_query","angle_image","lift","pitch_sweep","trace","trace_any",
           "trace_from_pose","wrist_pair"]
