"""Reconstruction input readers and layer builders for the 02F.5D atlas."""
from collections import Counter
from fractions import Fraction
from math import cos, radians, sin, sqrt
from pathlib import Path
import json

import numpy as np

from ..uru_02f.request import Profile, digest
from ..uru_02f5c.reach import candidate_codes
from ..uru_02f5c.verify_reach import read_codes
from .reconstruct.intervals import RadialSet
from .reconstruct.isosurface import contour
from .reconstruct.sampling import Cartesian, Evidence
from .reconstruct.topology import Mesh, audit, combine, surface_distances


def read_json(path):
    def unique(items):
        result = dict(items)
        if len(items) != len(result):
            raise ValueError(f"Duplicate key in {path}")
        return result

    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique, parse_constant=lambda v: float("nan"))


def ideal(abc):
    """R0 and F0 for freely usable wrist-center annulus and freely orientable tool."""
    a, b, c = map(Fraction, abc)
    inner, outer = abs(a-b), a+b

    def interval(lo, hi):
        return {"lo": str(lo), "hi": str(hi)}

    reach = [interval(max(Fraction(0), inner-c, c-outer), outer+c)]
    pieces = []
    if outer >= c:
        if 0 <= c-inner:
            pieces.append(interval(0, min(c-inner, outer-c)))
        if c+inner <= outer-c:
            pieces.append(interval(c+inner, outer-c))
        if len(pieces)==2 and pieces[0]["hi"] == pieces[1]["lo"]:
            pieces = [interval(0, outer-c)]
    return {"R0": reach, "F0": pieces}


def radial(intervals, label):
    model = RadialSet(tuple(intervals),label)
    kinds = model.classification()
    mesh = model.mesh()
    topology = audit(mesh)
    if any(p["boundary_edges"] or p["nonmanifold_edges"] or p["inconsistent_edges"] for p in topology["components"]):
        raise ValueError("closed radial mesh failed topology")
    stable = surface_distances(model.mesh(12),mesh)
    topology["signed_volume_estimate"] = topology["signed_volume_estimate"] if "solid" in kinds else None
    semantic = {"geometry": "radial" if intervals else "empty", "evidence": [Evidence.ANALYTIC.value],
                "intervals": intervals, "dimensions": kinds, "authority": label,
                "analytic_volume": model.volume(), "topology": topology,
                "resolution_comparison": stable, "radial_render_divisions": [12,24]}
    return mesh, semantic


def original_profiles(inputs):
    windows = read_json(inputs)
    mapping = {}
    for w in windows:
        profile = {k:w[k] for k in ("abc","stops","units")}
        row = mapping.setdefault(w["profile"], {"id":w["profile"], **profile, "cohort":"original","windows":[]})
        if any(row[k] != v for k,v in profile.items()):
            raise ValueError("windows disagree on the physical profile")
        row["windows"].append(w)
    return list(mapping.values())


def shell(row):
    a,b,c = map(lambda v:float(Fraction(v)), row["abc"])
    alpha = radians(float(row["stops"][0][1]))
    low, high = map(radians,map(float,row["stops"][2][1]))
    inner = sqrt(a*a+b*b+2*a*b*cos(high))
    outer = sqrt(a*a+b*b+2*a*b*cos(low))
    return a,b,c,alpha,inner,outer


def rebuild_reach(row, intervals):
    a,b,c,alpha,_,outer = shell(row)
    side = outer*sin(alpha)+c
    radius = outer+c
    grid = Cartesian.enclosed([(-radius,radius),(-side,side),(-radius,radius)],intervals)
    exact = tuple(map(Fraction,row["abc"]))
    profile = Profile.create(row["stops"],units="degrees")
    xyz = grid.coordinates()
    proposals = candidate_codes(exact,profile,xyz,grid.denominator)
    admitted = read_codes(exact,profile,xyz,grid.denominator,proposals)
    shape = tuple(len(axis) for axis in grid.ticks)
    return grid, (admitted == ord("Y")).reshape(shape), (admitted != ord("O")).reshape(shape)


