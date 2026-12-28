"""Build an offline, evidence-bound gallery from the admitted arm registry."""
import base64
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from gzip import compress
from pathlib import Path
import shutil

import numpy as np

from ..uru_02f.request import digest, encoded
from ..uru_02f5d.reconstruct.mesh_manifest import digest_file, reopen_obj, write_obj
from . import narrow, typical_verify
from .registry import load, read_registry, write
from .sections import slice_mesh
from .workspaces import (at_point, empty_layer, narrow_survivors, proof_points,
                         radial_layer, radial_record, source_mesh)


TAGS=("R0","F0","RL","FL")
PILOT=("04","02","09","10")


def gzip64(data):
    return base64.b64encode(compress(data,compresslevel=5,mtime=0)).decode("ascii")


def script(path, function, *values):
    payload=b",".join(encoded(v).strip().replace(b"<",b"\\u003c") for v in values)
    path.write_bytes(function.encode()+b"("+payload+b");\n")


def mesh_asset(path,key,mesh):
    arrays={name:gzip64(np.asarray(arr,dtype=dtype).tobytes()) for name,arr,dtype in (
        ("vertices",mesh.vertices,"<f4"),("faces",mesh.faces,"<u4"),("points",mesh.points,"<f4"))}
    script(path,"UruMesh",key,arrays)


def layer_entry(output,key,mesh,info):
    path=output/"mesh"/(key+".js")
    mesh_asset(path,key,mesh)
    bytes_hash=digest_file(path)
    return {**info,"key":key,"mesh":f"mesh/{key}.js","mesh_sha256":bytes_hash,
            "bounds":info["topology"]["bounds"]}


def display_points(row,variant,existence,radial):
    # All directed packets originate in the independently validated inverse API.
    records=proof_points(row["physical"],variant,existence)
    for record in records:
        reach,full=at_point(row["physical"],variant,record["p"],radial)
        if record["direction"]=="YES" and reach=="NO":
            raise ValueError(f"independent directed pose contradicts {variant} reach")
        if record["direction"]=="NO" and full=="YES":
            raise ValueError(f"independent blocked direction contradicts {variant} universal grade")
        record["reach"]="YES" if record["direction"]=="YES" else reach
        record["full"]=full
    return records


def build_case(args):
    root,row,prepared,levels=args
    key,arm,kind,physical=(row[k] for k in ("case","arm","profile","physical"))
    member=root/"evidence"/key
    member.mkdir()
    source=radial_record(physical,180) if kind in ("typical90","narrow") else prepared["radial"][key]
    ideal={tag:radial_layer(source[tag],"Ideal wrist shell and unrestricted tool direction") for tag in TAGS[:2]}
    sampled={}
    if kind in ("wide","typical180"):
        limited={tag:radial_layer(source[tag],"Calibrated closed radial workspace") for tag in TAGS[2:]}
        existence={"existence":"NONEMPTY" if source["FL"] else "EMPTY",
                   "authority":"independently verified radial decomposition","radial":source["FL"]}
    elif kind=="typical90":
        existence=typical_verify.classification(physical)
        limited={}
        for tag in ("RL","FL"):
            if tag=="FL" and existence["existence"]=="EMPTY":
                limited[tag]=empty_layer("Analytic rear-equator and radial obstruction",existence["sha256"])
            else:
                mesh,layer,lookup=source_mesh(physical,"typical",tag,levels)
                limited[tag]=(mesh,{**layer, "region_status":existence["existence"] if tag=="FL" else layer["region_status"]})
                sampled[tag]=lookup
    else:
        existence=narrow.search_axis(physical)
        reach,info,lookup=source_mesh(physical,"narrow","RL",levels)
        limited={"RL":(reach,info)}
        sampled["RL"]=lookup
        if existence["necessary"]["existence"]=="EMPTY":
            limited["FL"]=empty_layer("Strictly disjoint yaw and wrist-shell bounds",
                                       existence["necessary"]["sha256"])
            existence["existence"]="EMPTY"
        else:
            limited["FL"]=narrow_survivors(physical,existence,levels,member)
            existence["existence"]=limited["FL"][1]["region_status"]
    layers={}
    shapes={}
    for tag,(mesh,meta) in {**ideal,**limited}.items():
        layers[tag]={"key":arm+"-"+tag,"mesh":"mesh/"+arm+"-"+tag+".js",**meta} if tag in TAGS[:2] else (
                     layer_entry(root,key+"-"+tag,mesh,meta))
        layers[tag]["physical_id"]=row["physical_id"]
        layers[tag]["task"]="reach" if tag.startswith("R") else "full-pointing"
        layers[tag]["proof_links"]=[f"evidence/{key}/proofs.json"]
        shapes[tag]=mesh
    lookup=sampled.get("RL")
    if lookup:
        registered={}
        for tag in ("RL","FL"):
            source_view=sampled.get(tag)
            if source_view and tag in source_view:
                registered[tag]=gzip64(source_view[tag].encode("ascii"))
        script(root/"lookup"/(key+".js"),"UruLookup",key,{"xyz":lookup["xyz"],"shape":lookup["shape"],"fields":registered})
    scans=display_points(row,kind,existence,source)
    if kind=="typical90" and "FL" in sampled:
        if sampled["FL"]["FL"]!=sampled["RL"]["FL"]:
            raise ValueError("independent registered Typical FL field changed")
        for r,f in zip(sampled["RL"]["RL"],sampled["FL"]["FL"],strict=True):
            if r=="N" and f=="Y":
                raise ValueError("registered full-pointing is disjoint from reach")
    write(member/"proofs.json",{"source":row["physical_id"],"layers":layers,"existence":existence,"inspections":scans})
    file=root/"geometry"/(key+".obj")
    write_obj(file,shapes)
    reimport=reopen_obj(file,shapes)
    if not reimport["exact_roundtrip"]:
        raise ValueError("independent geometry round-trip check failed")
    write(root/"geometry"/(key+"-sections.json"),{"case":key,"units":"model","frame":"shoulder XYZ",
          "sections":{tag:{name:slice_mesh(mesh,i,0) for i,name in enumerate(("YZ","XZ","XY"))}
                      for tag,mesh in shapes.items()}})
    print(key,existence["existence"],{tag:layers[tag]["geometry"] for tag in TAGS},flush=True)
    return {**row,"layers":layers,"existence":existence["existence"],"inspections":scans,
            "lookup":"lookup/"+key+".js" if lookup else None,
            "geometry":"geometry/"+file.name,"sections":f"geometry/{key}-sections.json",
            "reimport":reimport,"proofs":f"evidence/{key}/proofs.json"}


