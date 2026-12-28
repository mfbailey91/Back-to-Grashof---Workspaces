"""Scope-bound layer inventory and targeted 02G reconstruction disposition."""
from base64 import b64decode
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from csv import DictReader,DictWriter
from gzip import decompress
from pathlib import Path
import json

import numpy as np

from ..uru_02f.request import digest
from ..uru_02f5d.reconstruct.mesh_manifest import digest_file,reopen_obj,write_obj
from ..uru_02f5e.gallery_build import TAGS,mesh_asset
from ..uru_02f5e.registry import load,read_registry,write
from ..uru_02f5e.sections import slice_mesh
from . import mesh_checks,partial
from .mesh_stage import reopen,seal


STATUSES={"exact analytic":"analytic","analytic empty":"exact-empty",
          "qualified sampled contour":"qualified-sampled","partial or unavailable contour":"partial"}
CONTROLLED_RELATIONS=(("FL","RL"),("FL","F0"),("F0","R0"),("RL","R0"))


def read_mesh_script(source,key):
    text=Path(source).read_text()
    tag="UruMesh("
    if not text.startswith(tag) or not text.endswith(");\n"):
        raise ValueError("unrecognized parent mesh asset")
    string,blob=json.loads("["+text[len(tag):-3]+"]")
    if (string!=key or set(blob)-{"layout"}!={"vertices","faces","points"}
        or blob.get("layout","xyz flat, little endian, gzip")!="xyz flat, little endian, gzip"):
        raise ValueError("parent mesh key belongs to different layer")
    v,f,p=tuple(np.frombuffer(decompress(b64decode(blob[field],validate=True)),dtype=dtype).reshape(-1,3)
                for field,dtype in (("vertices","<f4"),("faces","<u4"),("points","<f4")))
    if not np.isfinite(v).all() or not np.isfinite(p).all() or (len(f) and f.max()>=len(v)):
        raise ValueError("nonfinite or detached parent mesh coordinate")
    return v,f,p


def reopen_parent(context):
    atlas=context["release5e"]/"atlas"
    summary=load(atlas/"atlas.json")
    registry=read_registry(context["release5e"]/"prepared/registry.json")
    if summary["registry"]!=registry["sha256"]:
        raise ValueError("five-stop atlas scope changed")
    members={item["case"]:item for item in registry["members"]}
    by_case={}
    observed={}
    for row in summary["cases"]:
        key=row["case"]
        member=members.pop(key)
        if row["physical"]!=member["physical"] or row["physical_id"]!=member["physical_id"]:
            raise ValueError("atlas row detached from calibrated physical scope")
        if set(row["layers"])!=set(TAGS):
            raise ValueError("missing original reach or pointing task")
        for name,layer in row["layers"].items():
            asset=layer["mesh"]
            digest_seen=digest_file(atlas/asset)
            if layer.get("mesh_sha256",digest_seen)!=digest_seen:
                raise ValueError("parent mesh asset changed")
            if asset not in observed:
                vertices,faces,points=read_mesh_script(atlas/asset,layer["key"])
                observed[asset]={"sha256":digest_seen,"vertices":len(vertices),"triangles":len(faces),
                                 "points":len(points),"point_values":points[:2].tolist()}
            task="reach" if name.startswith("R") else "full-pointing"
            if (layer["physical_id"]!=member["physical_id"] or layer.get("task",task)!=task
                or ("task" not in layer and (row["cohort"]!="control" or not layer["key"].endswith("-"+name)))):
                raise ValueError("old asset linked to wrong physical task")
        by_case[key]=row
    if members or len(by_case)!=40:
        raise ValueError("parent registry does not reopen all primary and control rows")
    return atlas,by_case,observed


def read_contract(path):
    with path.open(newline="") as stream:
        return list(DictReader(stream))


def historical_status(layer):
    if layer["geometry"]=="empty" and layer["region_status"]=="EMPTY":
        return "analytic empty"
    if layer["geometry"]=="radial" and layer["region_status"]=="NONEMPTY":
        return "exact analytic"
    return layer["mesh_status"]


def inherited(row,tag,registered,observed,atlas):
    layer=row["layers"][tag]
    status=STATUSES[historical_status(layer)]
    lower_dimensional=row["case"].startswith("09-") and tag=="F0"
    if lower_dimensional:
        p=observed[layer["mesh"]]
        if p["points"]!=1 or p["point_values"]!=[[0,0,0]] or p["triangles"]==0:
            raise ValueError("ideal 09 origin or sphere missing")
        radial=layer["intervals"]
        if [v["hi"]["bounds"] for v in radial]!=[["0","0"],["3/2","3/2"]]:
            raise ValueError("ideal 09 dimension strata altered")
        status="lower-dimensional"
    if status=="exact-empty":
        p=observed[layer["mesh"]]
        if p["points"] or p["triangles"]:
            raise ValueError("exact empty layer has rediscovered geometry")
    proof=row["proofs"]
    if not (atlas/proof).is_file():
        raise ValueError("parent proof link missing")
    return {**registered,"status":status,"source_stage":"parent5e","mesh":layer["mesh"],"key":layer["key"],
            "mesh_sha256":observed[layer["mesh"]]["sha256"],"obj":row["geometry"] if status!="partial" else None,
            "proof":proof,"first_hold":"parent contour failed qualification" if status=="partial" else None,
            "numerical_volume":0. if lower_dimensional else layer.get("topology",{}).get("signed_volume_estimate"),
            "analytic_volume":layer.get("analytic_volume"),"mesh_status":historical_status(layer),
            "region_status":layer["region_status"],"geometry":layer["geometry"],"bounds":layer["bounds"],
            "dimensions":layer.get("dimensions",[]),"sections":row["sections"],
            "volume_status":layer.get("volume_status","withheld")}


