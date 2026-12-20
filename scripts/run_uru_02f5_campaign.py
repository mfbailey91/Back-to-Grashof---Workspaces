#!/usr/bin/env python3
"""Generate checked paired point classifications from physical inputs alone."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import gzip
from pathlib import Path
import json
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.families import family_certificate, verify_family
from grashof_workspace.pointing_families.uru_02f4 import spatial as previous_spatial
from serve_uru_02f4 import AtlasPointwise

ENGINE=None
ORDERED=None


def load(path):
    return json.loads(path.read_bytes())


def requests(profiles,tips):
    by_id={r["id"]:r for r in profiles}
    if len(by_id)!=len(profiles) or len({t["id"] for t in tips})!=len(tips):
        raise ValueError("physical inputs contain duplicate keys")
    for tip in tips:
        profile=by_id[tip["profile"]]
        for condition in ("finite","free"):
            stops=deepcopy(profile["stops"])
            if condition=="free":
                for joint in (1,3,4):
                    stops[joint]=None
            yield {"id":tip["id"],"profile":profile["id"],"condition":condition,
                   "request":{"abc":profile["abc"],"p":tip["p"],"stops":stops}}


def query(raw):
    return Request.create(tuple(raw["abc"]),tuple(raw["p"]),stops=raw["stops"],units="degrees")


def initialize(candidate):
    global ENGINE,ORDERED
    if candidate:
        from grashof_workspace.pointing_families.uru_02f5 import spatial
        from serve_uru_02f5 import OrderedPointwise

        ORDERED=spatial
        ENGINE=OrderedPointwise()
    else:
        ENGINE=AtlasPointwise()


def evaluate(item):
    raw=item["request"]
    q=query(raw)
    old=previous_spatial.evaluate(q)
    family=family_certificate(q)
    if not previous_spatial.verify(q,old) or (family is not None and not verify_family(q,family)):
        raise ValueError("inherited analytical proof did not reopen")
    if family is not None and old["status"]=="NO":
        raise ValueError("inherited analytical contradiction")
    inherited="YES" if family is not None else old["status"]
    analytical=None
    if ORDERED is not None:
        from grashof_workspace.pointing_families.uru_02f5.verify import verify

        analytical=ORDERED.evaluate(q)
        if not verify(q,analytical):
            raise ValueError("new analytical proof did not reopen")
        if {analytical["status"],inherited}=={"NO","YES"}:
            raise ValueError("new and inherited analytical proofs contradict")
    start=perf_counter()
    current,_=ENGINE.point(raw,False)
    elapsed=perf_counter()-start
    checked=reopen_point(raw,current,binary64=False)
    if checked["request_id"]!=q.identity:
        raise ValueError("end-to-end result uses a differently authored request")
    full=checked["effective_full"]
    base=full["base"]
    proof=base["certificate"]
    patch=proof if base["method"] in ("cube-cover","cube-exclusion","incomplete-cover") else None
    summary={"id":item["id"],"profile":item["profile"],"condition":item["condition"],
             "physical_id":q.identity,"previous_spatial":old["status"],"previous_family_yes":family is not None,
             "previous_analytical":inherited,"new_analytical":analytical and analytical["status"],
             "new_method":analytical and analytical["method"],"new_reason":analytical and analytical["reason"],
             "native":full["status"],"native_reason":full["reason"],"native_proof":full["sha256"],
             "position":checked["position_evidence"],"base_method":base["method"],
             "base_status":base["status"],"cells":patch and patch["visited"],"seconds":elapsed}
    return summary,{"request":item,"old_spatial":old,"old_family":family,"analytical":analytical,"point":checked}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("profiles","tips","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--candidate",action="store_true")
    parser.add_argument("--reverse",action="store_true")
    parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    profiles=load(args.profiles)
    tips=load(args.tips)
    tasks=list(requests(profiles,tips))
    if args.reverse:
        tasks.reverse()
    input_id=digest(tasks)
    args.output.mkdir()
    (args.output/"input-seal.json").write_bytes(encoded({"requests":len(tasks),"physical_inputs":input_id}))
    rows=[]
    counts={}
    with ProcessPoolExecutor(max_workers=args.workers,initializer=initialize,initargs=(args.candidate,)) as pool, (
        args.output/"receipts.jsonl.gz").open("xb") as stream, gzip.GzipFile(fileobj=stream,mode="wb",mtime=0) as archive:
        for summary,packet in pool.map(evaluate,tasks,chunksize=1):
            rows.append(summary)
            archive.write(encoded(packet)+b"\n")
            counts.setdefault(summary["condition"],Counter())[summary["native"]]+=1
            if len(rows)%100==0:
                print(len(rows),counts,flush=True)
    data={"input_seal":input_id,"rows":rows,"counts":counts,"candidate":args.candidate,
          "policy":"stock-192-depth5-automatic-384"}
    (args.output/"summary.json").write_bytes(encoded(data))
    print(len(rows),counts,flush=True)


if __name__=="__main__":
    main()
