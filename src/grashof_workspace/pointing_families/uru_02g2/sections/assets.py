"""Candidate wire formats. The stage D08 reader controls publication."""
from math import fsum

import numpy as np

from ...uru_02f5d.reconstruct.mesh_manifest import write_obj
from ...uru_02f5d.reconstruct.topology import Mesh
from ...uru_02f5e.gallery_build import mesh_asset
from ...uru_02g_atlas.gallery_stage import read_js_mesh
from ...uru_02g_atlas import mesh_checks


def candidate(directory, case, layer, level, mesh):
    folder=directory/"assets"
    folder.mkdir(exist_ok=True)
    key=f"{case}-{layer}-L{level}"
    js,obj=folder/(key+".js"),folder/(key+".obj")
    rounded=Mesh(np.asarray(mesh.vertices,"<f4"),np.asarray(mesh.faces,"<u4"),np.asarray(mesh.points,"<f4"))
    mesh_asset(js,key,rounded)
    write_obj(obj,{layer:rounded})
    return {"level":level,"key":key,"mesh":f"assets/{js.name}","obj":f"assets/{obj.name}",
            "triangles":len(rounded.faces)}


def readback(directory, item, layer):
    js=read_js_mesh(directory/item["mesh"],item["key"])
    obj=mesh_checks.read_obj(directory/item["obj"],layer)
    if not (np.array_equal(js.vertices,obj.vertices) and np.array_equal(js.faces,obj.faces) and
            np.array_equal(js.points,obj.points)):
        raise ValueError("JS and OBJ candidate coordinates or cells differ")
    if len(js.faces)!=item["triangles"]:
        raise ValueError("candidate triangle count differs from its descriptor")
    return js,obj


def parent_obj(path, layer):
    """Read one group of the atlas multi-layer OBJ, checking actual xyz rows."""
    verts, faces, ids=[],[],[]
    active=None
    for line in path.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        verb,*args=line.split()
        if verb=="g":
            active,=args
        elif verb=="v":
            if len(args)!=3:
                raise ValueError("invalid parent OBJ vertex")
            verts.append(tuple(map(float,args)))
        elif active==layer and verb in ("f","p"):
            if len(args)!=(3 if verb=="f" else 1) or any(not value.isdecimal() for value in args):
                raise ValueError("noncanonical parent triangle or point")
            if verb=="f":
                faces.append(tuple(int(i)-1 for i in args))
            else:
                ids.append(int(args[0])-1)
    used=sorted({index for f in faces for index in f})
    if any(index<0 or index>=len(verts) for index in used+ids):
        raise ValueError("parent OBJ contains an invalid absolute index")
    lookup={index:j for j,index in enumerate(used)}
    return Mesh(np.array([verts[index] for index in used],float).reshape(-1,3),
                np.array([[lookup[x] for x in f] for f in faces],np.int32).reshape(-1,3),
                np.array([verts[index] for index in ids],float).reshape(-1,3))


def parent_wires(context, row, layer):
    root=context.parent/"stages/C08/atlas"
    data=row["layers"][layer]
    js=read_js_mesh(root/data["mesh"],data["key"])
    obj=parent_obj(root/"cases"/row["case"]/"workspace.obj",layer)
    if not np.array_equal(js.vertices[js.faces],obj.vertices[obj.faces]):
        raise ValueError(f"parent JS and OBJ triangles differ for {row['case']} {layer}")
    return js,obj


def extract_sign(mesh, sign):
    faces=mesh.faces[np.all(sign*mesh.vertices[mesh.faces][:,:,0]>0,axis=1)]
    vertices=np.unique(faces)
    return Mesh(mesh.vertices[vertices],np.searchsorted(vertices,faces).astype(np.int32),
                mesh.points[sign*mesh.points[:,0]>0])


def signed_volume(mesh):
    vertices=mesh.vertices.astype(np.float64,copy=False)
    tri=vertices[mesh.faces]
    cross=np.cross(tri[:,1],tri[:,2])
    return fsum(np.einsum("ij,ij->i",tri[:,0],cross))/6
