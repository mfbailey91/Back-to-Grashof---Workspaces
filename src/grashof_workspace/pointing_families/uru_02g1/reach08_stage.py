"""C04 adapter for scoped reach recovery and audited sampled meshes."""
from collections import Counter
from os import environ
from shutil import copyfile

import numpy as np

from ..uru_02f5d.reconstruct.isosurface import contour
from ..uru_02f5d.reconstruct.mesh_manifest import reopen_obj,write_obj
from ..uru_02f5d.reconstruct.topology import component_faces
from ..uru_02f5e.contour_study import components,match,triangle_distances
from ..uru_02f5e.gallery_build import mesh_asset
from ..uru_02f5e.sections import slice_mesh
from ..uru_02g_atlas import inventory,mesh_checks
from . import records,recover08


KEY="08-narrow-RL"


def flags(quality):
    top=quality["topology"]
    return (top["valid_winding"] and not quality["nonmanifold_vertex_links"]
            and not quality["contacts"]["possible_unintended_intersections"]
            and all(not p["boundary_edges"] and not p["degenerate_faces"] for p in top["components"]))


def material(mesh,audit,grid,grades):
    parts=[mesh.vertices[mesh.faces[f]] for f in component_faces(mesh)]
    roles=[p["winding"] for p in audit["components"]]
    if roles.count("outward")!=1 or not parts:
        return {"inside":False,"components":None,"cavities":roles.count("inward")}
    i=roles.index("outward")
    # A verified reach sample near the median positive-X volume is fixed
    # by the grid. Its classification is reopened with the entire lattice.
    points=grid.coordinates()
    yes=np.flatnonzero(grades.ravel()==ord("Y"))
    if not len(yes):
        raise ValueError("expected a physical reach witness")
    candidates=points[yes[::max(1,len(yes)//200)]]/grid.denominator
    for tip in candidates:
        winds=[mesh_checks.winding(tip,tri) for tri in parts]
        if abs(sum(winds)-1)<1e-6:
            # The centroid of a cavity face belongs to the enclosing outer
            # solid. No signed volume is assigned to the cavity as material.
            inside=all(abs(mesh_checks.winding(tri[0].mean(axis=0),parts[i])-1)<1e-6
                       for j,tri in enumerate(parts) if roles[j]=="inward")
            return {"inside":inside,"components":1 if inside else None,"cavities":roles.count("inward"),
                    "witness_tip":tip.tolist(),"winding":winds}
    return {"inside":False,"components":None,"cavities":roles.count("inward")}


def geometry(directory,samples,member,*,reopen=False):
    reports=[]
    meshes=[]
    assets=directory/"assets"
    if not reopen:
        assets.mkdir(exist_ok=True)
    for level,(grid,grades) in samples.items():
        mesh,calc=contour(grid,grades==ord("Y"),grades!=ord("O"),binary=True)
        obj=assets/f"{KEY}-L{level}.obj"
        if not reopen:
            write_obj(obj,{"RL":mesh})
        roundtrip=reopen_obj(obj,{"RL":mesh})
        mesh=mesh_checks.read_obj(obj,"RL")
        info=mesh_checks.inspect(mesh,{})
        labels=components(mesh,info["topology"])
        diameter=float(np.linalg.norm([max(np.diff(t))/grid.denominator for t in grid.ticks]))
        reports.append({"level":level,"diameter":diameter,"audit":info,"components":labels,
            "section_z0":slice_mesh(mesh,2,0),"border":calc["safe_closed_border"],
            "omitted":calc["unknown_cells_omitted"],"roundtrip":roundtrip,
            "material":material(mesh,info["topology"],grid,grades)})
        meshes.append(mesh)
    comparisons=[]
    for a,b,old,new in zip(meshes[:-1],meshes[1:],reports[:-1],reports[1:],strict=True):
        local=match(old["components"],new["components"],old["diameter"])
        distances=[triangle_distances(a,b),triangle_distances(b,a)]
        comparisons.append({"bijection":local,"sampled_distances":distances,
           "pass":local["bijection"] and all(d["max"]<=old["diameter"] for d in distances)})
    accepted=(all(row["border"] and not row["omitted"] and row["material"]["inside"] and flags(row["audit"])
                  for row in reports) and all(p["pass"] for p in comparisons))
    merged=meshes[-1]
    js=assets/f"{KEY}.js"
    if not reopen:
        mesh_asset(js,KEY,merged)
    actual=inventory.read_mesh_script(js,KEY)
    if any(not np.array_equal(a,b) for a,b in zip(actual,(merged.vertices.astype("<f4"),
                                                          merged.faces.astype("<u4"),
                                                          merged.points.astype("<f4")),strict=True)):
        raise ValueError("reach display differs from reopened OBJ")
    proof="mesh.json"
    row={"case":"08-narrow","layer":"RL","physical_id":member["physical_id"],"qualification":"qualified-sampled" if accepted else "partial",
         "mesh":f"assets/{KEY}.js","key":KEY,"evidence":proof,
         "first_hold":None if accepted else "reach geometry qualification gate"}
    if accepted:
        row.update(numerical_volume=reports[-1]["audit"]["topology"]["signed_volume_estimate"],
                   obj=f"assets/{KEY}-L80.obj",material_components=reports[-1]["material"]["components"])
    return {"case":"08-narrow","task":"reach","physical_id":member["physical_id"],"levels":reports,
            "transitions":comparisons,"geometry":row},[row]


def interrupt(directory,phase,ordinal,path,payload):
    request=environ.get("URU_02G1_INTERRUPT")
    if request!=f"C04:{phase}-{ordinal}":
        return
    if phase=="half":
        # Keep the half-written attempt outside the admitted checkpoint.
        # The underlying batch remains absent and is retried from its addresses.
        partial={"schema":payload["schema"],"rows":payload["rows"][:len(payload["rows"])//2]}
        records.write(directory/(path.name+".unpublished"),partial)
    records.write(directory/"interruption.json",{"phase":phase,"batch_number":ordinal,
                                                   "file":path.name,"checkpointed":path.is_file()})
    raise RuntimeError(f"C04 controlled interruption {phase}-{ordinal}")


def produce(directory,context,upstream):
    checkpoints=context.output/"checkpoints"/"C04"
    handler=lambda phase,i,path,payload:interrupt(directory,phase,i,path,payload)
    member,samples,facts=recover08.complete(context.parent,checkpoints,context.workers,checkpoint=handler)
    local=directory/"batches"
    local.mkdir()
    for name in sorted(checkpoints.iterdir()):
        if name.name=="roster.json" or name.suffixes==[".json",".gz"]:
            copyfile(name,local/name.name)
    audit,assets=geometry(directory,samples,member)
    records.write(directory/"mesh.json",audit)
    records.write(directory/"recovery.json",facts)
    records.write(directory/"gallery-assets.json",assets)


def read(directory,context,upstream):
    member,samples,facts=recover08.complete(context.parent,directory/"batches",context.workers,only_verify=True)
    audit,assets=geometry(directory,samples,member,reopen=True)
    for name,content in (("mesh.json",audit),("recovery.json",facts),("gallery-assets.json",assets)):
        if records.encoded(records.read(directory/name))!=records.encoded(content):
            raise ValueError("reach recovery report detached from samples or assets")
    attempts=sum(row["prior_pending"] for row in facts.values())
    pending=sum(row["attempted_open"] for row in facts.values())
    identity=member["physical_id"]
    return records.result("C04",[
        records.claim("08 Narrow RL point completion","ACCEPT" if not pending else "PARTIAL",
                      "replayed all original flat indices",physical=identity,proof=("recovery.json",)),
        records.claim("08 Narrow RL mesh","ACCEPT" if "obj" in assets[0] else "PARTIAL",
                      "three registered numerical refinements, signed shells and material witness",
                      physical=identity,proof=("mesh.json","gallery-assets.json"))],
        {"attempted":attempts,"attempted_open":pending,"unattempted":0,"levels":len(facts)})
