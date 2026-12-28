"""Research atlas assembled from verified stage evidence and actual exports."""
from base64 import b64decode
from collections import Counter
import csv
from fractions import Fraction as Q
from gzip import decompress
from html import escape
from pathlib import Path
from shutil import copy2
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from ..uru_02f5d.reconstruct.mesh_manifest import reopen_obj, write_obj
from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02f5e.gallery_build import gzip64, script
from ..uru_02f5e.model import solve_chain
from ..uru_02f5e.registry import legal, physical_id
from ..uru_02g1.archives import entries, recover
from ..uru_02g1.gallery import js_args
from . import records, triangles, download_checks
from .geometry_readback import path_for


WEB = "docs/paper/interactive/uru_joint_workspace_atlas_02g2"
RENDER = "docs/paper/interactive/uru_joint_workspace_atlas_02g"
TAGS = ("R0","F0","RL","FL")
BROWSER_EXPORTS = {"OBJ", "MTL", "OBJ manifest", "section JSON", "section CSV", "point JSON", "PNG", "GLB"}
BROWSER_CONTROLS = {
    "normal and fallback 40-route articulation", "five atlas views", "origin direction isolation",
    "exact coordinate reentry", "negative elbow export", "centered material cut", "tangent point",
    "missing layer export status", "diagnostic opt-in", "analytical comparison", "unknown tip", "mobile",
}
SCREENSHOTS = {"arm10.png", "comparison.png", "mobile.png"}


def tied(context, stage, name):
    root = context.output / "stages" / stage
    p = records.member(root, name)
    packet = records.unseal(records.read(root / "stage.json"))
    if packet["files"].get(name) != records.sha(p):
        raise ValueError(f"{stage} evidence is detached: {name}")
    return p


def safe_copy(p, root, relative):
    target = root / relative
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("invalid atlas asset path")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        if records.sha(target) != records.sha(p):
            raise ValueError("conflicting atlas asset path")
    else:
        copy2(p, target)
    return target


def value_status(evidence):
    yes, no = "YES" in evidence, "NO" in evidence
    return "CONFLICT" if yes and no else "YES" if yes else "NO" if no else "OPEN"


def aggregate_positions(identity, entries):
    by_tip = {}
    for item in entries:
        key = tuple(str(Q(x)) for x in item["p"])
        by_tip.setdefault(key, []).append(item)
    result=[]
    for tip, items in by_tip.items():
        reach, full, full_proof = [], [], None
        for value in items:
            direction, ray = value.get("direction"), value.get("ray")
            if ray is not None and direction=="YES" and value.get("pose") and value.get("proof"):
                reach.append("YES")
            if direction=="NO" and ray is not None and value.get("proof"):
                full.append("NO")
            if value.get("full")=="YES" and value.get("full_proof"):
                full.append("YES")
                reach.append("YES")
                full_proof = value["full_proof"]
            if ray is None and value.get("reach") in {"YES","NO"} and value.get("proof"):
                reach.append(value["reach"])
                if value["reach"]=="NO":
                    full.append("NO")
        position={"physical_id":identity,"p":list(tip),"task":"tip position","frame":"shoulder XYZ","units":"model"}
        result.append({"id":records.digest(position),**position,"reach":value_status(reach),
                       "full":value_status(full),"full_proof":full_proof})
    return result


def section_comparisons(context):
    """Read checked comparison attachments. A PNG never decides membership."""
    stages = context.output / "stages"
    sec = {}
    for stage in ("D04","D05","D06"):
        if (stages / stage / "gallery_sections.json").is_file():
            for row in records.read(tied(context,stage,"gallery_sections.json")):
                if row["case"] in sec:
                    continue
                figure = tied(context,stage,row["figure"])
                evidence = tied(context,stage,row["evidence"])
                sec[row["case"]] = (stage, row, figure, evidence)
    arm10="10-narrow"
    if arm10 not in sec and (stages / "D04/arm10_comparison.png").is_file():
        sec[arm10] = ("D04", {"case":arm10,"title":"Arm 10 Narrow positive X at z = 1.4",
                            "plane":"XY","offset":"1.4"},tied(context,"D04","arm10_comparison.png"),
                      tied(context,"D04","signed_section_details.json"))
    if (stages / "D05/typical_section_details.json").is_file():
        source=tied(context,"D05","typical_section_details.json")
        figure=tied(context,"D05","typical_comparison.png")
        for name,data in records.read(source).items():
            if name not in sec:
                sec[name]=("D05",{"case":name,"title":f"{name} and Typical90 reference sections",
                                  "plane":"XY","offset":data["plane"]["offset"]},figure,source)
    return sec


