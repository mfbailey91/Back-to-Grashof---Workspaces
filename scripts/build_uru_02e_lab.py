#!/usr/bin/env python3
"""Bind sealed 09 sections and freshly verified point displays into the offline Lab."""
from __future__ import annotations

import argparse
import math
import re
import shutil
from pathlib import Path
from typing import Any

from run_uru_02e import ARM_GEOMETRY, POLICY, ROOT, read, sha, write

from grashof_workspace.pointing_families.uru_02e.chart import ChartQuery
from grashof_workspace.pointing_families.uru_02e.lifts import FIVE_STOP_PROFILE, pair_witnesses
from grashof_workspace.pointing_families.uru_02e.region import find_position, inspect_region
from grashof_workspace.pointing_families.uru_02e.section import canonical

LAB=ROOT/"docs/paper/interactive/pointing_lab"


def display_phase(path: Path) -> dict[str,Any]:
    d=read(path)
    spec=d["spec"]
    if spec["name"]!="09":
        raise ValueError("this viewer is registered for the arm 09 section")
    f=d["ideal_shell"]["outer"]/d["grid"]["unit"]
    output=[]
    for row in d["cells"]:
        a,b,c,e=[i*f for i in row["rect"]]
        item={"b":[a,c,b,e],"s":row["state"],"id":row["id"]}
        proof=row.get("proof")
        if row["state"]=="IN":
            item["q"]=[2*math.atan(proof["yaw_tangent"]),2*math.atan(proof["pitch_tangent"])]
            item["assembly"]=proof["assembly"]
            item["wrist"]=proof["wrist"]
        elif proof:
            item["proof"]=proof["kind"]
        output.append(item)
    seam="shifted seam" if spec["seam"]!=-math.pi else "standard seam"
    return {"cells":output,"sha":d["sha256"],"source_sha256":sha(path),
            "label":f"{spec['n']} · {'half-cell' if spec['shift'] else 'base grid'} · {seam}"}


def probe_record(row: dict[str,Any], index: int) -> dict[str,Any]:
    lengths,bearing=ARM_GEOMETRY["09"]
    q=ChartQuery(lengths,tuple(row["p"]))
    profile=FIVE_STOP_PROFILE
    policy=read(POLICY)
    base=find_position(q,profile,yaw_budget=policy["yaw_budget"],
                       use_bounds=True,bound_budget=policy["bound_budget"])
    poses={}
    for side in (None,1,-1):
        witness=base.witness if side is None else find_position(q,profile,wrist=side,
                 yaw_budget=policy["yaw_budget"]).witness
        if witness:
            for w in (witness,*pair_witnesses(q,*witness.source[:2],profile)):
                poses[w.witness_id]=w.as_dict()
    choices=list(poses.values())
    # Start the upper comparison on the alternate wrist if present.
    if index==2:
        choices.sort(key=lambda w:w["wrist"]!=-1)
    norm=math.hypot(*bearing)
    r=sum(row["p"][i]*bearing[i]/norm for i in range(2))
    return {"id":row["name"],"title":("Lower","Gap","Upper")[index],"query_id":q.identity,
        "target":row["p"],"r":r,"z":row["p"][2],"position":base.status,"reason":base.reason,
        "point_evidence":base.as_dict(),"witnesses":choices,
        "configuration_enclosure":inspect_region(q,profile,yaw_count=13)}


def build(sections: Path,controls: Path,output: Path) -> None:
    identity=read(sections/"sections-manifest.json")
    phases=[]
    for name,digest in identity["files"].items():
        path=sections/name
        if sha(path)!=digest:
            raise ValueError(f"changed section bytes: {name}")
        phases.append(display_phase(path))
    probes=[probe_record(row,i) for i,row in enumerate(read(controls)["09"]["probes"])]
    lengths,bearing=ARM_GEOMETRY["09"]
    payload={"schema":"uru.02e.lab.v1","lengths":lengths,
             "bearing":[x/math.hypot(*bearing) for x in bearing],
             "stops":[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]],
             "section_manifest_sha256":sha(sections/"sections-manifest.json"),"phases":phases,"cases":probes}

    output.mkdir(parents=True,exist_ok=False)
    lab=output/"lab"
    shutil.copytree(LAB,lab,ignore=shutil.ignore_patterns("__pycache__",".DS_Store"))
    html=lab/"index.html"
    old=html.read_text()
    html.write_text(re.sub(r'(src="uru_02e_route\.js" data-entry=")[^"]+',r'\g<1>uru_02e/index.html',old))
    (lab/"uru_02e/section-data.js").write_bytes(b"window.uru02e="+canonical(payload).replace(b"<",b"\\u003c")+b";\n")
    write(output/"arm09-point-evidence.json",{"schema":payload["schema"],"cases":probes,
          "section_manifest_sha256":payload["section_manifest_sha256"]})
    (output/"index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>URU 02E review</title>"
        '<main><h1>URU 02E · arm 09 section</h1><p><a href="lab/index.html?lab=v2&amp;family=A&amp;workspace=limited&amp;experiment=02e">'
        "Open the articulated Pointing Lab</a></p></main>\n",encoding="utf-8",
    )
    print(output/"index.html")


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("sections","controls","output"):
        p.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    build(args.sections,args.controls,args.output)


if __name__=="__main__":
    main()
