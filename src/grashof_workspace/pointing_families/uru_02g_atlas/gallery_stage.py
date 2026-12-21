"""Assemble the separate offline 02G atlas from checked, registered assets."""
from base64 import b64decode
from collections import Counter
from fractions import Fraction as Q
from gzip import decompress
from html import escape
import json
from math import degrees
from pathlib import Path
from shutil import copy2

import numpy as np

from ..uru_02f5d.reconstruct.mesh_manifest import reopen_obj,write_obj
from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02f3.directions import heading,verify_heading
from ..uru_02f5e.gallery_build import gzip64,script
from ..uru_02f5e.model import pose_receipt,solve_chain
from ..uru_02f5e.registry import legal,physical_id,read_registry,stop_components
from ..uru_02f5f.baseline import make_request
from ..uru_02f5f.verify_topology import verify_witness
from .run_state import inventory,read,reopen,seal,sha,write

WEB="docs/paper/interactive/uru_joint_workspace_atlas_02g"
TAGS=("R0","F0","RL","FL")
EXPORTABLE={"analytic","exact-empty","lower-dimensional","qualified-sampled"}
LABEL={"analytic":"exact analytic","exact-empty":"exact empty","lower-dimensional":"lower-dimensional",
       "qualified-sampled":"qualified sampled","partial":"partial diagnostic","withheld":"withheld"}


def inside(root,name):
    root=root.resolve()
    path=(root/name).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"unbound atlas asset {name}")
    return path


def copy_asset(src,root,relative,known=None):
    dst=inside(root,relative)
    if known and sha(src)!=known:
        raise ValueError(f"altered physical gallery asset {relative}")
    if dst.exists():
        if sha(src)!=sha(dst):
            raise ValueError(f"incompatible gallery asset reuse {relative}")
    else:
        dst.parent.mkdir(parents=True,exist_ok=True)
        copy2(src,dst)
    return dst


def read_js_mesh(path,key):
    raw=path.read_bytes().strip()
    prefix=b"UruMesh("
    if not raw.startswith(prefix) or not raw.endswith(b");"):
        raise ValueError(f"not a local geometry wrapper {path}")
    registered,arrays=json.loads(b"["+raw[len(prefix):-2]+b"]")
    fields={"vertices","faces","points"}
    valid_layout=(arrays.keys()==fields or
                  (arrays.keys()==fields|{"layout"} and arrays["layout"]=="xyz flat, little endian, gzip"))
    if registered!=key or not valid_layout:
        raise ValueError(f"mesh wire detached from intended layer at {path.name}")
    decoded=[np.frombuffer(decompress(b64decode(arrays[name],validate=True)),dtype=dtype).reshape(-1,3)
             for name,dtype in (("vertices","<f4"),("faces","<u4"),("points","<f4"))]
    v,f,p=decoded
    if not np.isfinite(v).all() or not np.isfinite(p).all() or (f.size and np.max(f)>=len(v)):
        raise ValueError("invalid mesh indexing or spatial values")
    return Mesh(v,f,p)


def signed_picks(row,topology):
    arm,physical=row["arm"],row["physical"]
    results=[]
    for certified in topology["profiles"][arm]["witnesses"]:
        verify_witness(physical,certified)
        p=certified["tip"]
        q=make_request(physical,p)
        for ray in ([1,0,0],[-1,0,0],[0,1,0],[0,0,1]):
            proof=heading(q,ray)
            if not verify_heading(q,ray,proof):
                raise ValueError("new signed inspection did not reopen")
            if proof["strict_status"]!="YES":
                continue
            poses=[]
            for witness in (proof["witness"],*proof["alternatives"]):
                angles=[degrees(float(v)) for v in witness["source"]]+[0]
                for i,stop in enumerate(physical["stops_deg"]):
                    for lo,hi in stop_components(stop):
                        for endpoint in (lo,hi):
                            if abs(angles[i]-float(endpoint))<1e-11:
                                angles[i]=float(endpoint)
                if legal(physical["stops_deg"],angles):
                    pose=pose_receipt(physical,angles)
                    if np.linalg.norm(np.array(pose["tip"])-np.array([float(Q(v)) for v in p]))>1e-6:
                        raise ValueError("articulated witness did not reproduce inspected tip")
                    poses.append(pose)
            results.append({"p":p,"ray":ray,"direction":"YES","reach":"YES","full":"YES",
                            "pose":poses[0] if poses else None,"other_poses":poses[1:],
                            "proof":proof,"full_proof":certified,"component":certified["band"]})
            break
        else:
            raise ValueError("certified component tip requires a legal direction for the model")
    return results


