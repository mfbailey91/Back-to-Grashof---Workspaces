"""Continuous path constructions and position-pinned replay."""

from __future__ import annotations

import cmath
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Any

import numpy as np

from grashof_workspace.pointing_families.source import fk, task_jacobian

from .model import Angles, Lift, Query, validate_lift


@dataclass(frozen=True, slots=True)
class MotionEvent:
    parameter: float
    kind: str
    reason: str
    free: tuple[int, ...] = ()
    end: float | None = None
    dwell: bool | None = None

    @property
    def is_dwell(self) -> bool:
        if self.dwell is not None:
            return self.dwell
        return self.kind in {"dwell", "wrist-pole-dwell", "zero-forearm-dwell"}


@dataclass(frozen=True, slots=True)
class Path:
    joint: int
    at: Callable[[float], Angles]
    winding: tuple[int,int,int,int,int] | None
    proof: str
    regular: bool | None = None
    dwell: bool = False
    stationary_tool: bool | None = None
    parameter_end: float = math.tau
    breakpoints: tuple[float, ...] = ()
    events: tuple[MotionEvent, ...] = ()
    displacement: Angles | None = None
    side_formula: Callable[[float,int],Angles] | None = None


def unit(value: float) -> complex:
    return complex(math.cos(value),math.sin(value))


def clamp_cos(value: float) -> float:
    if not -1-1e-13 <= value <= 1+1e-13:
        raise ValueError("distance beyond the analytic path's triangle")
    return min(1.,max(-1.,value))


def triangle(a: float,b: float,g: float) -> float:
    return math.acos(clamp_cos((g*g-a*a-b*b)/(2*a*b)))


def elbow_path(query: Query) -> Path | None:
    """One elbow turn, including the equal-link zero-diagonal dwell."""
    if not query.elbow_full or not query.c or not query.rho:
        return None
    a,b,c,rho = query.a,query.b,query.c,query.rho
    phi = math.atan2(-query.z,query.r)
    theta = query.theta or 0.
    equal = query.exact_lengths[0] == query.exact_lengths[1]
    dwell = 1. if equal else 0.
    a_ex,b_ex,c_ex = query.exact_lengths
    m,M = abs(a_ex-b_ex),a_ex+b_ex
    # Strictly noncollinear wrist triangles and a nonzero transverse yaw column.
    strict = (not equal and query.r2_exact > 0
              and max(Fraction(0),c_ex-m)**2 < query.rho2_exact < (c_ex+m)**2
              and (c_ex > M or query.rho2_exact > (M-c_ex)**2))

    def angles(t: float) -> Angles:
        if equal and math.pi <= t <= math.pi+dwell:
            shoulder = phi+math.pi*(t-math.pi)/dwell
            return theta,shoulder,math.pi,0.,phi-shoulder-math.pi
        elbow = t if t < math.pi else t-dwell
        if equal:
            proximal_phase = elbow/2 if elbow < math.pi else elbow/2-math.pi
            diagonal = 2*a*abs(math.cos(elbow/2))
            delta = math.acos(clamp_cos(diagonal/(2*rho)))
        else:
            K = a+b*unit(elbow)
            diagonal = abs(K)
            proximal_phase = cmath.phase(K)
            delta = math.acos(clamp_cos((rho*rho+diagonal*diagonal-c*c)/(2*rho*diagonal)))
        shoulder = phi+delta-proximal_phase
        # The relative terminal vector lies in the closed lower half-plane.
        terminal = phi+math.atan2(-diagonal*math.sin(delta),rho-diagonal*math.cos(delta))
        return theta,shoulder,elbow,0.,terminal-shoulder-elbow

    proximal_winding = int(b_ex > a_ex)
    return Path(3,angles,(0,-proximal_winding,1,0,proximal_winding-1),
                "M-elbow-fold" if equal else "M-elbow",
                regular=True if strict else None,dwell=equal,parameter_end=math.tau+dwell,
                breakpoints=(math.pi,math.pi+1.) if equal else (),
                events=(MotionEvent(math.pi,"dwell","Zero proximal diagonal. Shoulder and wrist pitches compensate.",
                                    (2,),math.pi+1.),) if equal else ())


