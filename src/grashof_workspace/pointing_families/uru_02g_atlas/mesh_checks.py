"""Reopen successor OBJ coordinates, material components and sampled tolerances."""
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from ..uru_02f5d.reconstruct.topology import Mesh,audit,component_faces


def read_obj(path,tag):
    source=Path(path)
    vertices=[]
    faces=[]
    points=[]
    group=None
    material=None
    for line in source.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        verb,*values=line.split()
        if verb=="g":
            if group is not None or values!=[tag]:
                raise ValueError("unexpected OBJ layer membership")
            group=tag
        elif verb=="mtllib":
            if line.partition(" ")[2].strip()!=source.with_suffix(".mtl").name or not source.with_suffix(".mtl").is_file():
                raise ValueError("detached OBJ material")
            material=source.with_suffix(".mtl").name
        elif verb=="usemtl":
            if values!=[tag]:
                raise ValueError("wrong OBJ material")
        elif verb=="v" and len(values)==3 and group:
            vertices.append([float(v) for v in values])
        elif verb=="f" and len(values)==3 and group:
            faces.append([int(v)-1 for v in values])
        elif verb=="p" and len(values)==1 and group:
            points.append(int(values[0])-1)
        else:
            raise ValueError("unsupported OBJ entry")
    if group is None or material is None:
        raise ValueError("incomplete OBJ structure")
    all_xyz=np.asarray(vertices,dtype=np.float64).reshape(-1,3)
    if points and points!=list(range(len(vertices)-len(points),len(vertices))):
        raise ValueError("unbound point strata")
    count=len(vertices)-len(points)
    f=np.asarray(faces,dtype=np.int32).reshape(-1,3)
    if len(f) and (set(np.unique(f))!=set(range(count)) or np.any(f<0)):
        raise ValueError("orphan or invalid mesh vertices")
    return Mesh(all_xyz[:count],f,all_xyz[count:])


def vertex_links(mesh):
    around=[defaultdict(set) for _ in mesh.vertices]
    for a,b,c in mesh.faces:
        for v,i,j in ((a,b,c),(b,c,a),(c,a,b)):
            around[v][i].add(j)
            around[v][j].add(i)
    bad=[]
    for i,link in enumerate(around):
        if not link or any(len(v)!=2 for v in link.values()):
            bad.append(i)
            continue
        todo=[next(iter(link))]
        visited=set()
        while todo:
            v=todo.pop()
            if v not in visited:
                visited.add(v)
                todo.extend(link[v]-visited)
        if len(visited)!=len(link):
            bad.append(i)
    return bad


def separates(a,b,axis):
    ua=np.einsum("ijk,ik->ij",a,axis)
    ub=np.einsum("ijk,ik->ij",b,axis)
    err=2e-12*np.linalg.norm(axis,axis=1)
    return (ua.max(axis=1)+err<ub.min(axis=1))|(ub.max(axis=1)+err<ua.min(axis=1))


def intersect(a,b):
    # Full triangle SAT includes coplanar axes. Inputs avoid the shared corners.
    ea=np.roll(a,-1,axis=1)-a
    eb=np.roll(b,-1,axis=1)-b
    na=np.cross(ea[:,0],ea[:,1])
    nb=np.cross(eb[:,0],eb[:,1])
    sep=separates(a,b,na)|separates(a,b,nb)
    for i in range(3):
        sep|=separates(a,b,np.cross(na,ea[:,i]))|separates(a,b,np.cross(nb,eb[:,i]))
        for j in range(3):
            sep|=separates(a,b,np.cross(ea[:,i],eb[:,j]))
    return ~sep


def triangle_contacts(mesh):
    tri=mesh.vertices[mesh.faces]
    centroid=tri.mean(axis=1)
    radii=np.linalg.norm(tri-centroid[:,None,:],axis=2).max(axis=1)
    lower,upper=tri.min(axis=1),tri.max(axis=1)
    tree=cKDTree(centroid)
    marked=[]
    disjoint_pairs=0
    near_shared_pairs=0
    for start in range(0,len(tri),128):
        stop=min(start+128,len(tri))
        found=tree.query_ball_point(centroid[start:stop],radii[start:stop]+radii.max()+1e-12)
        left=np.repeat(np.arange(start,stop),[len(item) for item in found])
        right=np.concatenate(found).astype(int)
        eligible=(left<right)&np.all((lower[left]<=upper[right]+1e-12)&(lower[right]<=upper[left]+1e-12),axis=1)
        left,right=left[eligible],right[eligible]
        if not len(left):
            continue
        shared=mesh.faces[left,:,None]==mesh.faces[right,None,:]
        same_right=shared.any(axis=1)
        same_left=shared.any(axis=2)
        shared_count=same_left.sum(axis=1)
        # Adjacent shared edges can only intersect elsewhere if coplanar.
        # Inset only shared vertices in both triangles, preserving the interior.
        near_shared_pairs+=int((shared_count>0).sum())
        disjoint_pairs+=int((shared_count==0).sum())
        a,b=tri[left].copy(),tri[right].copy()
        a+=same_left[:,:,None]*3e-7*(centroid[left,None,:]-a)
        b+=same_right[:,:,None]*3e-7*(centroid[right,None,:]-b)
        overlaps=intersect(a,b)
        for i,j in zip(left[overlaps],right[overlaps],strict=True):
            marked.append([int(i),int(j)])
            if len(marked)>=24:
                return {"possible_unintended_intersections":marked,"truncated":True,
                       "bbox_unshared_pairs_examined":disjoint_pairs,"bbox_shared_pairs_examined":near_shared_pairs}
    return {"possible_unintended_intersections":marked,"truncated":False,
            "bbox_unshared_pairs_examined":disjoint_pairs,"bbox_shared_pairs_examined":near_shared_pairs}


def winding(point,tri):
    vectors=tri-point
    a,b,c=vectors.transpose((1,0,2))
    A,B,C=(np.linalg.norm(v,axis=1) for v in (a,b,c))
    n=np.einsum("ij,ij->i",a,np.cross(b,c))
    d=A*B*C+np.einsum("ij,ij->i",a,b)*C+np.einsum("ij,ij->i",b,c)*A+np.einsum("ij,ij->i",c,a)*B
    return float(np.arctan2(n,d).sum()/(2*np.pi))


def inspect(mesh,witnesses,*,contacts=True):
    topology=audit(mesh)
    parts=component_faces(mesh)
    shells=[mesh.vertices[mesh.faces[part]] for part in parts]
    links=vertex_links(mesh)
    intersections=triangle_contacts(mesh) if contacts and len(mesh.faces) else None
    witness_results={}
    for name,point in witnesses.items():
        measures=[winding(np.asarray(point),tri) for tri in shells]
        witnesses_inside=[i for i,value in enumerate(measures) if abs(value-1)<1e-6]
        witness_results[name]={"point":list(point),"winding_by_shell":measures,"inside":witnesses_inside}
    hits=[x["inside"] for x in witness_results.values()]
    bijection=(len(hits)==len(shells) and all(len(v)==1 for v in hits)
               and len(set(v[0] for v in hits))==len(shells))
    return {"topology":topology,"nonmanifold_vertex_links":links,"contacts":intersections,
            "witnesses":witness_results,"witness_bijection":bijection}
