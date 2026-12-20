#!/usr/bin/env python3
"""Reseal candidate mutations in scratch and exercise production proof readers."""

from __future__ import annotations

import argparse
import copy
import csv
import gzip
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace

import check_uru_02f3a_scenarios as cases
import check_uru_02f4_spatial as spatial
import compare_uru_02f4_grids as grids

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator
from grashof_workspace.pointing_families.uru_02f4.bank import (
    CSV_FIELDS,
    csv_row,
    open_dataset,
)
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice

LOCAL = "w5-14-local"


def _capture(check, output):
    try:
        code=check()
    except SystemExit as exc:
        code=exc.code
    except (AssertionError, ArithmeticError, AttributeError, FileNotFoundError, KeyError,
            TypeError, ValueError) as exc:
        return {"accepted":False,"reason":str(exc)}
    packet=cases.read(output)
    problems=[item for item in packet["results"] if item.get("error") or item.get("failures")]
    return {"accepted":not bool(code),"details":problems,"gate":packet["gate"]}


def _roster_cases(args, output):
    rows=cases.read(args.scenarios/"candidates.json")
    spots={row["id"]:i for i,row in enumerate(rows)}
    results={}
    def evaluate(label, records, accepted=False, recheck=()):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            path=base/"candidates.json"
            cases.write(path,records)
            cases.write(base/"seal.json",{"schema":cases.SCENARIOS,"requests":cases.sha(args.requests),
                        "candidates":cases.sha(path),"rows":43})
            target=base/"score.json"
            options=SimpleNamespace(inputs=args.requests,expected=args.grading,
                                    candidates=base,output=target)
            if accepted:
                result=_capture(lambda: cases.score(options),target)
            else:
                try:
                    physical, joined, expected = cases.read_score_inventory(options)
                except (KeyError, TypeError, ValueError) as exc:
                    result={"accepted":False,"reason":str(exc),"stage":"inventory"}
                else:
                    details=[cases.score_row(physical[id_],joined[id_],expected[id_]["checks"])
                             for id_ in recheck]
                    reasons=[row for row in details if row.get("error") or row.get("failures")]
                    result={"accepted":not reasons,"details":reasons,"stage":"semantic readback"}

        results[label]={**result,"expected_accepted":accepted}

    evaluate("authentic-reordered",rows[::-1],True)
    evaluate("43-copies-of-R001",[rows[spots["R001"]]]*43)
    evaluate("grades-without-receipts",[
        {k:entry[k] for k in ("id","case","binary64","checks","seconds")} for entry in rows
    ],recheck=("R001",))
    changed=copy.deepcopy(rows)
    a,b=(changed[spots[tag]] for tag in ("R001","R006"))
    a["record"],b["record"]=b["record"],a["record"]
    evaluate("point-record-transplant",changed,recheck=("R001","R006"))
    for identifier,key in (("R011","before_point_circle"),("R007","union_map"),("R009","restored")):
        changed=copy.deepcopy(rows)
        del changed[spots[identifier]]["additional"][key]
        evaluate(f"removed-{key}",changed,recheck=(identifier,))
    changed=copy.deepcopy(rows)
    changed[spots["R001"]]["case"]["request"]["p"][0]=2
    evaluate("substituted-physical-input",changed,recheck=("R001",))
    changed=copy.deepcopy(rows)
    changed[spots["R001"]]["checks"]["heading"]="ALWAYS"
    evaluate("declared-grade-conflicts-with-point",changed,recheck=("R001",))
    changed=copy.deepcopy(rows)
    victim=changed[spots["R001"]]
    victim["record"],_=Pointwise(FullPolicy(auto_refine=False)).point(
        victim["case"]["request"],bool(victim["binary64"]))
    evaluate("authentic-point-with-different-solver-policy",changed,recheck=("R001",))
    cases.write(output,results)
    return results


def _spatial_cases(args, output):
    rows=cases.read(args.spatial/"candidates.json")
    results={}
    def evaluate(label,records,accepted=False):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            path=base/"candidates.json"
            spatial.write(path,records)
            spatial.write(base/"seal.json",{"physical_sha256":spatial.sha(args.spatial_inputs),
                          "candidate_sha256":spatial.sha(path),"rows":len(rows)})
            target=base/"score.json"
            result=_capture(lambda: spatial.score(SimpleNamespace(
                physical=args.spatial_inputs,expected=args.spatial_grading,
                candidates=base,out=target)),target)
        results[label]={**result,"expected_accepted":accepted}
    evaluate("authentic-reordered",rows[::-1],True)
    evaluate("repeated-first-scenario",[rows[0]]*len(rows))
    changed=copy.deepcopy(rows)
    changed[0]["spatial"],changed[1]["spatial"]=changed[1]["spatial"],changed[0]["spatial"]
    evaluate("spatial-proof-transplant",changed)
    for key in ("cube","cover","transition"):
        changed=copy.deepcopy(rows)
        next(row for row in changed if row[key] is not None)[key]=None
        evaluate(f"removed-{key}",changed)
    cases.write(output,results)
    return results