def target(job):
    case,tag,physical,identity,root=job
    key=f"{case}-{tag}"
    path=root/"attempts"/key
    asset_dir=root/"assets"
    try:
        mesh,report=partial.compute((case,tag,physical,path))
    except (ValueError,ArithmeticError) as exc:
        return {"case":case,"layer":tag,"physical_id":identity,"status":"withheld","mesh":None,
                "obj":None,"first_hold":str(exc),"study":str(path.relative_to(root)),"work_counts":{}}
    sampled=report["chart_analysis"]
    checks=mesh_checks.inspect(mesh,{}) if len(mesh.faces) else None
    fault_seed={"safe_border_and_transition":sampled["mesh_status"]=="qualified sampled contour",
                "geometric_contacts":checks is not None and not checks["nonmanifold_vertex_links"] and
                    not checks["contacts"]["possible_unintended_intersections"]}
    accepted=all(fault_seed.values())
    proof=asset_dir/(key+".json")
    js=asset_dir/(key+".js")
    mesh_asset(js,key,mesh)
    stable=None
    if accepted:
        out=asset_dir/(key+".obj")
        write_obj(out,{tag:mesh})
        reopen_obj(out,{tag:mesh})
        stable=str(out.relative_to(root))
    sections={k:slice_mesh(mesh,axis,0) for axis,k in enumerate(("YZ","XZ","XY"))}
    record={"case":case,"layer":tag,"physical_id":identity,
            "status":"qualified-sampled" if accepted else "partial","key":key,
            "mesh":str(js.relative_to(root)),"mesh_sha256":digest_file(js),
            "obj":stable,"obj_sha256":None if stable is None else digest_file(root/stable),
            "first_hold":None if accepted else next(k for k,v in fault_seed.items() if not v),
            "quality_checks":fault_seed,"work_counts":report["counts"],
            "study":str((path/"study.json").relative_to(root)),
            "numerical_volume":sampled["topology"]["signed_volume_estimate"] if accepted else None,
            "mesh_status":sampled["mesh_status"] if accepted else "partial or unavailable contour",
            "region_status":"NONEMPTY" if len(mesh.faces) else "OPEN",
            "geometry":"mesh" if len(mesh.faces) else "unknown","bounds":sampled["topology"]["bounds"],
            "volume_status":"numerical estimate" if accepted else "withheld","sections":sections,
            "matrix":local_matrix(report),"proof":str(proof.relative_to(root))}
    write(proof,seal({"record":record,"export_audit":checks}))
    return record


def local_matrix(report):
    return {n:{"known":v["known"],"counts":v["counts"],"attempted":v["targeted"].get("recorded"),
               "unattempted":v["targeted"].get("unattempted"),"attempted_open":v["targeted"].get("attempted_open"),
               "outer_contact_cases":v["targeted"].get("outer_contact_cases"),
               "strict_one_sided":len(v["targeted"].get("strict_one_sided_indices",[])),
               "sign_conflicts":v["targeted"].get("float_sign_conflicts")}
            for n,v in report["stage_levels"].items()}


