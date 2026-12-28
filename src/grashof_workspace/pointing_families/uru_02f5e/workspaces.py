"""Construct four distinct layers from registered 02F.5E authority."""
from collections import Counter
from fractions import Fraction as Q
from math import degrees, sqrt

import numpy as np

from ..uru_02f.request import Profile
from ..uru_02f5c.reach import candidate_codes
from ..uru_02f5c.verify_reach import read_codes
from ..uru_02f5d.atlas_model import radial
from ..uru_02f5d.reconstruct.sampling import Cartesian
from ..uru_02f5d.reconstruct.topology import Mesh, audit, combine
from . import narrow, typical, typical_verify
from .contour_study import study
from .regenerate import radial_record
from .registry import legal
from .sections import slice_mesh


def radial_layer(intervals,authority):
    mesh,info=radial(intervals,authority)
    info.update(region_status="NONEMPTY" if intervals else "EMPTY", proof_scope="exact radial intervals",
                sample_counts={}, volume_status="analytic")
    return mesh,info


def empty_layer(authority,proof):
    mesh,info=radial_layer([],authority)
    info.update(proof=proof,proof_scope="universal obstruction over the continuous profile")
    return mesh,info


def grid_size(grid):
    return tuple(len(axis) for axis in grid.ticks)


def buffer(grid, reach, full=None):
    result={"xyz":grid.wire(),"shape":grid_size(grid)}
    if reach is not None:
        result["RL"]=reach.tobytes().decode("ascii")
    if full is not None:
        result["FL"]=full.tobytes().decode("ascii")
    return result


def source_mesh(physics, mode, tag, levels):
    a,b,c=map(Q,physics["abc"])
    buffers={}
    if mode=="typical":
        radius=float(a+b+c)
    else:
        radius=sqrt(float(a*a+b*b-a*b))+float(c)

    def compute(n):
        limits=((-radius,radius),)*3
        if mode=="narrow":
            bound=(radius-float(c))*0.225+float(c)
            limits=((-radius,radius),(-bound,bound),(-radius,radius))
        grid=Cartesian.enclosed(limits,(n,)*3)
        size=grid_size(grid)
        if mode=="typical":
            from .typical_verify_grid import read_grid
            codes=read_grid(physics,grid.coordinates(),grid.denominator)
            grades=tuple(values.reshape(size) for values in codes)
            margins=typical.margins(physics,*grid.matrices())
            term=("RL","FL").index(tag)
            field=np.broadcast_to(margins[term],size).copy()
            codes=grades[term]
            known=(codes!=ord("O"))&((field>=0)==(codes==ord("Y")))
            # A mathematically empty full layer has no continuum surface to interpolate.
            buffers[n]=buffer(grid,*grades)
            return grid,field,known
        stops=Profile.create(physics["stops_deg"][:5],units="degrees")
        args=(tuple(map(Q,physics["abc"])),stops,grid.coordinates(),grid.denominator)
        proposal=candidate_codes(*args)
        decisive=read_codes(*args,proposal).reshape(size)
        buffers[n]=buffer(grid,decisive)
        return grid,decisive==ord("Y"),decisive!=ord("O")

    mesh,info=study(compute,levels,binary=(mode=="narrow"))
    info["sample_counts"]={str(level):{key:dict(Counter(record[key])) for key in ("RL","FL") if key in record}
                           for level,record in buffers.items()}
    info["dimensions"]=["solid boundary"] if info["geometry"]=="mesh" else []
    info["evidence"]=["verified-center","independent-numerical-proposal"]
    info["authority"]=("Analytic meridian rule with separately verified lattice signs"
                       if mode=="typical" else "Independent reach-circle verifier at rational lattice tips")
    info["proof_scope"]=("continuous analytic set, sampled reconstruction" if mode=="typical" else
                         "registered lattice tips and numerical contour")
    info["region_status"]="NONEMPTY" if any(values.get("RL",{}).get("Y",0)
            for values in info["sample_counts"].values()) and tag=="RL" else "OPEN"
    return mesh,info,buffers[levels[-1]]


