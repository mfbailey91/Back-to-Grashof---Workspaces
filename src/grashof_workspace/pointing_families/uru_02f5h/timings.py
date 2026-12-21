"""Paired one-worker benchmark with explicit preparation and verified science."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import ceil
from resource import RUSAGE_SELF,getrusage
from statistics import median
from time import perf_counter,process_time
from types import SimpleNamespace

from ..uru_02f.request import digest
from ..uru_02f5f import baseline as io,campaign
from ..uru_02f5f1 import point,verify_point
from ..uru_02g_atlas.run_state import environment,read,reopen,seal,write
from . import prepared,transfer

MODES=("reference","direct","table","hybrid")
SEEDS=(101427,101428)
TRAINED_THRESHOLD=400
REPEATS=3


def freeze(context):
    e,f=context["release5e"],context["release5f"]
    fixed=read(f/"benchmark/physical.json")["rows"]
    prior=read(f/"challenge/physical.json")["rows"]
    _,profiles=campaign.physical_context(e)
    protected={campaign.key(row) for row in fixed+prior}
    batches=[("initial18",fixed),("fresh300-baseline",prior)]
    for seed in SEEDS:
        rows=campaign.draw(profiles,protected,seed=seed)["rows"]
        protected.update(campaign.key(r) for r in rows)
        batches.append((f"fresh300-{seed}",rows))
    batches.append(("repeat-final-300",batches[-1][1]))
    # Exact rational coordinate rotations place distinct tips at the same radius.
    same=[]
    for arm,q0 in (("02",Q("1.1")),("06",Q("1.3")),("10",Q("1.2"))):
        for j in range(1,13):
            t=Q(j,320)
            same.append({"arm":arm,"tip":[str(q0*(1-t*t)/(1+t*t)),str(-q0*2*t/(1+t*t)),"0"]})
    batches.append(("equal-radii",same))
    batches.append(("isolated-hard-contacts",campaign.axis_controls()))
    hold=reopen(read(context["output"]/"stages/H1/physical.json"))["rows"]
    sparse=[row for i,row in enumerate(hold) if i%16==0]
    batches.append(("sparse-holdouts",sparse))
    return [[name,rows] for name,rows in batches]


def one(mode,context,batches):
    born=perf_counter()
    registry=context["release5e"]/"prepared/registry.json"
    topology_path=context["release5f"]/"topology/topology_package.json"
    tops=read(topology_path)
    exact=campaign.physical_context(context["release5e"])
    originals=transfer.state(registry,topology_path)
    prepared_tables={}
    prepare_s=0.
    preparation={}
    lines=[]
    seen=set()
    seq=0
    setup=perf_counter()-born

    def build(label):
        nonlocal prepare_s
        started=perf_counter()
        table=prepared.prepare(registry,tops)
        made=perf_counter()
        accepted=prepared.load(table,registry,tops)
        ended=perf_counter()
        prepare_s+=ended-started
        preparation[label]={"produce_s":made-started,"readback_s":ended-made}
        return accepted

    if mode=="table":
        prepared_tables=build("cold")
    for name,rows in batches:
        t0,c0=perf_counter(),process_time()
        work=[]
        for job in rows:
            seq+=1
            if mode=="hybrid" and seq==TRAINED_THRESHOLD:
                prepared_tables=build(name)
            t=perf_counter()
            if "physical" in job:
                q=transfer.query(job["physical"],job["tip"])
                ident=q.task_id("full-pointing")
                ref_obj=SimpleNamespace(q=q,reason=None)
                if mode=="reference":
                    token=campaign.independent_reference(ref_obj)
                    mid=perf_counter()
                    if not campaign.verify_reference(ref_obj,token):
                        raise ValueError("held-out reference readback failed")
                    grade=token["grade"]
                    route="reference"
                else:
                    candidate=transfer.predict(job,originals)
                    mid=perf_counter()
                    if not transfer.read_prediction(job,candidate,originals):
                        raise ValueError("held-out prediction readback failed")
                    grade=candidate["grade"]
                    route="transfer"
                    if grade=="OPEN":
                        fallback=campaign.independent_reference(ref_obj)
                        if not campaign.verify_reference(ref_obj,fallback):
                            raise ValueError("held-out fallback readback failed")
                        grade=fallback["grade"]
                        route="fallback"
            else:
                q=campaign.request_for(job,exact)
                ident=q.query_id
                top=tops["profiles"][job["arm"]]["cover"]
                if mode=="reference":
                    token=campaign.independent_reference(q)
                    mid=perf_counter()
                    if not campaign.verify_reference(q,token):
                        raise ValueError("reference readback failed")
                    grade=token["grade"]
                    route="reference"
                else:
                    table=prepared_tables.get(job["arm"])
                    entries=table.thaw() if table is not None and q.sector<0 else None
                    receipt=point.classify(q,topology=top,slabs=entries)
                    mid=perf_counter()
                    if not verify_point.verify(q,receipt,topology=top):
                        raise ValueError("analytical readback failed")
                    grade=receipt["grade"]
                    edges=receipt["proof"].get("edges")
                    radius=[] if not isinstance(edges,dict) else edges.get("radius_squared",[])
                    route="table" if len(radius)==2 and radius[0]!=radius[1] else "exact-radius" if radius else "guards"
                    if grade=="OPEN":
                        fallback=campaign.independent_reference(q)
                        if not campaign.verify_reference(q,fallback):
                            raise ValueError("fallback readback failed")
                        grade=fallback["grade"]
                        route="fallback"
            work.append({"query":ident,"grade":grade,"producer_s":mid-t,"readback_s":perf_counter()-mid,
                         "route":route,"repeat":ident in seen})
            seen.add(ident)
        lines.append({"batch":name,"wall_s":perf_counter()-t0,"cpu_s":process_time()-c0,
                      "decision":dict(Counter(row["grade"] for row in work)),
                      "routes":dict(Counter(row["route"] for row in work)),"samples":work})
    return {"startup_s":setup,"preparation_s":prepare_s,"preparation":preparation,
            "peak_rss_platform_units":getrusage(RUSAGE_SELF).ru_maxrss,"batches":lines}


def assessment(runs):
    out={}
    conflicts=0
    for repeat in runs:
        baseline=repeat["measurements"]["reference"]["batches"]
        for mode in MODES[1:]:
            target=repeat["measurements"][mode]["batches"]
            for left,right in zip(baseline,target,strict=True):
                for a,b in zip(left["samples"],right["samples"],strict=True):
                    if a["query"]!=b["query"]:
                        raise ValueError("benchmark changed its paired physical query")
                    if {a["grade"],b["grade"]}=={"YES","NO"}:
                        conflicts+=1
    for mode in MODES:
        values=[r["measurements"][mode] for r in runs]
        setup=median(v["startup_s"]+v["preparation_s"] for v in values)
        means=[]
        for trial in values:
            first=[s for b in trial["batches"][:4] for s in b["samples"]]
            means.append(sum(v["producer_s"]+v["readback_s"] for v in first)/len(first))
        out[mode]={"setup_s":setup,"first_visit_s":median(means),
                   "median_total_s":median(v["startup_s"]+v["preparation_s"]+sum(
                     sum(s["producer_s"]+s["readback_s"] for s in b["samples"]) for b in v["batches"]) for v in values),
                   "p95_query_s":median(sorted(s["producer_s"]+s["readback_s"] for b in v["batches"]
                       for s in b["samples"])[int(.95*sum(len(b["samples"]) for b in v["batches"]))] for v in values)}
    direct,table=(out[k] for k in ("direct","table"))
    extra=table["setup_s"]-direct["setup_s"]
    saving=direct["first_visit_s"]-table["first_visit_s"]
    out["break_even_first_visits"]=ceil(extra/saving) if extra>0 and saving>0 else None
    out["decisive_conflicts"]=conflicts
    out["full_mesh_query_stream"]="separate mesh builder operates on meridian boundary ordinates"
    return out


def run(destination,context):
    batches=freeze(context)
    write(destination/"physical.json",seal({"seeds":list(SEEDS),"batches":batches}))
    repetitions=[]
    for turn in range(REPEATS):
        order=MODES[turn:]+MODES[:turn]
        facts={}
        for mode in order:
            with ProcessPoolExecutor(max_workers=1) as pool:
                facts[mode]=pool.submit(one,mode,context,batches).result()
        repetitions.append({"repetition":turn+1,"order":list(order),"measurements":facts})
    result=assessment(repetitions)
    write(destination/"benchmark.json",seal({"modes":list(MODES),"workers":1,"environment":environment(),
          "schedule":digest(batches),"raw":repetitions,"assessment":result,
          "dispatch":{"hybrid_prepare_after":TRAINED_THRESHOLD,
                      "training":"historical three-profile cold preparation and fresh stream"}}))
    return {"decision":"PARTIAL" if not result["decisive_conflicts"] else "REJECT",
            "summary":"Paired measured query service and preparation; mesher boundary evaluations tracked separately",
            "work":{"repetitions":REPEATS,"requests_per_mode":sum(len(rows) for _,rows in batches),
                    "conflicts":result["decisive_conflicts"]}}


def verify(destination,context):
    physical=reopen(read(destination/"physical.json"))
    result=reopen(read(destination/"benchmark.json"))
    if (physical["batches"]!=freeze(context) or result["schedule"]!=digest(physical["batches"])
            or len(result["raw"])!=REPEATS or result["modes"]!=list(MODES)
            or assessment(result["raw"])!=result["assessment"]):
        raise ValueError("detached or modified paired benchmark")
    return {"repetitions":REPEATS,"assessment":result["assessment"]}
