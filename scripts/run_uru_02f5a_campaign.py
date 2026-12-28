#!/usr/bin/env python3
"""Generate no-heading 02F.5A campaign streams from the physical inventory."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
from pathlib import Path
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.families import family_certificate
from grashof_workspace.pointing_families.uru_02f4 import spatial
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate
from run_uru_02f5_campaign import query
from score_uru_02f5a_campaign import METHODS_5A,NATIVE_POLICY,campaign_manifest,physical_rows,reconstruct,totals
from serve_uru_02f5a import SuccessorPointwise

ENGINE=None


def initialize():
    global ENGINE
    ENGINE=SuccessorPointwise()


def check(item):
    raw=item["request"]
    q=query(raw)
    start=perf_counter()
    checked,_=ENGINE.point(raw,False)
    elapsed=perf_counter()-start
    base=checked["base_full"]
    row={"request":item,"old_spatial":spatial.evaluate(q),"old_family":family_certificate(q),
         "analytical":evaluate(q),"point":checked,
         "successor":base["certificate"] if base["method"] in METHODS_5A else None}
    return {**reconstruct(item,row,"5a"),"seconds":elapsed},row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--reverse",action="store_true")
    parser.add_argument("--workers",type=int,default=5)
    args=parser.parse_args()
    if args.workers<1:
        parser.error("workers must be positive")
    controls=physical_rows(args.inputs)
    if args.reverse:
        controls.reverse()
    input_id=digest(controls)
    args.out.mkdir()
    (args.out/"input-seal.json").write_bytes(encoded({"requests":len(controls),"physical_inputs":input_id}))
    rows=[]
    with ProcessPoolExecutor(max_workers=args.workers,initializer=initialize) as pool, \
            (args.out/"receipts.jsonl.gz").open("xb") as raw, gzip.GzipFile(fileobj=raw,mode="wb",mtime=0) as stream:
        for summary,record in pool.map(check,controls,chunksize=4):
            stream.write(encoded(record))
            rows.append(summary)
            if len(rows)%100==0:
                print(len(rows),flush=True)
    (args.out/"summary.json").write_bytes(encoded(
        {"role":"5a","policy":NATIVE_POLICY,"order":"reverse" if args.reverse else "forward",
         "input_seal":input_id,"counts":totals(rows),"rows":rows}))
    (args.out/"manifest.json").write_bytes(encoded(campaign_manifest(args.out,controls,"5a",args.reverse)))
    print(len(rows),totals(rows),flush=True)


if __name__=="__main__":
    main()
