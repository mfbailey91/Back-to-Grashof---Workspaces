#!/usr/bin/env python3
"""Study held full-pointing contacts without changing historical center or mesh grades."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

import numpy as np
from scipy.ndimage import generate_binary_structure, label
from scipy.spatial import cKDTree

from grashof_workspace.pointing_families.uru_02f.request import FULL_POINTING, Profile, Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5c import disk, missing, verify_disk
from grashof_workspace.pointing_families.uru_02f5d import axial
from grashof_workspace.pointing_families.uru_02f5d.atlas_model import (
    _ticks_for_sublevel, original_profiles, read_json, replay_windows,
)
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.isosurface import contour, section
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.sampling import Cartesian
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import component_faces, surface_distances


LEVELS = (6,18,26)
BUDGET = 112
DEPTH = 14
RAY_LIMIT = 2


def save(path, content):
    with path.open("xb") as stream:
        stream.write(encoded(content))


def counts(hit):
    return {str(n): int(label(hit, generate_binary_structure(3, i))[1])
            for i, n in enumerate(LEVELS, 1)}


def grade_lattice(wire, subset):
    original = tuple(np.asarray(axis) for axis in wire["ticks"])
    axes = tuple(_ticks_for_sublevel(t) for t in original) if subset else original
    indices = tuple(np.searchsorted(t,s) for t,s in zip(original,axes))
    data = np.frombuffer(wire["fields"]["finite"].encode(),dtype=np.uint8)
    readings = data.reshape(tuple(map(len,original)),order="F")[np.ix_(*indices)]
    return Cartesian(axes,wire["denominator"]), readings==ord("Y"), readings!=ord("O")


def diagonal_cells(hit, known):
    marks = set()
    for axis in range(3):
        u,v = [other for other in range(3) if other != axis]
        cut = np.moveaxis(hit,(axis,u,v),(0,1,2))
        checked = np.moveaxis(known,(axis,u,v),(0,1,2))
        full = checked[:,:-1,:-1]&checked[:,1:,:-1]&checked[:,:-1,1:]&checked[:,1:,1:]
        a,b,c,d = cut[:,:-1,:-1],cut[:,1:,:-1],cut[:,:-1,1:],cut[:,1:,1:]
        for face in np.argwhere(full & (a==d) & (b==c) & (a!=b)):
            for offset in (-1,0):
                cell = [0,0,0]
                cell[axis],cell[u],cell[v] = face[0]+offset,face[1],face[2]
                if all(0<=i<length-1 for i,length in zip(cell,hit.shape)):
                    marks.add(tuple(map(int,cell)))
    return sorted(marks)


def components(mesh, grid, hit, report):
    positive = grid.coordinates()[hit.ravel()]/grid.denominator
    index = cKDTree(positive) if len(positive) else None
    sets = []
    for indices,tissue in zip(component_faces(mesh),report["topology"]["components"],strict=True):
        cloud = mesh.vertices[np.unique(mesh.faces[indices])]
        nearby = [] if index is None else index.query(cloud)[1]
        witnesses = sorted(set(tuple(v) for v in positive[nearby])) if len(nearby) else []
        lo, hi = cloud.min(axis=0),cloud.max(axis=0)
        sets.append((cloud, {**tissue, "bounds": [lo.tolist(),hi.tolist()],
                            "nearest_positive_samples": len(witnesses),
                            "witness_examples": witnesses[:4]}, set(witnesses)))
    return sets


def map_components(a, b, pitch):
    links = []
    trees = [cKDTree(points) for points,_,_ in b]
    for i,(points,left,left_witnesses) in enumerate(a):
        own = cKDTree(points)
        a_min,a_max = map(np.asarray,left["bounds"])
        for j,((candidate,right,right_witnesses),tree) in enumerate(zip(b,trees)):
            b_min,b_max = map(np.asarray,right["bounds"])
            if np.any(a_min>b_max+pitch) or np.any(b_min>a_max+pitch):
                continue
            ab,_ = tree.query(points)
            ba,_ = own.query(candidate)
            if min(ab.min(),ba.min()) > pitch:
                continue
            shared = left_witnesses & right_witnesses
            links.append({"from": i,"to": j,"directed_sample_vertex_distance": [
                float(ab.min()), float(ab.max()), float(ba.min()), float(ba.max())],
                          "shared_witness_count": len(shared),
                          "shared_witness_examples": sorted(shared)[:4],
                          "same_euler": left["euler"]==right["euler"],
                          "same_orientation": left["winding"]==right["winding"],
                          "A_bounds_inside_B": bool(np.all(a_min>=b_min) and np.all(a_max<=b_max)),
                          "B_bounds_inside_A": bool(np.all(b_min>=a_min) and np.all(b_max<=a_max))})
    return {"candidate_links": links,
            "unmatched_from": sorted(set(range(len(a)))-{v["from"] for v in links}),
            "unmatched_to": sorted(set(range(len(b)))-{v["to"] for v in links}),
            "possible_merges": sorted(j for j in range(len(b)) if sum(v["to"]==j for v in links)>1),
            "possible_splits": sorted(i for i in range(len(a)) if sum(v["from"]==i for v in links)>1),
            "scope": "mesh components by bounds and sampled proximity, including cavity orientation"}


def feature_study(grid, hit, known):
    standard, details = contour(grid,hit,known,binary=True)
    mirror, mirrored = contour(grid,hit,known,binary=True,mirror_axis=0)
    a = components(standard,grid,hit,details)
    b = components(mirror,grid,hit,mirrored)
    pitch = max(float(np.diff(axis).max())/grid.denominator for axis in grid.ticks)
    content = {"occupancy": counts(hit), "components": [r for _,r,_ in a], "mirrored_components": [r for _,r,_ in b],
               "mirrored_map": map_components(a,b,pitch), "mirror_distances": surface_distances(standard,mirror),
               "unknown_samples": int((~known).sum()), "exact_border_guard": details["safe_closed_border"]}
    return content, a, standard


def sufficient_proof(request):
    fast = axial.exclude(request)
    if fast is not None:
        return "N", {"kind":"direction", "ray":fast["ray"], "heading":fast["proof"]}
    cover = disk.produce(request,budget=BUDGET,depth=DEPTH)
    if cover["strict_status"] == "YES":
        return "Y", {"kind":"disk", "cover":cover}
    for ray,_ in missing.disk_proposals(request, cover)[:RAY_LIMIT]:
        vector = missing.primitive(ray, missing.PRECISIONS[0])
        if not vector:
            continue
        result = heading(request, list(vector))
        if result["strict_status"] == "NO":
            return "N", {"kind":"direction", "ray":list(vector), "heading":result}
    return "O", {"kind":"disk", "cover":cover}


def verify_proof(request, grade, item):
    if item["kind"] == "direction":
        return (grade=="N" and item["heading"]["strict_status"]=="NO"
                and verify_heading(request,item["ray"],item["heading"]))
    return (item["kind"]=="disk" and grade in ("Y","O")
            and item["cover"]["strict_status"]==("YES" if grade=="Y" else "OPEN")
            and verify_disk.verify(request,item["cover"]))


def local_grid(grid, cell, refinement):
    axes = []
    supports = []
    for ticks, i in zip(grid.ticks, cell):
        start, end = max(0,i-1), min(len(ticks)-1,i+2)
        if i==start or i+1==end:
            raise ValueError("disputed cell lacks an original one-cell guard")
        refined = [int((refinement-j)*a+j*b)
                   for a,b in zip(ticks[start:end], ticks[start+1:end+1]) for j in range(refinement)]
        axes.append(np.asarray([*refined,int(ticks[end]*refinement)]))
        supports.append([int(ticks[start]),int(ticks[end])])
    return Cartesian(tuple(axes),grid.denominator*refinement),supports


def local_replay(row, base, cell, root, from_disk=False):
    lengths = tuple(map(Fraction,row["abc"]))
    profile = Profile.create(row["stops"],units="degrees")
    cache = {}
    tiers = []
    surfaces = []
    for factor in (2,4):
        grid,supports = local_grid(base,cell,factor)
        shape = tuple(map(len,grid.ticks))
        hit, known = (np.zeros(shape,dtype=bool) for _ in range(2))
        points = [tuple(Fraction(int(v),grid.denominator) for v in xyz) for xyz in grid.coordinates()]
        proof_file = root/f"{row['id']}-factor-{factor}.json"
        if not from_disk:
            records = []
            for point in points:
                request = Request.from_profile(lengths,point,profile)
                if point not in cache:
                    cache[point] = sufficient_proof(request)
                grade, proof = cache[point]
                records.append({"tip":list(map(str,point)), "request":request.identity, "task_id":request.task_id(FULL_POINTING), "grade":grade, "proof":proof})
            body={"grid":grid.wire(),"records":records,"grade_task":FULL_POINTING,
                  "policy":{"budget":BUDGET,"depth":DEPTH,"ray_limit":RAY_LIMIT}}
            save(proof_file,{**body,"sha256":digest(body)})
        sealed = read_json(proof_file)
        if (sealed["sha256"]!=digest({k:v for k,v in sealed.items() if k!="sha256"})
                or sealed["grid"]!=grid.wire() or len(sealed["records"]) != len(points)
                or sealed["grade_task"]!=FULL_POINTING):
            raise ValueError("local lattice receipt inventory was modified")
        for index,(point,record) in enumerate(zip(points,sealed["records"],strict=True)):
            request = Request.from_profile(lengths,point,profile)
            grade = record["grade"]
            if (record["tip"]!=list(map(str,point)) or record["request"]!=request.identity
                    or record["task_id"]!=request.task_id(FULL_POINTING)
                    or not verify_proof(request,grade,record["proof"])):
                raise ValueError("local grade failed independent readback")
            hit.flat[index] = grade=="Y"
            known.flat[index] = grade!="O"
        study, groups, mesh = feature_study(grid,hit,known)
        surfaces.append((groups,mesh))
        study["safe_for_closure"] = False
        study["grades"] = {grade:sum(r["grade"]==grade for r in sealed["records"]) for grade in "YNO"}
        study["factor"] = factor
        study["guarded_bounds"] = {"ticks": supports, "denominator": base.denominator}
        study["proof_file"] = proof_file.name
        study["proof"] = sealed["sha256"]
        tiers.append(study)
    distance = surface_distances(surfaces[0][1],surfaces[1][1])
    maps = map_components(surfaces[0][0],surfaces[1][0],
                          max(float(np.diff(v).max())/base.denominator for v in base.ticks)/2)
    return {"tiers":tiers,"map":maps,"bidirectional_distances":distance}


def carry_out(args):
    row, projection, admitted, root, from_disk = args
    windows = replay_windows(projection, row)
    if any(admitted["grids"][win["id"]]!=win["proof"] for win in windows):
        raise ValueError("historical topology lacks independent exact projection admission")
    detail = next(w for w in windows if w["id"].endswith("-detail"))
    samples = [grade_lattice(detail,stride) for stride in (True,False)]
    strata = [feature_study(*sample) for sample in samples]
    models = [value[2] for value in strata]
    candidates = [diagonal_cells(hit,known) for _,hit,known in samples]
    # Choose a fine checkerboard face away from the outer registry guard.
    # Score by the number of independently confirmed nearby YES/NO pairs.
    grid,hit,known = samples[1]
    options = [cell for cell in candidates[1] if all(1 <= i < n-2 for i,n in zip(cell,hit.shape))]
    base = grid
    selected_mesh = models[1]
    if not options:
        base,hit,known = samples[0]
        selected_mesh = models[0]
        options = [cell for cell in candidates[0] if all(1 <= i < n-2 for i,n in zip(cell,hit.shape))]
    def weight(cell):
        region = tuple(slice(i-1,i+3) for i in cell)
        k,h = known[region],hit[region]
        return min(int((h&k).sum()),int((~h&k).sum())), -sum(abs(i-n//2) for i,n in zip(cell,hit.shape))
    choice = max(options, key=weight, default=None)
    local = None
    if choice is not None:
        local = local_replay(row, base, choice, root, from_disk)
        cuts = {}
        for axis,name in enumerate(("YZ","XZ","XY")):
            offset = Fraction(int(base.ticks[axis][choice[axis]])+int(base.ticks[axis][choice[axis]+1]),
                              2*base.denominator)
            segments = section(selected_mesh,axis,offset)
            limits = [[int(t[i-1])/base.denominator,int(t[i+2])/base.denominator]
                      for t,i in zip(base.ticks,choice)]
            cuts[name] = {"offset": str(offset),"segments":[s for s in segments if all(
                max(p[u] for p in s)>=lo and min(p[u] for p in s)<=hi
                for u,(lo,hi) in enumerate(limits))]}
        local["cuts"] = cuts
        local["cell"] = choice
        local["original_registration"] = digest(base.wire())
    mapping = map_components(strata[0][1],strata[1][1],
                             max(float(np.diff(axis).max())/samples[0][0].denominator for axis in samples[0][0].ticks))
    return {"profile":row["id"],"projection":detail["proof"],"coarse":strata[0][0],
            "fine":strata[1][0],"component_map":mapping,"distances":surface_distances(*models),
            "diagonal_boxes":[len(c) for c in candidates],"refined":local,
            "gate":"HOLD","reason":"global contour has changing component incidence and untested or OPEN local contacts"}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--physical",type=Path,required=True)
    cli.add_argument("--projection",type=Path,required=True)
    cli.add_argument("--admission",type=Path,required=True)
    cli.add_argument("--profile",nargs="+",default=["P046","P163"])
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--verify-only",action="store_true")
    cli.add_argument("--workers",type=int,default=2)
    args = cli.parse_args()
    authority = read_json(args.admission)
    manifest = read_json(args.projection.parent/"manifest.json")
    if (authority["projection"]!=manifest["sha256"]
            or authority["sha256"]!=digest({k:v for k,v in authority.items() if k!="sha256"})
            or authority["gate"]!="PASS"):
        raise ValueError("incorrect preserved projection authority")
    profiles = {r["id"]:r for r in original_profiles(args.physical)}
    args.out.mkdir(parents=True,exist_ok=args.verify_only)
    tasks=[(profiles[key],args.projection,authority,args.out,args.verify_only) for key in args.profile]
    with ProcessPoolExecutor(args.workers) as pool:
        observations=list(pool.map(carry_out,tasks))
    name = "component_map_verified.json" if args.verify_only else "component_map.json"
    save(args.out/name,{"scope":"local point evidence and mesh diagnostics, no continuous claim", "profiles":observations})
    for item in observations:
        print(item["profile"],item["gate"],item["diagonal_boxes"],
              [(t["factor"],t["grades"]) for t in (item["refined"] or {}).get("tiers",[])])


if __name__ == "__main__":
    main()