def old_input(context):
    parent = context.parent / "stages/C08/atlas"
    doc = records.read(parent / "atlas.json")
    inventory = records.unseal(records.read(parent/"manifest.json"))["files"]
    return parent, doc, inventory


def profiles(context):
    path = tied(context,"D07","topology.csv")
    other = tied(context,"D07","scalar_events.csv")
    with path.open(newline="") as f:
        topo=list(csv.DictReader(f))
    with other.open(newline="") as f:
        scalar=list(csv.DictReader(f))
    if len(topo)!=108 or len(scalar)!=18:
        raise ValueError("topology or scalar roster differs")
    return topo, scalar


def research_pages(root, context, cases, comparisons):
    top, scalars = profiles(context)
    def page(title, content):
        return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                '<link rel="stylesheet" href="style.css"><main class="wrap"><p><a href="index.html">Back to workspace atlas</a>'
                '</p><h1>'+escape(title)+'</h1>'+content+'</main></html>')
    def body(rows, keys, id_):
        head="".join("<th>"+escape(key.replace("_"," "))+"</th>" for key in keys)
        cells="".join("<tr>"+"".join("<td>"+escape(str(row.get(key,"")))+"</td>" for key in keys)+"</tr>"
                      for row in rows)
        return f'<table id="{id_}"><thead><tr>{head}</tr></thead><tbody>{cells}</tbody></table>'
    columns = [k for k in ("arm","profile","half_ranges","S","U","V","decision","proven_count","components","reason",
                           "first_failed","basis") if any(k in r for r in top)]
    if not columns:
        columns=[key for key in top[0] if key!="physical_id"]
    counts=Counter(r["decision"] for r in top)
    study=(f'<p>{counts["ACCEPT"]} of {len(top)} topology profiles verified. '
           f'{len(top)-counts["ACCEPT"]} remain open.</p>'
           '<p><a href="parameters/topology.csv" download>Topology CSV</a> · '
           '<a href="parameters/scalar_events.csv" download>Scalar events CSV</a></p>'
           '<label>Filter topology <input id="filter" type="search" placeholder="Arm, limits, status or guard"></label>'
           +body(top,columns,"topology")+'<h2>Scalar brackets</h2>'+body(scalars,list(scalars[0]),"events")
           +'<script>document.querySelector("#filter").addEventListener("input",({target})=>{'
           'for(const row of document.querySelectorAll("#topology tbody tr"))row.hidden='
           '!row.textContent.toLowerCase().includes(target.value.toLowerCase());});</script>')
    (root/"study.html").write_text(page("Joint-limit parameter study",study))
    for name in ("topology.csv","scalar_events.csv"):
        safe_copy(tied(context,"D07",name),root,"parameters/"+name)
    index = ['<div class="section-plates">']
    for name, metadata in comparisons.items():
        index.append(f'<figure><figcaption>{escape(metadata["title"])}</figcaption>'
                     f'<img loading="lazy" src="{escape(metadata["figure"])}" style="max-width:100%" alt="Compared section">'
                     f'<p><a href="index.html#case={escape(name)}">Inspect {escape(name)}</a></p></figure>')
    from .gallery_plates import plates
    for supplied in plates(root,context,cases,tied):
        name=escape(supplied["figure"])
        evidence=escape(supplied["evidence"])
        index.append(f'<figure><figcaption>{escape(supplied["title"])}</figcaption>'
                     f'<img loading="lazy" src="sections/{name}" style="max-width:100%" alt="Research section plate">'
                     f'<p>Physical ID {escape(supplied["physical"])}</p>'
                     f'<p><a href="sections/{evidence}">Section evidence</a></p></figure>')
    index.append("</div>")
    for cohort, title in (("primary","30 primary cases"),("control","Ten open-shoulder controls")):
        index.append("<h2>"+title+"</h2><ul>")
        for row in cases:
            if row["cohort"]==cohort:
                name = escape(row["case"])
                index.append(f'<li><a href="index.html#case={name}">{name}</a></li>')
        index.append("</ul>")
    (root/"plates.html").write_text(page("Workspace section plates", "".join(index)))


