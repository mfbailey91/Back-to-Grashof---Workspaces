"""Measure topology correspondence and contour error independently of classifications."""
from itertools import pairwise

import numpy as np
from scipy.spatial import cKDTree

from ..uru_02f5d.reconstruct.isosurface import contour
from ..uru_02f5d.reconstruct.topology import component_faces


def squared_to_segments(point, first, second):
    ab=second-first
    sq=np.einsum("ij,ij->i",ab,ab)
    projection=np.divide(np.einsum("ij,ij->i",point-first,ab),sq,where=sq>0,out=np.zeros_like(sq))
    delta=first+np.clip(projection,0,1)[:,None]*ab-point
    return np.einsum("ij,ij->i",delta,delta)


def closest_triangle(point, triangle):
    a,b,c=triangle.transpose(1,0,2)
    ab,ac=b-a,c-a
    normal=np.cross(ab,ac)
    sq=np.einsum("ij,ij->i",normal,normal)
    d=np.einsum("ij,ij->i",point-a,normal)
    q=point-(d/sq)[:,None]*normal
    inside=np.ones(len(triangle),dtype=bool)
    for v,w in ((a,b),(b,c),(c,a)):
        inside &= np.einsum("ij,ij->i",np.cross(w-v,q-v),normal) >= -1e-16
    bound=np.where(inside,d*d/sq,np.inf)
    for v,w in ((a,b),(b,c),(c,a)):
        bound=np.minimum(bound,squared_to_segments(point,v,w))
    return float(np.sqrt(bound.min()))


def surface_samples(mesh):
    points=[]
    for part in component_faces(mesh):
        tri=mesh.vertices[mesh.faces[part]]
        vertices=np.unique(tri.reshape(-1,3),axis=0)
        picks=np.unique(np.concatenate((vertices.argmin(axis=0),vertices.argmax(axis=0),
            np.linspace(0,len(vertices)-1,min(64,len(vertices)),dtype=int))))
        points.append(vertices[picks])
        faces=np.linspace(0,len(tri)-1,min(40,len(tri)),dtype=int)
        points.append(tri[faces].mean(axis=1))
    return np.concatenate(points)


def triangle_distances(source,target):
    if not len(source.faces) or not len(target.faces):
        return None
    points=surface_samples(source)
    triangles=target.vertices[target.faces]
    centers=triangles.mean(axis=1)
    envelope=np.linalg.norm(triangles-centers[:,None,:],axis=2).max()
    index=cKDTree(centers)
    upper=cKDTree(target.vertices).query(points)[0]
    values=[closest_triangle(point,triangles[index.query_ball_point(point,limit+envelope+1e-12)])
            for point,limit in zip(points,upper,strict=True)]
    return {"samples":len(values),"max":max(values),"p95":float(np.percentile(values,95))}


def components(mesh, audit):
    output=[]
    for indices,record in zip(component_faces(mesh),audit["components"],strict=True):
        vertices=mesh.vertices[np.unique(mesh.faces[indices])]
        output.append({"min":vertices.min(axis=0).tolist(),"max":vertices.max(axis=0).tolist(),
                       "center":vertices.mean(axis=0).tolist(),"orientation":record["winding"],
                       "euler":record["euler"],"faces":len(indices)})
    return output


def match(left, right, tolerance):
    edges=[]
    for first in left:
        compatible=[]
        for j,second in enumerate(right):
            lp=np.asarray(first["min"])-tolerance
            hp=np.asarray(first["max"])+tolerance
            if (first["orientation"]==second["orientation"] and first["euler"]==second["euler"]
                and np.all(lp<=second["max"]) and np.all(hp>=second["min"])):
                compatible.append(j)
        edges.append(compatible)
    return {"candidates":edges,"bijection":len(left)==len(right) and all(len(edge)==1 for edge in edges)
            and len({edge[0] for edge in edges})==len(right)}


def study(builder, levels, *, binary=False):
    stages=[]
    for n in levels:
        grid,field,known=builder(n)
        mesh,report=contour(grid,field,known,binary=binary)
        diag=[max(np.diff(np.asarray(axis)))/grid.denominator for axis in grid.ticks]
        comp=components(mesh,report["topology"])
        report.update(pitch=diag,component_inventory=comp)
        stages.append((mesh,report))
    comparisons=[]
    for (lo,a),(hi,b) in pairwise(stages):
        diagonal=float(np.linalg.norm(a["pitch"]))
        comparisons.append({"previous_cell_diagonal":diagonal,
                            "match":match(a["component_inventory"],b["component_inventory"],diagonal),
                            "coarse_to_fine_triangles":triangle_distances(lo,hi),
                            "fine_to_coarse_triangles":triangle_distances(hi,lo),
                            "volume_change":None if a["topology"]["signed_volume_estimate"] is None or
                                b["topology"]["signed_volume_estimate"] is None else
                                b["topology"]["signed_volume_estimate"]-a["topology"]["signed_volume_estimate"]})
    mesh,last=stages[-1]
    borders=all(row["safe_closed_border"] and not row["unknown_cells_omitted"]
                and row["topology"]["valid_winding"] and len(row["topology"]["components"])>0
                and all(not part["boundary_edges"] for part in row["topology"]["components"]) for _,row in stages)
    stable=borders and len(comparisons)>=2 and all(item["match"]["bijection"] and all(
        item[key] and item[key]["max"]<=item["previous_cell_diagonal"] for key in
        ("coarse_to_fine_triangles","fine_to_coarse_triangles")) for item in comparisons)
    top=dict(last["topology"])
    if not stable:
        top["signed_volume_estimate"]=None
    return mesh, {"geometry":"mesh" if len(mesh.faces) else "unknown","topology":top,
                  "resolutions":[row for _,row in stages],"transitions":comparisons,
                  "mesh_status":"qualified sampled contour" if stable else "partial or unavailable contour",
                  "volume_status":"numerical estimate" if stable else "withheld",
                  "triangle_model":"conforming tetrahedra on registered lattice"}
