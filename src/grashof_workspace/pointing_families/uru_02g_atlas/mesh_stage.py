"""Run, publish and independently reopen the 02G signed surface studies."""
from fractions import Fraction as Q

import numpy as np

from ..uru_02f.request import digest
from ..uru_02f5d.reconstruct.mesh_manifest import digest_file,reopen_obj,write_obj
from ..uru_02f5e.contour_study import triangle_distances
from ..uru_02f5e.gallery_build import mesh_asset
from ..uru_02f5e.registry import load,read_registry,write
from ..uru_02f5e.sections import slice_mesh
from ..uru_02f5f import verify_edges,verify_shoulders,verify_topology
from . import mesh_checks,signed


ARM_ORDER=("10","06","02")
POLICY={"levels":signed.LEVELS,"edge_leaves":signed.EDGE_LEAVES,
        "radial_bracket":str(signed.BRACKET),"shell_inset":str(signed.SHELL_INSET),
        "final_component_volume_relative_difference":0.045,
        "surface_error":"sampled point-to-triangle versus preceding patch diameter",
        "intersection_tolerance_model_units":2e-12}


def seal(value):
    return {**value,"sha256":digest(value)}


def reopen(value):
    if value!=seal({k:v for k,v in value.items() if k!="sha256"}):
        raise ValueError("mesh evidence seal changed")
    return value


def authority(context):
    registry=read_registry(context["release5e"]/"prepared/registry.json")
    packet=reopen(load(context["release5f"]/"topology/topology_package.json"))
    if packet["registry"]!=registry["sha256"]:
        raise ValueError("signed topology proof belongs to another registry")
    members={r["case"]:r for r in registry["members"]}
    return packet,members


def qualified(audit,components):
    rows=audit["topology"]["components"]
    return (len(rows)==components and audit["witness_bijection"] and not audit["nonmanifold_vertex_links"]
            and not audit["contacts"]["possible_unintended_intersections"]
            and all(p["boundary_edges"]==p["nonmanifold_edges"]==p["inconsistent_edges"]==p["degenerate_faces"]==0
                    and p["euler"]==2 and p["winding"]=="outward" for p in rows))


def crossing_points(witnesses,mesh):
    result={}
    for name,(x,y,z) in witnesses.items():
        section=slice_mesh(mesh,2,z)
        crossings=[]
        for (xa,ya,_),(xb,yb,_) in section["segments"]:
            if ya==0==yb:
                crossings.extend((xa,xb))
            elif min(ya,yb)<=0<=max(ya,yb) and ya!=yb:
                crossings.append(xa+(xb-xa)*(-ya)/(yb-ya))
        distinct=[]
        for v in sorted(crossings):
            if not distinct or abs(v-distinct[-1])>1e-8:
                distinct.append(v)
        inside=sum(v>x for v in distinct)%2==1
        result[name]={"cut":"Z","offset":z,"inspect_tip":[x,y,z],"line_crossings_x":distinct,
                      "inside_export_section":inside,"segments":section["segments"]}
    return result


def mesh_level(path,key,mesh,labels,evidence,witnesses,physical_id):
    write_obj(path,{"FL":mesh})
    roundtrip=reopen_obj(path,{"FL":mesh})
    reopened=mesh_checks.read_obj(path,"FL")
    quality=mesh_checks.inspect(reopened,witnesses)
    for name,row in quality["witnesses"].items():
        if len(row["inside"])==1:
            measured=quality["topology"]["components"][row["inside"][0]]["signed_volume"]
            reference=evidence["quadrature"][name]
            reference["mesh_signed_volume"]=measured
            reference["mesh_minus_quadrature"]=None if measured is None else measured-reference["volume"]
    sections=crossing_points(witnesses,reopened)
    row={"mesh_file":path.name,"mesh_sha256":digest_file(path),
         "material_sha256":digest_file(path.with_suffix(".mtl")),"mesh_roundtrip":roundtrip,
         "audit":quality,"sections":sections,"physical_id":physical_id,"layer":"FL","task":"full-pointing",
         "evidence":evidence,"triangle_chart_inventory":{tag:labels.count(tag) for tag in sorted(set(labels))}}
    write(path.with_suffix(".json"),seal(row))
    return reopened,row


def transition(low,high,previous,following):
    a=triangle_distances(low,high)
    b=triangle_distances(high,low)
    tol=previous["evidence"]["sampled_patch_diameter"]
    first=previous["evidence"]["quadrature"]
    second=following["evidence"]["quadrature"]
    return {"coarse":previous["evidence"]["resolution"],"fine":following["evidence"]["resolution"],
            "coarse_to_fine":a,"fine_to_coarse":b,"preceding_patch_diameter":tol,
            "pass":a["max"]<=tol and b["max"]<=tol,
            "quadrature_refinement_deltas":{name:v["volume"]-first[name]["volume"] for name,v in second.items()}}