def layer_data(context, inventory_row, previous):
    row = inventory_row
    wire = case_mesh_name(row)
    if wire:
        d08 = context.output / "stages/D08"
        mesh_file = path_for(context,d08,row,"JS")
        model = triangles.wire_mesh(mesh_file,row["key"])
        vertices = np.concatenate((model.xyz,model.points))
        bounds = [vertices.min(axis=0).tolist(),vertices.max(axis=0).tolist()] if len(vertices) else None
    else:
        bounds = None
    status = row["qualification"]
    layer={k:previous[k] for k in ("task","geometry","dimensions","region_status","intervals") if k in previous}
    layer.update(physical_id=row["physical_id"],qualification=status,mesh_status={
        "partial":"partial diagnostic","analytic":"exact analytic","exact-empty":"exact empty",
        "lower-dimensional":"lower-dimensional"}[status],
        proof_scope=row.get("first_hold") or "Reopened calibrated physical evidence",
        mesh=wire,mesh_sha256=row["js_sha256"],key=row["key"],bounds=bounds,
        solid_export=row["solid_export"],source_stage=row["source"],
        material_components=None,volume_status="withheld",numerical_volume=None,
        reconstruction_evidence=f'evidence/{row["case"]}-{row["layer"]}.json')
    return layer


def case_mesh_name(row):
    return "mesh/"+row["case"]+"-"+row["layer"]+".js" if row["mesh"] else None


def comparison_assets(root, sections):
    values={}
    for name,(stage,data,figure,proof) in sections.items():
        rel=f"sections/{name}.png"
        evidence=f"sections/{name}-"+proof.name
        safe_copy(figure,root,rel)
        safe_copy(proof,root,evidence)
        values[name] = {**data,"source_stage":stage,"figure":rel,"evidence":evidence}
    return values