def axis_path(query: Query, pose: Lift, joint: int, *, pole: bool = False) -> Path:
    if not validate_lift(query,pose):
        raise ValueError("path seed failed independent FK")
    allowed = ((joint == 1 and not query.r2_exact)
               or (joint in (4,5) and not query.exact_lengths[2])
               or (joint == 4 and pole and abs(math.cos(pose.angles[4])) < 1e-15))
    if not allowed:
        raise ValueError("path seed does not satisfy a free rotation theorem")
    winding = tuple(int(i==joint) for i in range(1,6))
    proof = "M-wrist-pole" if pole else "M-axis-yaw" if joint == 1 else "M-zero-offset"

    def at(t: float) -> Angles:
        a,b,c,d,e = pose.angles
        scale = winding
        return a+scale[0]*t,b+scale[1]*t,c+scale[2]*t,d+scale[3]*t,e+scale[4]*t

    return Path(joint,at,(winding[0],winding[1],winding[2],winding[3],winding[4]),
                proof,stationary_tool=True if pole else None)


def fixture_path(tag: str, query: Query) -> Path:
    """Analytic T1–T5 maps. Only apply to the exact fixture geometry."""
    a,b,c = query.a,query.b,query.c
    g = query.x
    if tag == "T1":
        shoulder = -math.pi/2-math.atan2(b,a)
        forearm = shoulder+math.pi/2
        delta_z = query.z-math.hypot(a,b)

        def yaw(t: float) -> Angles:
            H,J = g*math.cos(t),-g*math.sin(t)
            X = math.cos(forearm)*H-math.sin(forearm)*delta_z
            Z = math.sin(forearm)*H+math.cos(forearm)*delta_z
            return t,shoulder,math.pi/2,math.atan2(J,X),math.atan2(-Z,math.hypot(X,J))

        return Path(1,yaw,(1,0,0,0,0),"M-T1",regular=True)
    if tag == "T2":
        def shoulder_turn(t: float) -> Angles:
            ground = g-a*unit(t)
            elbow_terminal = triangle(b,c,abs(ground))
            forearm = cmath.phase(ground/(b+c*unit(elbow_terminal)))
            return 0.,t,forearm-t,0.,elbow_terminal

        return Path(2,shoulder_turn,(0,1,-1,0,0),"M-T2",regular=True)
    if tag == "T3":
        path = elbow_path(query)
        if path is None or path.winding != (0,0,1,0,-1):
            raise ValueError("T3 elbow predicates changed")
        return path
    if tag == "T4":
        def wrist_yaw_turn(t: float) -> Angles:
            yaw = -math.asin(c*math.sin(t)/g)
            projected = b+c*math.cos(t)
            beta = triangle(a,projected,g*math.cos(yaw))
            shoulder = -cmath.phase(a+projected*unit(beta))
            return yaw,shoulder,beta,t,0.

        return Path(4,wrist_yaw_turn,(0,0,0,1,0),"M-T4",regular=True)
    if tag == "T5":
        def wrist_pitch_turn(t: float) -> Angles:
            distal = b+c*unit(t)
            beta = triangle(a,abs(distal),g)
            shoulder = -cmath.phase(a+abs(distal)*unit(beta))
            return 0.,shoulder,beta-cmath.phase(distal),0.,t

        return Path(5,wrist_pitch_turn,(0,0,0,0,1),"M-T5",regular=True)
    raise ValueError(f"unknown positive path {tag}")


def pose_data(query: Query, lift: Lift) -> dict[str, Any]:
    residual = validate_lift(query,lift)
    if residual is None:
        raise ValueError("pose reconstruction does not pin the tip")
    pose = fk("A",query.lengths,lift.angles)
    jac = task_jacobian(pose)
    singular = np.linalg.svd(jac[:3]/query.scale,compute_uv=False)
    result = {
        "angles": lift.angles,"chart":lift.chart,"branch":lift.branch,"free":lift.free,
        "points":pose.centers.tolist(),"axes":pose.axes.tolist(),"axis_points":pose.axis_points.tolist(),
        "direction":pose.direction.tolist(),"frame":pose.rotation.tolist(),
        "residual":max(residual),"fk_residuals":residual,
        "rank":int(np.count_nonzero(singular>1e-10)),"position_min_sigma":float(singular[-1]),
        "pointing_sensitivity_rank":int(np.linalg.matrix_rank(jac[3:],tol=1e-10)),
    }
    if lift.wrist_contact is not None:
        result["wrist_contact"] = asdict(lift.wrist_contact)
    return result


