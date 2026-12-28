#!/usr/bin/env python3
"""Replay the actual legacy 02F.4A downloads and required counterexamples."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.transfers import check_direction, check_study
from reopen_uru_02f3a_study import reopen


def read(path):
    return json.loads(path.read_bytes())


def deny(check):
    try:
        check()
    except (KeyError, TypeError, ValueError) as problem:
        return {"rejected":str(problem)}
    raise ValueError("An invalid transfer was admitted.")


def run(release):
    grids=release/"grids"
    downloaded=release/"evidence/extracted-downloads"

    def original(name):
        files=downloaded/name
        return (read(files/"download.study.json"), (files/"checked-point.json").read_bytes(),
                read(files/"direction-0.json"))

    first,other=original("heading-01"),original("heading-13")
    intact=[reopen(*row,grids=grids) for row in (first,other)]
    if intact[0]["effective_id"]!=intact[1]["effective_id"]:
        raise ValueError("Cross-pair control needs the same admissible sphere.")
    mixed=deny(lambda:reopen(first[0],first[1],other[2],grids=grids))
    v2=deepcopy(first[0])
    # This original study was entered directly at the same physical center.
    idx=9847
    grid=v2["atlas"]["grid"]
    registration=read(grids/grid/"index.json")
    shard=next(item for item in registration["shards"] if item["start"]<=idx<item["start"]+item["count"])
    row=read(grids/grid/shard["path"])["rows"][idx-shard["start"]]
    v2["atlas"].update(index=idx,proof_id=row["full"]["evidence_id"],slice=13)
    if check_study(v2,detached=first[1],grids=grids)["atlas_scope"]!="center":
        raise ValueError("Study did not reopen at its exact reported center.")
    malformed={}
    for name,bad_value in [("omitted",None),("blank",""),("wrong_type",[])]:
        altered=deepcopy(v2)
        if name=="omitted":
            altered["evidence"].pop("point_json")
        else:
            altered["evidence"]["point_json"]=bad_value
        malformed[name]=deny(lambda:check_study(altered,grids=grids))
    later=deepcopy(v2)
    later["atlas"]["slice"]=14
    malformed["adjacent_slice"]=deny(lambda:check_study(later,grids=grids))

    old_map=check_direction(read(downloaded/"mapped-direction.json"))
    return {"intact":intact,"cross_pair":mixed,"valid_atlas":v2["atlas"],
            "malformed_v2":malformed,"legacy_map":old_map}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent_release",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    evidence=run(args.parent_release)
    args.output.write_bytes(encoded(evidence)+b"\n")
    print("Two actual legacy studies reopened separately, cross-pair and four malformed v2 studies rejected.")


if __name__=="__main__":
    main()