def atlas_data(root, context, *, create):
    old, frozen, pinned = old_input(context)
    coverage = {(r["case"],r["layer"]):r for r in records.read(tied(context,"D08","export_policy.json"))}
    sections=section_comparisons(context)
    if create:
        comparisons=comparison_assets(root,sections)
    else:
        comparisons={}
        for name,(stage,data,figure,proof) in sections.items():
            rel=f"sections/{name}.png"
            evidence=f"sections/{name}-"+proof.name
            if records.sha(records.member(root,rel))!=records.sha(figure) or records.sha(records.member(root,evidence))!=records.sha(proof):
                raise ValueError("displayed section comparison differs from checked stage")
            comparisons[name]={**data,"source_stage":stage,"figure":rel,"evidence":evidence}
    directory=context.output / "stages/D08"
    signed_path=context.output/"stages/D04/signed_section_details.json"
    signed=records.read(tied(context,"D04","signed_section_details.json")) if signed_path.is_file() else {}
    data=[]
    for original in frozen["cases"]:
        name=original["case"]
        fields=("arm","case","cohort","existence","physical","physical_id","poses","profile","reduced_key","model")
        row={k:original[k] for k in fields}
        if physical_id(row["physical"])!=row["physical_id"]:
            raise ValueError("atlas row altered its exact model")
        row["inspections"]=[]
        for item in original["inspections"]:
            entry=dict(item)
            reference=entry.get("section_view")
            if reference:
                rel=f"historical/{name}-{Path(reference).name}"
                source=records.member(old,reference)
                if create:
                    safe_copy(source,root,rel)
                elif records.sha(records.member(root,rel))!=records.sha(source):
                    raise ValueError("saved section does not match its evidence")
                entry["section_view"]=rel
            for pose in ([entry["pose"]] if entry.get("pose") else [])+entry.get("other_poses",[]):
                q=pose["q_deg"]
                pivots,axis=solve_chain(row["physical"]["abc"],q)
                if not legal(row["physical"]["stops_deg"],q) or not np.allclose(pivots[-1],list(map(lambda x:float(Q(x)),entry["p"])),atol=1e-7,rtol=0):
                    raise ValueError("saved pose disagrees with calibrated FK")
                if not np.allclose(axis,pose["tool_axis"],atol=1e-7,rtol=0):
                    raise ValueError("saved wrist heading differs")
            row["inspections"].append(entry)
        row["comparison"]=comparisons.get(name)
        if name in signed and row["comparison"] is not None:
            detail=signed[name]
            proof=detail["point_and_disk"]
            if proof["physical_id"]!=row["physical_id"] or proof["disk"]["grade"]!="YES":
                raise ValueError("analytical cut detached from strictly verified tip")
            tip=detail["reflections"]["reflections"][0]["tip"]
            row["inspections"].insert(0,{"p":tip,"direction":"OPEN","ray":None,"reach":"YES","full":"YES",
                "pose":None,"proof":proof["point"],"full_proof":proof,
                "label":"Verified tip in analytical cut","section_view":row["comparison"]["figure"],
                "section":{"plane":"XY","offset":detail["plane"]["offset"]}})
        row["positions"]=aggregate_positions(row["physical_id"],row["inspections"])
        assets={}
        row["layers"]={}
        for tag in TAGS:
            inv=coverage[name,tag]
            if inv["physical_id"]!=row["physical_id"] or inv["task"]!=original["layers"][tag]["task"]:
                raise ValueError("D08 task or physical ID differs from case")
            layer=layer_data(context,inv,original["layers"][tag])
            filename=layer["reconstruction_evidence"]
            if create:
                target=root/filename
                target.parent.mkdir(exist_ok=True)
                records.write(target,inv)
            elif records.read(records.member(root,filename))!=inv:
                raise ValueError("layer evidence metadata differs from D08")
            if layer["mesh"]:
                source=path_for(context,directory,inv,"JS")
                if create:
                    safe_copy(source,root,layer["mesh"])
                installed=records.member(root,layer["mesh"])
                if records.sha(installed)!=layer["mesh_sha256"]:
                    raise ValueError("display layer does not match the D08 observed JS bytes")
                if layer["solid_export"]:
                    payload=triangles.wire_mesh(installed,layer["key"])
                    assets[tag]=Mesh(payload.xyz,payload.faces,payload.points)
            row["layers"][tag]=layer
        row["geometry"]=row["obj_manifest"]=row["export_payload"]=None
        folder=root/"cases"/name
        if assets:
            if create:
                folder.mkdir(parents=True,exist_ok=True)
            geometry=folder/"workspace.obj"
            sidecar=folder/"workspace.json"
            payload=folder/"downloads.js"
            if create:
                write_obj(geometry,assets)
            spec=records.sealed({"case":name,"physical_id":row["physical_id"],"units":"model",
                    "frame":"shoulder XYZ","layers":list(assets),"obj":records.sha(geometry),
                    "mtl":records.sha(geometry.with_suffix(".mtl")),
                    "reimport":reopen_obj(geometry,assets)})
            downloads={"obj":geometry,"mtl":geometry.with_suffix(".mtl"),"obj-spec":sidecar}
            if create:
                records.write(sidecar,spec)
                script(payload,"UruDownloads",name,{key:gzip64(path.read_bytes()) for key,path in downloads.items()})
            else:
                if records.read(sidecar)!=spec:
                    raise ValueError("export physical sidecar changed")
                actual_name,actual=js_args(payload,"UruDownloads")
                if actual_name!=name or set(actual)!=set(downloads) or any(
                    decompress(b64decode(actual[k],validate=True))!=v.read_bytes() for k,v in downloads.items()):
                    raise ValueError("actual offline download bytes changed")
            row["geometry"],row["obj_manifest"],row["export_payload"]=[p.relative_to(root).as_posix() for p in (geometry,sidecar,payload)]
        row["lookup"]=None
        row["proofs"]=f"evidence/{name}.json"
        proof=records.sealed({"physical_id":row["physical_id"],"physical":row["physical"],
                              "layers":row["layers"],"positions":row["positions"],"comparison":row["comparison"]})
        if create:
            records.write(root/row["proofs"],proof)
        elif records.read(records.member(root,row["proofs"]))!=proof:
            raise ValueError("case evidence differs from physical data")
        data.append(row)
    return {**{k:frozen[k] for k in ("arms","classes","order","aliases","levels") if k in frozen},
            "schema":"uru.02g2.atlas.v1","cases":data,"references":[],"source":records.digest(context.code),
            "scope":"Four physically distinct workspaces with exact-tip and diagnostic mesh evidence"},comparisons


