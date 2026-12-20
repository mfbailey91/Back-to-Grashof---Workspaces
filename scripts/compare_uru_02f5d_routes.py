#!/usr/bin/env python3
"""External 02F.5D parity. Reads historical verdicts only after all cold runs seal."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import mean
import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5d.dispatch import ROUTES
from uru_02f5c_disk import file_hash,read,read_rows,roster,sealed,store_json


def view(path,requests,old):
    m=read(path/"manifest.json")
    if m!=sealed({k:v for k,v in m.items() if k!="sha256"}):
        raise ValueError("unsealed cold order")
    packets=path/"proofs.jsonl.gz"
    if file_hash(packets)!=m["proofs"]:
        raise ValueError("cold proof stream differs from verdict")
    expected=requests if m["order"]=="forward" else requests[::-1]
    identities=[]
    got={}
    for req,row in zip(expected,read_rows(packets),strict=True):
        key=req["physical_id"]
        if row["physical_id"]!=key or row["receipt"]["physical_id"]!=key:
            raise ValueError(f"out-of-order scientific receipt {key}")
        identities.append(key)
        got[key]=row["receipt"]["grade"]
        if got[key]!=old[key]:
            raise ValueError(f"prior decision changed at exact request {key} and destinations {req['destinations']}")
    if digest(got)!=m["scientific"] or digest(identities)!=m["order_digest"]:
        raise ValueError("run's stated grades or measured order differ")
    return m


def wrong_x_fold(parent):
    registry=parent/"inputs/registry"
    data=parent/"evidence/spatial/final/data"
    results=Counter()
    examples=[]
    for group in read(registry/"manifest.json")["groups"].values():
        with np.load(registry/group["archive"],allow_pickle=False) as matrix:
            pts=matrix["point_numerators"]
            r,f=(np.zeros(len(pts),dtype="u1") for _ in range(2))
            for name in group["grids"]:
                ids=matrix[name]
                layers=read(data/f"{name}.json")["fields"]
                for saved,key in ((r,"position_direct"),(f,"finite")):
                    incoming=np.frombuffer(layers[key].encode("ascii"),dtype="u1")
                    if np.any((saved[ids]!=0)&(saved[ids]!=incoming)):
                        raise ValueError(f"{name}: physically duplicated center disagrees")
                    saved[ids]=incoming
            if not all(np.all(a) for a in (r,f)):
                raise ValueError("missing exact full-lattice grade")
            fold=pts.copy()
            fold[:,0]=np.abs(fold[:,0])
            order=np.lexsort(tuple(fold.T[::-1]))
            neighboring=np.all(fold[order][1:]==fold[order][:-1],axis=1)
            results["groups"]+=len(order)-int(neighboring.sum())
            for key,grades in (("reach",r),("pointing",f)):
                opposed=neighboring&(grades[order][1:]!=grades[order][:-1])
                results[key]+=int(opposed.sum())
                if key=="pointing" and len(examples)==0 and np.any(opposed):
                    i=int(np.flatnonzero(opposed)[0])
                    examples=[{"coordinates":pts[j].tolist(),"denominator":group["source"]["denominator"],
                               "abc":group["source"]["abc"],"grade":chr(int(grades[j]))}
                              for j in order[i:i+2]]
    return results,examples


def main():
    p=ArgumentParser(description=__doc__)
    for arg in ("parent","experiments","out"):
        p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    requests=roster(a.parent/"inputs/matched-physical.jsonl.gz","forward")
    root=a.parent/"evidence"
    old={row["physical_id"]:"YES" for row in read_rows(root/"disk/verified-forward/grades.jsonl.gz")
         if row["grade"]=="YES"}
    old.update({row["physical_id"]:"NO" for row in read_rows(root/"missing/verified-forward/grades.jsonl.gz")
                if row["grade"]=="NO"})
    bad,examples=wrong_x_fold(a.parent)
    if (bad["pointing"],bad["reach"])!=(4023,434):
        raise ValueError("signed-X full-lattice negative controls differ")
    run={}
    for route in ROUTES:
        f=view(a.experiments/(route+"-forward"),requests,old)
        r=view(a.experiments/(route+"-reverse"),requests,old)
        if f["order_digest"]==r["order_digest"] or f["scientific"]!=r["scientific"] or f["workers"]!=r["workers"]:
            raise ValueError("raw cold orders are not comparable")
        run[route]={"forward":f,"reverse":r}
    speed={}
    for route,measure in run.items():
        row={}
        for cost in ("solve_plus_readback_elapsed_s","worker_cpu_s"):
            direct=mean(run["direct"][order]["cost"][cost] for order in ("forward","reverse"))
            other=mean(measure[order]["cost"][cost] for order in ("forward","reverse"))
            row[cost]=direct/other
        speed[route]=row
    summary=sealed({"gate":"PASS","requests":len(requests),"all_decisions":dict(Counter(old.values())),
                    "registered_matched":sum(len(r["destinations"]) for r in requests),
                    "prior_decisive_changes":0,"reflection_groups":run["combined"]["forward"]["groups"],
                    "bad_absolute_x_groups":bad["pointing"],"bad_absolute_x_reach":bad["reach"],"example_wrong_fold":examples,
                    "runs":run,"relative_to_direct":speed})
    store_json(a.out,summary)
    print(summary["all_decisions"],speed,flush=True)


if __name__=="__main__":
    main()
