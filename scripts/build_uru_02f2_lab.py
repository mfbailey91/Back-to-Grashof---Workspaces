#!/usr/bin/env python3
"""Build checked offline replay and live launch copies of the native Lab."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import zipfile
from pathlib import Path
from urllib.parse import urlencode

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, grid_rows, position_input, reopen_position
from run_uru_02f2_grids import read, read_shard, save

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT/"docs/paper/interactive/pointing_lab"
BASE_QUERY = {"lab":"v2","family":"A","workspace":"limited","experiment":"02f2"}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def write(path,text):
    path.write_text(text, encoding="utf-8")


def route(study=None):
    data = dict(BASE_QUERY)
    if study:
        data["study"] = encoded(study).decode().strip()
    return "lab/index.html?"+html.escape(urlencode(data))


def lab_copy(root, parent):
    lab=root/"lab"
    shutil.copytree(LAB,lab,ignore=shutil.ignore_patterns(".DS_Store","__pycache__"))
    archived=parent/"viewer/lab"
    route_page=lab/"index.html"
    page=route_page.read_text()
    for milestone, filename in [("02e","section-data.js"),("02f","data.js"),("02f1","data.js")]:
        route=lab/f"uru_{milestone}"
        route.mkdir(exist_ok=True)
        # Include generated data exactly as it was verified in the 02F1 product.
        shutil.copyfile(archived/f"uru_{milestone}"/filename,route/filename)
        page,count=re.subn(rf'(src="uru_{milestone}_route\.js" data-entry=")[^"]+',
                           rf'\g<1>uru_{milestone}/index.html',page)
        if count!=1:
            raise ValueError(f"historical {milestone} route missing or duplicated")
    write(route_page,page)
    return lab


def package(root, zip_path, scope):
    paths={p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob("*")) if p.is_file()}
    manifest=root/"offline-manifest.json"
    save(manifest,{"schema":"uru.02f2.offline.v1","scope":scope,"files":paths})
    paths[manifest.name]=sha(manifest)
    write(root/"SHA256SUMS","".join(f"{value}  {name}\n" for name,value in sorted(paths.items())))
    with zipfile.ZipFile(zip_path,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as archive:
        for name in (*paths.keys(),"SHA256SUMS"):
            archive.write(root/name,name)
    with zipfile.ZipFile(zip_path) as archive:
        if len(archive.namelist())!=len(paths)+1 or set(archive.namelist())!={*paths,"SHA256SUMS"}:
            raise ValueError("incorrect ZIP inventory")
        for name,value in paths.items():
            with archive.open(name) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=value:
                    raise ValueError(f"incorrect bytes in ZIP at {name}")
    return len(paths)


def volume_corpus(directory, lab):
    reg=read(directory/"registration.json")
    sealed=read(directory/"seal.json")["datasets"]
    chunks=lab/"uru_02f2/replay"
    chunks.mkdir()
    result=[]
    for name,spec in reg["specs"].items():
        grid=Grid.create(spec)
        meta=grid.metadata()
        shards=[]
        for start in range(0,grid.total,grid.n**2):
            file=directory/name/f"{start:06d}.json"
            item=read_shard(file,grid,start,meta)
            if item["sha256"]!=sealed[name]["shards"][file.name]:
                raise ValueError("volume shard has lost its calculation seal")
            raw=file.read_bytes()
            relative=f"replay/{name}-{start:06d}.js"
            digest=hashlib.sha256(raw).hexdigest()
            destination=lab/"uru_02f2"/relative
            write(destination,"window.uru02f2AcceptChunk("+json.dumps(relative)+","+json.dumps(raw.decode())+");\n")
            shards.append({"file":relative,"sha256":digest,"grid_id":meta["grid_id"],"start":start,
                           "count":len(item["rows"])})
        planes={axis:[Grid.create({**spec,"axis":axis,"offset":a}).metadata() for a in grid.values]
                for axis in "xyz"}
        result.append({"name":name,"grid":meta,"planes":planes,"shards":shards})
    return result


def signed_record(request, record):
    raw=encoded(record)
    return {"request":request,"bytes":raw.decode(),"sha256":hashlib.sha256(raw).hexdigest()}


def generate_small(inputs, parent, studies):
    # Physical-only generation intentionally reads no answer ledgers.
    w=read(inputs/"w_sections.json")
    engines=Engine()
    direct=[]
    points=read(inputs/"points.json")
    for profile in w["profiles"]:
        req={"abc":w["abc"],"stops":profile["stops"],"axis":"x","offset":w["x"],"n":27}
        grid=Grid.create(req)
        result=grid_rows(engines,grid,0,729)
        direct.append(signed_record(req,{"grid":grid.metadata(),"start":0,"rows":result,"complete":True}))
        points.extend({"abc":w["abc"],"stops":profile["stops"],"p":p}
                      for p in ([0.,.5,1.],[0.,-.5,1.]))
    old=(parent/"viewer/lab/uru_02f1/data.js").read_text().strip()
    old=json.loads(old[len("window.uru02f1="):-1])["arms"]
    for arm in old.values():
        points.extend({"abc":arm["abc"],"p":p["p"],"stops":p["stops"]} for p in arm["probes"])
    points.extend(s["input"] for s in studies)
    items={}
    for row in points:
        raw={key:value for key,value in row.items() if key not in {"id","units"}}
        authored=position_input(raw,binary64=True)
        if "heading" in raw:
            authored["heading"]=raw["heading"]
        data=engines.point(authored)
        reopen_position(authored,data)
        name=encoded(raw)
        item=signed_record(raw,data)
        if name in items and items[name]["sha256"]!=item["sha256"]:
            raise ValueError("duplicate point has opposite evidence")
        items[name]=item
    return list(items.values()),direct


def attach_replay(lab, script, corpus):
    raw=encoded(corpus).decode().strip().replace("<","\\u003c")
    marker="/* CORPUS */"
    loader=script.read_text()
    if loader.count(marker)!=1:
        raise ValueError("invalid replay loader source")
    write(lab/"uru_02f2/replay-data.js",loader.replace(marker,raw))
    for relative,prefix in [("index.html",""),("workspace_atlas/index.html","../")]:
        p=lab/relative
        source=p.read_text()
        after=source.replace("</head>",f'<script src="{prefix}uru_02f2/replay-data.js"></script>\n</head>',1)
        if after==source:
            raise ValueError("cannot attach checked replay")
        write(p,after)


def offline(args):
    score=read(args.volume_score)
    if score["gate"]!="PASS" or score["released_centers"]!=265812 or score["discrepancies"]:
        raise ValueError("unverified baseline volume inventory")
    studies=read(args.studies)
    args.output.mkdir()
    lab=lab_copy(args.output,args.parent)
    volumes=volume_corpus(args.volumes,lab)
    points,planes=generate_small(args.inputs,args.parent,studies)
    corpus={"schema":"uru.02f2.replay.v1","volumes":volumes,"points":points,"planes":planes,"studies":studies}
    attach_replay(lab,args.loader,corpus)
    write(args.output/"index.html",
          '<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
          '<title>02F.2 Pointing Lab</title><link rel=stylesheet href="lab/v3.css">'
          '<header><h1>Pointing Laboratory</h1><p>02F.2 joint-limit studies</p></header>'
          '<main><p><a href="'+route()+'">Open the native Pointing Lab</a></p><ul>'+
          "".join('<li><a href="'+route(study)+'">'+html.escape(study["label"])+'</a></li>' for study in studies)+
          '</ul><p><a href="lab/workspace_atlas/index.html?experiment=02f2">Open the Pointing Workspace Atlas</a></p></main>\n')
    study_dir=args.output/"studies"
    study_dir.mkdir()
    for i,study in enumerate(studies,1):
        save(study_dir/f"study-{i:02d}.json",study)
    save(args.output/"study-index.json",{"points":len(points),"sections":len(planes),"volumes":len(volumes),
                                       "volume_centers":sum(v["grid"]["total"] for v in volumes),
                                       "studies":studies})
    print("Offline checksummed files",package(args.output,args.archive,"native offline replay"),flush=True)


def live(args):
    args.output.mkdir()
    lab_copy(args.output,args.parent)
    shutil.copytree(ROOT/"src",args.output/"src",ignore=shutil.ignore_patterns(".DS_Store","__pycache__","*.pyc"))
    shutil.copyfile(ROOT/"scripts/serve_uru_02f2.py",args.output/"serve_uru_02f2.py")
    write(args.output/"launch.sh",'''#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
export PYTHONPATH="$root/src${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
exec "${PYTHON:-python3}" "$root/serve_uru_02f2.py" --lab "$root/lab" "$@"
''')
    (args.output/"launch.sh").chmod(0o755)
    write(args.output/"README.md",'''# Launch the native 02F.2 Lab

Use the project's Python environment with NumPy and SciPy. Run `sh launch.sh --port 0`
from this folder. Open the loopback URL printed by the launcher. Ctrl-C stops the service.
The service requires no Internet connection and binds to 127.0.0.1.

Set PYTHON to the full path of the project's Python executable if needed.
''')
    print("Live checksummed files",package(args.output,args.archive,"loopback live calculations"),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest="kind",required=True)
    for name in ("offline","live"):
        c=commands.add_parser(name)
        for field in ("parent","output","archive"):
            c.add_argument("--"+field,type=Path,required=True)
        if name=="offline":
            for field in ("volumes","volume-score","inputs","studies"):
                c.add_argument("--"+field,type=Path,required=True)
            c.add_argument("--loader",type=Path,default=LAB/"uru_02f2/replay-loader.js")
    args=p.parse_args()
    (offline if args.kind=="offline" else live)(args)


if __name__=="__main__":
    main()
