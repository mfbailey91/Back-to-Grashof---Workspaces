#!/usr/bin/env python3
"""Bind the admitted draw bytes to the fresh results and recheck old controls."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from uru_02f5c_disk import file_hash,read,sealed,store_json
from uru_02f5d_challenge import ROSTERS,blind,frozen,identity,physics
from replay_uru_02f5d_legacy_challenges import direct_case


def checked(a):
    if a!=sealed({k:v for k,v in a.items() if k!="sha256"}):
        raise ValueError("invalid challenge evidence envelope")
    return a


def guard_fresh(draw,method,order_receipt,physical_bytes):
    case_list=physics(draw["seed"])
    ids=[identity(raw) for raw in case_list]
    strata=[{"group":name,"ids":ids[i*32:(i+1)*32]} for i,name in enumerate(ROSTERS)]
    if (len(ids)!=192 or len(set(ids))!=192 or physical_bytes!=encoded(case_list)
            or draw["strata"]!=strata or draw["method"]!=method["sha256"]
            or [r["physical_id"] for r in order_receipt["items"]]!=ids):
        raise ValueError("fresh seed, strata, scored exact order or physical bytes changed")
    return case_list


def replay(inputs,folder,method,baseline=None,draw=None):
    first,last,summary=(checked(read(folder/f"{name}.json")) for name in ("forward","reverse","summary"))
    for found,order in ((first,"forward"),(last,"reverse")):
        if found["method"]!=method["sha256"] or found["order"]!=order:
            raise ValueError("solver result bound to another freeze or cold order")
    if first["items"]!=list(reversed(last["items"])) or first["sha256"]==last["sha256"]:
        raise ValueError("separate cold records disagree")
    if summary["order_manifests"]!={"forward":first["sha256"],"reverse":last["sha256"]}:
        raise ValueError("detached challenge summary")
    if draw:
        cases=guard_fresh(draw,method,first,inputs.read_bytes())
    else:
        cases=read(inputs)
    ids=[identity(item) for item in cases]
    if len(set(ids))!=len(ids) or ids!=[row["physical_id"] for row in first["items"]]:
        raise ValueError("native challenge identity changed")
    grades=Counter(row["grade"] for row in first["items"])
    refs=Counter(row["reference"]["strict_status"] if row["reference"] else "UNSUPPORTED" for row in first["items"])
    methods=Counter(row["method"] for row in first["items"])
    transitions=Counter()
    existing={r["physical_id"]:r["automatic"] for r in baseline["rows"]} if baseline else {}
    if baseline and (len(existing)!=len(baseline["rows"]) or existing.keys()!=set(ids)):
        raise ValueError("archived challenge physical membership changed")
    strata=None
    if draw:
        strata={name:Counter(row["grade"] for row in first["items"][i*32:(i+1)*32])
                for i,name in enumerate(ROSTERS)}
    if summary.get("strata")!=strata:
        raise ValueError("declared strata differ from the reconstructed physical outcomes")
    for raw,row in zip(cases,first["items"],strict=True):
        # This intentionally repeats the deterministic solver from pristine
        # physical bytes as well as reopening its separate directed reader.
        if encoded(direct_case(raw) if first.get("route")=="direct" else blind(raw))!=encoded(row):
            raise ValueError(f"challenge physical proof changed: {row['physical_id']}")
        before=existing.get(row["physical_id"])
        if baseline:
            if before is None:
                raise ValueError("archived challenge pair did not match by physical identity")
            transitions[before+" -> "+row["grade"]]+=1
            if before in {"YES","NO"} and row["grade"]!=before:
                raise ValueError(f"archived decisive result was not preserved: {row['physical_id']}")
    span=sum(len(row["axis_proofs"]) for row in first["items"])
    if summary["count"]!=len(first["items"]) or summary["outcomes"]!=grades or summary["references"]!=refs or summary["headings"]!=span:
        raise ValueError("declared challenge counts differ from reconstructed evidence")
    return {"size":len(cases),"automatic":grades,"reference":refs,"methods":methods,"signed_headings":span,
            "archived_transitions":transitions,"orders":summary["order_manifests"],
            "fresh_strata":strata}


def main():
    p=ArgumentParser(description=__doc__)
    for name in ("root","parent","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--scope",choices=("fresh","retrospective"),required=True)
    p.add_argument("--freeze",type=Path)
    a=p.parse_args()
    parent=a.parent/"evidence/challenges"
    s=a.root
    method=frozen(a.freeze or s/"freeze.json")
    draw=None
    audit=None
    if a.scope=="fresh":
        draw=checked(read(s/"fresh/audit.json"))
        audit=checked(read(s/"audit.json"))
        if not (audit["input_count"]==192 and audit["regenerated_exact_bytes"] and audit["overlaps"]==[]
                and audit["prior_identities"]==383 and audit["matched_windows_checked"]==25
                and audit["strata"]==list(ROSTERS) and draw["physical"]==file_hash(s/"fresh/physical.json")):
            raise ValueError("wrong physical overlap/draw authority")
        control=[("fresh",s/"fresh/physical.json",s/"fresh-results",None,draw)]
    else:
        control=[("prior-48",parent/"prior-final/physical.json",s/"old-48-fixed",read(parent/"prior-final/verified.json"),None),
                 ("prior-96",parent/"fresh/physical.json",s/"old-96-fixed",read(parent/"fresh/verified.json"),None)]
    report={}
    for label,source,proof,prior,d in control:
        report[label]=replay(source,proof,method,prior,d)
        print(label,report[label]["automatic"],flush=True)
    # A correctly resealed order mutation must still fail against the draw.
    if draw is not None:
        bytes_original=(s/"fresh/physical.json").read_bytes()
        rows=read(s/"fresh/physical.json")
        authentic=read(s/"fresh-results/forward.json")
        changed={**authentic,"items":list(reversed(authentic["items"]))}
        for name,alternate_bytes,alternate_receipt in (
                    ("physical_order",encoded(rows[::-1]),authentic),
                    ("scored_order",bytes_original,sealed({k:v for k,v in changed.items() if k!="sha256"}))):
            try:
                guard_fresh(draw,method,alternate_receipt,alternate_bytes)
            except ValueError:
                report.setdefault("mutations",{})[name]="REJECTED"
            else:
                raise ValueError("fresh resealed reorder was admitted")
    store_json(a.out,sealed({"gate":"PASS","method":method["sha256"],
                             "draw":draw["sha256"] if draw is not None else None,
                             "exact_physical":draw["physical"] if draw is not None else None,
                             "overlap":audit["sha256"] if audit is not None else None,"cohorts":report}))


if __name__=="__main__":
    main()