def combine(context,assets,signed):
    atlas,cases,found=reopen_parent(context)
    contract=read_contract(context["kit"]/"contracts/atlas.csv")
    control=read_contract(context["kit"]/"contracts/controls.csv")
    expected={(p["case"],tag) for p in cases.values() if p["cohort"]=="primary" for tag in TAGS}
    if len(contract)!=120 or {(p["case"],p["layer"]) for p in contract}!=expected:
        raise ValueError("primary coverage matrix has an orphan or duplicate")
    controls=set()
    for row in control:
        member=cases[row["case"]]
        if member["physical_id"]!=row["physical_id"] or member["cohort"]!="control" or row["case"] in controls:
            raise ValueError("control roster detached or duplicated")
        controls.add(row["case"])
    if len(controls)!=10:
        raise ValueError("wrong open-shoulder control count")
    output=[]
    for spec in contract:
        case,tag=spec["case"],spec["layer"]
        parent=cases[case]
        parent_status=historical_status(parent["layers"][tag])
        task="reach" if tag.startswith("R") else "full-pointing"
        if task!=spec["task"] or parent_status!=spec["prior_status"] or spec["physical_id"]!=parent["physical_id"]:
            raise ValueError("atlas study row moved physical identity or historical status")
        if (case,tag) in assets:
            result={**spec,**assets[case,tag],"source_stage":"02G.2"}
        elif tag=="FL" and case in signed:
            result={**spec,**signed[case],"proof":signed[case].get("audit"),"source_stage":"02G.1"}
        else:
            result=inherited(parent,tag,spec,found,atlas)
        output.append(result)
    held=sum(r["status"] in ("partial","withheld") for r in output)
    return {"schema":"uru.02g.atlas-inventory.v1","rows":output,
            "controls":[{"case":case,"physical_id":cases[case]["physical_id"],"source_stage":"parent5e"}
                        for case in sorted(controls)],"old_counts":dict(Counter(x["prior_status"] for x in contract)),
            "status_counts":dict(Counter(x["status"] for x in output)),"held":held,
            "mesh_assets_reopened":len(found),
            "relations":{"checked_profiles":40,"constraints":CONTROLLED_RELATIONS,
                "scope":"same calibrated frame, closed joint subsets, and existence for any direction",
                "grade_basis":"universal implies existential, additional physical stops imply ideal membership",
                "mesh_comparison":"separate study and no inferred grading across approximate surfaces"}}


def inventory_stage(destination,context):
    for name in ("attempts","assets"):
        (destination/name).mkdir()
    _,cases,_=reopen_parent(context)
    jobs=[(case,tag,cases[case]["physical"],cases[case]["physical_id"],destination) for case,tag in partial.TARGETS]
    records=[]
    with ProcessPoolExecutor(max_workers=min(3,context["workers"])) as pool:
        for answer in pool.map(target,jobs):
            records.append(answer)
    existing=reopen(load(context["output"]/"stages/02G.1/mesh_audit.json"))["records"]
    rows={(row["case"],row["layer"]):row for row in records}
    coverage=combine(context,rows,existing)
    write(destination/"coverage.json",seal(coverage))
    write(destination/"mesh_audit.json",seal({"schema":"uru.02g.mesh-inventory.v1","attempts":records,
                                             "signed":{k:v["status"] for k,v in existing.items()}}))
    fields=("case","layer","task","physical_id","prior_status","status","action","source_stage","mesh","obj","proof",
            "first_hold","numerical_volume")
    with (destination/"coverage.csv").open("x",newline="") as stream:
        writer=DictWriter(stream,fieldnames=fields,extrasaction="ignore")
        writer.writeheader()
        writer.writerows(coverage["rows"])
    return {"decision":"PARTIAL" if coverage["held"] else "ACCEPT",
            "summary":"Reopened all primary layers and separate ten shoulder controls",
            "work_counts":{"layers":len(coverage["rows"]),"controls":len(coverage["controls"]),
                           "partial_attempts":len(records)+len(existing),"held":coverage["held"]}}


def verify_inventory(destination,context):
    audit=reopen(load(destination/"mesh_audit.json"))
    attempts={(row["case"],row["layer"]):row for row in audit["attempts"]}
    if len(attempts)!=len(partial.TARGETS) or set(attempts)!=set(partial.TARGETS):
        raise ValueError("targeted reach or Typical attempt missing")
    _,cases,_=reopen_parent(context)
    for row in attempts.values():
        if row["status"]=="withheld":
            if row["obj"] or not row["first_hold"]:
                raise ValueError("undocumented held targeted reconstruction")
            continue
        study=load(destination/row["study"])
        proof=reopen(load(destination/row["proof"]))
        if proof["record"]!=row or row["matrix"]!=local_matrix(study) or row["work_counts"]!=study["counts"]:
            raise ValueError("targeted receipt and reported counts differ")
        partial.recheck_lattices(row["case"],row["layer"],cases[row["case"]]["physical"],
                                 (destination/row["study"]).parent,study)
        if row["status"]=="qualified-sampled":
            path=destination/row["obj"]
            geometry=mesh_checks.read_obj(path,row["layer"])
            if digest_file(path)!=row["obj_sha256"] or mesh_checks.inspect(geometry,{})!=proof["export_audit"]:
                raise ValueError("targeted certified mesh failed reopen")
        elif row["obj"] or row["numerical_volume"] is not None:
            raise ValueError("partial targeted surface promoted")
    earlier=reopen(load(context["output"]/"stages/02G.1/mesh_audit.json"))["records"]
    old=combine(context,attempts,earlier)
    actual=reopen(load(destination/"coverage.json"))
    if digest(old)!=digest({k:v for k,v in actual.items() if k!="sha256"}):
        raise ValueError("coverage differs from task-bound asset replay")
    with (destination/"coverage.csv").open(newline="") as stream:
        rows=list(DictReader(stream))
    if len(rows)!=len(old["rows"]) or any(any(str(row.get(k) if row.get(k) is not None else "")!=v
            for k,v in csvrow.items()) for row,csvrow in zip(old["rows"],rows,strict=True)):
        raise ValueError("coverage CSV no longer describes the audited tasks")
    return actual
