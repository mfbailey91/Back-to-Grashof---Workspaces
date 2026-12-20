#!/usr/bin/env python3
"""Project the independently reopened 5B phases onto the unchanged physical lattice."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import statistics
from pathlib import Path
import json

from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from build_uru_02f5a_atlas import javascript_bytes,loss
from uru_02f5b_spatial import METHOD_CODES,checked_seal,indexed_point,read_json,seal,stage_read,write


def grades(path,phase,manifest,queue):
    record=read_json(path)
    if (not checked_seal(record) or record["verified"] is not True or record["scope"]!=phase
            or record["stage"]!=manifest["sha256"] or record["count"]!=len(queue)):
        raise ValueError(f"{phase}: independent readback identity changed")
    joined={row["physical_id"]:row for row in record["rows"]}
    if len(joined)!=len(record["rows"]) or set(joined)!={job["physical_id"] for job in queue}:
        raise ValueError(f"{phase}: exact readback queue differs")
    if any(row["grade"] not in ({"YES","NO","OPEN"} if phase=="b4" else {"YES","ABSTAIN"})
           for row in joined.values()):
        raise ValueError(f"{phase}: invalid strict grade")
    for identity, row in joined.items():
        carries_proof = row["grade"] != "ABSTAIN"
        versioned = isinstance(row["proof"], str) and len(row["proof"]) == 64 and all(
            char in "0123456789abcdef" for char in row["proof"])
        if carries_proof != versioned or not carries_proof and row["method"] is not None:
            raise ValueError(f"{phase}: missing or unbound proof at {identity}")
    return record,joined


def grade(row):
    return row["grade"][0]


def native(board,registration):
    source=board/"data"/(registration["id"]+".json")
    data=read_json(source)
    if digest({k:v for k,v in data.items() if k!="proof"})!=data["proof"]:
        raise ValueError("frozen comparison grid digest changed")
    if any(data[k]!=v for k,v in registration.items()):
        raise ValueError(f"{registration['id']}: re-used grid has different coordinates, units or order")
    return data


def read_phase(paths,phase,stage,jobs):
    filtered=[job for job in jobs if job["baseline"]=="O"] if phase=="b4" else jobs
    packet,data=grades(paths[0],phase,stage,filtered)
    if len(paths)==2:
        _,reverse=grades(paths[1],phase,stage,filtered)
        def scientific(table):
            return {key:{k:v for k,v in row.items() if k not in ("seconds","shard")}
                    for key,row in table.items()}
        if scientific(data)!=scientific(reverse):
            raise ValueError(f"{phase}: reverse run changes a physical proof")
    return packet,data


def run(args):
    stage,grids,jobs=stage_read(args.stage,recompute=args.reopen_shared,workers=args.workers)
    b4,four=read_phase(args.b4,"b4",stage,jobs)
    if args.b5:
        b5,five=read_phase(args.b5,"b5",stage,jobs)
        if not args.checkpoint:
            raise ValueError("B5 requires the earlier verified B4 publication checkpoint")
        checkpoint=read_json(args.checkpoint)
        if (not checked_seal(checkpoint) or checkpoint["b4"]!=b4["sha256"] or checkpoint["b5"] is not None):
            raise ValueError("B4 was never published alone with these proofs")
    else:
        b5,five=None,{}
    destinations={}
    unique=Counter()
    method=Counter()
    deltas=Counter()
    duplicates=Counter()
    conflicts=[]
    residual=[]
    replacements=[]
    shared_overlap=0
    for job in jobs:
        ident=job["physical_id"]
        prior=job["baseline"]
        current=grade(four[ident]) if ident in four else prior
        newer=five.get(ident)
        final=current
        if newer is not None and newer["grade"]=="YES":
            if current=="N":
                conflicts.append({"physical_id":ident,"request":job["request"],
                                  "b4":four.get(ident),"b5":newer,"destinations":job["destinations"]})
            elif current=="O":
                final="Y"
            elif ident in four:
                original=four[ident]
                replacements.append({"physical_id":ident,"b4_method":original["method"],
                                     "b4_proof":original["proof"],"b5_proof":newer["proof"],
                                     "b4_visited":original["visited"],"b4_seconds":original["seconds"],
                                     "b5_seconds":newer["seconds"]})
            else:
                shared_overlap+=1
        unique[(current,final)]+=1
        trans=(current,final)
        deltas[trans]+=len(job["destinations"])
        label=(newer["method"] if final!=current else four[ident]["method"] if ident in four else "shared-analytic")
        method[label]+=1
        facts={"physical_id":ident,"b4":four.get(ident),"b5":newer if newer and newer["grade"]=="YES" else None}
        for key in job["destinations"]:
            if tuple(key) in destinations:
                raise ValueError("multiple physical roster entries address one voxel")
            destinations[tuple(key)]=(current,final,label,facts)
        duplicates[len(job["destinations"])]+=1
        if final=="O":
            residual.append({**job,"b4":four[ident],"b5":None if newer is None else newer["grade"]})
    if conflicts:
        args.out.mkdir()
        write(args.out/"conflicts.json",conflicts)
        raise ValueError(f"{len(conflicts)} verified contradictions hold this spatial projection")
    args.out.mkdir()
    (args.out/"data").mkdir()
    registered_counts=Counter()
    trace=[]
    summary_by_grid={}
    for window in grids:
        reg=window["registration"]
        name=reg["id"]
        old=native(args.parent_atlas,reg)
        fields={key:value for key,value in window["fields"].items()}
        if any(fields[key]!=old["fields"][key] for key in ("ideal","free")):
            raise ValueError(f"{name}: reference geometry changed")
        fields["finite_5a"]=old["fields"]["finite"]
        base=list(fields["finite"])
        end=base.copy()
        reasons=list(fields["reason"])
        refs={}
        totals=Counter()
        for i,value in enumerate(fields["free"]):
            if value=="Y":
                f,g,m,e=destinations[name,i]
                base[i],end[i]=f,g
                if old["fields"]["finite"][i] in "YN" and old["fields"]["finite"][i]!=f:
                    raise ValueError(f"{name}/{i}: a decisive parent grade changed")
                if m in METHOD_CODES:
                    reasons[i]=METHOD_CODES[m]
                if e["b4"] is not None or e["b5"] is not None:
                    refs[str(i)]={**e,"selected_policy":"B5" if g!=f else "B4"}
                totals[(old["fields"]["finite"][i],f,g)]+=1
            elif end[i]!="N":
                raise ValueError(f"{name}/{i}: unresolved exterior of matched reference")
        fields["finite_b4"]="".join(base)
        fields["finite"]="".join(end)
        fields["reason"]="".join(reasons)
        fields["position_implied"]="".join("Y" if grade=="Y" else "U" for grade in end)
        fields["ideal_loss"]="".join(loss(ref,current) for ref,current in zip(fields["ideal"],end,strict=True))
        fields["free_loss"]="".join(loss(ref,current) for ref,current in zip(fields["free"],end,strict=True))
        totals={":".join(k):v for k,v in totals.items()}
        registered_counts.update(totals)
        counts={key:Counter(value) for key,value in fields.items()}
        shared=window["statistics"]
        policy="02F.5B verified point decisions at registered centers"
        record={**{k:v for k,v in old.items() if k not in {
                    "fields","proof","inspections","stats","proof_scope","policy"}},
                **reg,"policy":policy,"fields":fields,"inspections":{},"proof_refs":refs,
                "proof_scope":{**window["scope"],"position_implied":"full YES entails at least one legal configuration",
                               "registered_layer":"a point-grade only","phase4":b4["sha256"],
                               "phase5":None if b5 is None else b5["sha256"]},
                "stats":{"centers":len(end),"directed_center_queries":shared["directed_center_queries"],
                         "shared_fast_exclusion":shared["shared_fast_exclusion"],"count":counts}}
        record["proof"]=digest(record)
        file=args.out/"data"/(name+".json")
        write(file,record)
        summary_by_grid[name]={"id":name,"json":"data/"+name+".json","script":"data/"+name+".js",
                               "proof":record["proof"],"grid_id":record["grid_id"],"stats":record["stats"],
                               "transition":totals}
    with (args.out/"residuals.jsonl.gz").open("xb") as raw,gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0) as stream:
        for row in residual:
            stream.write(encoded(row))
    b4_time=[r["seconds"] for r in four.values()]
    changed=sum(n for (a,z),n in unique.items() if a!=z)
    summary={"schema":"uru.02f5b.spatial-projection.v1","stage":stage["sha256"],"b4":b4["sha256"],
             "b5":None if b5 is None else b5["sha256"],"grids":summary_by_grid,
             "matched_registration_transitions":registered_counts,
             "matched_distinct_b4_to_b5":{f"{k[0]}:{k[1]}":n for k,n in unique.items()},
             "method_by_distinct_winner":method,"destinations_per_physical":duplicates,
             "rows":stage["statistics"],"baseline_scientific_cost":{"visited":sum(r["visited"] for r in four.values()),
                     "max_seconds":max(b4_time),"median_seconds":statistics.median(b4_time),
                     "seconds_not_used_in_decisions":True},
             "b5_new_distinct":changed,
             "b5_already_yes":shared_overlap+len(replacements),
             "b5_replacement_cost":{"shared_analytical_overlap":shared_overlap,
                     "reopened_b4_solver_positives":len(replacements),
                     "b4_signed_cells_visited":sum(row["b4_visited"] for row in replacements),
                     "b5_sphere_cells_visited":0,
                     "b4_measured_seconds":sum(row["b4_seconds"] for row in replacements),
                     "b5_measured_seconds":sum(row["b5_seconds"] for row in replacements)},
             "residual_distinct":len(residual),
             "residual_registrations":sum(len(r["destinations"]) for r in residual)}
    write(args.out/"replacement-proofs.json",replacements)
    write(args.out/"manifest.json",seal(summary))
    print(json.dumps({"registered":registered_counts,"unique":summary["matched_distinct_b4_to_b5"],
                     "residual":[summary["residual_distinct"],summary["residual_registrations"]]},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("stage","parent-atlas","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--b4",type=Path,nargs="+",required=True)
    parser.add_argument("--b5",type=Path,nargs="+")
    parser.add_argument("--checkpoint",type=Path)
    parser.add_argument("--workers",type=int,default=7)
    parser.add_argument("--reopen-shared",action="store_true")
    args=parser.parse_args()
    if len(args.b4)>2 or args.b5 and len(args.b5)>2:
        parser.error("supply the forward readback and optionally the reverse readback")
    run(args)


if __name__=="__main__":
    main()