def replay_windows(parent, row):
    grids = []
    for w in row["windows"]:
        path = parent / (w["id"] + ".json")
        data = read_json(path)
        if any(w[k] != data.get(k) for k in ("abc","stops","denominator","axes","order","units")):
            raise ValueError(f"mismatched registered window {w['id']}")
        if data["proof"] != digest({k:v for k,v in data.items() if k != "proof"}):
            raise ValueError(f"undigested registered evidence {w['id']}")
        f = data["fields"]
        values = {k:f[k] for k in ("finite","position_direct")}
        shape = tuple(len(w["axes"][axis]) for axis in ("x","y","z"))
        if set(values["finite"]) - set("YNO") or set(values["position_direct"]) - set("YNO"):
            raise ValueError("invalid registered grade alphabet")
        if not all(len(s) == np.prod(shape) for s in values.values()):
            raise ValueError("mismatched grade field and grid")
        grids.append({"id":w["id"],"ticks":[w["axes"][axis] for axis in ("x","y","z")],
                      "denominator":w["denominator"],"fields":values,
                      "proof":data["proof"],"count":int(np.prod(shape))})
    return grids


def paired_tiers(callback, resolutions, authority, evidence, binary=False, diagnostics=None):
    ma, da = contour(*callback(resolutions[0]),binary=binary)
    mb, db = contour(*callback(resolutions[1]),binary=binary)
    if diagnostics is not None:
        for level, mesh, record in zip(resolutions, (ma, mb), (da, db)):
            record["geometry_registration"] = diagnostics(level, mesh)
    signatures = [{(part["euler"],part["winding"]) for part in d["topology"]["components"]} for d in (da,db)]
    topology_stable = signatures[0] == signatures[1] and len(
        da["topology"]["components"]) == len(db["topology"]["components"])
    certified_boundary = all(d["safe_closed_border"] and d["topology"]["valid_winding"] and
                             all(p["boundary_edges"]==0 for p in d["topology"]["components"]) for d in (da,db))
    status = "resolved contour at sampled pitches" if topology_stable and certified_boundary else "resolution or unknown-cell boundary remains open"
    db["topology"]["signed_volume_estimate"] = db["topology"]["signed_volume_estimate"] if certified_boundary and topology_stable else None
    return mb, {
        "geometry":"mesh" if len(mb.faces) else "unknown", "authority":authority,
        "evidence":[evidence,Evidence.NUMERICAL.value], "topology":db["topology"],
        "two_pitch":[da,db], "resolution_comparison":surface_distances(ma,mb),
        "topology_stable":topology_stable,"mesh_scope":status,
    }


def _ticks_for_sublevel(ticks):
    sub = ticks[::2]
    return sub if sub[-1] == ticks[-1] else np.append(sub, ticks[-1])


def registered_fl(row, grids):
    fine = next(g for g in grids if g["id"].endswith("-detail"))
    ticks = tuple(np.asarray(axis,dtype=np.int64) for axis in fine["ticks"])
    den = fine["denominator"]
    shape = tuple(len(v) for v in ticks)
    grades = np.frombuffer(fine["fields"]["finite"].encode(),dtype=np.uint8).reshape(shape,order="F")
    _,_,c,alpha,_,outer = shell(row)
    r = outer-c
    if r < c/sin(alpha):
        # Geometry authority may prove emptiness, but this reader is scoped to contours.
        return Mesh.empty(), {"geometry":"unknown","evidence":[Evidence.VERIFIED.value,Evidence.UNKNOWN.value],
                              "authority":"historical registered centers only"}
    yaw = c/sin(alpha)
    y = max(0, (r*sin(alpha)-c)/cos(alpha))
    z = sqrt(max(0, r*r-yaw*yaw))
    protected = all(t[0]/den < -bound and t[-1]/den > bound for t,bound in zip(ticks,(r,y,z)))
    if not protected:
        points = np.stack(np.meshgrid(*[a/den for a in ticks],indexing="ij"),axis=-1)[grades==ord("Y")]
        return Mesh(np.empty((0,3)),np.empty((0,3),dtype=np.int32),points),{
            "geometry":"samples","authority":f"{fine['id']} has verified centers, whole support unproved",
            "evidence":[Evidence.VERIFIED.value,Evidence.UNKNOWN.value]}

    def sample(stride):
        axes = tuple(_ticks_for_sublevel(a) if stride == 2 else a for a in ticks)
        indices = tuple(np.searchsorted(a,b) for a,b in zip(ticks,axes))
        selected = grades[np.ix_(*indices)]
        return Cartesian(axes,den), selected == ord("Y"), selected != ord("O")

    return paired_tiers(sample,(2,1),f"{fine['id']} verified centers, exterior support from necessary shell and yaw guards",
                        Evidence.VERIFIED.value,binary=True)


