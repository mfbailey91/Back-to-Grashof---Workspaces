#!/usr/bin/env python3
"""Build proof-backed opt-in Pointing Lab assets for the 02F.5A release."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import gzip
import hashlib
import json
from pathlib import Path
import shutil

from build_uru_02f4_lab import pack_offline
from build_uru_02f5_lab import GUIDE, LAB, capture
from serve_uru_02f3 import canonical, point_wire
from serve_uru_02f5a import SuccessorPointwise
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.evidence import merge, verify_effective, verify_map
from grashof_workspace.pointing_families.uru_02f3.transfers import compact_point


ROUTE = "lab/index.html?lab=v2&family=A&workspace=limited&experiment=02f4&research=02f5a"
W5 = {"abc":[1,1,.25], "p":[1,0,0], "stops":[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}
W5_RAYS = [[1,0,0],["9/41","-40/41",0]]


def read(path):
    return json.loads(path.read_bytes())


def json_script(value):
    return encoded(value).replace(b"<",b"\\u003c")


def raw_point(wire):
    return {k:v for k,v in wire.items() if k not in {"point_record_json","effective_full_json","study_point_json"}}


def circles(q, proof):
    records={}
    for angle in (0,90,180,270):
        row=circle(q,angle,proof)
        if not verify_circle(q,angle,row,proof):
            raise ValueError("checked history section did not reopen")
        records[str(angle)]={**row,"record_json":canonical(row)}
    return records


def history(raw, packets, *, engine_type=SuccessorPointwise):
    """Preseal every retained subset, including the empty and cleared states.

    A browser chooses an existing certificate by exact request and set union.
    It cannot sign, relabel or compose a new proof packet.
    """
    engine=engine_type()
    _,q=engine.problem(raw,True)
    initial=raw_point(packets[0]["record"])
    base=initial["effective_full"]
    rays=[]
    claims=[]
    for packet in packets[1:]:
        current=raw_point(packet["record"])
        selected=current["heading"]["checked_heading"]
        claim={"kind":"selected","proof":selected}
        if claim in current["effective_full"]["claims"] and claim not in base["claims"]:
            rays.append(packet["request"]["heading"])
            claims.append(claim)
    if not rays or len(rays)>12:
        raise ValueError("expected a small checked history with independently retained rays")
    outputs={}
    selected_points={}
    for mask in range(1<<len(rays)):
        evidence=[*base["claims"],*(claim for i,claim in enumerate(claims) if mask&(1<<i))]
        full=merge(q,base["base"],base["position"],evidence)
        if not verify_effective(q,full):
            raise ValueError("sealed point history did not reopen")
        active=engine._decorate(initial["checked_position"],full,None,None)
        bare=active
        selected={}
        for i,requested in enumerate(rays):
            if mask&(1<<i):
                point=engine._decorate(initial["checked_position"],full,claims[i]["proof"],requested)
                selected[str(i)]=point
        selected_points[mask]=selected
        outputs[mask]={"record":bare,"circles":circles(q,full)}
    return {"request":raw,"rays":rays,"states":outputs,"selected":selected_points}


class WireBank:
    """Deduplicate unchanged canonical JSON values across immutable receipts."""

    def __init__(self):
        self.fragments=[]
        self.indices={}

    def add(self,value):
        # The newline belongs to the whole canonical object, not its members.
        text=encoded(value).decode().removesuffix("\n")
        if text not in self.indices:
            self.indices[text]=len(self.fragments)
            self.fragments.append(text)
        return self.indices[text]

    def point(self,record):
        if record is None:
            return None
        raw=raw_point(record)
        capsule=compact_point(raw)
        return [self.fields(raw),self.fields(capsule)]

    def fields(self,value):
        return {key:self.add(part) for key,part in value.items()}

    def sections(self,rows):
        return {angle:self.add({k:v for k,v in row.items() if k!="record_json"}) for angle,row in rows.items()}

    def packet(self,value):
        return {**value,"record":self.point(value["record"]),"bare":self.point(value["bare"]),
                "circles":self.sections(value["circles"])}

    def history(self,value):
        return {**value,"states":{mask:{"record":self.point(data["record"]),"circles":self.sections(data["circles"])}
                                 for mask,data in value["states"].items()},
                "selected":{mask:{ray:self.point(point) for ray,point in chosen.items()}
                            for mask,chosen in value["selected"].items()}}


def import_atlas_replay(path, *, engine_type=SuccessorPointwise):
    entries=read(path)
    if not isinstance(entries,list):
        raise ValueError("atlas replay must be an array of canonical native packs")
    for pack in entries:
        request=pack["request"]
        answer=reopen_point(request,raw_point(pack["record"]),binary64=True)
        if pack["record"]!=point_wire(answer):
            raise ValueError("atlas point disagrees with its canonical wire record")
        _,q=engine_type().problem(request,True)
        if pack["bare"] is not None:
            physical={k:v for k,v in request.items() if k!="heading"}
            bare=reopen_point(physical,raw_point(pack["bare"]),binary64=True)
            if pack["bare"]!=point_wire(bare):
                raise ValueError("atlas bare point differs from its wire record")
        for angle,row in pack["circles"].items():
            record={k:v for k,v in row.items() if k!="record_json"}
            if row["record_json"]!=canonical(record) or not verify_circle(q,angle,record,answer["effective_full"]):
                raise ValueError("atlas section did not reopen for the current effective point")
        for branch,row in pack["maps"].items():
            record={k:v for k,v in row.items() if k!="record_json"}
            if branch!=record["branch"] or row["record_json"]!=canonical(record) or not verify_map(q,record):
                raise ValueError("atlas direction map did not reopen")
    return entries


def image(source,target,panel,release):
    shutil.copy2(source,target)
    return {"href":f"uru_{release}/figures/{target.name}","panel":panel,
            "sha256":hashlib.sha256(target.read_bytes()).hexdigest()}


def panels(figures,lab,release="02f5a"):
    """Separate the two axes from the checked comparison plot for served links."""
    from PIL import Image

    target=lab/f"uru_{release}/figures"
    target.mkdir()
    with Image.open(figures/"guided-xy-xz.png") as combined:
        width,height=combined.size
        for name,edges in (("xy",(0,0,width//2,height)),("xz",(width//2,0,width,height))):
            combined.crop(edges).save(target/f"{name}.png")
    result={}
    for name in ("xy","xz"):
        file=target/f"{name}.png"
        result[name]={"href":f"uru_{release}/figures/{name}.png","panel":name.upper(),
                      "sha256":hashlib.sha256(file.read_bytes()).hexdigest()}
    result["parameters"]=image(figures/"ordered-share-finger.png",target/"parameters.png","ORDERED_SHARE",release)
    if release=="02f5b":
        result["P047-domain"]=image(figures/"closed-p047-sections.png",target/"p047-domain.png","P047_DOMAIN",release)
    return result


def main(*, release="02f5a", engine_type=SuccessorPointwise):
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("pins","parent-viewer","viewer","evidence","figures"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--atlas-replay",type=Path)
    parser.add_argument("--atlas",type=Path)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    rows=read(args.pins)
    if (not isinstance(rows,list) or any(not isinstance(row,dict) or set(row)!={"id","p","abc","stops","rays"}
            or not isinstance(row["rays"],list) for row in rows) or len({row["id"] for row in rows})!=len(rows)):
        parser.error("pin catalog contains duplicate IDs or unexpected authored fields")
    jobs=[(row["id"],{name:row[name] for name in ("p","abc","stops")},row["rays"]) for row in rows]
    b01=next(raw for key,raw,_ in jobs if key=="B01")
    a,b,c=b01["abc"]
    axes=[[sign if dim==axis else 0 for dim in range(3)] for axis in range(3) for sign in (1,-1)]
    jobs.extend((("B01-swap",{**b01,"abc":[b,a,c]},[*axes,[1,-4,0]]),("W5-14-history",W5,W5_RAYS)))
    args.evidence.mkdir(parents=True,exist_ok=False)
    shelf={}
    summary={}
    groups=[]
    worker=partial(capture,engine_type=engine_type)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        with (args.evidence/"pins.jsonl.gz").open("xb") as stream, gzip.GzipFile(fileobj=stream,mode="wb",mtime=0) as receipts:
            for key,case,packets in pool.map(worker,jobs):
                summary[key]=case
                if key in {*GUIDE,"B01-swap","W5-14-history"}:
                    for packet in packets:
                        shelf[encoded(packet["request"])]=packet
                if key in {"B01","W5-14-history"}:
                    groups.append((packets[0]["request"],packets))
                receipts.write(encoded({"id":key,"case":case,"pointwise":packets})+b"\n")
                print(key,case["full"],case["method"],flush=True)
        variants=list(pool.map(partial(make_history,engine_type=engine_type),groups))
    (args.evidence/"pin-summary.json").write_bytes(encoded({"input_sha256":digest(jobs),"pins":summary}))
    bank=WireBank()
    variants=[bank.history(v) for v in variants]
    (args.evidence/"history-inventory.json").write_bytes(encoded([
        {"request":v["request"],"rays":v["rays"],"sealed_states":len(v["states"]),"inventory_sha256":digest(v)}
        for v in variants
    ]))
    if args.atlas_replay:
        for packet in import_atlas_replay(args.atlas_replay,engine_type=engine_type):
            shelf[encoded(packet["request"])]=packet
    shutil.copytree(args.parent_viewer,args.viewer)
    for name in ("SHA256SUMS","offline-manifest.json"):
        (args.viewer/name).unlink(missing_ok=True)
    lab=args.viewer/"lab"
    for name in ("index.html","uru_02f2/lab.js","uru_02f2/state.js","uru_02f3/pointwise.js","uru_02f4/replay.js","uru_02f4/atlas.js","uru_02f5/study.js"):
        src,dst=LAB/name,lab/name
        text=src.read_text()
        if name=="index.html":
            additions=('<script src="uru_02f4/atlas-data.js"></script>\n'
                       '<script>const researchVersion=new URLSearchParams(location.search).get("research");'+
                       ('if(["02f5","02f5a","02f5b"].includes(researchVersion))' if release=="02f5b" else 'if(["02f5","02f5a"].includes(researchVersion))')+
                       "document.write('<script src=\"uru_'+researchVersion+'/research-replay.js\"><\\/script>');</script>\n"
                       '<script src="uru_02f4/replay.js"></script>\n')
            text=text.replace("</head>",additions+"</head>",1)
        dst.write_text(text)
    research=lab/f"uru_{release}"
    research.mkdir()
    linked=panels(args.figures,lab,release)
    assets={}
    for key in GUIDE:
        (research/f"{key}.json").write_bytes(encoded(summary[key]))
        assets[key]={"evidence":f"uru_{release}/{key}.json",**linked}
    payload={"points":[bank.packet(v) for v in shelf.values()],"histories":variants,"fragments":bank.fragments}
    (research/"research-replay.js").write_bytes(f"globalThis.uru{release}Replay=".encode()+json_script(payload)+
        f";\nglobalThis.uru{release}Assets=".encode()+json_script(assets)+b";\n")
    landing="""<!doctype html><html lang="en"><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="lab/v3.css">
<title>URU 02F.5A Pointing Lab</title><main><h1>URU 02F.5A Pointing Workspace</h1>
<p><a href='"""+ROUTE.replace("02f5a",release).replace("&","&amp;")+"""'>Open the Pointing Lab</a></p>
<p><a href="lab/uru_02f5a/atlas/index.html">Open the Pointing Workspace Atlas</a></p></main></html>"""
    (args.viewer/"index.html").write_text(landing.replace("02F.5A", "02F.5B").replace("uru_02f5a", "uru_02f5b") if release=="02f5b" else landing)
    if args.atlas:
        shutil.copytree(args.atlas,research/"atlas")
    if args.archive:
        if not (research/"atlas/index.html").is_file():
            parser.error("offline release requires the integrated atlas")
        pack_offline(args.viewer,args.archive)


def make_history(item,*,engine_type=SuccessorPointwise):
    return history(*item,engine_type=engine_type)


if __name__=="__main__":
    main()