def _seal(path, packet):
    body={k:v for k,v in packet.items() if k!="sha256"}
    packet["sha256"]=digest(body)
    path.write_bytes(encoded(packet))


def _grid_cases(args, output):
    physical=grids.physical_registrations()[LOCAL]
    oracle={"local": cases.read(args.grid_expected)["local"]}
    results={}
    def evaluate(label, change=None):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            shutil.copytree(args.grids/LOCAL,root/LOCAL)
            shutil.copyfile(args.grids/"registry.json",root/"registry.json")
            local=root/LOCAL
            index=grids.read(local/"index.json")
            registry=grids.read(root/"registry.json")
            if change is not None:
                change(local,index,registry)
            _seal(local/"index.json",index)
            registry["datasets"][LOCAL]={**index["grid"], "path":f"{LOCAL}/index.json",
                "sha256":index["sha256"], "counts":index["counts"], "global":index["global"]}
            _seal(root/"registry.json",registry)
            score=grids.expected_rows(root,oracle)[LOCAL]
            try:
                open_dataset(root,LOCAL,Evaluator(Lattice.create(physical)))
                complete={"accepted":True}
            except (AssertionError,FileNotFoundError,KeyError,TypeError,ValueError) as exc:
                complete={"accepted":False,"reason":str(exc)}
        results[label]={**score,"complete_replay":complete,"expected_accepted":change is None}

    def strip_no(local,index,_registry):
        last=index["shards"].pop()
        packet=grids.read(local/last["path"])
        rows=packet["rows"]
        if len(rows)!=305 or any(row["full"]["status"]!="NO" for row in rows):
            raise ValueError("wrong trailing physical controls")
        (local/last["path"]).unlink()
        index["grid"]["total"]-=len(rows)
        for row in rows:
            counts=index["counts"]
            counts["full"]["NO"]-=1
            counts["position"][row["limited_position"]["status"]]-=1
            counts["methods"][row["full"]["method"]]-=1
            counts["by_ideal_full"][row["ideal"]["full"]]["NO"]-=1
        _csv(local,index)

    def _csv(local,index):
        with gzip.open(local/"centers.csv.gz","wt",newline="",encoding="utf-8") as stream:
            out=csv.writer(stream)
            out.writerow(CSV_FIELDS)
            for part in index["shards"]:
                out.writerows(map(csv_row,grids.read(local/part["path"])["rows"]))

    def change_row(local,index,operation,select=0):
        first=index["shards"][select]
        path=local/first["path"]
        packet=grids.read(path)
        operation(packet["rows"])
        _seal(path,packet)
        first["sha256"]=packet["sha256"]
        _csv(local,index)

    def duplicate(local,index,_registry):
        def mutate(rows):
            rows[1]={**rows[0],"index":rows[1]["index"]}
        change_row(local,index,mutate)

    def axes(_local,index,_registry):
        index["grid"]["axis_order"].reverse()

    def plane(_local,index,_registry):
        index["grid"]["fixed"]["z"]="1/10000"

    def profile(_local,index,_registry):
        index["grid"]["input"]["stops"][0]=[-15,15]

    def swapped_full(local,index,_registry):
        def swap(rows):
            a=next(row for row in rows if row["full"]["status"]=="FULL")
            b=next(row for row in rows if row["full"]["status"]=="NO")
            a["full"],b["full"]=b["full"],a["full"]
        part=next(i for i,v in enumerate(index["shards"])
                  if any(row["full"]["status"]=="FULL" for row in grids.read(local/v["path"])["rows"]))
        change_row(local,index,swap,part)

    for label,operation in (
        ("authentic",None),("drop-305-trailing-no",strip_no),("duplicate-no-center",duplicate),
        ("wrong-axis-order",axes),("wrong-fixed-plane",plane),("substituted-profile",profile),
        ("moved-full-mask",swapped_full),
    ):
        evaluate(label,operation)
    cases.write(output,results)
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("requests","grading","scenarios","spatial","spatial-inputs","spatial-grading",
                 "grids","grid-expected","output"):
        p.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir()
    suites=(
        _roster_cases(args,args.output/"scenario-mutations.json"),
        _spatial_cases(args,args.output/"spatial-mutations.json"),
        _grid_cases(args,args.output/"grid-mutations.json"),
    )
    passed=all(result["accepted"] == result["expected_accepted"]
               and result.get("complete_replay",result)["accepted"] == result["expected_accepted"]
               for suite in suites for result in suite.values())
    details={"gate":"PASS" if passed else "HELD","counts":[len(suite) for suite in suites]}
    cases.write(args.output/"summary.json",details)
    print(details)
    return int(not passed)


if __name__=="__main__":
    raise SystemExit(main())