def parameter_plot(path,records):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.lines import Line2D

    fig,axes=plt.subplots(3,3,figsize=(10.7,8.4),sharex=True,sharey=True)
    colors={2:"#0e7468",4:"#234f83"}
    for i,arm in enumerate(("02","06","10")):
        for j,bend in enumerate((150,165,180)):
            ax=axes[i,j]
            ax.set_xticks([160,170,180])
            ax.set_yticks([150,165,180])
            ax.set_xlim(156,184);ax.set_ylim(145,185)
            ax.grid(color="#e0eaea")
            ax.set_title(f"Arm {arm}   J5 ±{bend}°",fontsize=10)
            for record in records:
                s,w4,w5=map(Q,record["half_ranges"])
                if record["arm"]!=arm or s not in (160,170,180) or w4 not in (150,165,180) or w5!=bend:
                    continue
                exact=record["decision"]=="ACCEPT"
                value=record["upper_component_count"]
                ax.scatter(float(s),float(w4),marker="o" if exact else "x",s=62,zorder=3,
                           color=colors.get(value,"#ad5d2a"))
            if i==2:ax.set_xlabel("J2 half-range (degrees)")
            if j==0:ax.set_ylabel("J4 half-range (degrees)")
    fig.suptitle("Connected full-pointing regions under variable joint limits",weight="bold",y=.98)
    fig.legend(handles=[Line2D([],[],marker="o",ls="",color=colors[k],label=f"{k} components") for k in (2,4)]+
               [Line2D([],[],marker="x",ls="",color="#ad5d2a",label="Exact count held")],
               loc="lower center",ncols=3,frameon=False)
    fig.subplots_adjust(bottom=.13,top=.91,wspace=.18,hspace=.29)
    fig.savefig(path,dpi=160)
    plt.close(fig)


def note(root,context):
    stages=context["output"]/"stages"
    g=stages/"G3"
    h=stages/"H3"
    for label,folder in (("parameters",g),("performance",h)):
        (root/label).mkdir()
        for item in sorted(folder.iterdir()):
            if item.suffix in (".json",".csv",".svg",".png",".pdf") and item.name!="stage.json":
                copy2(item,root/label/item.name)
    parameter_plot(root/"parameters/stop-transitions.png",read(g/"topology.json")["rows"])
    body=["<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>",
          "<title>URU stop transitions and preparation</title><link rel=stylesheet href=style.css>",
          "<main class=wrap><p><a href=index.html>Workspace atlas</a></p><h1>Stop transitions and preparation</h1>",
          "<h2>Parameter study</h2><p>Continuous claims, strict event brackets and unresolved profiles have separate evidence.</p>",
          "<img style='max-width:100%' src='parameters/stop-transitions.png' alt='Verified and held parameter-space counts'><ul>"]
    for path in sorted((root/"parameters").iterdir()):
        label=escape(path.name)
        body.append(f'<li><a href="parameters/{label}">{label}</a></li>')
    body.extend(("</ul><h2>Direct and prepared evaluation</h2>",
                 '<p><a href="performance/benchmark.json">Paired timings and independent coverage</a></p>'))
    evidence=read(h/"benchmark.json")["assessment"]
    body.append("<table><thead><tr><th>Mode</th><th>Startup and preparation</th><th>Mean first visit</th></tr></thead><tbody>")
    for label in ("reference","direct","table","hybrid"):
        row=evidence[label]
        body.append(f"<tr><th>{label}</th><td>{row['setup_s']:.3f} s</td><td>{row['first_visit_s']*1000:.3f} ms</td></tr>")
    body.append("</tbody></table></main></html>")
    (root/"study.html").write_text("\n".join(body))


