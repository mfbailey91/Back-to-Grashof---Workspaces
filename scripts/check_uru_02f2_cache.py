#!/usr/bin/env python3
"""Check disabled, cold, warm and reopened 02F2 calculations and measure their costs."""
from __future__ import annotations

import argparse
import math
import platform
import resource
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f2.cache import measurement, restore, snapshot
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, grid_rows

from run_uru_02f2_grids import generation, read, save


def timed(work):
    start = time.perf_counter()
    outcome = work()
    return (time.perf_counter()-start)*1000, outcome


def times(values):
    return {"median":median(values),"p95":sorted(values)[math.ceil(.95*len(values))-1],"n":len(values)}


def handoff(row):
    return Engine(cache=False).point(row)


def run(inputs, output):
    output.mkdir()
    registered = read(inputs)
    cases = [r for r in registered if "gap" in r["id"]][:1]+[r for r in registered if "pocket" in r["id"]][:1]
    default=[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]]
    w = {"abc":[1.,1.,.25], "p":[0.,.5,1.],
         "stops":[*default[:3],[-90,90],default[4]]}
    cases += [w, {**w,"stops":[*default[:3],["-88.625","88.875"],default[4]]},
              {**w,"p":[0.,0.,1.],"stops":default}]
    if len(cases)!=5:
        raise ValueError("point benchmark needs 09 gap, 10 pocket and three W controls")
    geometry=Grid.create({**w,"axis":"x","offset":0.,"n":27})
    log={}
    golden=None
    cold=None
    for name,engine in (("disabled",Engine(False)),("cold",Engine())):
        pt=[timed(lambda:engine.point(row)) for row in cases]
        pl=timed(lambda:grid_rows(engine,geometry,0,729))
        signatures=([d["evidence_hash"] for _,d in pt],digest(pl[1]))
        if golden is None:
            golden=signatures
        elif golden!=signatures:
            raise ValueError("cold cache changed physical evidence")
        log[name]={"point_ms":times([t for t,_ in pt]),"visible_plane_ms":pl[0],
                   "first_useful_point_ms":pt[0][0],"cache":measurement(engine)}
        cold=engine
    artifact=snapshot(cold)
    save(output/"persisted-cache.json",artifact)
    load_ms,restored=timed(lambda:restore(read(output/"persisted-cache.json")))
    for name,engine in (("warm",cold),("reloaded",restored)):
        pt=[timed(lambda:engine.point(row)) for row in cases]
        pl=timed(lambda:grid_rows(engine,geometry,0,729))
        if ([d["evidence_hash"] for _,d in pt],digest(pl[1]))!=golden:
            raise ValueError("warm or reloaded cache changed physical evidence")
        log[name]={"point_ms":times([t for t,_ in pt]),"visible_plane_ms":pl[0],
                   "first_useful_point_ms":pt[0][0],"cache":measurement(engine)}
    reloaded_before=measurement(restored)
    restored.memo.clear()
    original=Engine(False).point(cases[-1])
    reopened=restored.point(cases[-1])
    after=measurement(restored)
    if original["evidence_hash"]!=reopened["evidence_hash"] or after["reused_prepared"]<=reloaded_before["reused_prepared"]:
        raise ValueError("reopened coefficients were unused or changed a point")
    if after["atlas_vectors"]<=0:
        raise ValueError("the exercised cache has no signed endpoint vectors")
    parallel=cases+[geometry.point(k*31) for k in range(20)]
    with ProcessPoolExecutor(max_workers=1) as pool:
        serial=list(pool.map(handoff,parallel))
    with ProcessPoolExecutor(max_workers=4) as pool:
        reordered=list(reversed(list(pool.map(handoff,reversed(parallel)))))
    if [x["evidence_hash"] for x in serial]!=[x["evidence_hash"] for x in reordered]:
        raise ValueError("worker or ordering parity failed")
    small={"W-resume-9":{"abc":w["abc"],"stops":w["stops"],"axis":"volume","n":9}}
    save(output/"resume-grid.json",small)
    generation(output/"resume-grid.json",output/"interrupted",1,False,take=1)
    if (output/"interrupted/seal.json").exists():
        raise ValueError("an interrupted inventory was incorrectly sealed complete")
    generation(output/"resume-grid.json",output/"interrupted",4,True)
    generation(output/"resume-grid.json",output/"uninterrupted",1,False)
    if (output/"interrupted/seal.json").read_bytes()!=(output/"uninterrupted/seal.json").read_bytes():
        raise ValueError("completed grid differs after resume")
    save(output/"summary.json",{"gate":"PASS","runtime":platform.platform(),"python":sys.version,
          "cases":len(cases),"worker_parity_rows":len(serial),"grid_resume_rows":729,"rates":log,
          "load_ms":load_ms,"reloaded_coefficients_consumed":after,"measurement_units":"milliseconds",
          "peak_rss_raw":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
          "peak_rss_units":"bytes on Darwin, KiB on Linux",
          "receipt_hashes":golden,"notes":"Latencies are diagnostics only."})
    print("PASS checked cache, worker order and interrupted grid replay",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for f in ("inputs","output"):
        p.add_argument("--"+f,type=Path,required=True)
    a=p.parse_args()
    run(a.inputs,a.output)


if __name__=="__main__":
    main()
