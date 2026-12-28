"""Physical-only transfer prediction and independent holdout comparison."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from itertools import product
from math import cos, radians, sin, sqrt
import random
from types import SimpleNamespace

from ..uru_02f.request import digest, encoded
from ..uru_02f1.request import physical_input
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5e.registry import legal, make_profile, physical_id, read_registry, stop_components
from ..uru_02f5f import baseline as io, campaign, domain, scope, verify_domain
from ..uru_02f5f1 import point, verify_point
from ..uru_02g_atlas.run_state import read, reopen, seal, write

SCALE=Q(7,5)
SEED=23122026


def query(physical,tip):
    reduced=five_axis(physical)
    return physical_input({**reduced,"p":list(map(str,map(Q,tip)))})


def lengths(physical):
    return tuple(map(Q,physical["abc"]))


def law(physical,base):
    if physical_id(physical)==physical_id(base):
        return "identity",Q(1)
    a,b,c=lengths(base)
    p,q,r=lengths(physical)
    same=make_profile((p,q,r),base["stops_deg"])
    if physical_id(same)==physical_id(physical) and (p/a,q/b,r/c)==(SCALE,)*3:
        return "exact-similarity",SCALE
    # Under baseline guards both positive-sheet shoulders lie within ±156 degrees.
    # The common vetoes and wrist certificate keep the same physical evidence.
    if (p,q,r)==(a,b,c):
        shifted=make_profile((a,b,c),base["stops_deg"])
        shifted["stops_deg"][1]=physical["stops_deg"][1]
        if (physical_id(shifted)==physical_id(physical)
            and any(Q(lo)<=-156 and Q(hi)>=156 for lo,hi in stop_components(physical["stops_deg"][1]))):
            return "positive-sheet-shoulder-containment",Q(1)
    return "ordered-geometry-or-stop-guard",None


def draw(bases):
    rng=random.Random(SEED)
    output={}
    for arm,physical in sorted(bases.items()):
        a,b,c=map(float,lengths(physical))
        yaw=sin(radians(13))
        slope=cos(radians(13))
        high=sqrt(a*a+b*b-a*b)-c
        points=[]
        for sx,sy,sz,side,kind in product((-1,1),(-1,1),(-1,1),(-1,1),
                                            ("yaw","outer","inner","interior")):
            x=c/yaw+(high-c/yaw)*rng.uniform(.21,.61)
            wiggle=10**-rng.choice((3,4,5))
            limit=(x*yaw-c)/slope
            y=limit*rng.uniform(.2,.68)
            z=sqrt(max(.03,high*high-x*x-y*y))*rng.uniform(.18,.73)
            if kind=="yaw":
                y=limit+side*wiggle
            elif kind=="outer":
                z=sqrt(max(.03,high*high-x*x-y*y))+side*wiggle
            elif kind=="inner":
                m=sqrt(a*a+b*b+2*a*b*cos(radians(175)))+c
                if m>x:
                    z=sqrt(max(.008,m*m-x*x-y*y))+side*wiggle
                else:
                    z+=side*wiggle
            point_=[str(Q(round(v*10**9),10**9)) for v in (sx*x,sy*y,sz*z)]
            points.append({"tip":point_,"kind":kind,"side":side,"signs":[sx,sy,sz]})
        if len({tuple(row["tip"]) for row in points})!=64:
            raise ValueError("physical holdout draw repeated a tip")
        output[arm]=points
    return output


def state(registry,topology):
    rows=read_registry(registry)["members"]
    bases={item["arm"]:item["physical"] for item in rows
           if item["arm"] in ("02","06","10") and item["profile"]=="narrow"}
    catalog=scope.load_registry(registry)
    top={arm:row["cover"] for arm,row in read(topology)["profiles"].items()}
    return bases,catalog,top


def predict(job,context):
    bases,catalog,top=context
    base=bases[job["arm"]]
    physical,tip=job["physical"],list(map(Q,job["tip"]))
    method,factor=law(physical,base)
    if factor is None or (method=="positive-sheet-shoulder-containment" and tip[0]<=0):
        reason="ordered-geometry-or-stop-guard" if factor is None else "asymmetric-negative-band-unproved"
        return {"method":method,"grade":"OPEN","guard":reason,"proof":None}
    q=scope.request(base,[v/factor for v in tip],registry=catalog)
    if method=="positive-sheet-shoulder-containment":
        proof=domain.produce(q)
        if not verify_domain.verify(q,proof):
            raise ValueError("independent common guard refused original positive sheet")
    else:
        proof=point.classify(q,topology=top[job["arm"]])
        if not verify_point.verify(q,proof,topology=top[job["arm"]]):
            raise ValueError("independent point reader refused normalized result")
    return {"method":method,"grade":proof["grade"],"guard":proof["reason"],
            "scale":str(factor),"base_request":q.query_id,"proof":proof}


def read_prediction(job,prediction,context):
    base,catalog,top=context
    baseline=base[job["arm"]]
    physical,tip=job["physical"],tuple(map(Q,job["tip"]))
    method,factor=law(physical,baseline)
    if prediction["method"]!=method:
        return False
    if factor is None or (method=="positive-sheet-shoulder-containment" and tip[0]<=0):
        return prediction["grade"]=="OPEN" and prediction["proof"] is None
    p=prediction["proof"]
    q=scope.request(baseline,[v/factor for v in tip],registry=catalog)
    if prediction["base_request"]!=q.query_id or Q(prediction["scale"])!=factor or p["grade"]!=prediction["grade"]:
        return False
    return (verify_domain.verify(q,p) if method=="positive-sheet-shoulder-containment"
            else verify_point.verify(q,p,topology=top[job["arm"]]))


def independent(job):
    q=query(job["physical"],job["tip"])
    packet=campaign.independent_reference(SimpleNamespace(q=q,reason=None))
    if not campaign.verify_reference(SimpleNamespace(q=q),packet):
        raise ValueError("independent transfer packet failed")
    return packet


_STATE=None

def init(registry,topology):
    global _STATE
    _STATE=state(registry,topology)

def make_prediction(job):
    return {"request":job["request"],"analytical":predict(job,_STATE)}


def reference_row(job):
    return {"request":job["request"],"reference":independent(job)}


def combine(jobs,candidates,references,context,*,verify=True):
    totals=Counter()
    rows=[]
    seen=set()
    for job,left,right in zip(jobs,candidates,references,strict=True):
        q=query(job["physical"],job["tip"])
        task=q.task_id("full-pointing")
        if task in seen or left["request"]!=right["request"] or task!=job["request"] or task!=right["request"]:
            raise ValueError("duplicate or orphan transfer request")
        seen.add(task)
        analytical,reference=left["analytical"],right["reference"]
        if verify and (not read_prediction(job,analytical,context) or
                       not campaign.verify_reference(SimpleNamespace(q=q),reference)):
            raise ValueError("invalid transfer evidence")
        a,r=analytical["grade"],reference["grade"]
        conflict={a,r}=={"YES","NO"}
        totals[job["test"],a,r]+=1
        rows.append({key:job[key] for key in ("profile","arm","test","physical_id","request","tip","kind","side","signs")}
                    | {"analytical":a,"reference":r,"first_guard":analytical["guard"],
                       "combined":"OPEN" if conflict else a if a!="OPEN" else r,"conflict":conflict})
    return rows,[[*k,v] for k,v in sorted(totals.items())]


def run(destination,context):
    frozen=read(context["kit"]/"contracts/holdouts.json")
    registry=context["release5e"]/"prepared/registry.json"
    topology=context["release5f"]/"topology/topology_package.json"
    once=state(registry,topology)
    bases,_,_=once
    drawn=draw(bases)
    jobs=[]
    for item in frozen:
        if physical_id(item["physical"])!=item["physical_id"]:
            raise ValueError("held out physical input changed")
        for drawn_tip in drawn[item["arm"]]:
            p=(str(Q(v)*(SCALE if item["test"]=="scale" else 1)) for v in drawn_tip["tip"])
            row={**item,**drawn_tip,"tip":list(p)}
            row["request"]=query(row["physical"],row["tip"]).task_id("full-pointing")
            jobs.append(row)
    write(destination/"physical.json",seal({"seed":SEED,"profiles":len(frozen),"rows":jobs}))
    with ProcessPoolExecutor(max_workers=context["workers"],initializer=init,initargs=(registry,topology)) as pool:
        candidates=destination/"candidate.jsonl.gz"
        references=destination/"reference.jsonl.gz"
        io.write_stream(candidates,pool.map(make_prediction,jobs,chunksize=4))
        io.write_stream(references,pool.map(reference_row,jobs,chunksize=4))
    rows,counts=combine(jobs,io.read_stream(candidates),io.read_stream(references),once)
    write(destination/"summary.json",seal({"total":len(rows),"analytical_reference":counts,
            "conflicts":sum(r["conflict"] for r in rows),"rows":rows,
            "similarity":{"length":"7/5","area":"49/25","volume":"343/125","topology":"same by homeomorphism"}}))
    return {"decision":"PARTIAL","summary":"Exact similarity transferred; changed lengths and negative asymmetric bands use verified point fallbacks",
            "work":{"profiles":len(frozen),"tips":len(rows),"conflicts":sum(r["conflict"] for r in rows)}}


def verify(destination,context):
    doc=reopen(read(destination/"physical.json"))
    summary=reopen(read(destination/"summary.json"))
    once=state(context["release5e"]/"prepared/registry.json",context["release5f"]/"topology/topology_package.json")
    expected=draw(once[0])
    frozen={r["profile"]:r for r in read(context["kit"]/"contracts/holdouts.json")}
    discovered={}
    for row in doc["rows"]:
        key=row["profile"]
        ref=frozen[key]
        if any(row[k]!=v for k,v in ref.items()):
            raise ValueError("transfer profile differs from frozen physical input")
        scale=SCALE if ref["test"]=="scale" else 1
        discovered.setdefault(key,[]).append({"tip":[str(Q(v)/scale) for v in row["tip"]],
                       **{k:row[k] for k in ("kind","side","signs")}})
    if set(discovered)!=set(frozen) or any(rows!=expected[frozen[k]["arm"]] for k,rows in discovered.items()):
        raise ValueError("holdout physical draw changed")
    result,counts=combine(doc["rows"],io.read_stream(destination/"candidate.jsonl.gz"),
                          io.read_stream(destination/"reference.jsonl.gz"),once)
    if result!=summary["rows"] or counts!=summary["analytical_reference"] or len(result)!=768:
        raise ValueError("transfer evidence populations differ")
    return {"tips":len(result),"conflicts":sum(row["conflict"] for row in result)}
