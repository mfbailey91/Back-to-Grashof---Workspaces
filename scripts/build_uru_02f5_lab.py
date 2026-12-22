#!/usr/bin/env python3
"""Build the opt-in native Lab replay from authored pin inputs and checked proofs."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import shutil

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.directions import verify_heading
from serve_uru_02f3 import canonical, point_wire
from serve_uru_02f5 import OrderedPointwise
from build_uru_02f4_lab import pack_offline

GUIDE=("B01","A01","A04","A05","A06","A02","A03")
ROUTE="lab/index.html?lab=v2&family=A&workspace=limited&experiment=02f4&research=02f5"
LAB=Path(__file__).resolve().parents[1]/"docs/paper/interactive/pointing_lab"


def read(path):
    return json.loads(path.read_bytes())


def capture(row, engine_type=OrderedPointwise):
    key,raw,rays=row
    engine=engine_type()
    initial,_=engine.point(raw,True)
    initial=reopen_point(raw,initial,binary64=True)
    packs=[]
    headings=[]
    for selected in (None,*rays):
        request=raw if selected is None else {**raw,"heading":selected}
        if selected is None:
            checked,bare=initial,None
        else:
            # Each requested ray is a separate physical control. Earlier tested
            # rays are not inputs to the clean whole-sphere decision.
            engine=engine_type()
            checked,bare=engine.point(request,True)
            checked=reopen_point(request,checked,binary64=True)
            bare=reopen_point(raw,bare,binary64=True)
        _,q=engine.problem(raw,True)
        proof=checked["effective_full"]
        sections={}
        for angle in (0,90,180,270):
            record=circle(q,angle,proof)
            if not verify_circle(q,angle,record,proof):
                raise ValueError("exact pin circle did not reopen")
            sections[str(angle)]={**record,"record_json":canonical(record)}
        if selected is not None:
            heading=checked["heading"]["checked_heading"]
            if not verify_heading(q,heading["requested"],heading):
                raise ValueError("exact pin ray, calibrated stops or FK did not reopen")
            headings.append({"ray":selected,"checked":heading["strict_status"],
                             "effective":checked["heading"]["strict_status"],
                             "witness":heading["witness"],"proof":digest(heading)})
        packs.append({"request":request,"record":point_wire(checked),
                      "bare":point_wire(bare) if bare is not None else None,"circles":sections,"maps":{}})
    return key,{"request":raw,"physical_id":initial["request_id"],"full":initial["full_pointing"]["strict_status"],
                "base":initial["base_full"]["strict_status"],"method":initial["base_full"]["method"],
                "reason":initial["base_full"]["reason"],"headings":headings,
                "discovered_missing_ray":initial["base_full"]["missing_ray"],"selected_imports_before_clean":0},packs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pins","parent-viewer","viewer","evidence"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--archive",type=Path)
    p.add_argument("--figures",type=Path)
    p.add_argument("--transitions",type=Path)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--prepare-only",action="store_true")
    args=p.parse_args()
    if args.prepare_only == (args.archive is not None):
        p.error("select --prepare-only or supply --archive")
    physical=read(args.pins)
    jobs=[(row["id"],{name:row[name] for name in ("p","abc","stops")},row["rays"]) for row in physical]
    b01=next(raw for key,raw,_ in jobs if key=="B01")
    a,b,c=b01["abc"]
    a_ids=set(GUIDE)-{"B01"}
    axes=[[sign if dim==axis else 0 for dim in range(3)] for axis in range(3) for sign in (1,-1)]
    jobs.append(("B01-swap",{**b01,"abc":[b,a,c]},[*axes,[1,-4,0]]))
    args.evidence.mkdir(parents=True,exist_ok=True)
    authored={"jobs":len(jobs),"physical_inputs_sha256":digest(jobs)}
    (args.evidence/"pin-input-seal.json").write_bytes(encoded(authored))
    shelf,summary={},{}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        with (args.evidence/"pin-receipts.jsonl.gz").open("xb") as stream, gzip.GzipFile(fileobj=stream,mode="wb",mtime=0) as receipts:
            for key,case,packets in pool.map(capture,jobs):
                summary[key]=case
                if key in a_ids|{"B01","B01-swap"}:
                    for packet in packets:
                        shelf[encoded(packet["request"])]=packet
                receipts.write(encoded({"id":key,"case":case,"pointwise":packets})+b"\n")
                print(key,case["full"],case["method"],Counter(c["effective"] for c in case["headings"]),flush=True)
    (args.evidence/"pin-summary.json").write_bytes(encoded(summary))
    # Keep the native atlas shards from the reviewed correction and update only source files.
    shutil.copytree(args.parent_viewer,args.viewer)
    for name in ("SHA256SUMS","offline-manifest.json"):
        (args.viewer/name).unlink(missing_ok=True)
    lab=args.viewer/"lab"
    for name in ("index.html","uru_02f2/lab.js","uru_02f3/pointwise.js","uru_02f4/replay.js"):
        src,dst=LAB/name,lab/name
        text=src.read_text()
        if name=="index.html":
            additions=('<script src="uru_02f4/atlas-data.js"></script>\n'
                       '<script>if(new URLSearchParams(location.search).get("research")==="02f5")'
                       "document.write('<script src=\"uru_02f5/research-replay.js\"><\\/script>');</script>\n"
                       '<script src="uru_02f4/replay.js"></script>\n')
            text=text.replace("</head>",additions+"</head>",1)
        dst.write_text(text)
    research=lab/"uru_02f5"
    shutil.copytree(LAB/"uru_02f5",research,dirs_exist_ok=True)
    for key in GUIDE:
        (research/f"{key}.json").write_bytes(encoded(summary[key]))
    assets={key:{"evidence":f"uru_02f5/{key}.json","xy":"../figures/guided-xy-xz.png",
                 "xz":"../figures/guided-xy-xz.png","parameters":"../figures/ordered-share-finger.png"} for key in GUIDE}
    payload=encoded({"points":list(shelf.values())}).replace(b"<",b"\\u003c")
    (research/"research-replay.js").write_bytes(
        b"globalThis.uru02f5Replay="+payload+b";\nglobalThis.uru02f5Assets="+encoded(assets)+b";\n")
    header='<!doctype html><html lang="en"><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
    (args.viewer/"index.html").write_text(header+f"""<title>URU 02F.5 investigation</title>
<link rel="stylesheet" href="lab/v3.css"><main>
<h1>URU 02F.5 ordered-link investigation</h1>
<p><a href="{ROUTE.replace('&','&amp;')}">Open Pointing Lab V2 at B01</a></p>
<p>Try the six axis directions, then select the oblique ray. Use the next study button for the link swap and individual stop edits.</p>
<p><a href="figures/index.html">XY and XZ comparisons and parameter outcomes</a></p>
<p><a href="transitions/q2-transition.png">Q2 transition</a> · <a href="transitions/q5-transition.png">Q5 transition</a></p>
<p>The disconnected Lab replays the displayed exact points and rays. The live service checks new physical inputs.</p>
</main></html>""")
    if args.figures:
        shutil.copytree(args.figures,args.viewer/"figures")
    if args.transitions:
        destination=args.viewer/"transitions"
        destination.mkdir()
        for name in ("q2-transition.png","q5-transition.png","transitions.json"):
            shutil.copyfile(args.transitions/name,destination/name)
    if args.archive:
        if not (args.viewer/"figures/index.html").is_file() or not (args.viewer/"transitions/q5-transition.png").is_file():
            p.error("a complete archive needs --figures and --transitions")
        pack_offline(args.viewer,args.archive)


if __name__=="__main__":
    main()