def build_signed(job):
    arm,member,source,root=job
    physical=member["physical"]
    proof=verify_topology.reopen(physical,source["cover"])
    valid={}
    for witness in source["witnesses"]:
        verify_topology.verify_witness(physical,witness)
        valid[witness["band"]]=tuple(map(float,map(Q,witness["tip"])))
    key=member["case"]+"-FL"
    stages=root/"levels"/member["case"]
    stages.mkdir()
    data=signed.scope_data(physical,proof)
    all_rows=[]
    comparisons=[]
    prior_mesh=None
    for i,level in enumerate(signed.LEVELS,1):
        mesh,labels,evidence=signed.construct(physical,proof,level,data)
        reopened,row=mesh_level(stages/f"{key}-L{i}.obj",key,mesh,labels,evidence,valid,member["physical_id"])
        if prior_mesh is not None:
            comparisons.append(transition(prior_mesh,reopened,all_rows[-1],row))
        all_rows.append(row)
        prior_mesh=reopened
    final=all_rows[-1]
    components=len(valid)
    pass_layers=all(qualified(row["audit"],components) for row in all_rows)
    pass_sections=all(k["inside_export_section"] for row in all_rows for k in row["sections"].values())
    final_integrals=final["evidence"]["quadrature"]
    pass_volume=all("mesh_signed_volume" in row and row["mesh_signed_volume"] is not None
                   and abs(row["mesh_minus_quadrature"])<=POLICY["final_component_volume_relative_difference"]*row["volume"]
                   for row in final_integrals.values())
    accepted=pass_layers and pass_sections and pass_volume and all(v["pass"] for v in comparisons)
    reasons=[key for key,good in (("mesh audit",pass_layers),("section crossings",pass_sections),
                 ("volume cross-check",pass_volume),("refinement distances",all(v["pass"] for v in comparisons))) if not good]
    output=root/"assets"
    final_dir=stages/f"{key}-L{len(signed.LEVELS)}.obj"
    export=None
    if accepted:
        export=output/f"{key}.obj"
        write_obj(export,{"FL":prior_mesh})
        reopen_obj(export,{"FL":prior_mesh})
    js=output/f"{key}.js"
    mesh_asset(js,key,prior_mesh)
    observed=final["audit"]["topology"]
    report={"case":member["case"],"layer":"FL","physical_id":member["physical_id"],"task":"full-pointing",
            "units":"model","source_topology_proof":proof["proof"],
            "component_witnesses":{p["band"]:{"exact_tip":p["tip"],"proof":p["disk_sha256"] if "disk_sha256" in p else digest(p)} for p in source["witnesses"]},
            "status":"qualified-sampled" if accepted else "partial","first_hold":None if accepted else reasons[0],
            "holds":reasons,"continuous_components":components,
            "mesh_shells":len(observed["components"]),"numerical_volume":observed["signed_volume_estimate"] if accepted else None,
            "meridian_integrals":final_integrals,"transition_events":data[-1]["events"],
            "levels":[str((stages/entry["mesh_file"]).relative_to(root)) for entry in all_rows],
            "transitions":comparisons,"sections":final["sections"],
            "proof_scope":"continuous physical set from separately checked signed bands, numerical surface",
            "bounds":observed["bounds"],"volume_status":"numerical estimate" if accepted else "withheld",
            "mesh_status":"qualified sampled contour" if accepted else "partial or unavailable contour",
            "region_status":"NONEMPTY","geometry":"mesh","key":key,
            "mesh":str(js.relative_to(root)),"mesh_sha256":digest_file(js),
            "obj":None if export is None else str(export.relative_to(root)),
            "obj_sha256":None if export is None else digest_file(export),
            "diagnostic_obj":str(final_dir.relative_to(root)),"audit":f"assets/{key}.json"}
    write(output/f"{key}.json",seal(report))
    return report


def signed_stage(destination,context):
    topology,members=authority(context)
    (destination/"assets").mkdir()
    (destination/"levels").mkdir()
    records=[]
    # Construction order starts with the smaller polar bands on arm 10.
    for arm in ARM_ORDER:
        member=members[arm+"-narrow"]
        try:
            records.append(build_signed((arm,member,topology["profiles"][arm],destination)))
        except (ValueError,ArithmeticError) as exc:
            records.append({"case":member["case"],"layer":"FL","physical_id":member["physical_id"],
                "status":"withheld","first_hold":str(exc),"mesh":None,"obj":None})
    result={"schema":"uru.02g.signed-surfaces.v1","policy":POLICY,"parent":topology["sha256"],
            "records":{row["case"]:row for row in records}}
    write(destination/"mesh_audit.json",seal(result))
    return records


