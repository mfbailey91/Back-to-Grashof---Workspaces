"""Independent interval challenges and the five reference sections."""

from __future__ import annotations

import math
from collections import Counter
from fractions import Fraction
from itertools import product
from typing import Any

import numpy as np

from .atlas import angle_image, tool_label
from .circular import AngularPrecisionError
from .model import Query
from .motion import Path, replay
from .pitch_turn import classify_pitch_turn, pitch_path
from .verification import xyz
from .yaw_turn import classify_yaw_turn, yaw_path

ELEVATIONS=(-90,-45,0,45,90)
JOINT_ORDER=("tool","q1","q2","q3","q4","q5")


def lattice() -> list[tuple[int,int,int,int]]:
    return [(a,b,c,16-a-b-c) for a,b,c in product(range(1,9),range(1,9),range(9))
            if 0<=16-a-b-c<=8]


def grid_path(query:Query,path:Path | None,expected:bool) -> dict[str,Any]:
    if not expected:
        return {"status":"NOT_APPLICABLE"}
    if path is None:
        return {"status":"OPEN","reason":"proof predicate passed without a numerical construction"}
    try:
        result=replay(query,path,360,check_rank=False)
    except (ArithmeticError,ValueError) as exc:
        return {"status":"OPEN","reason":str(exc)}
    return {k:v for k,v in result.items() if k in (
        "status","reason","proof","winding","max_scaled_position_error","closure_rad",
        "max_increment_rad","count","steps","dwell","subdivisions","unresolved_segments",
    )}


def section(elevation:int,reference:dict[str,Any], audit:bool=True) -> dict[str,Any]:
    expected={tuple(row["weights"]):row for row in reference["points"]}
    counts:Counter[str]=Counter()
    points=[]
    differences=[]
    open_replays=[]
    for weights in lattice():
        a,b,c,d=(Fraction(n,16) for n in weights)
        q=Query.from_elevation((a,b,c),d,elevation)
        labels=["EMPTY" if not q.reachable else tool_label(q)]
        for i in range(1,6):
            try:
                labels.append(angle_image(q,i).kind)
            except AngularPrecisionError:
                labels.append("OPEN")
        full=[label=="FULL" for label in labels]
        pitch=classify_pitch_turn(q)
        yaw=classify_yaw_turn(q)
        values=expected[weights]
        if (full!=values["full"] or pitch.meridian.passes!=values["meridian"]
                or pitch.transverse.passes!=values["transverse"] or not q.reachable):
            differences.append({"weights":weights,"labels":labels,"reference":values,
                                "actual_routes":[pitch.meridian.passes,pitch.transverse.passes]})
        for joint,flag in zip(JOINT_ORDER,full,strict=True):
            counts[joint+"_full"]+=int(flag)
        counts["reachable"]+=q.reachable
        counts["pitch_turn"]+=pitch.status=="YES"
        counts["yaw_turn"]+=yaw.status=="YES"
        counts["pitch_blocked_full"]+=full[2] and pitch.status=="NO"
        if full[2] and pitch.status=="NO" and not q.z2_exact:
            counts["minimum_distance" if pitch.obstruction=="minimum-distance" else "maximum_distance"]+=1
        if pitch.transverse.passes:
            counts["transverse_priority"]+=1
        elif pitch.meridian.passes:
            counts["meridian_only"]+=1
        replays={}
        regular_paths:set[str]=set()
        if audit:
            for key,status,constructor in (("yaw",yaw.status,yaw_path),("pitch",pitch.status,pitch_path)):
                if status=="YES":
                    try:
                        path=constructor(q)
                    except (ArithmeticError,ValueError) as exc:
                        open_replays.append({"weights":weights,"joint":key,"reason":str(exc)})
                        continue
                    receipt=grid_path(q,path,True)
                    replays[key]=receipt
                    if receipt["status"]=="VERIFIED":
                        counts[key+"_replayed"]+=1
                        counts[key+"_poses"]+=receipt["count"]
                        if path is not None and path.regular is True:
                            regular_paths.add(key)
                    else:
                        open_replays.append({"weights":weights,"joint":key,**receipt})
        full3,full4,full5=full[3:]
        status_of={True:"YES",False:"NO"}
        turns=["NOT_APPLICABLE",yaw.status,pitch.status,
               status_of[full3],status_of[full4],status_of[full5]]
        component=turns.copy()
        component[2]=pitch.component_full
        regular=["NOT_APPLICABLE",
                 "YES" if "yaw" in regular_paths else "UNKNOWN" if full[1] else "NO",
                 "YES" if "pitch" in regular_paths else "UNKNOWN" if pitch.status=="YES"
                 else "NO" if pitch.status=="NO" else "UNKNOWN",
                 "UNKNOWN" if full3 else "NO","UNKNOWN" if full4 else "NO","UNKNOWN" if full5 else "NO"]
        for i,label in enumerate(labels):
            if label=="OPEN" and i>=3:
                turns[i]=component[i]=regular[i]="UNKNOWN"
        points.append({
            "weights":weights,"uvw":q.coordinates,"lengths":q.lengths,"target":q.target,
            "labels":labels,"motion":turns,"component":component,"winding":turns,
            "monotone":turns,"regular":regular,"elevation":None if not q.rho2_exact else elevation,
            "routes":{"M":pitch.meridian.passes,"T":pitch.transverse.passes},
            "replays":replays,
        })
    return {"elevation":elevation,"points":points,"counts":dict(counts),
            "reference_disagreements":differences,"open_replays":open_replays}


