#!/usr/bin/env python3
"""Package the original Lab, verified atlas centers and a small proof replay corpus."""
from __future__ import annotations

import argparse
import base64
import json
import os
import zipfile
import shutil
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle

from build_uru_02f2_lab import sha
from serve_uru_02f3 import canonical, point_wire
from grashof_workspace.pointing_families.uru_02f3.evidence import verify_map
from grashof_workspace.pointing_families.uru_02f4.parameters import verify_parameter_tile, verify_region_annotation
from serve_uru_02f4 import AtlasPointwise

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT/"docs/paper/interactive/pointing_lab"
ROUTE = "lab/index.html?lab=v2&family=A&workspace=limited&experiment=02f4"
FULL = {"UNCOMPUTED":0,"OPEN":1,"NO":2,"FULL":3,"CONFLICT":4}


def read(path):
    return json.loads(path.read_bytes())


def write(path, raw):
    with path.open("xb") as out:
        out.write(raw if isinstance(raw,bytes) else raw.encode())


def position_code(row):
    status, strict = row["status"], row["strict_status"]
    if status == "YES":
        return 3 if strict == "YES" else 4
    return {"UNCOMPUTED":0,"OPEN":1,"NO":2,"CONFLICT":5}[status]


def admitted(value):
    return value is True or value in ("YES", "FULL")


def pack_row(row):
    ideal = row["ideal"]
    return (FULL[row["full"]["status"]] | (int(admitted(ideal["full"])) << 3)
            | (position_code(row["limited_position"]) << 4) | (int(admitted(ideal["position"])) << 7))


def seal_matches(packet, expected):
    body = {k:v for k,v in packet.items() if k != "sha256"}
    return packet.get("sha256") == expected == digest(body)


def display_row(row):
    return {k:row[k] for k in ("index","p","request_id","ideal","limited_position","full","proof_ref")}


def atlas_assets(grids, lab):
    registry = read(grids/"registry.json")
    if not seal_matches(registry,registry["sha256"]):
        raise ValueError("atlas registry seal changed")
    out = lab/"uru_02f4"
    result = {}
    for slug, grid in registry["datasets"].items():
        registered = read(grids/slug/"index.json")
        if (registered["grid"] != {k:grid[k] for k in registered["grid"]}
                or not seal_matches(registered,grid["sha256"])):
            raise ValueError(f"grid {slug} changed after registration")
        target = out/"grids"/slug
        target.mkdir(parents=True)
        packed = bytearray()
        chunks = []
        status_counts = dict.fromkeys(FULL,0)
        for item in registered["shards"]:
            source = grids/slug/item["path"]
            if not source.is_file():
                source = grids/item["path"]
            shard = read(source)
            rows = shard["rows"]
            expected = len(packed)
            if (shard["grid_id"] != grid["id"] or shard["start"] != expected or item["start"] != expected
                    or not seal_matches(shard,item["sha256"])):
                raise ValueError(f"shard order or grid ID changed for {slug}")
            if [r["index"] for r in rows] != list(range(expected, expected+item["count"])):
                raise ValueError(f"shard indices changed for {slug}")
            for row in rows:
                packed.append(pack_row(row))
                status_counts[row["full"]["status"]]+=1
            file = target/f"{expected:06d}.js"
            # Browser readback never derives grades from the glyphs. The checked row retains all IDs.
            write(file, b"window.uru02f4AcceptChunk("+encoded(slug)+b","+encoded(expected)+b","+encoded([display_row(row) for row in rows])+b");\n")
            chunks.append({"start":expected,"count":len(rows),"file":file.relative_to(lab).as_posix()})
        if len(packed) != grid["total"] or status_counts != registered["counts"]["full"]:
            raise ValueError(f"incomplete compact inventory for {slug}")
        csv = grids/slug/"centers.csv.gz"
        if csv.is_file():
            try:
                os.link(csv,target/"centers.csv.gz")
            except OSError:
                shutil.copyfile(csv,target/"centers.csv.gz")
        result[slug] = {"counts":registered["counts"],"status_counts":status_counts,
                        "label":grid.get("label",slug),"global":registered.get("global"),
                        "packed":base64.b64encode(packed).decode(),"shards":chunks,
                        "csv":(target/"centers.csv.gz").relative_to(lab).as_posix() if csv.is_file() else None}
    return registry,result


def capture(request, maps=()):
    engine = AtlasPointwise()
    record, bare = engine.point(request,True)
    record = reopen_point(request,record,binary64=True)
    wire = point_wire(record)
    bare_wire = None
    if bare is not None:
        raw={k:v for k,v in request.items() if k!="heading"}
        bare_wire=point_wire(reopen_point(raw,bare,binary64=True))
    authored,q = engine.problem(request,True)
    effective=record["effective_full"]
    circle_rows={}
    for angle in (0,90,180,270):
        checked=circle(q,angle,effective)
        if not verify_circle(q,angle,checked,effective):
            raise ValueError("packaged circle failed independent readback")
        circle_rows[str(angle)]={**checked,"record_json":canonical(checked)}
    maps_rows={}
    for view in maps:
        mapped=engine.map(request,True,view,{"cells":768,"depth":7})
        if not verify_map(q,mapped):
            raise ValueError("packaged map failed scope readback")
        maps_rows[view]={**mapped,"record_json":canonical(mapped)}
    return {"request":request,"record":wire,"bare":bare_wire,"circles":circle_rows,"maps":maps_rows}


