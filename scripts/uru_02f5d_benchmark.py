#!/usr/bin/env python3
"""Run and verify exact physics in five modes over independently sorted cold orders."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path
from resource import getrusage,RUSAGE_SELF
from statistics import median
from time import perf_counter,process_time
import hashlib

from grashof_workspace.pointing_families.uru_02f.request import Request,digest,encoded
from grashof_workspace.pointing_families.uru_02f5d import dispatch
from uru_02f5c_disk import file_hash,physical,read,read_rows,roster,sealed,store_gzip,store_json


def groups(rows):
    buckets=defaultdict(list)
    for entry in rows:
        raw=entry["request"]
        x,y,z=map(Fraction,raw["p"])
        buckets[(tuple(raw["abc"]),encoded(raw["stops"]),x,abs(y),abs(z))].append(entry)
    return buckets


def choose(rows,n):
    buckets=groups(rows)
    if n:
        return [item for bucket in sorted(buckets.values(),key=lambda value:hashlib.sha256(
                 ("5Cfast:"+value[0]["physical_id"]).encode()).digest())[:n] for item in bucket]
    return rows


def grouping(raw,workers):
    x,y,z=map(Fraction,raw["p"])
    word=encoded((raw["abc"],raw["stops"],str(x),str(abs(y)),str(abs(z))))
    return int.from_bytes(hashlib.sha256(word).digest()[:8],"big")%workers


def emit(answer):
    return {"receipt":answer.receipt,
            "source":None if answer.source is None else answer.source.as_dict(),
            "standing":answer.original}


def timing(values):
    values=sorted(values)
    count=len(values)
    if not count:
        return {}
    return {"sum":sum(values),"p50":median(values),"p90":values[(count-1)*90//100],
            "p99":values[(count-1)*99//100],"max":values[-1]}


def work(data):
    route, workload=data
    solver=dispatch.Dispatcher(route)
    start=perf_counter()
    cpu=process_time()
    out=[]
    measured=defaultdict(list)
    for index,raw in workload:
        begin=perf_counter()
        q=physical(raw)
        prepared=perf_counter()
        answer=solver.run(q)
        calculated=perf_counter()
        if not dispatch.verify(q,answer):
            raise ValueError(f"{route}: exact receipt does not reopen at {q.identity}")
        finished=perf_counter()
        measured["parse"].append(prepared-begin)
        measured["solve"].append(calculated-prepared)
        measured["readback"].append(finished-calculated)
        out.append((index,{"physical_id":q.identity,**emit(answer)}))
    result={"wall":perf_counter()-start,"cpu":process_time()-cpu,
            "maximum_rss":getrusage(RUSAGE_SELF).ru_maxrss,"work":dict(solver.work)}
    return out,result,dict(measured)


def roots():
    root=Path(dispatch.__file__).resolve().parent
    return {p.name:file_hash(p) for p in sorted(root.glob("*.py")) if p.name in {
        "scope.py","axial.py","symmetry.py","contact.py","verify_contact.py","verify_transport.py","families.py","dispatch.py"}}


def solve(a):
    protocol=perf_counter()
    rows=choose(roster(a.inputs,"forward"),a.groups)
    n=len(rows)
    group_count=len(groups(rows))
    if a.order=="reverse":
        rows=rows[::-1]
    tasks=[[] for _ in range(a.workers)]
    for index,row in enumerate(rows):
        bucket=grouping(row["request"],a.workers)
        tasks[bucket].append((index,row["request"]))
    prepared=perf_counter()
    a.out.mkdir()
    results=[]
    measured=defaultdict(list)
    calls=Counter()
    worker_reports=[]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for packets,summary,samples in pool.map(work,((a.route,p) for p in tasks)):
            worker_reports.append(summary)
            calls.update(summary["work"])
            results.extend(packets)
            for k,v in samples.items():
                measured[k].extend(v)
    verified=perf_counter()
    by_index=[packet for _,packet in sorted(results)]
    if [r["physical_id"] for r in by_index]!=[r["physical_id"] for r in rows]:
        raise ValueError("worker changed the exact physical roster or order")
    proofs=a.out/"proofs.jsonl.gz"
    store_gzip(proofs,by_index)
    grade={row["physical_id"]:row["receipt"]["grade"] for row in by_index}
    report={"schema":"uru.02f5d.bench.v1","route":a.route,"order":a.order,"input":file_hash(a.inputs),
            "scientific":digest(grade),"order_digest":digest([r["physical_id"] for r in rows]),
            "count":n,"groups":group_count,"workers":a.workers,"proofs":file_hash(proofs),
            "source":roots(),"grade":dict(Counter(grade.values())),"work":dict(calls),
            "cost":{"prepare_s":prepared-protocol,"solve_plus_readback_elapsed_s":verified-prepared,
                    "publish_s":perf_counter()-verified,"bytes":proofs.stat().st_size,
                    "worker_cpu_s":sum(row["cpu"] for row in worker_reports),
                    "max_worker_rss":max(row["maximum_rss"] for row in worker_reports),
                    "phases":{k:timing(v) for k,v in measured.items()}}}
    store_json(a.out/"manifest.json",sealed(report))
    print(a.route,a.order,n,group_count,report["grade"],calls,round(verified-prepared,3),flush=True)


def verify_run(a):
    doc=read(a.run/"manifest.json")
    if doc!=sealed({k:v for k,v in doc.items() if k!="sha256"}) or doc["source"]!=roots():
        raise ValueError("run manifest or source changed")
    rows=choose(roster(a.inputs,"forward"),doc["groups"] if doc["count"]<42911 else 0)
    if doc["order"]=="reverse":
        rows.reverse()
    raw=a.run/"proofs.jsonl.gz"
    if (file_hash(raw)!=doc["proofs"] or file_hash(a.inputs)!=doc["input"]
            or digest([r["physical_id"] for r in rows])!=doc["order_digest"]):
        raise ValueError("wrong proof stream or physical order")
    proofs=read_rows(raw)
    output={}
    for job,line in zip(rows,proofs,strict=True):
        q=physical(job["request"])
        origin=Request.reopen(line["source"]) if line["source"] is not None else None
        if not q.identity==job["physical_id"]==line["physical_id"]:
            raise ValueError("physical destination mismatch")
        answer=dispatch.Answer(line["receipt"],origin,line["standing"])
        if not dispatch.verify(q,answer):
            raise ValueError(f"scientific proof failed independent readback at {q.identity}")
        output[q.identity]=answer.receipt["grade"]
    if digest(output)!=doc["scientific"]:
        raise ValueError("declared grade not reproduced")
    store_json(a.out,sealed({"gate":"PASS","run":doc["sha256"],"distinct":len(output),"scientific":digest(output)}))


def main():
    cli=ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest="command",required=True)
    for name in ("solve","verify"):
        sub=subs.add_parser(name)
        sub.add_argument("--inputs",type=Path,required=True)
        sub.add_argument("--out",type=Path,required=True)
        if name=="solve":
            sub.add_argument("--groups",type=int,default=0)
            sub.add_argument("--workers",type=int,default=4)
            sub.add_argument("--order",choices=("forward","reverse"),required=True)
            sub.add_argument("--route",choices=dispatch.ROUTES,required=True)
        else:
            sub.add_argument("--run",type=Path,required=True)
    a=cli.parse_args()
    (solve if a.command=="solve" else verify_run)(a)


if __name__=="__main__":
    main()