def read_sealed(path,schema):
    packet=load(path)
    if packet["schema"]!=schema or packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"}):
        raise ValueError(f"detached inputs at {path}")
    return packet


def build_atlas(prepared,models,thumbs,web,out,workers,levels,pilot,reference=None,*,run_id):
    reg=read_registry(prepared/"registry.json")
    radial=read_sealed(prepared/"radial.json","uru.02f5e.radial-admission.v1")
    model=read_sealed(prepared/"models.json","uru.02f5e.model-readback.v1")
    out.mkdir()
    for name in ("arms","thumbs","mesh","geometry","lookup","evidence"):
        (out/name).mkdir()
    for source in web.iterdir():
        if source.suffix in {".js",".css",".html"}:
            shutil.copyfile(source,out/source.name)
    order=PILOT if pilot else tuple(reg["arms"])
    for arm in order:
        row=reg["arms"][arm]
        src=models/(arm+".glb")
        if digest_file(src)!=model["models"][arm]:
            raise ValueError(f"model byte digest changed for arm {arm}")
        shutil.copyfile(src,out/"arms"/src.name)
        script(out/"arms"/(arm+".js"),"UruModel",arm,gzip64(src.read_bytes()))
        shutil.copyfile(thumbs/(arm+".png"),out/"thumbs"/(arm+".png"))
        original=radial_record({"abc":row["abc"]},180)
        ideal={}
        for tag in TAGS[:2]:
            mesh,meta=radial_layer(original[tag],"Ideal radial interval")
            ideal[tag]=layer_entry(out,arm+"-"+tag,mesh,meta)
        row["ideal"]=ideal
    from .references import import_references
    refs=import_references(out,reference,radial) if reference else []
    by_reference={row["case"]:row for row in refs}
    rows=[row for arm in order for row in reg["members"] if row["arm"]==arm]
    jobs=[row for row in rows if row["cohort"]=="primary" or not by_reference]
    with ProcessPoolExecutor(max_workers=workers) as workers_pool:
        built=list(workers_pool.map(build_case,((out,row,radial,levels) for row in jobs)))
    by_case={row["case"]:row for row in built}
    results=[]
    for registered in rows:
        key=registered["case"]
        if key not in by_case:
            reference_id=radial["aliases"][key]
            inherited=by_reference[reference_id]
            if inherited["physical"]!=registered["physical"] or any(
                inherited["layers"][tag]["intervals"]!=radial["radial"][key][tag] for tag in TAGS
            ):
                raise ValueError("shoulder alias does not match its admitted physical intervals")
            row={**inherited,**registered,"alias":reference_id,
                 "existence":"NONEMPTY" if radial["radial"][key]["FL"] else "EMPTY",
                 "layers":{tag:dict(data,physical_id=registered["physical_id"]) for tag,data in inherited["layers"].items()},
                 "proofs": "evidence/radial.json"}
        else:
            row=by_case[key]
        arm=reg["arms"][row["arm"]]
        for tag in TAGS[:2]:
            row["layers"][tag].update(arm["ideal"][tag])
        row["poses"]=model["rows"][row["case"]]
        results.append(row)
    shutil.copyfile(prepared/"radial.json",out/"evidence/radial.json")
    document={"schema":"uru.02f5e.atlas.v1","run_id":run_id,"cases":results,"references":refs,"order":order,"pilot":pilot,
              "classes":list(dict.fromkeys(row["profile"] for row in results)),
              "arms":reg["arms"],"aliases":radial["aliases"],"registry":reg["sha256"],"levels":list(levels),
              "scope":"physical reach and universal pointing, roll free"}
    write(out/"atlas.json",document)
    script(out/"atlas-data.js","UruAtlas",document)
    write(out/"manifest.json",{"schema":"uru.02f5e.atlas-ledger.v1","atlas":digest(document),
          "files":{p.relative_to(out).as_posix():digest_file(p) for p in sorted(out.rglob("*")) if p.is_file()}})
    return document
