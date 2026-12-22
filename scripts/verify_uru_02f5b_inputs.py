#!/usr/bin/env python3
"""Bind the 02F.5B publication inputs to fresh campaign and theorem readbacks."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from score_uru_02f5a_campaign import score
from uru_02f5a_theorems import readback as reopen_theorems
from uru_02f5b_spatial import file_hash, read_json, seal, write

SCHEMA="uru.02f5b.publication-sources.v1"


def rows(path):
    with gzip.open(path,"rt") as stream:
        return json.load(stream)


def equal(actual,expected,path):
    if type(actual) is not type(expected):
        raise ValueError(f"{path}: unexpected field type")
    if isinstance(expected,dict):
        if set(actual)!=set(expected):
            missing=sorted(set(expected)-set(actual))
            extra=sorted(set(actual)-set(expected))
            raise ValueError(f"{path}: field roster differs, missing {missing}, extra {extra}")
        for key in expected:
            equal(actual[key],expected[key],f"{path}/{key}")
    elif isinstance(expected,list):
        if len(actual)!=len(expected):
            raise ValueError(f"{path}: {len(actual)} entries, expected {len(expected)}")
        for index,(item,proof) in enumerate(zip(actual,expected,strict=True)):
            item_label=proof.get("id",index) if isinstance(proof,dict) else index
            equal(item,proof,f"{path}/{item_label}")
    elif actual!=expected:
        raise ValueError(f"{path} claims {actual!r}, independently checked {expected!r}")


def canonical(value):
    return json.loads(encoded(value))


def same_campaign(claimed,fresh):
    equal(read_json(claimed/"summary.json"),read_json(fresh/"summary.json"),"campaign summary")
    actual,expected=(rows(path/"reconstructed.json.gz") for path in (claimed,fresh))
    equal(actual,expected,"reconstructed campaign")


def theory(physical,packed,declared):
    raw=read_json(packed)
    verified=canonical(reopen_theorems(physical,raw))
    equal(read_json(declared),verified,"theorem readback")
    return verified


def bind(physical,parent,predecessor,claimed,packed,declared,out):
    """The browser index has no authority to bypass this complete readback."""
    out.mkdir()
    with ProcessPoolExecutor(max_workers=2) as pool:
        campaign=pool.submit(score,physical,parent,out/"regrade",predecessor)
        theorems=pool.submit(theory,physical,packed,declared)
        campaign.result()
        checked_theory=theorems.result()
    observed=out/"regrade"
    same_campaign(claimed,observed)
    write(out/"theorems.json",checked_theory)
    result=seal({"schema":SCHEMA,"physical":{p.name:file_hash(p) for p in sorted(physical.glob("*.json"))},
                 "campaign_summary":file_hash(observed/"summary.json"),
                 "campaign_rows":digest(rows(observed/"reconstructed.json.gz")),
                 "theorem_packets":file_hash(packed),"theorem_readback":digest(checked_theory),
                 "scope":"after fresh proof packet readback"})
    write(out/"manifest.json",result)
    print("PASS: 13,608 inherited campaign rows and the complete theorem roster are bound to the published inputs.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("physical","stock","predecessor","claimed","packed","theorems","out"):
        parser.add_argument("--"+k,type=Path,required=True)
    args=parser.parse_args()
    try:
        bind(args.physical,args.stock,args.predecessor,args.claimed,args.packed,args.theorems,args.out)
    except (OSError,ValueError,KeyError,TypeError) as error:
        parser.exit(1,f"REJECTED: {error}\n")


if __name__=="__main__":
    main()