def assemble(directory, context):
    root=directory/"atlas"
    root.mkdir()
    old, frozen, pinned=old_input(context)
    for name in ("index.html","atlas.js","style.css","render.js"):
        path=context.source/(WEB if name in {"atlas.js","index.html"} else RENDER)/name
        safe_copy(path,root,name)
    for name, handle in pinned.items():
        if name.startswith(("arms/","thumbs/")):
            asset=records.member(old,name)
            if records.sha(asset)!=handle:
                raise ValueError("articulated asset differs from historical manifest")
            safe_copy(asset,root,name)
    doc, comparisons=atlas_data(root,context,create=True)
    records.write(root/"atlas.json",doc)
    script(root/"atlas-data.js","UruAtlas",doc)
    research_pages(root,context,doc["cases"],comparisons)
    records.write(root/"manifest.json",records.sealed({"schema":"uru.02g2.atlas.assets.v1",
                         "atlas":records.sha(root/"atlas.json"),"files":records.inventory(root)}))
    with ZipFile(directory/"URU_02G2_Offline_Atlas.zip","x",compression=ZIP_DEFLATED,compresslevel=1) as archive:
        for name in sorted(records.inventory(root)):
            archive.write(root/name,name)
    return root


def checked_browser(directory, atlas):
    saved=records.read(directory/"browser.json")
    if saved.get("status")=="BLOCKED":
        if not saved.get("reason"):
            raise ValueError("browser execution blocker is unspecified")
        return saved
    if saved.get("status") is not None or saved.get("atlas_sha256")!=records.read(atlas/"manifest.json")["sha256"]:
        raise ValueError("browser receipt is attached to a different delivered atlas")
    document=records.read(atlas/"atlas.json")
    roster=[row["case"] for row in document["cases"]]
    if (saved.get("routes")!=roster or saved.get("fallback_routes")!=roster or saved.get("errors")!=[]
        or saved.get("external_requests")!=[] or set(saved.get("checked",[]))!=BROWSER_CONTROLS
        or set(saved.get("exports",[]))!=BROWSER_EXPORTS):
        raise ValueError("browser interaction, route, export or error ledger is incomplete")
    exact=next(r for r in document["cases"] if r["case"]=="10-narrow")
    witness=next(p for p in exact["inspections"] if p.get("component")=="negative-upper")
    if saved.get("polar_witness")!=witness["p"] or saved.get("physical_id")!=exact["physical_id"]:
        raise ValueError("polar direction witness is detached from its physical model")
    for name in SCREENSHOTS:
        data=records.member(directory/"browser",name).read_bytes()
        if data[:8]!=b"\x89PNG\r\n\x1a\n" or len(data)<1500:
            raise ValueError("screenshot is missing or invalid")
    if set(saved.get("screenshots",[]))!=SCREENSHOTS:
        raise ValueError("browser screenshot roster is incomplete")
    wire=directory/"browser/downloaded"
    names={"point.json","section.json","section.csv","workspace.json","workspace.obj","workspace.mtl","arm.glb","section.png"}
    scanned=records.inventory(wire)
    if set(scanned)!=names or scanned!=records.read(records.member(directory/"browser","downloaded.json")):
        raise ValueError("downloaded asset inventory differs")
    point=records.read(wire/"point.json")
    pose=point["pose"]
    if (point["physical_id"]!=exact["physical_id"] or point["p"]!=["83911/100000","0","0"]
        or pose["kind"]!="verified-witness" or pose["q_deg"][2]>=0):
        raise ValueError("downloaded point pose is stale or detached")
    pivots,axis=solve_chain(exact["physical"]["abc"],pose["q_deg"])
    if not legal(exact["physical"]["stops_deg"],pose["q_deg"]) or not np.allclose(pivots[-1],pose["tip"],rtol=0,atol=1e-7) or not np.allclose(axis,pose["tool_axis"],rtol=0,atol=1e-7):
        raise ValueError("downloaded viewpoint fails independent FK")
    download_checks.point_target(exact,point,pivots[-1],axis)
    section=records.read(wire/"section.json")
    if (section["physical_id"]!=exact["physical_id"] or section["plane"]!="XY" or Q(section["exact_offset"])!=Q(7,5)
        or {k:v["task"] for k,v in section["sections"].items()}!={k:v["task"] for k,v in exact["layers"].items()}):
        raise ValueError("downloaded exact section offset or tasks differ")
    download_checks.section_target(wire,atlas,exact,section)
    proof=records.unseal(records.read(wire/"workspace.json"))
    if proof["physical_id"]!=exact["physical_id"] or proof["obj"]!=scanned["workspace.obj"] or proof["mtl"]!=scanned["workspace.mtl"]:
        raise ValueError("downloaded engineering asset provenance differs")
    if records.sha(atlas/exact["model"])!=scanned["arm.glb"] or (wire/"section.png").read_bytes()[:8]!=b"\x89PNG\r\n\x1a\n":
        raise ValueError("downloaded GLB or PNG is invalid")
    return saved