def normalize_status(row):
    status=row["status"]
    if status in LABEL:
        return status
    if "partial" in status:
        return "partial"
    if "degenerate" in status or "lower-dimensional" in status:
        return "lower-dimensional"
    if "empty" in status:
        return "exact-empty"
    if "analytic" in status:
        return "analytic"
    if "sampled" in status:
        return "qualified-sampled"
    raise ValueError(f"unknown geometric status {status}")


def build(destination,context):
    old=context["release5e"]/"atlas"
    stages=context["output"]/"stages"
    cat=reopen(read(stages/"02G.2/coverage.json"))
    roster={(row["case"],row["layer"]):row for row in cat["rows"]}
    signed=reopen(read(stages/"02G.1/mesh_audit.json"))["records"]
    topology=read(context["release5f"]/"topology/topology_package.json")
    frozen=read(old/"atlas.json")
    parent_manifest=read(old/"manifest.json")
    if sha(old/"atlas.json")!=parent_manifest["atlas"]:
        raise ValueError("5E gallery data differ from its parent inventory")
    files=parent_manifest["files"]
    root=destination/"atlas"
    root.mkdir()
    for name in ("index.html","style.css","atlas.js","render.js"):
        copy_asset(context["source"]/WEB/name,root,name)
    for arm in frozen["arms"]:
        for relative in (f"arms/{arm}.glb",f"arms/{arm}.js",f"thumbs/{arm}.png"):
            copy_asset(inside(old,relative),root,relative,files[relative])
    data=[]
    for member in frozen["cases"]:
        row=member.copy()
        row["layers"]={key:layer.copy() for key,layer in member["layers"].items()}
        lineage={}
        groups={}
        for tag in TAGS:
            layer=row["layers"][tag]
            is_primary=row["cohort"]=="primary"
            task="reach" if tag.startswith("R") else "full-pointing"
            if layer.get("task",task)!=task or layer.get("physical_id",row["physical_id"])!=row["physical_id"]:
                raise ValueError("inherited geometry task or physical alias changed")
            layer.update({"task":task,"physical_id":row["physical_id"]})
            entry=roster[row["case"],tag] if is_primary else None
            if entry and (entry["physical_id"]!=row["physical_id"] or entry["task"]!=layer["task"]):
                raise ValueError("changed gallery physical mechanism or task")
            if entry is None:
                status="exact-empty" if layer["region_status"]=="EMPTY" else (
                    "lower-dimensional" if set(layer.get("dimensions",())) in ({"point","sphere"},{"sphere"},{"point"})
                    else "analytic")
            else:
                status=normalize_status(entry)
            layer["mesh_status"]=LABEL[status]
            layer["qualification"]=status
            origin=entry.get("source_stage","parent5e") if entry else "parent5e"
            if origin not in ("02G.1","02G.2","parent5e"):
                raise ValueError("unknown gallery layer provenance")
            if entry and origin!="parent5e" and entry.get("mesh"):
                relative=entry["mesh"]
                record=signed.get(row["case"],{}) if origin=="02G.1" else {}
                key=entry.get("key") or record.get("key") or row["case"]+"-"+tag
                target="mesh/02g-"+row["case"]+"-"+tag+".js"
                file=copy_asset(inside(stages/origin,relative),root,target,record.get("mesh_sha256"))
                layer.update({"key":key,"mesh":target,"mesh_sha256":sha(file)})
                if record.get("bounds"):
                    layer["bounds"]=record["bounds"]
                audit={k:record[k] for k in ("status","sections","audit","numerical_volume","volume_status")
                       if k in record}
                if audit:
                    layer["reconstruction"]=audit
            elif entry and origin!="parent5e":
                layer["mesh"]=None
            elif layer.get("mesh"):
                relative=layer["mesh"]
                copy_asset(inside(old,relative),root,relative,files[relative])
                layer["mesh_sha256"]=files[relative]
            if entry and origin!="parent5e" and entry.get("proof"):
                original=inside(stages/origin,entry["proof"])
                relative=f'cases/{row["case"]}/{tag}-reconstruction.json'
                copy_asset(original,root,relative)
                layer["reconstruction_evidence"]=relative
            if entry and origin=="02G.2" and status=="partial" and entry.get("study"):
                study=inside(stages/origin,entry["study"])
                details=read(study)
                layers=details.get("stage_levels",{})
                if layers:
                    final=layers[max(layers,key=int)]
                    name=final["code_file"]
                    relative=f'cases/{row["case"]}/{tag}-{name}'
                    copy_asset(inside(study.parent,name),root,relative)
                    layer["unknown_mask"]=relative
                    layer["unattempted"]=sum((sample.get("unattempted") or 0) for sample in entry.get("matrix",{}).values())
            if status not in EXPORTABLE:
                layer["volume_status"]="withheld"
                layer.pop("analytic_volume",None)
                layer.pop("volume",None)
                if entry and entry.get("first_hold"):
                    layer["proof_scope"]=entry["first_hold"]
            if status in EXPORTABLE and layer.get("mesh"):
                groups[tag]=read_js_mesh(root/layer["mesh"],layer["key"])
            lineage[tag]={"task":layer["task"],"qualification":status,"provenance":origin,
                          "mesh":layer.get("mesh"),"mesh_sha256":layer.get("mesh_sha256")}
        if row.get("lookup"):
            relative=row["lookup"]
            copy_asset(inside(old,relative),root,relative,files[relative])
        if row.get("proofs"):
            relative=row["proofs"]
            copy_asset(inside(old,relative),root,relative,files[relative])
        if row["profile"]=="narrow" and row["arm"] in topology["profiles"]:
            row["inspections"]=signed_picks(row,topology)+member["inspections"]
        folder=root/"cases"/row["case"]
        folder.mkdir(parents=True,exist_ok=True)
        row["geometry"]=row["obj_manifest"]=row["export_payload"]=None
        if groups:
            obj=folder/"workspace.obj"
            write_obj(obj,groups)
            replay=reopen_obj(obj,groups)
            row["geometry"]=obj.relative_to(root).as_posix()
            sidecar=folder/"workspace.json"
            write(sidecar,seal({"case":row["case"],"physical_id":row["physical_id"],"coordinates":"shoulder XYZ",
                    "units":"model","layers":{tag:lineage[tag] for tag in groups},
                    "obj":sha(obj),"material":sha(obj.with_suffix(".mtl")),"reimport":replay}))
            row["obj_manifest"]=sidecar.relative_to(root).as_posix()
            package=folder/"downloads.js"
            script(package,"UruDownloads",row["case"],{key:gzip64(path.read_bytes()) for key,path in
                   (("obj",obj),("mtl",obj.with_suffix(".mtl")),("obj-spec",sidecar))})
            row["export_payload"]=package.relative_to(root).as_posix()
        description=folder/"evidence.json"
        write(description,seal({"schema":"uru.02g.inspection.v1","case":row["case"],"physical":row["physical"],
                    "physical_id":row["physical_id"],"layers":lineage,"parent":row["proofs"],
                    "inspections":row["inspections"]}))
        row["proofs"]=description.relative_to(root).as_posix()
        data.append(row)
    doc={**frozen,"schema":"uru.02g.atlas.v1","run_id":context["run_id"],"cases":data,"references":[],
         "scope":"Four independent workspace tasks and checkpointed geometry dispositions"}
    write(root/"atlas.json",doc)
    script(root/"atlas-data.js","UruAtlas",doc)
    note(root,context)
    write(root/"manifest.json",seal({"schema":"uru.02g.atlas.assets.v1","atlas":sha(root/"atlas.json"),
                                     "files":inventory(root)}))
    return data


