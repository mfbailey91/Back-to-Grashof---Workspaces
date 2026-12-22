#!/usr/bin/env python3
"""Measure five proof routes and independently reopen science, accounting and observations."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path
from resource import getrusage,RUSAGE_SELF
from statistics import median
from time import perf_counter,process_time
from uuid import uuid4
import hashlib
import math
import platform
import subprocess
import sys

from grashof_workspace.pointing_families.uru_02f.request import FULL_POINTING, Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f5d import dispatch, scope, symmetry, verify_transport
from uru_02f5c_disk import file_hash,physical,read,read_rows,roster,sealed,store_gzip,store_json

SCHEMA="uru.02f5e.bench.v2"
OBSERVATION="uru.02f5e.bench-observation.v1"
ROOT=Path(__file__).resolve().parents[1]
PHASES=("parse","solve","readback")
CONTEXT={"route","order","input","pilot_groups","workers","source","revision","run_id","nonce","environment"}
ROW={"physical_id","query_id","destination_digest","worker","transport","receipt","source","standing"}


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


def queue(inputs,order,limit):
    rows=choose(roster(inputs,"forward"),limit)
    return rows if order=="forward" else rows[::-1]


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
    route,worker,workload=data
    solver=dispatch.Dispatcher(route)
    start,cpu=perf_counter(),process_time()
    out=[]
    samples={phase:[] for phase in PHASES}
    for index,raw in workload:
        begin=perf_counter()
        q=physical(raw)
        prepared=perf_counter()
        answer=solver.run(q,task=FULL_POINTING)
        calculated=perf_counter()
        answer=dispatch.admitted(q,solver,answer)
        finished=perf_counter()
        for key,value in zip(PHASES,(prepared-begin,calculated-prepared,finished-calculated),strict=True):
            samples[key].append(value)
        out.append((index,{"physical_id":q.identity,"query_id":q.task_id(FULL_POINTING),
                           "worker":worker,"transport":solver.transport_status,**emit(answer)}))
    report={"worker":worker,"wall_s":perf_counter()-start,"cpu_s":process_time()-cpu,
            "rss_bytes":getrusage(RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024),
            "producer_calls":dict(solver.work),"phase_s":samples}
    return out,report


def roots():
    family=ROOT/"src/grashof_workspace/pointing_families"
    dirs=("uru_02e","uru_02f","uru_02f1","uru_02f2","uru_02f3","uru_02f5a","uru_02f5b","uru_02f5c")
    route_modules=("axial","contact","dispatch","families","scope","symmetry","verify_contact",
                   "verify_discovery","verify_transport")
    files=[ROOT/"scripts/uru_02f5d_benchmark.py",ROOT/"scripts/uru_02f5c_disk.py",
           *(family/"uru_02f5d"/(name+".py") for name in route_modules),
           *(path for name in dirs for path in (family/name).glob("*.py")),
           *(path for path in family.glob("*.py"))]
    return {str(p.relative_to(ROOT)):file_hash(p) for p in sorted(files)}


def history(context,rows):
    return digest({"shape":context_fields(context),"destinations":[
        [row["physical_id"],row["destinations"]] for row in rows]})


def context_fields(context):
    return {key:context[key] for key in CONTEXT-{"run_id"}}


def accounting(rows,packets):
    work_counts=Counter()
    for packet in packets:
        proof=packet["receipt"]
        work_counts.update(("kind:"+proof["kind"],"method:"+proof["method"],
                            "transport:"+packet["transport"],"worker:"+str(packet["worker"])))
    grade={row["physical_id"]:row["receipt"]["grade"] for row in packets}
    return {"scientific":digest(grade),"grade":dict(Counter(grade.values())),
            "order_digest":digest([r["physical_id"] for r in rows]),"count":len(rows),
            "groups":len(groups(rows)),"registered_destinations":sum(len(row["destinations"]) for row in rows),
            "destination_digest":digest([row["destinations"] for row in rows]),"work":dict(work_counts)}


def cost(observed,proof_bytes):
    workers=observed["workers"]
    observed_windows={key:observed[key] for key in ("prepare_s","solve_plus_readback_elapsed_s","publish_s")}
    return {**observed_windows,"bytes":proof_bytes,"worker_cpu_s":sum(row["cpu_s"] for row in workers),
            "max_worker_rss_bytes":max(row["rss_bytes"] for row in workers),
            "phases":{kind:timing([v for row in workers for v in row["phase_s"][kind]]) for kind in PHASES}}


def solve(a):
    if a.workers<1 or a.groups<0:
        raise ValueError("require positive worker count and nonnegative pilot size")
    start=perf_counter()
    rows=queue(a.inputs,a.order,a.groups)
    context={"route":a.route,"order":a.order,"input":file_hash(a.inputs),"pilot_groups":a.groups,
             "workers":a.workers,"source":roots(),"nonce":uuid4().hex,
             "revision":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
             "environment":{"platform":platform.platform(),"machine":platform.machine(),
                            "host":platform.node(),"python":sys.version.split()[0]}}
    context["run_id"]=history(context,rows)
    tasks=[[] for _ in range(a.workers)]
    for index,row in enumerate(rows):
        bucket=grouping(row["request"],a.workers)
        tasks[bucket].append((index,row["request"]))
    a.out.mkdir()
    prepared=perf_counter()
    results,worker_reports=[],[]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        for packets,summary in pool.map(work,((a.route,i,p) for i,p in enumerate(tasks))):
            worker_reports.append(summary)
            results.extend(packets)
    verified=perf_counter()
    by_index=[{**packet,"destination_digest":digest(rows[index]["destinations"])}
              for index,packet in sorted(results)]
    if [r["physical_id"] for r in by_index]!=[r["physical_id"] for r in rows]:
        raise ValueError("worker changed the exact physical roster or order")
    proofs=a.out/"proofs.jsonl.gz"
    store_gzip(proofs,by_index)
    result=accounting(rows,by_index)
    observation=sealed({"schema":OBSERVATION,"run_id":context["run_id"],"build":digest(context["source"]),
                        "route":a.route,"order":a.order,"environment":context["environment"],
                        "proofs":file_hash(proofs),"prepare_s":prepared-start,
                        "solve_plus_readback_elapsed_s":verified-prepared,
                        "publish_s":perf_counter()-verified,"workers":worker_reports})
    observed_path=a.out/"observations.json"
    store_json(observed_path,observation)
    report={"schema":SCHEMA,**context,**result,"proofs":observation["proofs"],
            "observation":file_hash(observed_path),"cost":cost(observation,proofs.stat().st_size)}
    store_json(a.out/"manifest.json",sealed(report))
    print(a.route,a.order,report["count"],report["grade"],round(verified-prepared,3),flush=True)


def seal_matches(record):
    return record==sealed({k:v for k,v in record.items() if k!="sha256"})


def allowed(route,receipt):
    kind=receipt["kind"]
    if kind in ("family","contact"):
        return route=="analytical"
    if receipt["method"]=="signed-reflection":
        return route in dispatch.SYMMETRIC
    return kind in ("disk","fallback") or (kind=="ray" and route in dispatch.AXIAL)


def check_route(route,q,line,origin,cache):
    item,base,status=line["receipt"],line["standing"],line["transport"]
    if not allowed(route,item):
        return False
    model=scope.centered(q) if route in dispatch.SYMMETRIC else None
    reflected=bool(model and scope.reflected_tip(q)!=q.query.exact_target)
    if not reflected:
        return status=="not-considered" and origin is None and base is None
    if item["kind"] in ("family","contact"):
        return status=="analytical-ineligible" and origin is None and base is None
    if (origin is None or base is None or not allowed(route,base)
            or origin.query.exact_target!=scope.reflected_tip(q)
            or verify_transport.symmetry_axes(origin,q) is None or not cache.verify(origin,base)):
        return False
    eligibility=dispatch.transport_eligibility(base)
    if status=="transported":
        return eligibility=="eligible" and item["method"]=="signed-reflection"
    if item["method"]=="signed-reflection":
        return False
    if status==eligibility and eligibility!="eligible":
        return True
    if eligibility!="eligible":
        return False
    repeated=symmetry.transport(origin,q,base)
    if status=="producer-failed":
        return repeated is None
    return (status=="reader-failed" and repeated is not None
            and not verify_transport.verify(origin,q,repeated,base,source_cache=cache))


def finite_duration(value):
    return type(value) in (float,int) and math.isfinite(value) and value>=0


def verify_observation(doc,observed,raw_size,packets):
    if not seal_matches(observed) or observed["schema"]!=OBSERVATION:
        raise ValueError("invalid sealed measurement record")
    for key in ("run_id","route","order","environment","proofs"):
        if observed[key]!=doc[key]:
            raise ValueError("measurement belongs to a different run, route or environment")
    if observed["build"]!=digest(doc["source"]):
        raise ValueError("measurement belongs to a different source build")
    for stage in ("prepare_s","solve_plus_readback_elapsed_s","publish_s"):
        if not finite_duration(observed[stage]):
            raise ValueError("invalid elapsed time")
    workers=observed["workers"]
    if [row["worker"] for row in workers]!=list(range(doc["workers"])):
        raise ValueError("wrong timing worker roster")
    counts=Counter(row["worker"] for row in packets)
    sizes={key:Counter(row["transport"] for row in packets if row["worker"]==key) for key in counts}
    for worker in workers:
        if (not all(finite_duration(worker[phase]) for phase in ("cpu_s","wall_s"))
                or type(worker["rss_bytes"]) is not int or worker["rss_bytes"]<=0
                or worker["cpu_s"]>worker["wall_s"]+.1
                or worker["wall_s"]>observed["solve_plus_readback_elapsed_s"]):
            raise ValueError("worker timings or memory exceed observed process bounds")
        samples=worker["phase_s"]
        if samples.keys()!=set(PHASES) or any(
                len(values)!=counts[worker["worker"]] or not all(map(finite_duration,values))
                for values in samples.values()):
            raise ValueError("not one valid observation per task and phase")
        if sum(sum(series) for series in samples.values())>worker["wall_s"]+.01:
            raise ValueError("phase readings exceed worker wall time")
        calls=worker["producer_calls"]
        transport=sizes.get(worker["worker"],{})
        if (not all(type(v) is int and v>=0 for v in calls.values())
                or calls.get("transported",0)!=transport.get("transported",0)+transport.get("reader-failed",0)
                or any(calls.get(call,0)!=transport.get(status,0)
                    for call,status in (("transport_not_applicable_formula","analytical-ineligible"),
                                        ("transport_no_transferable_proof","no-transferable-proof"),
                                        ("transport_unsupported_ray_type","unsupported-ray-type"),
                                        ("failed_transport","producer-failed"),
                                        ("failed_transport_readback","reader-failed")))):
            raise ValueError("producer observation contradicts physical route counts")
    if cost(observed,raw_size)!=doc["cost"]:
        raise ValueError("summary cost differs from raw observations")


def verify_run(a):
    doc=read(a.run/"manifest.json")
    if doc.get("schema")!=SCHEMA:
        raise ValueError("legacy benchmark requires its pinned reader and supplies no 5E timing admission")
    if not seal_matches(doc) or doc["source"]!=roots():
        raise ValueError("run manifest or source changed")
    if (doc["route"] not in dispatch.ROUTES or doc["order"] not in ("forward","reverse")
            or type(doc["workers"]) is not int or doc["workers"]<1
            or type(doc["pilot_groups"]) is not int or doc["pilot_groups"]<0):
        raise ValueError("invalid benchmark execution roster")
    rows=queue(a.inputs,doc["order"],doc["pilot_groups"])
    raw=a.run/"proofs.jsonl.gz"
    if file_hash(raw)!=doc["proofs"] or file_hash(a.inputs)!=doc["input"]:
        raise ValueError("wrong proof stream or physical input")
    proofs=read_rows(raw)
    if len(rows)!=len(proofs):
        raise ValueError("wrong number of physical destinations")
    source_cache=verify_transport.SourceAdmission()
    bad_routes=0
    for job,line in zip(rows,proofs,strict=True):
        q=physical(job["request"])
        if (line.keys()!=ROW or not q.identity==job["physical_id"]==line["physical_id"]
                or line["query_id"]!=q.task_id(FULL_POINTING)
                or line["destination_digest"]!=digest(job["destinations"])):
            raise ValueError("physical task or exact destination coverage mismatch")
        origin=Request.reopen(line["source"]) if line["source"] is not None else None
        answer=dispatch.Answer(line["receipt"],origin,line["standing"])
        if not dispatch.verify(q,answer,source_cache):
            raise ValueError(f"scientific proof failed independent readback at {q.identity}")
        if (line["worker"]!=grouping(job["request"],doc["workers"]) or
                not check_route(doc["route"],q,line,origin,source_cache)):
            bad_routes+=1
    calculated=accounting(rows,proofs)
    if calculated["scientific"]!=doc["scientific"]:
        raise ValueError("scientific verdict digest was not reproduced")
    issues=[f"false accounting field {key}" for key,value in calculated.items() if doc[key]!=value]
    if bad_routes:
        issues.append(f"{bad_routes} ineligible route or worker assignments")
    if doc["run_id"]!=history(doc,rows):
        issues.append("declared route, workers or revision differs from run identity")
    observation=a.run/"observations.json"
    try:
        if file_hash(observation)!=doc["observation"]:
            raise ValueError("raw measurement file does not match declared observation")
        verify_observation(doc,read(observation),raw.stat().st_size,proofs)
        measurement={"gate":"PASS"}
    except (OSError,KeyError,TypeError,ValueError) as failure:
        measurement={"gate":"REJECTED","reason":str(failure)}
    report=sealed({"gate":"PASS" if not issues and measurement["gate"]=="PASS" else "HOLD",
                   "run":doc["sha256"],"run_id":doc["run_id"],"scientific_gate":"PASS",
                   "accounting_gate":"PASS" if not issues else "REJECTED","accounting_issues":issues,
                   "measurement":measurement,"distinct":len(proofs),**calculated})
    store_json(a.out,report)
    return report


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
    if a.command=="solve":
        solve(a)
    elif verify_run(a)["gate"]!="PASS":
        raise SystemExit(1)


if __name__=="__main__":
    main()