def produce(directory, context, upstream):
    root=assemble(directory,context)
    command=["node",str(context.source/"scripts/check_uru_02g2_atlas.cjs"),"",str(directory/"browser")]
    with TemporaryDirectory(prefix="URU 02G2 deliverable ") as temp:
        fresh=Path(temp)/"Offline atlas with spaces"
        with ZipFile(directory/"URU_02G2_Offline_Atlas.zip") as archive:
            recover(archive,fresh)
        command[2]=str(fresh)
        try:
            completed=subprocess.run(command,capture_output=True,text=True,timeout=360)
        except (OSError,subprocess.TimeoutExpired) as error:
            records.write(directory/"browser.json",{"status":"BLOCKED","reason":str(error)})
        else:
            if completed.returncode:
                (directory/"browser.log").write_text(completed.stdout+completed.stderr)
                records.write(directory/"browser.json",{"status":"BLOCKED","reason":"offline browser validation failed"})
            else:
                copy2(directory/"browser/browser.json",directory/"browser.json")
    report=checked_browser(directory,root)
    records.write(directory/"downloads.json",{"exports":report.get("exports",[]),"status":report.get("status","ACCEPT")})


def read_stage(directory,context,upstream):
    import hashlib
    root=directory/"atlas"
    manifest=records.unseal(records.read(root/"manifest.json"))
    if records.inventory(root,exclude=("manifest.json",))!=manifest["files"]:
        raise ValueError("unexpected atlas asset inventory")
    doc,_=atlas_data(root,context,create=False)
    if (records.read(root/"atlas.json")!=doc or js_args(root/"atlas-data.js","UruAtlas")!=[doc]
        or records.sha(root/"atlas.json")!=manifest["atlas"]):
        raise ValueError("JS, JSON or atlas physical data changed")
    for name in ("index.html","atlas.js","style.css","render.js"):
        source=context.source/(WEB if name in {"index.html","atlas.js"} else RENDER)/name
        if records.sha(source)!=records.sha(root/name):
            raise ValueError("browser program changed after build")
    with ZipFile(directory/"URU_02G2_Offline_Atlas.zip") as z:
        if set(entries(z))!=set(records.inventory(root)):
            raise ValueError("offline archive asset roster changed")
        for name in z.namelist():
            with z.open(name) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=records.sha(root/name):
                    raise ValueError("offline archive differs from published bytes")
    browser=checked_browser(directory,root)
    expected={"exports":browser.get("exports",[]),"status":browser.get("status","ACCEPT")}
    if records.read(directory/"downloads.json")!=expected:
        raise ValueError("download ledger detached from browser receipt")
    return records.result("D09",[
        records.claim("atlas-wire","ACCEPT","verified actual JS, JSON, geometry and archive identity",
                      proof=("atlas/manifest.json","URU_02G2_Offline_Atlas.zip")),
        records.claim("offline-browser",expected["status"],browser.get("reason","all checked offline interactions passed"),
                      proof=("browser.json","downloads.json")),
    ],{"routes":len(browser.get("routes",[])),"fallback_routes":len(browser.get("fallback_routes",[])),
       "exports":expected["exports"]})