def capture_points(studies, probes):
    rows={}
    def add(request,maps=()):
        key=encoded(request)
        if key not in rows:
            rows[key]=capture(request,maps)

    for control in (*studies,*probes):
        raw=control.get("study",{}).get("input") or control["input"]
        request={k:v for k,v in raw.items() if k != "units" and v is not None}
        # Explicit free stops are nested in stops. The top-level optional selection can disappear.
        bare={k:v for k,v in request.items() if k != "heading"}
        add(bare,control.get("maps",[]))
        if "heading" in request:
            add(request)
    return list(rows.values())


def attach(lab, corpus):
    out=lab/"uru_02f4"
    data=encoded(corpus).replace(b"<",b"\\u003c")
    (out/"atlas-data.js").write_bytes(b"window.uru02f4Atlas="+data+b";\n")
    for relative,prefix in [("index.html",""),("workspace_atlas/index.html","../")]:
        page=lab/relative
        original=page.read_text()
        scripts="".join(f'<script src="{prefix}uru_02f4/{part}.js"></script>\n'
                        for part in ("atlas-data","replay"))
        page.write_text(original.replace("</head>",scripts+"</head>",1))



def pack_offline(root, archive):
    paths={p.relative_to(root).as_posix():sha(p) for p in sorted(root.rglob("*")) if p.is_file()}
    manifest=root/"offline-manifest.json"
    write(manifest,encoded({"schema":"uru.02f4a.offline.v2","files":paths}))
    paths[manifest.name]=sha(manifest)
    write(root/"SHA256SUMS","".join(f"{value}  {name}\n" for name,value in sorted(paths.items())))
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as bundle:
        for name in (*paths,"SHA256SUMS"):
            info=zipfile.ZipInfo(name)
            info.compress_type=zipfile.ZIP_DEFLATED
            with (root/name).open("rb") as stream, bundle.open(info,"w") as output:
                shutil.copyfileobj(stream,output,1024*1024)
    with zipfile.ZipFile(archive) as bundle:
        if len(bundle.namelist())!=len(paths)+1 or set(bundle.namelist())!={*paths,"SHA256SUMS"}:
            raise ValueError("offline ZIP inventory changed")
    return len(paths)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("grids","pins","output","archive"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--prepare-only",action="store_true")
    parser.add_argument("--regions",type=Path,help="independently reopen the optional proved region annotations")
    parser.add_argument("--parameters",type=Path,help="sealed, independently verified parameter atlas")
    parser.add_argument("--replay-requests",type=Path,help="additional physical-only studies to retain in offline replay")
    parser.add_argument("--refresh",action="store_true",help="refresh generated point studies and native scripts in an existing preview")
    args=parser.parse_args()
    args.output.mkdir(exist_ok=args.refresh)
    lab=args.output/"lab"
    if args.refresh:
        js=(lab/"uru_02f4/atlas-data.js").read_text().strip()
        previous=json.loads(js.removeprefix("window.uru02f4Atlas=").removesuffix(";"))
        registry,datasets=previous["registry"],previous["datasets"]
        if registry!=read(args.grids/"registry.json"):
            raise ValueError("refresh must retain the originally checked atlas data")
    shutil.copytree(LAB,lab,dirs_exist_ok=args.refresh,
                    ignore=shutil.ignore_patterns(".DS_Store","__pycache__","*.cjs","*.py",
                                                  "captures","family_captures","family_captures_six"))
    if not args.refresh:
        registry,datasets=atlas_assets(args.grids,lab)
    pins=read(args.pins)
    parameters=read(args.parameters or args.grids/"parameter-atlas.json")
    if not all(map(verify_parameter_tile,parameters)):
        raise ValueError("parameter atlas did not reopen")
    extras=[{"input":row["request"]} for row in read(args.replay_requests)] if args.replay_requests else []
    for tile in parameters:
        for verdict,corner in (tile.get("corners") or {}).items():
            corner_request=corner["request"]
            if verdict=="nonempty":
                corner_request={**corner_request,"heading":[1,0,0]}
            extras.append({"input":corner_request})
    regions=read(args.regions) if args.regions else []
    if not all(verify_region_annotation(r) for r in regions):
        raise ValueError("local region annotation did not reopen")
    corpus={"schema":"uru.02f4.atlas-view.v2","registry":registry,"datasets":datasets,
            "parameter_atlas":parameters,"regions":regions,"studies":pins["studies"],
            "points":capture_points(pins["studies"],[*pins["probes"],*extras])}
    attach(lab,corpus)
    (args.output/"index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>URU 02F.4A Pointing Atlas</title><link rel="stylesheet" href="lab/v3.css">
<header><h1>URU full-pointing workspace</h1><p>Verified 02F.4A replay in Pointing Lab V2.</p></header>
<main><p><a href="{ROUTE.replace('&','&amp;')}">Open the native Pointing Lab</a></p>
<p><a href="lab/workspace_atlas/index.html?experiment=02f4">Open the native gallery</a></p>
<p>The atlas centers and the included physical studies are available offline. Uncached poses require the live service.</p></main></html>""")
    print(f"Prepared {len(datasets)} checked datasets and {len(corpus['points'])} exact point replays.")
    if not args.prepare_only:
        print(f"Offline manifest files: {pack_offline(args.output,args.archive)}")


if __name__=="__main__":
    main()
