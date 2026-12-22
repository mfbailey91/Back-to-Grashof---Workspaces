#!/usr/bin/env python3
"""Replay altered scientific and timing records from a genuine 02F.5E pilot."""
from argparse import ArgumentParser, Namespace
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from grashof_workspace.pointing_families.uru_02f.request import digest
from uru_02f5c_disk import file_hash,read,read_rows,sealed,store_gzip,store_json
from uru_02f5d_benchmark import accounting,cost,queue,verify_run


def reseal(row):
    return sealed({key:value for key,value in row.items() if key!="sha256"})


def replay(pilot,inputs,out):
    authentic=read(pilot/"manifest.json")
    actual=read_rows(pilot/"proofs.jsonl.gz")
    observed=read(pilot/"observations.json")
    roster=queue(inputs,authentic["order"],authentic["pilot_groups"])
    translated=next(i for i,row in enumerate(actual)
                    if row["receipt"]["kind"]=="disk" and row["transport"]=="transported")
    outcomes={}
    with TemporaryDirectory(prefix="uru-timing-corruption-") as scratch:
        temp=Path(scratch)
        verified=verify_run(Namespace(run=pilot,inputs=inputs,out=temp/"original.json"))
        if verified["gate"]!="PASS":
            raise ValueError("genuine benchmark did not admit science and measurements")
        for label,key,value in (
                ("invented-count","count",len(actual)-1),
                ("false-grade-roster","grade",{"OPEN":len(actual)}),
                ("invented-work","work",{}),
                ("wrong-route","route","direct"),
                ("wrong-workers","workers",99),
                ("stale-revision","revision","0"*40),
                ("invented-time","cost",{**authentic["cost"],"solve_plus_readback_elapsed_s":.001})):
            target=temp/label
            target.mkdir()
            for file in ("proofs.jsonl.gz","observations.json"):
                (target/file).symlink_to(pilot/file)
            manifest=reseal({**authentic,key:value})
            store_json(target/"manifest.json",manifest)
            receipt=verify_run(Namespace(run=target,inputs=inputs,out=target/"report.json"))
            if (receipt["gate"]!="HOLD" or receipt["scientific_gate"]!="PASS"
                    or (receipt["accounting_gate"]=="PASS")!=(key=="cost")
                    or (key=="cost" and receipt["measurement"]["gate"]!="REJECTED")):
                raise ValueError(f"alteration {label} was not graded in the intended scope")
            outcomes[label]={"accounting":receipt["accounting_issues"],"measurement":receipt["measurement"],
                             "scientific_gate":receipt["scientific_gate"]}
        for label in ("forged-source","missing-destination","duplicate-request","false-transport-stage"):
            target=temp/label
            target.mkdir()
            packets=deepcopy(actual)
            row=packets[translated]
            if label=="forged-source":
                standing=row["standing"]
                standing["physical_id"]="foreign"
                standing["proof"]={"tree":standing["proof"]["tree"]}
                row["receipt"]["source_proof"]=digest(standing["proof"])
                row["receipt"]["source_receipt"]=digest(standing)
            elif label=="missing-destination":
                row["destination_digest"]=digest([])
            elif label=="duplicate-request":
                packets[translated]=deepcopy(packets[translated-1])
            else:
                row["transport"]="producer-failed"
            stream=target/"proofs.jsonl.gz"
            store_gzip(stream,packets)
            changed_observation=reseal({**observed,"proofs":file_hash(stream)})
            store_json(target/"observations.json",changed_observation)
            manifest=reseal({**authentic,**accounting(roster,packets),"proofs":file_hash(stream),
                             "observation":file_hash(target/"observations.json"),
                             "cost":cost(changed_observation,stream.stat().st_size)})
            store_json(target/"manifest.json",manifest)
            try:
                loaded=verify_run(Namespace(run=target,inputs=inputs,out=target/"report.json"))
            except ValueError as failure:
                expected="scientific proof failed" if label=="forged-source" else "exact destination coverage mismatch"
                if label=="false-transport-stage" or expected not in str(failure):
                    raise
                outcomes[label]={"gate":"REJECTED","reason":str(failure)}
            else:
                if label!="false-transport-stage" or loaded["accounting_gate"]!="REJECTED":
                    raise ValueError(f"resealed proof alteration {label} was admitted")
                outcomes[label]={"gate":"REJECTED","issues":loaded["accounting_issues"]}
        target=temp/"lost-sample"
        target.mkdir()
        changed=deepcopy(observed)
        next(row for row in changed["workers"] if row["phase_s"]["readback"])["phase_s"]["readback"].pop()
        changed=reseal(changed)
        store_json(target/"observations.json",changed)
        (target/"proofs.jsonl.gz").symlink_to(pilot/"proofs.jsonl.gz")
        store_json(target/"manifest.json",reseal({**authentic,"observation":file_hash(target/"observations.json"),
                    "cost":cost(changed,(target/"proofs.jsonl.gz").stat().st_size)}))
        receipt=verify_run(Namespace(run=target,inputs=inputs,out=target/"report.json"))
        if (receipt["measurement"]["gate"]!="REJECTED" or "per task and phase" not in receipt["measurement"]["reason"]
                or receipt["accounting_gate"]!="PASS" or receipt["scientific_gate"]!="PASS"):
            raise ValueError("mutated worker observation escaped cardinality gate")
        outcomes["missing-timing-sample"]=receipt["measurement"]
    store_json(out,sealed({"gate":"PASS","genuine":verified,"checks":outcomes}))


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("pilot","inputs","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    replay(args.pilot.resolve(),args.inputs,args.out)


if __name__=="__main__":
    main()
