#!/usr/bin/env python3
"""Cold direct route for the retrospective challenge cohorts."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5d import dispatch
from uru_02f5c_disk import read,sealed,store_json
from uru_02f5d_challenge import REF,SIGNED,frozen,identity,query


def direct_case(raw):
    q,extended=query(raw)
    if q is None or extended:
        raise ValueError("retrospective cohort previously used the five-axis task")
    result=dispatch.Dispatcher("direct").run(q)
    if not dispatch.verify(q,result):
        raise ValueError("independent direct route failed")
    ref=full_pointing(q,REF)
    if not verify_full(q,ref):
        raise ValueError("bounded position-direction reference failed")
    grade=result.receipt["grade"]
    if {"YES","NO"}<={ref["strict_status"],grade}:
        raise ValueError("strict independent retrospective disagreement")
    directions=[]
    for ray in SIGNED:
        proof=heading(q,ray)
        if not verify_heading(q,ray,proof):
            raise ValueError("invalid independently directed challenge control")
        if grade=="YES" and proof["strict_status"]=="NO":
            raise ValueError("directed control contradicted a whole-sphere positive")
        directions.append({"ray":ray,"proof":proof})
    return {"physical_id":identity(raw),"grade":grade,"method":result.receipt["method"],
            "packet":result.receipt,"reference":ref,"axis_proofs":directions}


def main():
    p=ArgumentParser(description=__doc__)
    for key in ("freeze","physical","out"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--workers",default=3,type=int)
    args=p.parse_args()
    method=frozen(args.freeze)
    data=read(args.physical)
    args.out.mkdir()
    first=None
    runs={}
    for label,sequence in (("forward",data),("reverse",data[::-1])):
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            records=list(pool.map(direct_case,sequence,chunksize=3))
        output=sealed({"order":label,"method":method["sha256"],"route":"direct","items":records})
        store_json(args.out/(label+".json"),output)
        runs[label]=output["sha256"]
        if first is None:
            first=records
        elif first!=records[::-1]:
            raise ValueError("direct physical replay differs by cold traversal order")
    summary=sealed({"route":"direct","order_manifests":runs,"count":len(data),
                    "outcomes":Counter(x["grade"] for x in first),
                    "references":Counter(x["reference"]["strict_status"] for x in first),
                    "headings":sum(len(x["axis_proofs"]) for x in first)})
    store_json(args.out/"summary.json",summary)
    print(summary,flush=True)


if __name__=="__main__":
    main()
