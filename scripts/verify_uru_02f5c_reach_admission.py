#!/usr/bin/env python3
"""Reopen both raw reach orders and compare the proposed published R masks byte for byte."""
from argparse import ArgumentParser
from pathlib import Path
import gzip
import json
import subprocess
import zipfile
import sys

from uru_02f5b_spatial import checked_seal, file_hash, read_json, reject_duplicates, seal, write


def grammar(root):
    """Reject ambiguous evidence representations before dispatching the geometric reader."""
    for path in root.glob("*.jsonl.gz"):
        with gzip.open(path,"rt") as stream:
            for row in stream:
                json.loads(row,object_pairs_hook=reject_duplicates)
    for path in root.glob("*.npz"):
        with zipfile.ZipFile(path) as stream:
            files=stream.namelist()
            if len(set(files))!=len(files) or any(not name.endswith(".npy") or "/" in name for name in files):
                raise ValueError(f"ambiguous compact certificate members: {path.name}")


def compare(old, candidate):
    left, right = (read_json(root/"manifest.json") for root in (old,candidate))
    if not checked_seal(left) or left!=right:
        raise ValueError("proposed reach report differs from the independent raw-packet reconstruction")
    for name in ("data",):
        expected = {f.name:file_hash(f) for f in (candidate/name).glob("*.json")}
        proposed = {f.name:file_hash(f) for f in (old/name).glob("*.json")}
        if expected != proposed or len(expected)!=19:
            raise ValueError("changed exact view coordinates, proof or grade")
    for name in ("residuals.jsonl.gz","source-fk-samples.json"):
        if file_hash(old/name)!=file_hash(candidate/name):
            raise ValueError(f"reopened reach evidence mismatch: {name}")
    return left


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--windows",type=Path,required=True)
    parser.add_argument("--raw",type=Path,required=True,
                        help="parent directory of forward-raw and reverse-raw")
    parser.add_argument("--proposed",type=Path,required=True,
                        help="parent directory of full and reverse-verified")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=6)
    args=parser.parse_args()
    args.out.mkdir()
    reports={}
    authority={}
    for order, name in (("forward","full"),("reverse","reverse-verified")):
        source=args.raw/f"{order}-raw"
        grammar(source)
        recovered=args.out/f"{order}-reopened"
        log=args.out/f"{order}.log"
        with log.open("xb") as output:
            command=[sys.executable,str(Path(__file__).with_name("uru_02f5c_reach.py")),
                     "verify","--windows",str(args.windows),"--run",str(source),
                     "--out",str(recovered),"--workers",str(args.workers)]
            subprocess.run(command,stdout=output,stderr=subprocess.STDOUT,check=True)
        value=compare(args.proposed/name,recovered)
        reports[order]=value
        policy=read_json(source/"policy.json")
        raw=read_json(source/"manifest.json")
        values={}
        for name in sorted(value["views"]):
            view=recovered/"data"/f"{name}.json"
            values[name]={"view":value["views"][name]["sha256"],"bytes":file_hash(view),
                          "registration":read_json(view)["registration"]}
        authority[order]={"run_manifest":raw["sha256"],"run_manifest_bytes":file_hash(source/"manifest.json"),
                          "policy":policy["sha256"],"policy_bytes":file_hash(source/"policy.json"),
                          "policy_source":policy["source"],"readback":value["sha256"],"views":values}
    f,r=reports["forward"],reports["reverse"]
    if (f["run"]==r["run"] or f["scientific_sha256"]!=r["scientific_sha256"]
            or f["physical"]!=r["physical"] or f["views"]!=r["views"]):
        raise ValueError("independent reach runs disagree or were replayed from one input order")
    write(args.out/"verified.json",seal({"gate":"PASS","physical":f["physical"],
                                         "scientific":f["scientific_sha256"],
                                         "run_manifests":{"forward":f["run"],"reverse":r["run"]},
                                         "readback_manifests":{"forward":f["sha256"],"reverse":r["sha256"]},
                                         "views":f["views"],"counts_distinct":f["totals_distinct"],
                                         "direct":True,"fresh_raw_replay":True,"schema":"uru.02f5d.raw-reach-admission.v1",
                                         "orders":authority}))
    print("PASS fresh raw packet replay in two orders, complete 19-mask exact equality.")


if __name__=="__main__":
    main()
