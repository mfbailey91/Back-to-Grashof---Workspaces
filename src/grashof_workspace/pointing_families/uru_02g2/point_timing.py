"""Measure and re-open the exact frozen benchmark schedule with one worker."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from math import fsum, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from resource import RUSAGE_SELF, getrusage
from statistics import median
from time import perf_counter, process_time
from types import SimpleNamespace

from ..uru_02f5f import baseline as io
from ..uru_02f5h.transfer import query as transfer_query
from ..uru_02g1 import prepared, timings
from ..uru_02g1.archived_point_inputs import open_inputs

from . import point_binding, point_evidence, records


def schedule(context):
    return timings.frozen_schedule(SimpleNamespace(parent=context.older))


@contextmanager
def benchmark_inputs(context):
    """Recover the distinct 02G.1 kit pins for the older archived authorities."""
    with TemporaryDirectory(prefix="02g2 prior benchmark pins ") as temp:
        kit=Path(temp)
        pins=kit/"contracts/parent.json"
        pins.parent.mkdir()
        path=context.parent/"URU_02G1_Reproducibility.zip"
        with ZipFile(path) as archive:
            names=archive.namelist()
            if names.count("kit/contracts/parent.json")!=1:
                raise ValueError("02G.1 source archive lacks its own benchmark pins")
            pins.write_bytes(archive.read("kit/contracts/parent.json"))
        with open_inputs(SimpleNamespace(parent=context.older,kit=kit,workers=context.workers)) as inputs:
            yield inputs


def guarded_task(job, exact):
    q, physical, identity = timings.target(job, exact)
    if "physical" in job:
        target = transfer_query(job["physical"], job["tip"])
        task = point_binding.task_record(job["physical"], job["tip"])
        if not point_binding.verify_request(target, q.q) or task["physical_id"] != physical:
            raise ValueError("timed transfer detached from exact physical source")
    else:
        point_binding.require_query(q)
    return q,physical,identity


def evidence_read(mode,q,job,receipt,tables,tops,old_state):
    if "physical" in job:
        target = transfer_query(job["physical"], job["tip"])
        if not point_binding.verify_request(target, q.q):
            raise ValueError("timed proof target detached")
        if "asymmetric" in receipt and not point_evidence.verify_archived_transfer(
                job["physical"],job["tip"],receipt["asymmetric"]):
            raise ValueError("timed asymmetric evidence has invalid exhaustion")
    else:
        point_binding.require_query(q)
        if "analytical" in receipt and not point_binding.verify(
                q,receipt["analytical"],topology=tops["profiles"][job["arm"]]["cover"]):
            raise ValueError("timed proof readback failed the exact task binding")
    return timings.read_decision(mode,q,job,receipt,tables,tops,old_state)


def one(mode, trial, jobs, inputs):
    started = perf_counter()
    registry, tops, exact, old_state = timings.state(inputs)
    startup = perf_counter() - started
    preparation, tables, batches, seen = {}, {}, [], set()
    sequence = 0

    def build(label):
        start = perf_counter()
        packet = prepared.prepare(registry,tops)
        made = perf_counter()
        tables = prepared.load(packet,registry,tops)
        preparation[label] = {"producer_s":made-start,"readback_s":perf_counter()-made,"table":packet["sha256"]}
        return tables

    if mode=="table":
        tables=build("cold")
    for batch_index,(name,batch) in enumerate(jobs):
        begin,cpu=perf_counter(),process_time()
        samples=[]
        for ordinal,job in enumerate(batch):
            sequence+=1
            if mode=="hybrid" and sequence==timings.THRESHOLD:
                tables=build(name)
            start=perf_counter()
            q,physical,identity=guarded_task(job,exact)
            packet=timings.source_receipts(mode,q,job,tables,tops,old_state)
            made=perf_counter()
            route,grade=evidence_read(mode,q,job,packet,tables,tops,old_state)
            samples.append({"mode":mode,"trial":trial,"batch":batch_index,"ordinal":ordinal,
                            "sequence":sequence,"request":identity,"physical":physical,"grade":grade,
                            "route":route,"repeat":identity in seen,"producer_s":made-start,
                            "readback_s":perf_counter()-made,"evidence":packet})
            seen.add(identity)
        batches.append({"name":name,"batch":batch_index,"wall_s":perf_counter()-begin,
                        "cpu_s":process_time()-cpu,"samples":samples})
    return {"mode":mode,"trial":trial,"startup_s":startup,"preparation":preparation,
            "peak_rss_platform_units":getrusage(RUSAGE_SELF).ru_maxrss,"batches":batches}


def _report(trials):
    report=timings.report(trials)
    for mode, group in report["modes"].items():
        for trial, summary in zip(trials,group["trials"],strict=True):
            raw=trial["measurements"][mode]
            tail=raw["batches"][-1]
            summary["extension_wall_s"]=tail["wall_s"]
            summary["extension_service_s"]=sum(s["producer_s"]+s["readback_s"] for s in tail["samples"])
            summary["union_total_s"]=summary["total_s"]+summary["extension_wall_s"]
            summary["prefix_cold"]={grade:sum(s["grade"]==grade and not s["repeat"]
                                     for b in raw["batches"][:-1] for s in b["samples"])
                                    for grade in ("YES","NO","OPEN")}
            summary["prefix_warm"]={grade:sum(s["grade"]==grade and s["repeat"]
                                     for b in raw["batches"][:-1] for s in b["samples"])
                                    for grade in ("YES","NO","OPEN")}
        for key in ("extension_wall_s","extension_service_s","union_total_s"):
            group["medians"][key]=median(round(row[key],12) for row in group["trials"])
    return report


def produce(directory,context):
    jobs=schedule(context)
    records.write(directory/"timing-schedule.json",records.sealed({"batches":jobs}))
    with benchmark_inputs(context) as inputs:
        registry,tops,_,_=timings.state(inputs)
        records.write(directory/"prepared-table.json",prepared.prepare(registry,tops))
        trials=[]
        for index in range(timings.TRIALS):
            order=timings.MODES[index:]+timings.MODES[:index]
            modes={}
            for mode in order:
                with ProcessPoolExecutor(max_workers=1) as worker:
                    modes[mode]=worker.submit(one,mode,index+1,jobs,inputs).result()
            trials.append({"trial":index+1,"order":list(order),"measurements":modes})
    io.write_stream(directory/"timings.jsonl.gz",trials)
    report=_report(trials)
    records.write(directory/"timing.json",records.sealed({"schema":"uru.02g2.solo-timing.v1",
                  "workers":1,"schedule":records.digest(jobs),"report":report}))
    records.write(directory/"timing-science.json",science(trials,jobs))


def science(trials,jobs):
    counts = {}
    for trial in trials:
        for mode, run in trial["measurements"].items():
            for batch in run["batches"]:
                counter=Counter((row["grade"],row["route"],row["repeat"]) for row in batch["samples"])
                counts[f"{trial['trial']}:{mode}:{batch['name']}"]=[[*key,n] for key,n in sorted(counter.items())]
    return {"schedule":records.digest(jobs),"workers":1,"measurements":counts,
            "samples":sum(sum(row[-1] for row in rows) for rows in counts.values()),
            "proof_conflicts":timings.report(trials)["proof_conflict"],"default":"direct"}


def require_serial_cost(raw):
    """Hybrid preparation happens inside the triggering batch. Cold table prep is separate."""
    for batch in raw["batches"]:
        prep = raw["preparation"].get(batch["name"]) if raw["mode"] == "hybrid" else None
        rows = batch["samples"] + ([prep] if prep is not None else [])
        wall = batch["wall_s"]
        costs = [r[k] for r in rows for k in ("producer_s", "readback_s")]
        if (not isfinite(wall) or any(not isfinite(v) or v < 0 for v in costs)
                or wall + 1e-9 < fsum(costs)):
            raise ValueError("serial wall time omits setup or service")


def validate_measurement(raw, mode, trial, jobs, tables, table_id, states):
    """Retain upstream schedule checks and re-check every actual typed channel."""
    timings.verify_run(raw, mode, trial, jobs, tables, table_id, states)
    require_serial_cost(raw)
    if raw["startup_s"] <= 0 or any(row[key] <= 0 for row in raw["preparation"].values()
                                    for key in ("producer_s","readback_s")):
        raise ValueError("measured setup omitted from timing cost")
    _,tops,exact,old_state=states
    for (_, batch), measure in zip(jobs,raw["batches"],strict=True):
        for job, sample in zip(batch,measure["samples"],strict=True):
            q,physical,identity=guarded_task(job,exact)
            if sample["physical"]!=physical or sample["request"]!=identity:
                raise ValueError("detached exact timing identity")
            active=tables if mode=="table" or (mode=="hybrid" and sample["sequence"]>=timings.THRESHOLD) else {}
            if evidence_read(mode,q,job,sample["evidence"],active,tops,old_state)!=(sample["route"],sample["grade"]):
                raise ValueError("timed proof differs after independent exact readback")


def read(directory,context):
    jobs=schedule(context)
    if records.unseal(records.read(directory/"timing-schedule.json"))!={"batches":jobs}:
        raise ValueError("published timing schedule differs from frozen schedule")
    table=records.read(directory/"prepared-table.json")
    trials=list(io.read_stream(directory/"timings.jsonl.gz"))
    with benchmark_inputs(context) as inputs:
        states=timings.state(inputs)
        tables=prepared.load(table,states[0],states[1])
        for index, trial in zip(range(timings.TRIALS),trials,strict=True):
            order=timings.MODES[index:]+timings.MODES[:index]
            if (set(trial)!={"trial","order","measurements"} or trial["trial"]!=index+1
                    or trial["order"]!=list(order) or set(trial["measurements"])!=set(order)):
                raise ValueError("timing trial order was changed")
            for mode in order:
                validate_measurement(trial["measurements"][mode],mode,index+1,jobs,tables,table["sha256"],states)
    actual=records.unseal(records.read(directory/"timing.json"))
    stable=science(trials,jobs)
    if (actual!={"schema":"uru.02g2.solo-timing.v1","workers":1,"schedule":records.digest(jobs),
                 "report":_report(trials)} or stable!=records.read(directory/"timing-science.json")):
        raise ValueError("timing evidence or cost accounting differs")
    return stable
