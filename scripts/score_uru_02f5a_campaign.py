#!/usr/bin/env python3
"""Reopen and score sealed URU campaigns using proof-derived outcomes."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import gzip
import hashlib
import json
import math
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.families import family_certificate, verify_family
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f4 import spatial as previous_spatial
from grashof_workspace.pointing_families.uru_02f5.verify import verify as verify_ordered
from run_uru_02f5_campaign import requests, query


SCHEMA = "uru.02f5a.campaign.v1"
LEGACY_POLICY = "stock-192-depth5-automatic-384"
NATIVE_POLICY = asdict(FullPolicy())
METHODS_5A = {"reversal-obstruction", "contact-ray-exclusion"}
COVER_METHODS = {"cube-cover", "cube-exclusion", "incomplete-cover"}
BASE_FIELDS = {"request", "old_spatial", "old_family", "analytical", "point"}


class RegradeError(ValueError):
    """A canonical roster item disagrees with the evidence supplied for it."""


def no_duplicates(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise RegradeError(f"duplicate JSON field {key}")
        values[key] = value
    return values


def parse(raw):
    return json.loads(raw, object_pairs_hook=no_duplicates)


def read(path):
    return parse(path.read_bytes())


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def physical_rows(root):
    profiles = read(root/"profiles.json")
    tips = read(root/"tips.json")
    if not isinstance(profiles,list) or not isinstance(tips,list) or not profiles or not tips:
        raise RegradeError("physical roster must contain nonempty arrays")
    for row in profiles:
        if (not isinstance(row,dict) or set(row)!={"id","abc","stops"}
                or not isinstance(row["id"],str) or not row["id"]
                or not isinstance(row["stops"],list) or len(row["stops"])!=5
                or not isinstance(row["abc"],list) or len(row["abc"])!=3):
            raise RegradeError("unknown or malformed physical profile fields")
        query({"abc":row["abc"],"stops":row["stops"],"p":[0,0,0]})
    for row in tips:
        if (not isinstance(row,dict) or set(row)!={"id","profile","p"}
                or not isinstance(row["id"],str) or not row["id"]
                or not isinstance(row["profile"],str) or not row["profile"]
                or not isinstance(row["p"],list) or len(row["p"])!=3):
            raise RegradeError("unknown or malformed physical tip fields")
    try:
        controls=list(requests(profiles,tips))
        for item in controls:
            query(item["request"])
    except (KeyError, ValueError, TypeError) as problem:
        raise RegradeError(f"invalid physical roster: {problem}") from problem
    return controls


def identity(row):
    return row["id"],row["condition"]


def compare_row(declared,reconstructed):
    row_id="/".join(identity(reconstructed))
    if not isinstance(declared,dict):
        raise RegradeError(f"{row_id}: expected a summary row")
    required=set(reconstructed)
    if set(declared)!=(required|{"seconds"}):
        raise RegradeError(f"{row_id}: summary field inventory differs")
    seconds=declared["seconds"]
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<0:
        raise RegradeError(f"{row_id}: invalid timing metadata")
    for field,value in reconstructed.items():
        if encoded(declared[field])!=encoded(value):
            raise RegradeError(f"{row_id}: {field} declared {declared[field]!r}, proof supports {value!r}")


def reconstruct(control,entry,role):
    row_id="/".join(identity(control))
    try:
        fields=BASE_FIELDS|({"successor"} if role=="5a" else set())
        if not isinstance(entry,dict) or set(entry)!=fields or encoded(entry["request"])!=encoded(control):
            raise RegradeError(f"{row_id}: physical request or stream order differs")
        raw=control["request"]
        q=query(raw)
        old,family=entry["old_spatial"],entry["old_family"]
        if not previous_spatial.verify(q,old):
            raise RegradeError(f"{row_id}: inherited spatial proof did not reopen")
        expected_family=family_certificate(q)
        if (family is None)!=(expected_family is None) or family is not None and not verify_family(q,family):
            raise RegradeError(f"{row_id}: inherited family proof inventory differs")
        inherited="YES" if family is not None else old["status"]
        analytical=entry["analytical"]
        if role=="stock":
            if analytical is not None:
                raise RegradeError(f"{row_id}: unexpected ordered-link proof in stock run")
        elif analytical is None or not verify_ordered(q,analytical):
            raise RegradeError(f"{row_id}: ordered analytical proof did not reopen")
        checked=reopen_point(raw,entry["point"],binary64=False)
        full=checked["effective_full"]
        base=full["base"]
        method,certificate=base["method"],base["certificate"]
        if (checked["request_id"]!=q.identity or checked["heading"] is not None
                or checked["identities"]["selected_ray"] is not None
                or checked["supplemental_obstruction"] is not None
                or any(claim["kind"] not in {"spatial"} for claim in full["claims"])):
            raise RegradeError(f"{row_id}: nonautomatic evidence or changed physical identity")
        if base["policy"]!=NATIVE_POLICY:
            raise RegradeError(f"{row_id}: fallback policy differs")
        if role=="stock" and method in METHODS_5A|{"ordered-link-geometry"}:
            raise RegradeError(f"{row_id}: stock used an ineligible method")
        if role!="5a" and method in METHODS_5A:
            raise RegradeError(f"{row_id}: predecessor used an ineligible method")
        if role=="ordered" and analytical["status"]!="OPEN" and (
            method!="ordered-link-geometry" or encoded(certificate)!=encoded(analytical)
        ):
            raise RegradeError(f"{row_id}: ordered analytical result does not match the chosen base proof")
        if role=="5a":
            successor=entry["successor"]
            if method in METHODS_5A:
                if encoded(successor)!=encoded(certificate):
                    raise RegradeError(f"{row_id}: successor proof does not match the verified base")
            elif successor is not None:
                raise RegradeError(f"{row_id}: unadmitted successor proof")
        else:
            successor=None
        grades={inherited,full["strict_status"]}
        if analytical is not None:
            grades.add(analytical["status"])
        if full["strict_status"]=="CONFLICT" or {"YES","NO"}<=grades:
            raise RegradeError(f"{row_id}: verified proofs contradict")
        row={"id":control["id"],"profile":control["profile"],"condition":control["condition"],
             "physical_id":q.identity,"previous_spatial":old["status"],"previous_family_yes":family is not None,
             "previous_analytical":inherited,"new_analytical":analytical and analytical["status"],
             "new_method":analytical and analytical["method"],"new_reason":analytical and analytical["reason"],
             "native":full["strict_status"],"native_reason":full["reason"],"native_proof":full["sha256"],
             "position":checked["position_evidence"],"base_method":method,"base_status":base["status"],
             "cells":certificate["visited"] if method in COVER_METHODS else None}
        if role=="5a":
            row.update(successor_status=successor and successor["strict_status"],
                       successor_method=method if successor is not None else None,
                       selected_heading=None,closure=base["strict_status"])
        return row
    except RegradeError:
        raise
    except (ArithmeticError, AttributeError, KeyError, RecursionError, TypeError, ValueError) as problem:
        raise RegradeError(f"{row_id}: proof reader rejected record: {problem}") from problem


def totals(rows):
    result={}
    for row in rows:
        result.setdefault(row["condition"],Counter())[row["native"]]+=1
    return result


def campaign_manifest(directory,controls,role,reverse):
    return {"schema":SCHEMA,"role":role,"order":"reverse" if reverse else "forward",
            "policy":NATIVE_POLICY,"input":digest(controls),"records":len(controls),
            "files":{filename:file_hash(directory/filename)
                     for filename in ("input-seal.json","receipts.jsonl.gz","summary.json")}}


def open_campaign(directory,controls,role,reverse):
    sequence=list(reversed(controls)) if reverse else controls
    summary=read(directory/"summary.json")
    input_id=digest(sequence)
    if read(directory/"input-seal.json")!={"requests":len(sequence),"physical_inputs":input_id}:
        raise RegradeError(f"{directory.name}: physical input seal or ordering differs")
    if role=="5a":
        if read(directory/"manifest.json")!=campaign_manifest(directory,sequence,role,reverse):
            raise RegradeError(f"{directory.name}: campaign manifest differs")
        fields={"input_seal","rows","counts","role","policy","order"}
        if (set(summary)!=fields or summary["role"]!=role or summary["policy"]!=NATIVE_POLICY
                or summary["order"]!=("reverse" if reverse else "forward")):
            raise RegradeError(f"{directory.name}: successor summary policy or order differs")
    else:
        fields={"input_seal","rows","counts","candidate","policy"}
        if (set(summary)!=fields or summary["candidate"] is not (role=="ordered")
                or summary["policy"]!=LEGACY_POLICY):
            raise RegradeError(f"{directory.name}: historical summary policy differs")
    if summary["input_seal"]!=input_id or len(summary["rows"])!=len(sequence):
        raise RegradeError(f"{directory.name}: summary has a stale seal or incomplete inventory")
    rows=[]
    with gzip.open(directory/"receipts.jsonl.gz","rb") as archive:
        stream=(line for line in archive if line.strip())
        for control,declared in zip(sequence,summary["rows"],strict=True):
            line=next(stream,None)
            if line is None:
                raise RegradeError(f"{'/'.join(identity(control))}: missing proof record")
            row=reconstruct(control,parse(line),role)
            compare_row(declared,row)
            rows.append(row)
        if next(stream,None) is not None:
            raise RegradeError(f"{directory.name}: unexpected extra proof record")
    if totals(rows)!=summary["counts"]:
        raise RegradeError(f"{directory.name}: aggregate counts disagree with reconstructed proofs")
    return {identity(row):row for row in rows}


def pairs(inputs,root,with_successor):
    controls=physical_rows(inputs)
    runs=[("stock","stock",False),("stock-reverse","stock",True),
          ("candidate","ordered",False),("candidate-reverse","ordered",True)]
    if with_successor is not None:
        runs.extend([("5a","5a",False),("5a-reverse","5a",True)])
    with ProcessPoolExecutor(max_workers=min(6,len(runs))) as pool:
        futures={tag:pool.submit(open_campaign,(with_successor/tag if role=="5a" else root/tag),
                                controls,role,reverse) for tag,role,reverse in runs}
        reopened={tag:f.result() for tag,f in futures.items()}
    for tag,role,reverse in runs:
        if not reverse and reopened[tag]!=reopened[tag+"-reverse"]:
            raise RegradeError(f"{role}: cold order changed the proof-derived rows")
    return reopened


def score(inputs,parent,output,successor=None):
    reopened=pairs(inputs,parent,successor)
    report={"gate":"PASS","rows":sum(map(len,reopened.values())),
            "runs":{name:totals(rows.values()) for name,rows in reopened.items()}}
    if successor is not None:
        old=reopened["candidate"]
        new=reopened["5a"]
        report["changes"]=[{"id":key[0],"condition":key[1],"physical_id":now["physical_id"],
                            "before":old[key]["native"],"after":now["native"],
                            "method":now["base_method"],"proof":now["native_proof"]}
                           for key,now in new.items() if now["native"]!=old[key]["native"]]
        if any(change["before"]!="OPEN" for change in report["changes"]):
            raise RegradeError("candidate changed a decisive parent grade; retain both proofs and hold the scope")
    output.mkdir()
    (output/"summary.json").write_bytes(encoded(report))
    with gzip.open(output/"reconstructed.json.gz","wb") as stream:
        stream.write(encoded({tag:list(rows.values()) for tag,rows in reopened.items()}))
    print(json.dumps(report,indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("verify")
    for name in ("inputs","campaign","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--role",choices=("stock","ordered","5a"),required=True)
    p.add_argument("--reverse",action="store_true")
    p=sub.add_parser("score")
    for name in ("inputs","parent","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--successor",type=Path)
    args=parser.parse_args()
    try:
        if args.command=="verify":
            control=physical_rows(args.inputs)
            rows=open_campaign(args.campaign,control,args.role,args.reverse)
            args.out.mkdir()
            (args.out/"verified.json").write_bytes(encoded({"counts":totals(rows.values()),"rows":list(rows.values())}))
            print(f"PASS: {len(rows)} rows reopened")
        else:
            score(args.inputs,args.parent,args.out,args.successor)
    except (ArithmeticError, AttributeError, EOFError, KeyError, OSError, TypeError, ValueError) as problem:
        parser.exit(1,f"REJECTED: {problem}\n")


if __name__=="__main__":
    main()
