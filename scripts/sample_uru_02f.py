#!/usr/bin/env python3
"""Generate the 02F exact voxel-center and plane-center inspection dataset."""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.uru_02e.region import find_position
from grashof_workspace.pointing_families.uru_02f.request import (
    FIVE_STOP_DEGREES,
    Profile,
    Request,
    digest,
    encoded,
)
from grashof_workspace.pointing_families.uru_02f.solver import decide, enumerate, witness_record

GEOMETRY={
    "09":((1.5,.75,.75),(-.6,-.8)),
    "10":((1.55,1.4,.05),(1.3764856629687632,-2.399637607348719)),
    "W":((1.,1.,.25),(math.cos(math.radians(110)),math.sin(math.radians(110)))),
}
PROFILE=Profile.create(FIVE_STOP_DEGREES)
WIDE=(*FIVE_STOP_DEGREES[:3],(-166,166),FIVE_STOP_DEGREES[4])
PHASES=(27,41)
DETAIL_WIDTH={"09":.204,"10":.058,"W":.136}


def unit(arm: str) -> tuple[float,float]:
    x,y=GEOMETRY[arm][1]
    r=math.hypot(x,y)
    return x/r,y/r


def point(arm: str,p: tuple[float,float,float],profile: Profile=PROFILE) -> Request:
    return Request.from_profile(GEOMETRY[arm][0],p,profile)


def pack(row: dict[str,Any], *, named: bool=False) -> list[Any]:
    d=row["combined"]
    method=d["method"]
    if method=="ideal_shell":
        return [0]
    if d["status"]=="YES":
        w=d["witness"]
        detail={k:w[k] for k in ("physical","turns","stop_clearance","branch","witness_id","components","active_stops")} if named else {}
        return [1,w["source"],w["assembly"],w["wrist"],w["fk_error"],w["independent_error"],method,detail]
    return [{"NO":2,"OPEN":3,"CONFLICT":4,"INVALID":4}[d["status"]],method,
            digest(d["certificate"]) if d["certificate"] else None]


def solve(arm: str,p: tuple[float,float,float]) -> list[Any]:
    return pack(decide(point(arm,p),bulk=True))


def centers(n: int,L: float) -> list[float]:
    return [L*(2*i+1-n)/n for i in range(n)]


def grid_row(arg: tuple[str,int,int]) -> list[list[Any]]:
    arm,n,row=arg
    p=centers(n,sum(GEOMETRY[arm][0]))
    y,z=p[row%n],p[row//n]
    return [solve(arm,(x,y,z)) for x in p]


def plane_row(arg: tuple[str,int,float,float,float,int]) -> list[list[Any]]:
    arm,n,width,r0,z0,row=arg
    p=centers(n,width/2)
    dx,dy=unit(arm)
    return [solve(arm,((r0+x)*dx,(r0+x)*dy,z0+p[row])) for x in p]


def probe(arm: str,name: str,pin: list[float],stops: Any=FIVE_STOP_DEGREES) -> dict[str,Any]:
    request=point(arm,tuple(pin),Profile.create(stops))
    result=decide(request)
    try:
        chart=enumerate(request,collect=True,max_strata=18000)
    except (ArithmeticError,ValueError) as error:
        chart={"status":"OPEN","reason":str(error)}
    alternatives=[]
    for sign in (1,-1):
        w=find_position(request.query,request.profile,wrist=sign).witness
        if w is not None:
            row=witness_record(request,w.source,free=w.free,contact=w.contact)
            if row:
                alternatives.append(pack({"combined":{"status":"YES","witness":row,"method":"signed chart alternative"}},named=True))
    result_record=pack(result,named=True)
    if name=="arm09-upper" and len(alternatives)>1:
        result_record=alternatives[-1]
    return {"id":name,"p":pin,"stops":stops,"record":result_record,"alternatives":alternatives,
            "request_id":request.identity,"receipt":{"request":request.as_dict(),"decision":result},
            "arrangement":compact_chart(chart)}


def compact_chart(chart: dict[str,Any]) -> dict[str,Any]:
    return {k:v for k,v in chart.items() if k not in {"strata","fibers","proof","certificate"}}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probes",type=Path,required=True)
    parser.add_argument("--additional",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--jobs",type=int,default=6)
    parser.add_argument("--arms",nargs="+",choices=GEOMETRY,default=list(GEOMETRY))
    parser.add_argument("--smoke",action="store_true")
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    anchors=json.loads(args.probes.read_bytes())
    additional=json.loads(args.additional.read_bytes())
    arms={}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for arm in args.arms:
            l=GEOMETRY[arm][0]
            L=sum(l)
            probe_rows=[probe(arm,name,p) for name,p in anchors[arm]]
            probe_rows += [probe(arm,r["id"],r["p"],r["stops_deg"]) for r in additional
                           if r.get("arm",r["id"].split("-")[0].removeprefix("arm"))==arm]
            if arm=="09":
                probe_rows += [probe(arm,name+"-wide",p,WIDE) for name,p in anchors[arm]]
            nrows=(7,9) if args.smoke else PHASES
            grids={}
            for n in nrows:
                records=[x for rows in pool.map(grid_row,((arm,n,i) for i in range(n*n)),chunksize=4)
                         for x in rows]
                grids[n]=records
                print(arm,n,dict(Counter(row[0] for row in records)),flush=True)
            pin=anchors[arm][1 if arm=="09" else -1][1]
            n=13 if args.smoke else 121
            planes={}
            for name,width,r0,z0 in (("meridian",2*L,0.,0.),
                    ("detail",DETAIL_WIDTH[arm],math.hypot(*pin[:2]),pin[2])):
                records=[x for rows in pool.map(plane_row,((arm,n,width,r0,z0,i) for i in range(n)),chunksize=3)
                         for x in rows]
                planes[name]={"n":n,"width":width,"center":[r0,z0],"records":records}
                print(arm,name,dict(Counter(row[0] for row in records)),flush=True)
            a={"abc":l,"bearing":unit(arm),"stops":FIVE_STOP_DEGREES,"probes":probe_rows,
                        "grids":grids,"planes":planes}
            (args.output/f"{arm}.json").write_bytes(encoded(a))
            arms[arm]=a
    (args.output/"viewer-data.json").write_bytes(encoded({
        "schema":"uru.02f.viewer.v1","arms":arms,"scope":"independent binary64 centers and literal off-grid requests",
        "index_order":"grid x fastest, then y, then z; signed-radius fastest on planes",
        "enum":{"0":"OUTSIDE_IDEAL","1":"YES","2":"NO","3":"OPEN","4":"CONFLICT"},
    }))


if __name__=="__main__":
    main()
