#!/usr/bin/env python3
"""Register physical inspection pins without reading expected classifications."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ELBOW=[[-140,-100],[100,140]]
PROFILES={
    "W5": [[-170,170],ELBOW,[-165,165],[-165,165]],
    "Wfree": [None,[80,140],None,None],
}
PIN_ARMS={
    "09": [-0.35826923076923073,-0.47769230769230764,0.17913461538461536],
    "10": [1.3764856629687632,-2.399637607348719,1.0875148128250753],
    "W": [0,.5,1],
}
PLUS=[1,0,0]
D_PLUS={"schema":"uru.02f3.signed-squares.v1","squares":["-9/64","0","55/64"]}
D_MINUS={"schema":"uru.02f3.signed-squares.v1","squares":["-9/64","0","-55/64"]}
TANGENT={"schema":"uru.02f3.signed-squares.v1","squares":["25/361","-336/361","0"]}


def read(path):
    return json.loads(path.read_bytes())


def study(input,axis="z"):
    return {"schema":"uru.02f3a.study.v1","input":input,
            "view":{"plane":{"axis":axis,"offset":0,"n":27},"layer":"full_pointing","mode":"section"},
            "policy":{"assisted":False}}


def volume_id(datasets, profile, alpha):
    pattern=profile.lower()
    available=[slug for slug, g in datasets.items() if g.get("axis")=="volume" and g.get("n")==27
               and slug.lower().startswith(pattern) and str(alpha) in slug]
    return available[0] if available else None


def registry(data):
    datasets=data["datasets"]
    studies=[]
    probes=[]
    def control(case,label,request,grid,axis="z",maps=()):
        studies.append({"id":case,"label":label,"grid":grid,"study":study(request,axis),"maps":maps})

    for name,domains in PROFILES.items():
        for alpha in (15,14,13):
            base={"abc":[1,1,.25],"p":[1,0,0],"stops":[[-alpha,alpha],*domains],"heading":PLUS}
            slug=volume_id(datasets,name,alpha)
            control(f"{name.lower()}-{alpha}",f"{name} at ±{alpha}°",base,slug,
                    maps=("union","positive","negative") if name=="W5" and alpha==15 else ())
            if name=="W5":
                probes.append({"input":{**base,"heading":["9/41","-40/41",0]}})
                for interval,ray in [([-140,-100],D_MINUS),([100,140],D_PLUS)]:
                    unilateral={**base,"stops":[*base["stops"][:2],interval,*base["stops"][3:]]}
                    probes.extend({"input":{**unilateral,"heading":d}} for d in (PLUS,ray))
                probes.extend({"input":{**base,"heading":d}} for d in (D_PLUS,D_MINUS))
    wide=studies[0]["study"]["input"]
    for label,x,ray in [("inner","19/20",TANGENT),("outer","21/20",[-1,0,0])]:
        base={**wide,"p":[x,0,0]}
        control(f"w5-{label}",f"W5 {label} axial pin at 15°",base,studies[0]["grid"])
        probes.append({"input":{**base,"heading":ray}})
    local=[name for name,g in datasets.items() if name.lower().startswith("w5") and
           (g.get("n")==121 or g.get("kind")=="local")]
    near={**studies[1]["study"]["input"],"p":["517/500",0,0]}
    control("w5-local","W5 narrow region at exact X = 1.034",near,local[0] if local else None)
    probes.append({"input":{**near,"p":[1.034,0,0]}})
    probes.append({"input":{**near,"p":["517/500","0","0"]}})
    for tag, tip in PIN_ARMS.items():
        grid=f"{tag}-released-27"
        raw=datasets.get(grid,{}).get("input")
        if raw is not None:
            feasible = [0,1,0] if tag=="09" else PLUS
            control(tag,f"Arm {tag} · feasible heading at the fixed tip",
                    {**raw,"p":[1,0,0],"heading":feasible},grid,"z")
            control(f"{tag}-archive",f"Arm {tag} · archived position check",{**raw,"p":tip},grid,"x")
    for i, raw in enumerate(read(ROOT/"configs/uru_02f2/studies.json")[:2],1):
        control(f"w-wrist-{i}",raw["label"],raw["input"],f"w-q4-{90 if i==1 else 89}-section","x")
    return {"studies":studies,"probes":probes}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--registry",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(registry(read(args.registry)),stream,indent=2)
        stream.write("\n")


if __name__=="__main__":
    main()
