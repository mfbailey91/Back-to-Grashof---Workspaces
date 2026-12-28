#!/usr/bin/env python3
"""Reopen the physical pin batch and score it against the separate frozen comparison."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import verify_circle
from grashof_workspace.pointing_families.uru_02f3.evidence import merge


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("pins","generated","reference","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    authored={r["id"]:r for r in json.loads(args.pins.read_bytes())}
    reference={r["id"]:r for r in json.loads(args.reference.read_bytes())}
    summary={}
    with gzip.open(args.generated,"rt") as stream:
        for line in filter(str.strip,stream):
            entry=json.loads(line)
            key=entry["id"]
            if key not in authored:
                continue
            if key in summary:
                raise ValueError("duplicate requested pin")
            roster=entry["pointwise"]
            raw={k:authored[key][k] for k in ("abc","p","stops")}
            _,q=Pointwise.problem(raw,True)
            if [row["request"] for row in roster] != [raw,*({**raw,"heading":ray} for ray in authored[key]["rays"])]:
                raise ValueError("authored pin or ray override")
            merged=None
            grades=[]
            for row in roster:
                point=reopen_point(row["request"],{k:v for k,v in row["record"].items()
                    if k not in {"point_record_json","effective_full_json","study_point_json"}},binary64=True)
                full=point["effective_full"]
                if set(row["circles"])!={"0","90","180","270"}:
                    raise ValueError("pin circle inventory changed")
                for angle,wire in row["circles"].items():
                    shown={k:v for k,v in wire.items() if k!="record_json"}
                    if encoded(shown).decode()!=wire["record_json"] or not verify_circle(q,angle,shown,full):
                        raise ValueError("pin circle did not reopen")
                if merged is None:
                    initial=merged=full
                else:
                    grades.append(point["heading"]["strict_status"])
                    proof=point["heading"]["checked_heading"]
                    merged=merge(q,merged["base"],merged["position"],
                                 [*merged["claims"],{"kind":"selected","proof":proof}],internal=True)
            frozen=reference[key]
            if (q.identity!=frozen["physical_id"] or grades!=frozen["rays"] or
                    merged["strict_status"]!=frozen["combined"]):
                raise ValueError(f"verified comparison changed at {key}")
            summary[key]={"physical_id":q.identity,"standalone":initial["strict_status"],
                "standalone_method":initial["base"]["method"],"automatic_missing_ray":initial["base"]["missing_ray"],
                "selected_rays":grades,"verified_combined":merged["strict_status"],"effective_id":merged["calculation_id"],
                "receipt_sha256":digest(merged),"effective_full":merged}
    if set(summary)!=set(authored) or set(reference)!=set(authored) or len(summary)!=24:
        raise ValueError("incomplete comparison inventory")
    report={"gate":"PASS","pins":len(summary),"headings":sum(len(r["selected_rays"]) for r in summary.values()),
            "clean":Counter(r["standalone"] for r in summary.values()),
            "after_independent_rays":Counter(r["verified_combined"] for r in summary.values()),
            "directions":Counter(g for r in summary.values() for g in r["selected_rays"]),"results":summary}
    args.output.write_bytes(encoded(report))
    print({k:v for k,v in report.items() if k!="results"})


if __name__=="__main__":
    main()
