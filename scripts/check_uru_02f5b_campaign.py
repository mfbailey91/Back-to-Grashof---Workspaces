#!/usr/bin/env python3
"""Replay the original 1,134 finite and 1,134 matched-free tip requests."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial
import gzip
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f5a.geometry import reopened, seal
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from score_uru_02f5a_campaign import file_hash, open_campaign, parse, physical_rows, read

SCHEMA="uru.02f5b.inherited-campaign.v1"


def request_record(row,coupled):
    actual,_=Pointwise(coupled=coupled).point(row["request"],False)
    return {"id":row["id"],"condition":row["condition"],"request":row["request"],"point":actual}


def metadata(rows,stream,coupled,reverse):
    return seal({"schema":SCHEMA,"physical":digest(rows),"count":len(rows),
                 "policy":asdict(FullPolicy()),"coupled":coupled,"reverse":reverse,
                 "compressed_sha256":file_hash(stream)})


def candidate_order(rows,reverse):
    return list(reversed(rows)) if reverse else rows


def physical(input_path):
    rows=physical_rows(input_path)
    if len(rows)!=2268 or Counter(row["condition"] for row in rows)!={"finite":1134,"free":1134}:
        raise ValueError("inherited physical cohort order or denominator changed")
    return rows


def solve(args):
    rows=candidate_order(physical(args.inputs),args.reverse)
    args.out.mkdir()
    stream=args.out/"receipts.jsonl.gz"
    worker=partial(request_record,coupled=args.coupled)
    seen=Counter()
    with stream.open("xb") as raw, gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0) as zipped, \
            ProcessPoolExecutor(max_workers=args.workers) as pool:
        for item in pool.map(worker,rows,chunksize=4):
            seen[item["condition"]]+=1
            zipped.write(encoded(item))
    with (args.out/"manifest.json").open("xb") as output:
        output.write(encoded(metadata(rows,stream,args.coupled,args.reverse)))
    print(json.dumps(seen),flush=True)


def read_run(path,rows,reverse):
    stamp=read(path/"manifest.json")
    ordered=candidate_order(rows,reverse)
    stream=path/"receipts.jsonl.gz"
    if (not reopened(stamp) or stamp!=metadata(ordered,stream,stamp["coupled"],reverse)
            or type(stamp["coupled"]) is not bool):
        raise ValueError("inherited candidate roster, phase or evidence bytes changed")
    parsed={}
    with gzip.open(stream,"rt") as src:
        for expected,pending in zip(ordered,map(parse,src),strict=True):
            raw=expected["request"]
            if set(pending)!={"id","condition","request","point"} or any(pending[k]!=expected[k]
                    for k in ("id","condition","request")):
                raise ValueError("candidate mixed requests, conditions or order")
            checked=reopen_point(raw,pending["point"],binary64=False)
            q=Pointwise.problem(raw,False)[1]
            full=checked["effective_full"]
            base=full["base"]
            if (q.identity!=checked["request_id"] or checked["heading"] is not None
                    or any(claim["kind"]=="selected" for claim in full["claims"])
                    or not stamp["coupled"] and base["method"]=="coupled-shoulder-wrist"
                    or base["policy"]!=stamp["policy"]):
                raise ValueError("admitted candidate record has foreign physical identity, policy or heading")
            index=expected["id"],expected["condition"]
            if index in parsed:
                raise ValueError("duplicate inherited candidate row")
            parsed[index]={"request_id":q.identity,"grade":full["strict_status"],"method":base["method"],
                           "native_proof":full["sha256"],"base_proof":base["sha256"],
                           "position":checked["position_evidence"]["strict_status"]}
    return parsed,stamp


def reference(path,rows,reverse):
    return open_campaign(path/("5a-reverse" if reverse else "5a"),rows,"5a",reverse)


def readback(args):
    rows=physical(args.inputs)
    with ProcessPoolExecutor(max_workers=4) as pool:
        futures=[pool.submit(read_run,args.forward,rows,False),pool.submit(read_run,args.reverse,rows,True),
                 pool.submit(reference,args.parent,rows,False),pool.submit(reference,args.parent,rows,True)]
        (forward,stamp),(reverse,stamp_reverse),old,old_rev=[future.result() for future in futures]
    if (stamp["coupled"]!=stamp_reverse["coupled"] or old!=old_rev or forward!=reverse
            or len(old)!=2268 or len(forward)!=2268 or old.keys()!=forward.keys()):
        raise ValueError("cold reverse reopened outcomes, policies or identities did not agree")
    grades={condition:Counter() for condition in ("finite","free")}
    old_grade={condition:Counter() for condition in grades}
    methods={condition:Counter() for condition in grades}
    positions={condition:Counter() for condition in grades}
    old_positions={condition:Counter() for condition in grades}
    change=[]
    decision_changes=[]
    position_changes=[]
    for key,before in old.items():
        after=forward[key]
        case,condition=key
        if before["physical_id"]!=after["request_id"]:
            raise ValueError("exact physical request changed between frozen 5A and 5B")
        old_grade[condition][before["native"]]+=1
        grades[condition][after["grade"]]+=1
        methods[condition][after["method"]]+=1
        position_before=before["position"]["strict_status"]
        old_positions[condition][position_before]+=1
        positions[condition][after["position"]]+=1
        if position_before!=after["position"]:
            position_changes.append({"case":case,"condition":condition,"physical_id":after["request_id"],
                                     "before":position_before,"after":after["position"]})
        if (before["native"],before["base_method"],before["native_proof"])!=(
                after["grade"],after["method"],after["native_proof"]):
            row={"case":case,"condition":condition,"physical_id":after["request_id"],
                 "before":{"grade":before["native"],"method":before["base_method"],"proof":before["native_proof"]},
                 "after":after}
            change.append(row)
            if before["native"]!=after["grade"]:
                decision_changes.append(row)
    report=seal({"schema":"uru.02f5b.inherited-campaign-readback.v1",
                 "phase":"b5" if stamp["coupled"] else "b4","gate":"HOLD" if decision_changes or position_changes else "PASS",
                 "rows":len(rows),"scope_counts":grades,"parent_scope_counts":old_grade,"cold_comparisons":len(rows),
                 "method_counts":methods,"changed_proofs":change,"decision_changes":decision_changes,
                 "position_counts":positions,"parent_position_counts":old_positions,
                 "position_changes":position_changes,
                 "forward_receipts":stamp["sha256"],"reverse_receipts":stamp_reverse["sha256"],
                 "reference_source":str(args.parent)})
    with args.out.open("xb") as f:
        f.write(encoded(report))
    print(json.dumps({"gate":report["gate"],"counts":grades,"proof_changes":len(change),
                      "decision_changes":len(decision_changes),"position_changes":len(position_changes)}),flush=True)
    if decision_changes or position_changes:
        raise SystemExit(1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="mode",required=True)
    for name in ("solve","verify"):
        sub=commands.add_parser(name)
        sub.add_argument("--inputs",type=Path,required=True)
        sub.add_argument("--out",type=Path,required=True)
        if name=="solve":
            sub.add_argument("--workers",type=int,default=4)
            sub.add_argument("--reverse",action="store_true")
            sub.add_argument("--coupled",action="store_true")
        else:
            for key in ("forward","reverse","parent"):
                sub.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    (solve if args.mode=="solve" else readback)(args)


if __name__=="__main__":
    main()

