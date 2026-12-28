"""Source-matched measured executions, separating producer and readback costs."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from statistics import median
from time import perf_counter, process_time

from ..uru_02f.request import digest
from . import baseline as io, campaign
from .point import classify
from .verify_point import verify


MODES=("current","analytical","combined")


def workload(source):
    pools={}
    for row in source:
        pools.setdefault((row["arm"],row["sheet"]),[]).append(row)
    out=[]
    for rows in pools.values():
        n=len(rows)
        out.extend(rows[n*i//4] for i in (1,2,3))
    return campaign.physical_jobs(out)


def runtime(args):
    mode,release,top_path,jobs,table=args
    startup=perf_counter()
    context=campaign.physical_context(release)
    top={arm:r["cover"] for arm,r in io.read(top_path)["profiles"].items()}
    requests=[campaign.request_for(job,context) for job in jobs]
    preparation=perf_counter()-startup
    phases={}
    for freshness in ("cold","warm"):
        grades=[]
        producing=0.
        reopening=0.
        fallbacks=0
        started,run_cpu=perf_counter(),process_time()
        for job,q in zip(jobs,requests,strict=True):
            start=perf_counter()
            if mode=="current":
                result=campaign.independent_reference(q)
                producing+=perf_counter()-start
                start=perf_counter()
                if not campaign.verify_reference(q,result):
                    raise ValueError("current baseline failed matched readback")
                reopening+=perf_counter()-start
                grade=result["grade"]
            else:
                packet=classify(q,topology=top[job["arm"]],slabs=table.get(job["arm"]))
                producing+=perf_counter()-start
                start=perf_counter()
                if not verify(q,packet,topology=top[job["arm"]]):
                    raise ValueError("analytical route failed matched readback")
                reopening+=perf_counter()-start
                grade=packet["grade"]
                if mode=="combined" and grade=="OPEN":
                    start=perf_counter()
                    result=campaign.independent_reference(q)
                    producing+=perf_counter()-start
                    start=perf_counter()
                    if not campaign.verify_reference(q,result):
                        raise ValueError("combined route fallback failed")
                    reopening+=perf_counter()-start
                    grade=result["grade"]
                    fallbacks+=1
            grades.append((q.query_id,grade))
        phases[freshness]={"preparation_s":preparation if freshness=="cold" else 0,
                           "producer_s":producing,"readback_s":reopening,
                           "wall_s":perf_counter()-started,"cpu_s":process_time()-run_cpu,
                           "worst_rss_platform_units":getrusage(RUSAGE_SELF).ru_maxrss,
                           "fallbacks":fallbacks,"counts":dict(Counter(grade for _,grade in grades)),
                           "science":digest(sorted(grades))}
    return phases


def run(source,release,top_path,root,table):
    outs=Path(root)
    outs.mkdir()
    data=workload(source)
    io.write(outs/"physical.json",io.seal({"schema":"uru.02f5f.benchmark-roster.v1","rows":data}))
    output=[]
    for rep in range(3):
        modes=MODES if rep%2==0 else tuple(reversed(MODES))
        records={}
        ordered=data if rep%2==0 else list(reversed(data))
        for mode in modes:
            with ProcessPoolExecutor(max_workers=1) as worker:
                records[mode]=worker.submit(runtime,(mode,release,top_path,ordered,table)).result()
        output.append({"repetition":rep+1,"mode_order":list(modes),"results":records})
    comparisons={}
    for mode in MODES[1:]:
        ratios={}
        for state in ("cold","warm"):
            pairs=[(r["results"]["current"][state],r["results"][mode][state]) for r in output]
            if any(now["science"]!=then["science"] for now,then in pairs):
                ratios[state]={"status":"held-unequal-decisive-coverage"}
            else:
                ratios[state]={"wall_ratio":median(a["wall_s"]/b["wall_s"] for a,b in pairs),
                               "cpu_ratio":median(a["cpu_s"]/b["cpu_s"] for a,b in pairs)}
        comparisons[mode]=ratios
    io.write(outs/"timing.json",io.seal({"workers":1,"repetitions":output,"comparisons":comparisons,
          "requests":len(data),"rss_unit":"bytes on macOS; KiB on Linux","reference_mode":"fresh disk and directed readers"}))
