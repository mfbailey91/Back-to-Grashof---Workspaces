#!/usr/bin/env python3
"""Compare paired cold runs only after proof, accounting and measurement admission."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5d.dispatch import ROUTES
from uru_02f5c_disk import file_hash,read,read_rows,sealed,store_json
from uru_02f5d_benchmark import accounting,history,queue,roots,seal_matches,verify_observation
from run_uru_02f5e_route_schedule import ROUTE_SCHEDULE

ORDERS=("forward","reverse")


def archive(benchmark,reopened):
    result={}
    for order in ORDERS:
        manifest=read(benchmark/("analytical-final-"+order)/"manifest.json")
        receipt=read(reopened/(order+".json"))
        if (not seal_matches(manifest) or not seal_matches(receipt) or receipt["gate"]!="PASS"
                or receipt["run"]!=manifest["sha256"] or receipt["scientific"]!=manifest["scientific"]
                or receipt["distinct"]!=42911 or manifest["order"]!=order):
            raise ValueError("missing independent replay for an immutable 5D order")
        result[order]=receipt
    if result["forward"]["scientific"]!=result["reverse"]["scientific"]:
        raise ValueError("legacy cold orders disagree")
    return result


def validated_proof_index(timings,readbacks):
    admitted={}
    for receipt_path in sorted(readbacks.glob("*.json")):
        run=timings/receipt_path.stem
        if not (run/"manifest.json").is_file():
            continue
        manifest=read(run/"manifest.json")
        receipt=read(receipt_path)
        if (not seal_matches(manifest) or not seal_matches(receipt) or receipt["gate"]!="PASS"
                or receipt["accounting_gate"]!="PASS" or receipt["scientific_gate"]!="PASS"
                or receipt["measurement"]["gate"]!="PASS" or receipt["run"]!=manifest["sha256"]
                or receipt["run_id"]!=manifest["run_id"]
                or file_hash(run/"proofs.jsonl.gz")!=manifest["proofs"]):
            raise ValueError(f"{run.name}: proof admission detaches")
        key=(manifest["proofs"],manifest["route"],manifest["order"],manifest["input"],
             manifest["workers"],manifest["pilot_groups"])
        admitted[key]=receipt
    return admitted


def inspect(run,order,route,inputs,queues,admitted,reference,cohort):
    manifest=read(run/"manifest.json")
    proofs=run/"proofs.jsonl.gz"
    raw_observation=run/"observations.json"
    if (not seal_matches(manifest) or manifest["workers"]!=4 or manifest["route"]!=route
            or manifest["order"]!=order or manifest["input"]!=file_hash(inputs)
            or manifest["proofs"]!=file_hash(proofs) or manifest["observation"]!=file_hash(raw_observation)
            or manifest["source"]!=roots()):
        raise ValueError(f"{run.name}: cold roster, build, or observed file mismatch")
    key=(manifest["proofs"],route,order,manifest["input"],manifest["workers"],manifest["pilot_groups"])
    evidence=admitted.get(key)
    if evidence is None:
        raise ValueError(f"{run.name}: no independent replay for these exact proof bytes")
    rows=queues[(order,manifest["pilot_groups"])]
    if history(manifest,rows)!=manifest["run_id"]:
        raise ValueError(f"{run.name}: wrong physical run identity")
    packets=read_rows(proofs)
    result=accounting(rows,packets)
    if len(packets)!=len(rows) or any(result[k]!=manifest[k] or result[k]!=evidence[k] for k in result):
        raise ValueError(f"{run.name}: physical destinations or science differ")
    changes=Counter()
    conflicts=[]
    for packet,job in zip(packets,rows,strict=True):
        key=job["physical_id"]
        if packet["physical_id"]!=key or packet["destination_digest"]!=digest(job["destinations"]):
            raise ValueError(f"{run.name}: missing exact destination mapping")
        before,after=reference[key],packet["receipt"]["grade"]
        if before!=after:
            changes[before+" → "+after]+=1
            if before!="OPEN" and after!="OPEN":
                conflicts.append({"physical_id":key,"baseline":before,"candidate":after,"request":job["request"]})
    if cohort=="legacy" and changes:
        raise ValueError(f"{run.name}: legacy science differs at exact registered requests")
    verify_observation(manifest,read(raw_observation),proofs.stat().st_size,packets)
    metadata={key:manifest[key] for key in ("run_id","cost","work","source","revision","environment","observation","sha256")}
    return {**metadata,"admitted_proof_run":evidence["run"],"proof_stream":manifest["proofs"],
            "grade":result["grade"],"scientific":result["scientific"],"coverage_changes":dict(changes),
            "decisive_conflicts":conflicts}


def compare(timings,readbacks,inputs,archive_benchmark,archive_readbacks,repetitions,cohort,out):
    previous=archive(archive_benchmark,archive_readbacks) if cohort=="legacy" else None
    baseline=read_rows(timings/"rep-1-direct-forward"/"proofs.jsonl.gz")
    reference={row["physical_id"]:row["receipt"]["grade"] for row in baseline}
    scientific=digest(reference)
    if previous is not None and scientific!=previous["forward"]["scientific"]:
        raise ValueError("candidate direct baseline disagrees with the reopened legacy science")
    admitted=validated_proof_index(timings,readbacks)
    runs={}
    queues={(order,0):queue(inputs,order,0) for order in ORDERS}
    expected=42911 if cohort=="legacy" else 180
    if len(queues[("forward",0)])!=expected or len(reference)!=expected:
        raise ValueError("timing roster changed or its physical keys are duplicated")
    environments=set()
    revisions=set()
    for rep,(order,routes) in enumerate(ROUTE_SCHEDULE[:repetitions],1):
        for route in routes:
            name=f"rep-{rep}-{route}-{order}"
            run=inspect(timings/name,order,route,inputs,queues,admitted,reference,cohort)
            environments.add(digest(run["environment"]))
            revisions.add(run["revision"])
            runs[(rep,order,route)]=run
    if len(environments)!=1 or len({r["run_id"] for r in runs.values()})!=len(runs):
        raise ValueError("different machines or repeated timing observations cannot be paired")
    paired={}
    for route in ROUTES:
        if any(runs[rep,order,route]["scientific"]!=runs[rep,order,"direct"]["scientific"]
               for rep,(order,_) in enumerate(ROUTE_SCHEDULE[:repetitions],1)):
            paired[route]={"status":"WITHHELD_COVERAGE_DIFF"}
            continue
        measures={}
        for metric in ("solve_plus_readback_elapsed_s","worker_cpu_s"):
            factors=[runs[rep,order,"direct"]["cost"][metric]/runs[rep,order,route]["cost"][metric]
                     for rep,(order,_) in enumerate(ROUTE_SCHEDULE[:repetitions],1)]
            measures[metric]={"raw_pairs":factors,"median_speedup":median(factors)}
        paired[route]=measures
    wall=paired["analytical"].get("solve_plus_readback_elapsed_s",{}).get("median_speedup")
    conflict=any(record["decisive_conflicts"] for record in runs.values())
    report={"gate":"HOLD_CONFLICT" if conflict else "PASS" if repetitions>=3 else "PARTIAL_REPETITIONS",
            "paired_repetitions":repetitions,
            "candidates":len(runs),"fixed_worker_count":4,"build":digest(roots()),
            "git_heads_in_observations":sorted(revisions),"legacy_opposite_orders":previous,
            "scientific":scientific,"count":expected,"timing_scope":cohort+" physical cohort",
            "analytical_target_1_5x_reached":wall>=1.5 if repetitions>=3 and wall is not None else None,
            "physical_orders":[order for order,_ in ROUTE_SCHEDULE[:repetitions]],
            "paired_performance":paired,"runs":{f"{a}-{b}-{c}":v for (a,b,c),v in runs.items()}}
    store_json(out,sealed(report))


def main():
    cli=ArgumentParser(description=__doc__)
    for name in ("timings","readbacks","inputs","out"):
        cli.add_argument("--"+name,type=Path,required=True)
    cli.add_argument("--archive-benchmark",type=Path)
    cli.add_argument("--archive-readbacks",type=Path)
    cli.add_argument("--cohort",choices=("legacy","primary"),default="legacy")
    cli.add_argument("--repetitions",type=int,choices=(1,2,3),default=3)
    a=cli.parse_args()
    if a.cohort=="legacy" and (a.archive_benchmark is None or a.archive_readbacks is None):
        cli.error("legacy timing needs independently verified archived traversals")
    compare(a.timings,a.readbacks,a.inputs,a.archive_benchmark,a.archive_readbacks,a.repetitions,a.cohort,a.out)


if __name__=="__main__":
    main()