def demand(query:Query,s:np.ndarray,yaw:np.ndarray) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    """Projected triangle test evaluated directly, independent of M/T arithmetic."""
    H=query.r*np.cos(yaw)
    J=-query.r*np.sin(yaw)
    l2=query.c**2-J**2
    ell=np.sqrt(np.maximum(0,l2))
    d=np.hypot(H-query.a*np.cos(s),-query.z-query.a*np.sin(s))
    margin=np.minimum(d-np.abs(query.b-ell),query.b+ell-d)
    return np.where(l2>=0,margin,-1.),J,ell


def independent_challenge(data:dict[str,Any]) -> dict[str,Any]:
    probes=np.linspace(0,math.tau,721)
    s=probes[None,:]
    base=np.linspace(-math.pi,math.pi,33)[:,None]
    phases=np.asarray([0.,math.pi/2,math.pi,3*math.pi/2])
    wave=[(a,phi) for a in (.15,.4,.8,1.4) for phi in phases]
    cases=[]
    contradictions=[]
    nonconstant=0
    for row in data["cases"]:
        q=Query(xyz(row["lengths"]),xyz(row["target"]))
        p=classify_pitch_turn(q)
        y=classify_yaw_turn(q)
        # Direct two-link triangle and yaw samples, independent of production quadratic.
        fixed_margin=demand(q,s,base)[0].min(axis=1)
        candidates=int(np.count_nonzero(fixed_margin>1e-9))
        clearance={}
        for route,u in (("M",0.),("T",-math.pi/2)):
            margin=float(demand(q,s,np.asarray(u))[0].min())
            clearance[route]=margin
            passed=p.meridian.passes if route=="M" else p.transverse.passes
            if (passed and margin < -1e-9) or (not passed and margin>1e-9):
                contradictions.append({"id":row["id"],"route":route,"direct_margin":margin})
        if p.status=="NO" and candidates:
            contradictions.append({"id":row["id"],"fixed_yaw_strict_sample_paths":candidates})
        waves=0
        for amplitude,phase in wave:
            profile=base+amplitude*np.sin(s+phase)
            curve_margin,J,_=demand(q,s,profile)
            # Certify interval clearance for the projected distance and both
            # triangle sides, using a physical derivative bound between probes.
            half_step=math.tau/1440
            lateral=np.max(np.abs(J),axis=1)+q.r*amplitude*half_step
            ell_min=np.sqrt(np.maximum(0.,q.c*q.c-lateral*lateral))
            bound=np.full_like(ell_min,np.inf)
            np.divide(q.r*q.r*amplitude,ell_min,out=bound,where=ell_min>0)
            good=curve_margin.min(axis=1)>(q.a+q.r*amplitude+bound)*half_step+1e-10
            waves+=int(good.sum())
        if p.status=="NO" and waves:
            contradictions.append({"id":row["id"],"continuously_feasible_varying_yaw_curves":waves})
        nonconstant+=waves
        H=q.r*np.cos(probes)
        J=q.r*np.sin(probes)
        G=np.hypot(H,q.z)
        ell=np.sqrt(np.maximum(0.,q.c*q.c-J*J))
        yaw_gap=np.maximum(np.abs(G-ell)-(q.a+q.b),abs(q.a-q.b)-(G+ell))
        excluded=bool(np.any(np.abs(J)>q.c+1e-10) or np.any(yaw_gap>1e-10))
        if y.status=="YES" and excluded:
            contradictions.append({"id":row["id"],"yaw":"direct projected interval excludes a yaw"})
        if y.status=="YES":
            witness=grid_path(q,yaw_path(q),True)
            if witness["status"]!="VERIFIED":
                contradictions.append({"id":row["id"],"yaw_replay":witness})
        transforms=[]
        x,y0,z=q.exact_target
        for scale,coords in ((Fraction("1e-6"),(-y0,x,z)),(Fraction("1e6"),(x,y0,-z))):
            changed=Query(xyz([j*scale for j in q.exact_lengths]),xyz([j*scale for j in coords]))
            pp=classify_pitch_turn(changed)
            yy=classify_yaw_turn(changed)
            agrees=(pp.status==p.status and yy.status==y.status and pp.component_full==p.component_full
                    and pp.meridian.passes==p.meridian.passes and pp.transverse.passes==p.transverse.passes
                    and all(angle_image(q,j).kind==angle_image(changed,j).kind for j in range(1,6)))
            transforms.append(agrees)
            if not agrees:
                contradictions.append({"id":row["id"],"invariance":str(scale)})
        cases.append({"id":row["id"],"P":p.status,"Y":y.status,"direct_pitch_margins":clearance,
                      "varying_yaw_curves":waves,"yaw_sample_exclusion":excluded,"invariance":transforms})
    return {"seed":data["seed"],"cases":cases,"contradictions":contradictions,
            "qualified_varying_yaw_projected_paths":nonconstant,
            "scope":"A positive-margin projected curve checks varying yaw. Search absence has no exclusion authority."}