def replay(query: Query, path: Path, steps: int, *, keep_samples: bool = False,
           max_depth: int = 18, check_rank: bool = True,
           audit_samples: bool = False) -> dict[str, Any]:
    if steps<1 or max_depth<0:
        raise ValueError("invalid path refinement budget")
    dwells = tuple(event for event in path.events if event.is_dwell)
    if path.dwell != bool(dwells) or any(event.end is None or event.end <= event.parameter
                                       for event in dwells):
        raise ValueError("path and dwell event intervals disagree")
    segment_cuts = sorted({0.,path.parameter_end,*path.breakpoints,
                           *(event.parameter for event in path.events),
                           *(event.end for event in path.events if event.end is not None)})
    if segment_cuts[0]!=0 or segment_cuts[-1]!=path.parameter_end:
        raise ValueError("path event lies outside its parameter domain")
    indices_to_probe = set(segment_cuts)
    joins = []
    if path.side_formula is not None:
        joint_axis = path.joint-1
        for parameter in segment_cuts[1:-1]:
            incoming, outgoing = path.side_formula(parameter,-1), path.side_formula(parameter,1)
            differences = tuple(a-b for a,b in zip(outgoing,incoming,strict=True))
            wrap_gap = max(abs(math.remainder(d,math.tau)) for d in differences)
            previous = math.nextafter(parameter,0.)
            following = math.nextafter(parameter,path.parameter_end)
            before, after = path.at(previous), path.at(following)
            reversal = max(0.,before[joint_axis]-incoming[joint_axis],
                           incoming[joint_axis]-outgoing[joint_axis],
                           outgoing[joint_axis]-after[joint_axis])
            if wrap_gap > 1e-10 or abs(differences[joint_axis]) > 1e-10 or reversal > 1e-10:
                return {"status":"OPEN","proof":path.proof,"joint":path.joint,"steps":steps,
                        "unresolved_segments":[{"range":[previous,following],
                            "reason":"two-sided formula join disagreement",
                            "wrapped_gap_rad":wrap_gap,"driven_reversal_rad":reversal}]}
            indices_to_probe.update((previous,following))
            joins.append({"parameter":parameter,"wrapped_gap_rad":wrap_gap,
                          "lift_turn_offsets":tuple(round(d/math.tau) for d in differences),
                          "driven_reversal_rad":reversal})
    initial = sorted({*map(float,np.linspace(0,path.parameter_end,steps+1)),*indices_to_probe})
    sampled: list[tuple[float,Angles]] = [(0.,path.at(0.))]
    unresolved = []
    subdivisions = depth_used = 0

    def separation(a: Angles,b: Angles) -> float:
        return max(abs(math.remainder(x-y,math.tau)) for x,y in zip(a,b,strict=True))

    def survey(left:float,a:Angles,right:float,b:Angles,depth:int) -> None:
        nonlocal subdivisions,depth_used
        midpoint = (left+right)/2
        m = path.at(midpoint)
        peak = max(separation(a,b),separation(a,m),separation(m,b))
        if peak<=.35:
            sampled.append((right,b))
        elif depth>=max_depth or not left<midpoint<right:
            unresolved.append({"range":[left,right],"wrapped_increment_rad":peak,
                               "reason":"adaptive step budget exhausted"})
            sampled.append((right,b))
        else:
            subdivisions+=1
            depth_used=max(depth_used,depth+1)
            survey(left,a,midpoint,m,depth+1)
            survey(midpoint,m,right,b,depth+1)

    for left,right in pairwise(initial):
        survey(left,sampled[-1][1],right,path.at(right),0)
    if unresolved:
        return {"status":"OPEN","proof":path.proof,"joint":path.joint,"steps":steps,
                "unresolved_segments":unresolved,"subdivisions":subdivisions,"max_depth":depth_used}
    raw = [row for _,row in sampled]
    retained = np.unwrap(np.asarray(raw),axis=0)
    delta = np.diff(retained,axis=0)
    joint = path.joint-1
    displacement = tuple(float(value) for value in retained[-1]-retained[0])
    mismatch = tuple(math.remainder(value, math.tau) for value in displacement)
    closure: float | None
    if path.winding is None:
        closure = None
        if abs(displacement[joint] - math.tau) > 1e-9 or max(map(abs,mismatch)) <= 1e-9:
            raise ValueError(f"open sweep did not advance a turn to a distinct endpoint: {path.proof}")
    else:
        closure = max(abs(value - math.tau*turn)
                      for value, turn in zip(displacement,path.winding,strict=True))
        if closure > 1e-9:
            raise ValueError(f"analytic path failed closure or winding: {path.proof}")
    if path.displacement is not None and any(abs(got-want)>1e-9 for got,want in
                                            zip(displacement,path.displacement,strict=True)):
        raise ValueError(f"path displacement does not match its witness contract: {path.proof}")
    if float(np.min(delta[:,joint])) < -1e-10:
        raise ValueError(f"analytic path failed closure, winding or monotonicity: {path.proof}")
    if float(np.abs(delta).max()) > .35:
        raise ValueError("a large branch increment requires adaptive subdivision")
    records = []
    old = None
    min_sigma = math.inf
    max_residual = direction_motion = link_motion = frame_motion = 0.
    observed_singular = []
    for i,row in enumerate(retained):
        angles = float(row[0]),float(row[1]),float(row[2]),float(row[3]),float(row[4])
        lifted=Lift(angles,"analytic_path",path.proof)
        if not check_rank and not keep_samples:
            residual=validate_lift(query,lifted)
            if residual is None:
                raise ValueError(f"path sample {i} failed both-route FK tolerance")
            max_residual=max(max_residual,*residual)
            continue
        data = pose_data(query,lifted)
        data["driven"] = angles[joint]
        if old:
            direction_motion += math.dist(data["direction"],old["direction"])
            frame_motion += float(np.linalg.norm(np.asarray(data["frame"])-np.asarray(old["frame"])))
            links = np.diff(np.asarray(data["points"]),axis=0)
            old_links = np.diff(np.asarray(old["points"]),axis=0)
            link_motion += float(np.linalg.norm(links-old_links))/query.scale
        old = data
        min_sigma = min(min_sigma,data["position_min_sigma"])
        max_residual = max(max_residual,data["residual"])
        if data["rank"] < 3:
            observed_singular.append(i)
        if keep_samples:
            records.append(data)
    indices = {parameter:i for i,(parameter,_) in enumerate(sampled)}
    for event in dwells:
        assert event.end is not None
        left, right = indices[event.parameter], indices[event.end]
        travel = np.max(np.abs(retained[left:right+1] - retained[left]),axis=0)
        if travel[joint] > 1e-10 or not any(travel[axis-1] > 1e-10 for axis in event.free):
            raise ValueError(f"dwell did not hold the driven angle and move a free axis: {event.kind}")
    segments = [{
        "range":[left,right],"sample_indices":[indices[left],indices[right]],
        "angles_start":retained[indices[left]].tolist(),"angles_end":retained[indices[right]].tolist(),
        "dwell":any(event.end is not None and event.parameter<=left
                    and right<=event.end for event in dwells),
        "formula":path.proof,"join":"shared physical endpoint",
        "rank_evidence":"analytic proof" if path.regular else "sampled only",
    } for left,right in pairwise(segment_cuts)]
    receipt: dict[str, Any] = {
        "status":"VERIFIED","subdivisions":subdivisions,"max_depth":depth_used,
        "unresolved_segments":[],"reversals":0,
        "segments":segments,
        **({"joins": joins} if path.side_formula is not None else {}),
        "events":[{"parameter":e.parameter,"kind":e.kind,"reason":e.reason,"free":e.free,"end":e.end,
                   "dwell":e.is_dwell,
                   "sample_indices":[indices[e.parameter],indices[e.end] if e.end is not None
                                     else indices[e.parameter]]} for e in path.events],
        "joint": path.joint,"winding": path.winding,"proof":path.proof,
        "closed":path.winding is not None,"monotone":True,"dwell":path.dwell,"regular":path.regular,
        "stationary_tool":path.stationary_tool,"steps":steps,"count":len(raw),
        "closure_rad":closure,"displacement_rad":displacement,"endpoint_mismatch_rad":mismatch,
        "max_increment_rad":float(np.abs(delta).max()),
        "max_scaled_position_error":max_residual,
        "min_sampled_position_sigma":min_sigma if math.isfinite(min_sigma) else None,
        "observed_singular_samples":observed_singular,
        "sampled_direction_motion":direction_motion if check_rank or keep_samples else None,
        "pointing_changes":"NO" if path.stationary_tool else "YES" if direction_motion>1e-9 else "UNKNOWN",
        "sampled_link_motion":link_motion if check_rank or keep_samples else None,
        "sampled_frame_motion":frame_motion if check_rank or keep_samples else None,"samples":records,
    }
    if audit_samples:
        receipt["audit_angles"] = retained.tolist()
        receipt["audit_parameters"] = [parameter for parameter, _ in sampled]
    return receipt