def p155_height(r):
    # Used only for contour proposals after analytical admission. The retained
    # scalar verifier certifies query grades separately at the actual tips.
    a,b,c,k = 4/3,2/3,1/5,4/3
    lower=np.full_like(r,c/sin(radians(13))-c)
    upper=np.full_like(r,sqrt(k))
    r=np.clip(r,c/sin(radians(13)),sqrt(k)-c)
    co,si=cos(radians(15)),sin(radians(15))
    for _ in range(48):
        s=(lower+upper)/2
        q=(k-s*s)/(2*b*s)
        t=np.sqrt(np.maximum(0,1-q*q))
        A=q*co+t*si
        test=s*s+c*c+2*c*s*A-r*r
        lower=np.where(test<0,s,lower)
        upper=np.where(test>=0,s,upper)
    s=(lower+upper)/2
    q=(k-s*s)/(2*b*s)
    t=np.sqrt(np.maximum(0,1-q*q))
    gamma=np.arctan2(b*t/a,(s*s+k)/(2*a*s))
    return (s+c*(q*co+t*si))*np.sin(gamma-radians(10))+c*(t*co-q*si)*np.cos(gamma-radians(10))


def closed_wedges(row, authority, negative_threshold=False):
    _,_,c,alpha,_,outer = shell(row)
    low, high = c/sin(alpha), outer-c
    if high < low:
        return radial([],authority)
    if high == low:
        m = Mesh.empty()
        m.points = np.asarray([[-high,0,0],[high,0,0]])
        return m, {"geometry":"points","authority":authority,"evidence":[Evidence.ANALYTIC.value],
                   "analytic_volume":0,"topology":audit(m)}
    y = (high*sin(alpha)-c)/cos(alpha)
    z = sqrt(high*high-low*low)
    panels = []
    inspections = []
    for sign in (-1,1):
        def sample(level):
            grid=Cartesian.enclosed(((low,high) if sign>0 else (-high,-low),(-y,y),(-z,z)),(level,level,level))
            x,yy,zz = grid.matrices()
            r=np.sqrt(x*x+yy*yy+zz*zz)
            field=np.minimum(high-r,np.abs(x)*sin(alpha)-np.abs(yy)*cos(alpha)-c)
            if sign<0 and negative_threshold:
                field=np.minimum(field,p155_height(r)-np.abs(zz))
            return grid,field,None

        mesh, profile = paired_tiers(sample,(24,42),authority,Evidence.ANALYTIC.value)
        panels.append(mesh)
        inspections.append(profile)
    mesh=combine(panels)
    top=audit(mesh)
    good = all(p["topology_stable"] and p["topology"]["signed_volume_estimate"] is not None for p in inspections)
    if not good:
        top["signed_volume_estimate"] = None
    return mesh,{"geometry":"mesh","authority":authority,"evidence":[Evidence.ANALYTIC.value,Evidence.NUMERICAL.value],
                 "topology":top,"signed_sheet_diagnostics":{"negative":inspections[0],"positive":inspections[1]},
                 "mesh_scope":"resolved contour at two pitches" if good else "resolution diagnostic remains open"}