def verify_signed(destination,context):
    packet,members=authority(context)
    report=reopen(load(destination/"mesh_audit.json"))
    if (report["schema"]!="uru.02g.signed-surfaces.v1" or report["parent"]!=packet["sha256"]
        or set(report["records"])!={arm+"-narrow" for arm in ARM_ORDER}
        or digest(report["policy"])!=digest(POLICY)):
        raise ValueError("misbound signed mesh inventory")
    for case,row in report["records"].items():
        member=members[case]
        if row["physical_id"]!=member["physical_id"]:
            raise ValueError("mesh scope changed")
        if row["status"]=="withheld":
            if row["obj"] is not None or not row["first_hold"]:
                raise ValueError("unexplained mesh hold")
            continue
        key=row["key"]
        sidecar=reopen(load(destination/row["audit"]))
        if sidecar!=seal(row) or digest_file(destination/row["mesh"])!=row["mesh_sha256"]:
            raise ValueError("mesh report or display payload changed")
        source=packet["profiles"][case[:2]]
        checked=verify_topology.reopen(member["physical"],source["cover"])
        valid={}
        for witness in source["witnesses"]:
            verify_topology.verify_witness(member["physical"],witness)
            valid[witness["band"]]=tuple(map(float,map(Q,witness["tip"])))
        reopened=[]
        facts=[]
        model=signed.scope_data(member["physical"],checked)
        lengths=tuple(map(Q,member["physical"]["abc"]))
        for obs,policy in zip(row["levels"],POLICY["levels"],strict=True):
            path=destination/obs
            fact=reopen(load(path.with_suffix(".json")))
            if (digest_file(path)!=fact["mesh_sha256"]
                or digest_file(path.with_suffix(".mtl"))!=fact["material_sha256"]
                or fact["physical_id"]!=member["physical_id"] or fact["evidence"]["resolution"]!=list(policy)):
                raise ValueError("altered signed level or policy")
            geom=mesh_checks.read_obj(path,"FL")
            described,_,expected=signed.construct(member["physical"],checked,policy,model)
            if (not np.array_equal(described.vertices,geom.vertices) or not np.array_equal(described.faces,geom.faces)
                or expected["scope"]!=fact["evidence"]["scope"] or expected["charts"]!=fact["evidence"]["charts"]
                or any(expected["quadrature"][band][name]!=fact["evidence"]["quadrature"][band][name]
                       for band in expected["quadrature"] for name in expected["quadrature"][band])):
                raise ValueError("signed OBJ or quadrature detached from boundary geometry")
            independent=mesh_checks.inspect(geom,valid)
            if (independent!=fact["audit"] or crossing_points(valid,geom)!=fact["sections"]):
                raise ValueError("signed OBJ failed independent geometric checks")
            for r,bounds in fact["evidence"]["radius_packets"].items():
                r=Q(r)
                envelope=verify_edges.check(lengths,r*r,bounds["edge_packet"])
                mode,shoulder=verify_shoulders.shoulder_bound(lengths,r*r)
                if (envelope is None or shoulder is None or any(envelope[k]!=bounds[k] for k in ("L","U"))
                    or mode!=bounds["shoulder_mode"] or shoulder.json()!=bounds["B"]):
                    raise ValueError("signed radial bounds did not reopen")
            reopened.append(geom)
            facts.append(fact)
        comparisons=[transition(a,b,l,r) for a,b,l,r in zip(reopened[:-1],reopened[1:],facts[:-1],facts[1:],strict=True)]
        if comparisons!=row["transitions"]:
            raise ValueError("signed refinement envelope changed")
        final=facts[-1]["evidence"]["quadrature"]
        qualified_status=(all(qualified(fact["audit"],len(valid)) for fact in facts)
            and all(k["inside_export_section"] for fact in facts for k in fact["sections"].values())
            and all("mesh_signed_volume" in a and a["mesh_signed_volume"] is not None and
                    abs(a["mesh_minus_quadrature"])<=POLICY["final_component_volume_relative_difference"]*a["volume"]
                    for a in final.values()) and all(x["pass"] for x in comparisons))
        if (row["status"]=="qualified-sampled")!=qualified_status:
            raise ValueError("mesh grade differs on quality replay")
        if qualified_status:
            if digest_file(destination/row["obj"])!=row["obj_sha256"]:
                raise ValueError("published signed OBJ detached")
            reopen_obj(destination/row["obj"],{"FL":reopened[-1]})
        elif row["obj"] is not None or row["numerical_volume"] is not None:
            raise ValueError("partial surface promoted to a solid export")
    return report


def stage(stage_id,destination,context):
    if stage_id=="02G.1":
        rows=signed_stage(destination,context)
        accepted=sum(row["status"]=="qualified-sampled" for row in rows)
        return {"decision":"ACCEPT" if accepted==len(rows) else "PARTIAL",
                "summary":"Signed meridian meshes and separately verified continuous component witnesses",
                "work_counts":{"attempted":len(rows),"qualified":accepted}}
    from .inventory import inventory_stage
    return inventory_stage(destination,context)


def verify(stage_id,destination,context):
    if stage_id=="02G.1":
        return verify_signed(destination,context)
    from .inventory import verify_inventory
    return verify_inventory(destination,context)
