#!/usr/bin/env python3
"""Measure the complete final-tier meridian service stream separately from point queries."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import isfinite
from multiprocessing import get_context
from pathlib import Path
from platform import machine,platform,python_version
from resource import RUSAGE_SELF,getrusage
from statistics import median
from time import perf_counter,process_time

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval,root,trig
from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5e.registry import read_registry
from grashof_workspace.pointing_families.uru_02f5f import baseline as io
from grashof_workspace.pointing_families.uru_02f5f import verify_edges,verify_shoulders


SCHEMA="uru.02g.radial-service-benchmark.v1"
PHASES=("fresh-process","repeat-identical-sequence")
ARMS=("10-narrow","06-narrow","02-narrow")


def required(condition,problem):
    if not condition:
        raise ValueError(problem)


def numerical(row):
    return {key:row[key] for key in ("r","L","U","B","yaw_bounds","active","shoulder_mode")}


def reopen_ordinate(lengths,r,row):
    r2=r*r
    cover=verify_edges.check(lengths,r2,row["edge_packet"])
    mode,B=verify_shoulders.shoulder_bound(lengths,r2)
    sine=trig(Q(13),True)[1]
    h=Interval(lengths[2]/sine.hi,lengths[2]/sine.lo)
    y2=Interval.point(r2)-h.square()
    yaw_bounds=root(Interval(max(Q(0),y2.lo),max(Q(0),y2.hi))).json()
    required(cover is not None and B is not None and row["r"]==str(r),"unadmitted radius packet")
    expected={"r":str(r),"L":cover["L"],"U":cover["U"],"B":B.json(),
              "yaw_bounds":yaw_bounds,"shoulder_mode":mode,
              "active":[cover[key] for key in ("active_lower_candidates","active_upper_candidates")]}
    required(numerical(row)==expected,"stored ordinate differs from the independent boundary")
    return digest(expected)


def workload(stage,registry_path):
    registry=read_registry(registry_path)
    by_case={row["case"]:row for row in registry["members"]}
    charts=[]
    service=[]
    cases={}
    inventory={}
    for case in ARMS:
        entry=by_case[case]
        lengths=tuple(map(Q,entry["physical"]["abc"]))
        asset=Path("levels")/case/(case+"-FL-L3.json")
        path=stage/asset
        row=io.reopen(io.read(path))
        evidence=row["evidence"]
        required(row["physical_id"]==entry["physical_id"] and row["task"]=="full-pointing"
                 and row["layer"]=="FL" and evidence["resolution"]==[48,32,24],"incorrect final-tier binding")
        inventory[asset.as_posix()]=io.sha(path)
        packets=evidence["radius_packets"]
        bounds={r:reopen_ordinate(lengths,Q(r),packet) for r,packet in packets.items()}
        complete=0
        expensive=[]
        for sheet in evidence["charts"]:
            name,mode=sheet["name"],sheet["mode"]
            for raw in sheet["radial_rows"]:
                r=Q(raw)
                required(str(r)==raw and r>0,"mesh chart radius is not canonical")
                charts.append([case,name,mode,raw])
                complete+=1
                if mode=="whole":
                    continue
                required(raw in bounds,"a meridian request has no stored independently reopened packet")
                service.append({"case":case,"physical_id":entry["physical_id"],"chart":name,"mode":mode,
                                "radius":raw,"bounds":bounds[raw],"lengths":list(map(str,lengths))})
                expensive.append(raw)
        required(set(expensive)==set(bounds),"orphan ordinate packet or missing chart query")
        cases[case]={"chart_rows":complete,"verified_meridian_calls":len(expensive),
                     "unique_verified_radii":len(bounds)}
    return io.seal({"tier":"L3","registry":registry["sha256"],"sidecar_sha256":inventory,
                    "chart_sequence_sha256":digest(charts),"chart_rows":len(charts),
                    "service":service,"case_counts":cases,
                    "unique_verified_radii":sum(row["unique_verified_radii"] for row in cases.values())})


def worker(job):
    from grashof_workspace.pointing_families.uru_02g_atlas.signed import meridian

    serialized=job
    opened=perf_counter()
    jobs=[(tuple(map(Q,row["lengths"])),Q(row["radius"])) for row in serialized]
    meridian.cache_clear()
    setup=perf_counter()-opened
    phases=[]
    seen=set()
    for title in PHASES:
        readings=[]
        cold_cpu,cold_wall=process_time(),perf_counter()
        for j,(params,raw) in enumerate(zip(jobs,serialized,strict=True)):
            first=(raw["physical_id"],raw["radius"]) not in seen
            seen.add((raw["physical_id"],raw["radius"]))
            at=perf_counter()
            value=meridian(*params)
            elapsed=perf_counter()-at
            established=digest(numerical(value))
            if established!=raw["bounds"]:
                raise ValueError("recomputed radius differs from archived mesh service output")
            readings.append({"index":j,"bounds":established,"first_visit":first,"wall_s":elapsed})
        phases.append({"name":title,"wall_s":perf_counter()-cold_wall,"cpu_s":process_time()-cold_cpu,
                       "readings":readings})
    cache=meridian.cache_info()
    return {"setup_s":setup,"phase":phases,"cache":{"hits":cache.hits,"misses":cache.misses},
            "peak_rss_platform_units":getrusage(RUSAGE_SELF).ru_maxrss}


def point_lane(path):
    if path is None:
        return None
    field=io.reopen(io.read(path))
    raw=field["raw"]
    first=raw[0]["measurements"]["direct"]["batches"]
    return {"task":"fixed-tip full pointing","source_sha256":io.sha(path),"repetitions":len(raw),
            "batch_counts":[[r["batch"],len(r["samples"])] for r in first],
            "assessment":field["assessment"],
            "scope":"separately measured H3 physical-point campaign"}


def summarize(trials):
    phases={}
    for index,phase in enumerate(PHASES):
        readouts=[value["phase"][index] for value in trials]
        phases[phase]={"median_wall_s":median(r["wall_s"] for r in readouts),
                       "median_cpu_s":median(r["cpu_s"] for r in readouts),
                       "median_call_s":median(median(item["wall_s"] for item in r["readings"])
                                              for r in readouts)}
    return {"median_setup_s":median(value["setup_s"] for value in trials),"phases":phases,
            "cache":trials[0]["cache"]}



def verify(stage,registry,path,points=None):
    archive=io.reopen(io.read(path))
    query_stream=workload(stage,registry)
    required(archive["schema"]==SCHEMA and archive["workers"]==1 and archive["workload"]==query_stream,
             "measurement stream differs from the independently reopened final tier")
    required(archive["point_lane"]==point_lane(points),"detached fixed-tip campaign")
    attempts=archive["paired_trials"]
    required(len(attempts)==3,"expected three fresh paired trials")
    unique=query_stream["unique_verified_radii"]
    actual=len(query_stream["service"])
    for item in attempts:
        expected_cache={"hits":2*actual-unique,"misses":unique}
        required(item["cache"]==expected_cache and isfinite(item["setup_s"])
                 and item["setup_s"]>=0 and item["peak_rss_platform_units"]>0,
                 "cache accounting differs from deterministic stream")
        seen=set()
        for phase,frames in zip(PHASES,item["phase"],strict=True):
            required(frames["name"]==phase and len(frames["readings"])==actual
                     and all(isfinite(frames[k]) and frames[k]>=0 for k in ("wall_s","cpu_s")),
                     "invalid phase timing or shortened query stream")
            for index,(row,fact) in enumerate(zip(query_stream["service"],frames["readings"],strict=True)):
                key=(row["physical_id"],row["radius"])
                required(fact["index"]==index and fact["bounds"]==row["bounds"]
                         and fact["first_visit"]==(key not in seen)
                         and isfinite(fact["wall_s"]) and fact["wall_s"]>=0,
                         "boundary grade or paired physical radius changed")
                seen.add(key)
    required(archive["meridian_summary"]==summarize(attempts),"measurements and report differ")
    return {"gate":"PASS","chart_rows":query_stream["chart_rows"],"meridian_calls":actual,
            "unique_verified_radii":unique,"paired_trials":len(attempts)}


def run(stage,registry,path,points=None):
    queries=workload(stage,registry)
    trials=[]
    for i in range(3):
        with ProcessPoolExecutor(max_workers=1,mp_context=get_context("spawn")) as child:
            trials.append(child.submit(worker,queries["service"]).result())
    archive=io.seal({"schema":SCHEMA,"workers":1,"environment":{"platform":platform(),"python":python_version(),
                      "machine":machine(),"rss_unit":"bytes on macOS, KiB on Linux"},
                     "workload":queries,"paired_trials":trials,"meridian_summary":summarize(trials),
                     "point_lane":point_lane(points),
                     "claim_scope":"meridian arithmetic and independent boundary enclosure only"})
    io.write(path,archive)
    return verify(stage,registry,path,points)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("run","verify"))
    parser.add_argument("--stage",type=Path,required=True,help="published 02G.1 stage root")
    parser.add_argument("--registry",type=Path,required=True,help="pinned 5E prepared registry")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--point-benchmark",type=Path)
    args=parser.parse_args()
    print(globals()[args.operation](args.stage,args.registry,args.output,args.point_benchmark))
