#!/usr/bin/env python3
"""Freeze a separate, geometry-only timing cohort across the 30 primary profiles."""
from argparse import ArgumentParser
from fractions import Fraction as Q
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import FULL_POINTING, digest
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02f5e.registry import read_registry
from uru_02f5c_disk import file_hash,physical,sealed,store_gzip,store_json


def stage(registry,out):
    study=read_registry(registry)
    rows=[]
    for member in study["members"]:
        if member["cohort"]!="primary":
            continue
        reduced=five_axis(member["physical"])
        a,b,c=map(Q,reduced["abc"])
        s=a+b
        tips=[(0,0,0),(s/2,s/16,s/8),(s/2,s/16,-s/8),
              (-s/2,s/16,s/8),(-s/2,s/16,-s/8),(s+c+Q(1,10),0,0)]
        for index,tip in enumerate(tips):
            raw={"abc":reduced["abc"],"stops":reduced["stops"],"p":[str(v) for v in tip]}
            request=physical(raw)
            rows.append({"physical_id":request.identity,"request":raw,"destinations":[[member["case"],index]]})
    if len(rows)!=180 or len({row["physical_id"] for row in rows})!=180:
        raise ValueError("timing profiles or exact queries were repeated or dropped")
    out.mkdir()
    stream=out/"physical.jsonl.gz"
    store_gzip(stream,rows)
    tasks=[physical(row["request"]).task_id(FULL_POINTING) for row in rows]
    store_json(out/"manifest.json",sealed({"count":len(rows),"profiles":30,"registry":file_hash(registry),
                                          "raw":file_hash(stream),"ordered_query_ids":digest(tasks),
                                          "scope":"separate primary-profile legacy-route fallback exercise"}))


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--registry",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    stage(args.registry,args.out)


if __name__=="__main__":
    main()