def stage(stage_id,destination,context):
    rows=build(destination,context)
    counts=Counter(l["qualification"] for row in rows if row["cohort"]=="primary" for l in row["layers"].values())
    return {"decision":"PARTIAL" if counts["partial"] or counts["withheld"] else "ACCEPT",
            "summary":"Forty calibrated offline views, retained incomplete surfaces and qualified-only OBJ exports",
            "work":{"cases":len(rows),"primary_layers":sum(counts.values()),"geometry":dict(counts)}}


def verify(stage_id,destination,context):
    root=destination/"atlas"
    manifest=reopen(read(root/"manifest.json"))
    if manifest["files"]!=inventory(root,("manifest.json",)) or manifest["atlas"]!=sha(root/"atlas.json"):
        raise ValueError("gallery asset inventory or anchor changed")
    registry={r["case"]:r for r in read_registry(context["release5e"]/"prepared/registry.json")["members"]}
    document=read(root/"atlas.json")
    cases=document["cases"]
    expected={(row["case"],row["layer"]):row for row in
              reopen(read(context["output"]/"stages/02G.2/coverage.json"))["rows"]}
    if len(cases)!=40 or {row["case"] for row in cases}!=set(registry):
        raise ValueError("gallery roster incomplete")
    checked=0
    for row in cases:
        case=registry[row["case"]]
        if (physical_id(row["physical"])!=row["physical_id"] or row["physical_id"]!=case["physical_id"]
                or set(row["layers"])!=set(TAGS)):
            raise ValueError("displayed calibration or layers changed")
        for p in row["poses"]:
            if not legal(row["physical"]["stops_deg"],p["q_deg"]):
                raise ValueError("gallery pose outside all closed physical stops")
            pivots,axis=solve_chain(row["physical"]["abc"],p["q_deg"])
            if not np.allclose(pivots,p["pivots"],atol=1e-7) or not np.allclose(axis,p["tool_axis"],atol=1e-7):
                raise ValueError("gallery articulated FK mismatch")
        for tag,layer in row["layers"].items():
            if row["cohort"]=="primary" and layer["qualification"]!=normalize_status(expected[row["case"],tag]):
                raise ValueError("gallery promoted an unresolved layer")
        exported={}
        for tag in TAGS:
            layer=row["layers"][tag]
            if layer["qualification"] in EXPORTABLE and layer.get("mesh"):
                exported[tag]=read_js_mesh(root/layer["mesh"],layer["key"])
        if exported:
            obj=inside(root,row["geometry"])
            receipt=reopen(read(inside(root,row["obj_manifest"])))
            wire=inside(root,row["export_payload"]).read_bytes().strip()
            prefix=b"UruDownloads("
            if not wire.startswith(prefix) or not wire.endswith(b");"):
                raise ValueError("offline export script changed")
            key,packed=json.loads(b"["+wire[len(prefix):-2]+b"]")
            expected_files={"obj":obj,"mtl":obj.with_suffix(".mtl"),"obj-spec":inside(root,row["obj_manifest"])}
            if key!=row["case"] or packed.keys()!=expected_files.keys() or any(
                    decompress(b64decode(packed[tag],validate=True))!=item.read_bytes()
                    for tag,item in expected_files.items()):
                raise ValueError("offline download contents differ from the checked OBJ or manifest")
            if (receipt["obj"]!=sha(obj) or receipt["reimport"]!=reopen_obj(obj,exported)
                    or receipt["physical_id"]!=row["physical_id"] or receipt["layers"].keys()!=exported.keys()):
                raise ValueError("OBJ is incomplete or promoted without layer evidence")
            checked+=1
    lower=next(r for r in cases if r["case"]=="09-wide")["layers"]["F0"]
    isolated=read_js_mesh(root/lower["mesh"],lower["key"])
    if (isolated.points.tolist()!=[[0.,0.,0.]] or not np.allclose(np.linalg.norm(isolated.vertices,axis=1),1.5,atol=1e-6)):
        raise ValueError("lower-dimensional ideal 09 point/sphere changed")
    if next(r for r in cases if r["case"]=="07-wide")["layers"]["F0"]["qualification"]!="exact-empty":
        raise ValueError("ideal 07 emptiness changed")
    return {"cases":len(cases),"primary_layers":len(expected),"qualified_obj_exports":checked}
