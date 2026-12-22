#!/usr/bin/env python3
"""Compare sealed paired campaigns and reopen all 189 profile decisions."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from fractions import Fraction
import gzip
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f5.spatial import profile_theorem
from grashof_workspace.pointing_families.uru_02f5.verify import verify, verify_profile
from run_uru_02f5_campaign import query


def read(path):
    return json.loads(path.read_bytes())


def index(path):
    rows=read(path/"summary.json")["rows"]
    joined={(r["id"],r["condition"]):r for r in rows}
    if len(joined)!=2268 or len(rows)!=len(joined):
        raise ValueError("paired source inventory differs")
    return joined


def reopen(path,rows,candidate,source):
    allowed=set(rows)
    with gzip.open(path/"receipts.jsonl.gz","rt") as archive:
        for line in archive:
            if not line.strip():
                continue
            entry=json.loads(line)
            held=entry["request"]
            key=held["id"],held["condition"]
            raw=held["request"]
            if key not in allowed:
                raise ValueError("candidate receipts contain a duplicate or unknown row")
            allowed.remove(key)
            if encoded(raw)!=encoded(source[key]):
                raise ValueError("campaign altered authored geometry or limits")
            q=query(raw)
            checked=reopen_point(raw,entry["point"],binary64=False)
            if (q.identity!=rows[key]["physical_id"] or
                    checked["effective_full"]["sha256"]!=rows[key]["native_proof"]):
                raise ValueError("point evidence does not match its campaign row")
            if candidate and not verify(q,entry["analytical"]):
                raise ValueError("analytical packet did not reopen")
    if allowed:
        raise ValueError("incomplete receipt inventory")


def csv_file(path,rows):
    if rows:
        with path.open("x",newline="") as out:
            writer=csv.DictWriter(out,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    else:
        path.write_text("No records\n")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("profiles","tips","stock","stock-reverse","candidate","candidate-reverse","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--reopen",action="store_true")
    a=parser.parse_args()
    roster=read(a.profiles)
    tips=read(a.tips)
    from run_uru_02f5_campaign import requests

    controls={(r["id"],r["condition"]):r["request"] for r in requests(roster,tips)}
    paths=(a.stock,a.stock_reverse,a.candidate,a.candidate_reverse)
    stock,stock_reverse,candidate,candidate_reverse=map(index,paths)
    compare=lambda rows:{key:{k:v for k,v in row.items() if k!="seconds"} for key,row in rows.items()}
    if compare(stock)!=compare(stock_reverse) or compare(candidate)!=compare(candidate_reverse):
        raise ValueError("cold reverse walk changed a classification or its independently checked proof")
    if a.reopen:
        with ProcessPoolExecutor(max_workers=4) as pool:
            tasks=[pool.submit(reopen,path,entries,ordered,controls) for path,entries,ordered in
                   zip(paths,(stock,stock_reverse,candidate,candidate_reverse),(False,False,True,True),strict=True)]
            for task in tasks:
                task.result()
    a.output.mkdir()
    analytics={}
    every=[]
    deltas=[]
    residual=[]
    conflicts=[]
    grouped=defaultdict(list)
    for condition in ("finite","free"):
        group=[(before,candidate[key]) for key,before in stock.items() if key[1]==condition]
        counts=lambda rows,key:Counter(r[key] for r in rows)
        b,c=zip(*group,strict=True)
        new=[one for old,one in group if old["previous_analytical"]=="OPEN" and one["new_analytical"] in {"YES","NO"}]
        gains=[one for old,one in group if old["native"]=="OPEN" and one["native"] in {"YES","NO"}]
        regressions=[one for old,one in group if old["native"]!="OPEN" and one["native"]!=old["native"]]
        analytics[condition]={"parent_analytical":counts(b,"previous_analytical"),"new_analytical":counts(c,"new_analytical"),
           "stock_pipeline":counts(b,"native"),"combined_pipeline":counts(c,"native"),"reopened_original_open":len(new),
           "reopened_original_open_by_method":counts(new,"new_method"),"pipeline_gains":len(gains),
           "pipeline_gain_methods":counts(gains,"new_method"),"pipeline_regressions":len(regressions),
           "abstentions":counts([r for r in c if r["native"]=="OPEN"],"new_reason"),
           "stock_cover_cells":sum(r["cells"] or 0 for r in b),"combined_cover_cells":sum(r["cells"] or 0 for r in c)}
        conflicts.extend(regressions)
        for old,one in group:
            raw=controls[one["id"],condition]
            row={"id":one["id"],"profile":one["profile"],"condition":condition,"physical_id":one["physical_id"],
                "xyz":str(raw["p"]),"inherited_analytical":old["previous_analytical"],"ordered_analytical":one["new_analytical"],
                "ordered_method":one["new_method"],"stock":old["native"],"candidate":one["native"],
                "base_method":one["base_method"],"proof":one["native_proof"]}
            every.append(row)
            grouped[condition,one["profile"]].append(row)
            if (old["previous_analytical"]=="OPEN" and one["new_analytical"]!="OPEN" or old["native"]!=one["native"]):
                deltas.append(row)
            if one["native"]=="OPEN":
                residual.append({**row,"request":raw,"reason":one["native_reason"]})
    if any(row["native"]=="CONFLICT" for row in candidate.values()) or conflicts:
        raise ValueError("candidate returned conflicting verified evidence")
    profiles=[]
    packets=[]
    for profile in roster:
        for condition in ("free","finite"):
            group=grouped[condition,profile["id"]]
            any_key=group[0]["id"],condition
            inputs=controls[any_key]
            q=query(inputs)
            checked=profile_theorem(q)
            if not verify_profile(q,checked):
                raise ValueError("profile certificate did not reopen")
            first=next((row for row in group if row["candidate"]=="YES"),None)
            if first and checked["status"]=="EMPTY":
                raise ValueError("verified tip contradicts global EMPTY")
            outcome="NONEMPTY" if first else checked["status"]
            certified_sheets=sorted({("positive" if Fraction(controls[r["id"],condition]["p"][0])>0 else "negative")
                                     for r in group if r["candidate"]=="YES"})
            first_length,second_length,finger=map(Fraction,profile["abc"])
            profiles.append({"profile":profile["id"],"condition":condition,"share":str(first_length/(first_length+second_length)),"finger":str(finger),
                "yaw":inputs["stops"][0][1],"elbow":str(inputs["stops"][2][-1]),"profile_outcome":outcome,
                "theorem":checked["status"],"complete_on_theoretical_domain":checked["complete_domain"],
                "sample_witness":first and first["physical_id"],"verified_tip_sheets":",".join(certified_sheets)})
            packets.append({"profile":profile["id"],"condition":condition,"request":inputs,"theorem":checked,
                            "checked_tip":first})
    with gzip.open(a.output/"profiles.json.gz","wb") as stream:
        stream.write(encoded(packets))
    csv_file(a.output/"profiles.csv",profiles)
    csv_file(a.output/"all-tips.csv",every)
    csv_file(a.output/"deltas.csv",deltas)
    (a.output/"residual-open.json").write_bytes(encoded(residual))
    data={"gate":"PASS","counts":analytics,"cold_order":"identical identities and receipts",
          "independent_fresh_readback":a.reopen,
          "profiles":{condition:Counter(r["profile_outcome"] for r in profiles if r["condition"]==condition)
                      for condition in ("free","finite")},"conflicts":conflicts}
    (a.output/"summary.json").write_bytes(encoded(data))
    print(json.dumps(data,indent=2))


if __name__=="__main__":
    main()