def narrow_survivors(physics, obstruction, levels, directory):
    c=Q(physics["abc"][2])
    lower,upper=[tuple(map(Q, v)) for v in obstruction["necessary"]["search_radius"]]
    outer=float(upper[1])
    from math import sin,cos,radians
    sn,cs=sin(radians(13)),cos(radians(13))
    horizontal=float(c)/sn
    span=max(.002,(outer*sn-float(c))/cs)
    height=max(.002,sqrt(max(0,outer*outer-horizontal*horizontal)))
    union,metas,proof_rows=[],[],[]
    for sheet in (1,-1):
        xlim=(horizontal,outer) if sheet==1 else (-outer,-horizontal)
        witnesses=next(row["witness"] for row in obstruction["sheets"] if row["sector"]==sheet)
        if witnesses:
            proof_rows.append(witnesses)
        codes_at={}

        def solve_grid(n):
            step=max(4,n//5)
            xyz=Cartesian.enclosed((xlim,(-span,span),(-height,height)),(step,step,step),padding=1)
            raw=xyz.coordinates()
            codes=np.full(len(raw),ord("O"),dtype=np.uint8)
            remaining=[]
            for index,ticks in enumerate(raw):
                point=tuple(Q(int(v),xyz.denominator) for v in ticks)
                decision=codes_at.get(point)
                if decision is None:
                    necessary=narrow.necessary(physics,point)
                    if necessary["full"]=="NO":
                        if not narrow.read_necessary(physics,point,necessary):
                            raise ValueError("independent signed-sector exclusion differs")
                        decision="N"
                    else:
                        remaining.append((index,point))
                        continue
                    codes_at[point]=decision
                codes[index]=ord(decision)
            # Expensive whole-direction checks are capped and sampled in fixed
            # spatial order. Unattempted tips remain explicitly OPEN.
            picks=np.linspace(0,len(remaining)-1,min(160,len(remaining)),dtype=int)
            for pick in picks:
                index,point=remaining[pick]
                packet=narrow.point(physics,point,disk_budget=384)
                decision=packet["full"]["grade"][0]
                codes[index]=ord(decision)
                codes_at[point]=decision
                if decision=="Y":
                    proof_rows.append(packet)
            codes=codes.reshape(grid_size(xyz))
            metas.append({"sheet":sheet,"pitch":n,"grid":xyz.wire(),"counts":dict(Counter(str(chr(v)) for v in codes.flatten()))})
            return xyz,codes==ord("Y"),codes!=ord("O")

        mesh,info=study(solve_grid,levels,binary=True)
        union.append(mesh)
        metas[-1]["contour_assessment"]=info
    from .registry import write
    write(directory/"narrow-samples.json",{"schema":"uru.02f5e.narrow-samples.v1","packets":proof_rows,"registrations":metas})
    mesh=combine(union)
    top=audit(mesh)
    top["signed_volume_estimate"]=None
    return mesh,{"geometry":"mesh" if len(mesh.faces) else "unknown","region_status":"NONEMPTY" if proof_rows else "OPEN",
                 "proof_scope":"verified center or obstruction with unevaluated cells",
                 "authority":"Two independently classified signed-sector experiments",
                 "sample_counts":[entry["counts"] for entry in metas],"resolution_records":metas,"topology":top,
                 "dimensions":["candidate boundary"] if len(mesh.faces) else [],"volume_status":"withheld",
                 "evidence":["verified-center","unknown","independent-numerical-proposal"],
                 "mesh_status":"partial or unavailable contour"}


def proof_points(physical, variant, existence):
    from ..uru_02f1.request import physical_input
    from ..uru_02f3.directions import heading, verify_heading

    def make(p, ray, known=None):
        raw={"abc":physical["abc"],"stops":physical["stops_deg"][:5],"p":list(map(str,p))}
        q=physical_input(raw)
        packet=heading(q,ray)
        if not verify_heading(q,ray,packet):
            raise ValueError("selected heading failed original inverse verification")
        grade=packet["strict_status"]
        poses=[]
        witnesses=[packet["witness"],*packet["alternatives"]] if packet["witness"] and grade=="YES" else []
        for witness in witnesses:
            angles=[degrees(float(v)) for v in witness["source"]]+[0]
            for i,stop in enumerate(physical["stops_deg"]):
                from .registry import stop_components
                for endpoint in (float(v) for interval in stop_components(stop) for v in interval):
                    if abs(angles[i]-endpoint)<1e-11:
                        angles[i]=endpoint
            if legal(physical["stops_deg"],angles):
                from .model import pose_receipt
                rendered=pose_receipt(physical,angles)
                target=np.array([float(Q(v)) for v in p])
                if np.linalg.norm(np.array(rendered["tip"])-target)>1e-6:
                    raise ValueError("direction witness model does not reach the inspected tip")
                poses.append(rendered)
        return {"p":list(map(str,p)),"ray":list(ray),"direction":grade,"pose":poses[0] if poses else None,
                "other_poses":poses[1:], "reach":"YES" if grade=="YES" else (known or "OPEN"), "proof":packet}

    candidates=[]
    if variant=="typical90" and existence.get("witness"):
        candidates.append(existence["witness"]["exact_tip"])
    if variant=="narrow":
        candidates.extend(row["witness"]["physical"]["p"] for row in existence["sheets"] if row["witness"])
    points = []
    a,b,c=map(Q,physical["abc"])
    # Rationals only. These samples are inventory inputs, independent of expected grades.
    for tip in candidates+[["0","0","0"],[str((a+b)/2),"0","0"],[str(-(a+b)/2),"0","0"]]:
        for ray in ((1,0,0),(-1,0,0),(0,1,0)):
            result=make(tip,ray)
            if result["direction"]!="OPEN":
                points.append(result)
    return points



def at_point(physical, variant, p, radial_bounds=None):
    point=tuple(map(Q,p))
    if variant=="typical90":
        return typical_verify.read_point(physical,point)
    if variant=="narrow":
        fact=narrow.point(physical,point)
        return fact["reach"]["grade"],fact["full"]["grade"]
    squared=sum(v*v for v in point)
    values=[]
    for layer in ("RL","FL"):
        grade="NO"
        for unit in radial_bounds[layer]:
            lo,hi=(tuple(map(Q,unit[name]["bounds"])) for name in ("lo","hi"))
            if lo[1]**2<=squared<=hi[0]**2:
                grade="YES"
                break
            if lo[0]**2<=squared<=hi[1]**2:
                grade="OPEN"
        values.append(grade)
    return tuple(values)
