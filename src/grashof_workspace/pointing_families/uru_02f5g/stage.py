"""Deterministic exact physical campaigns and separately checked 5G decisions."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path

from ..uru_02f5f import baseline as io, topology as parent_top
from ..uru_02f5f.verify_topology import reopen as reopen_anchor,verify_witness
from . import domain,events,mixed,opening06,points,reader,roster,topology
from .scope import ARMS,BASE,admits,profile


SPLIT_STAGES={"anchor","one-axis","edge-limit"}


def relevant(id,row):
    return (row["stage"] in SPLIT_STAGES)==(id=="G1")


def jobs(id,frozen):
    for physical in frozen["sweep"]:
        if relevant(id,physical):
            for feature,side,tip in frozen["tips"][physical["arm"]]:
                yield physical["physical"],tip


def monotonic(rows,registered):
    physical={m["physical_id"]:admits(m["physical"]) for m in registered}
    by_tip={}
    for row in rows:
        m=physical[row["physical_id"]]
        by_tip.setdefault((m.lengths,tuple(row["tip"])),[]).append((m.half_ranges,row["combined"]))
    checked=0
    conflicts=[]
    for (lengths,tip),items in by_tip.items():
        for left,grade in items:
            if grade!="YES":
                continue
            for right,other in items:
                if all(x<=y for x,y in zip(left,right,strict=True)) and other in ("YES","NO"):
                    checked+=1
                    if other=="NO":
                        conflicts.append({"geometry":list(map(str,lengths)),"tip":list(tip),
                                          "yes_stops":list(map(str,left)),"no_stops":list(map(str,right))})
    return {"established_nested_pairs":checked,"conflicts":conflicts}


def overview(rows):
    counts={key:dict(Counter(row[key]["grade"] for row in rows)) for key in ("analytical","independent")}
    counts["combined"]=dict(Counter(row["combined"] for row in rows))
    counts["first_open_guards"]=dict(Counter(row["analytical"]["reason"] for row in rows if row["combined"]=="OPEN"))
    return counts


def scalar_rows(frozen):
    results=[]
    for row in frozen["events"]:
        m=admits(row["physical"])
        interval=events.value(m,row["event"])
        good=interval.lo>0 if row["side"]=="below" else interval.hi<0
        if not good or not reader.read_event(m,row["event"],row["side"]):
            raise ValueError("scalar margin did not survive both arithmetic routes")
        results.append({**row,"event_interval":interval.json(),
                        "theorem":events.meaning(row["event"],row["side"]),
                        "topology":"not inferred from scalar event",
                        "double_wrist_exclusion_checked":domain.wrist_cover(m)[0]})
    return roster.seal({"rows":results,"count":len(results)})


def anchor_tables():
    cases={}
    for arm,lengths in ARMS.items():
        physical=profile(lengths,BASE)
        cover=parent_top.produce(physical)
        result=reopen_anchor(physical,cover)
        wagers=parent_top.witnesses(physical)
        witnesses=wagers["witnesses"]
        for row in witnesses:
            verify_witness(physical,row)
        cases[arm]={"physical":physical,"cover":cover,"readback":result,"witnesses":witnesses}
    return cases


def topology_rows(frozen,parent=None,partitions=None,open06=None):
    parent=anchor_tables() if parent is None else parent
    m10=admits(profile(ARMS["10"],BASE))
    modes=(True,False,"positive-lower")
    if partitions is None:
        partitions=[]
        for mode in modes:
            part,count=topology.cover(m10,mode)
            partitions.append({"mode":mode,"partition":part,"visited":count,
                               "margin":None if part is None else topology.reopen(m10,part,mode)})
    for mode,row in zip(modes,partitions,strict=True):
        if row["mode"]!=mode:
            raise ValueError("unknown polar cover domain")
        if row["partition"] is not None and topology.reopen(m10,row["partition"],mode)!=row["margin"]:
            raise ValueError("optimistic polar cover margin")
    open06=opening06.packet() if open06 is None else opening06.packet(open06["covers"])
    result=[]
    for item in frozen["sweep"]+frozen["events"]:
        name=item["arm"]
        phys=item["physical"]
        m=admits(phys)
        S,U,V=m.half_ranges
        necessary=domain.dimensions(m.lengths)
        edges=mixed.guard(m)
        first_hold="variable signed or coupled failure bands not globally covered"
        grade,lower,upper,claim="PARTIAL",None,None,first_hold
        if m.half_ranges==BASE:
            exact=len(parent[name]["witnesses"])
            grade,lower,upper,claim="ACCEPT",exact,exact,"reopened exact 5F anchor"
        elif m.contains_anchor and name=="02":
            grade,lower,upper,claim="ACCEPT",2,2,"unchanged shell-and-wedge by two inclusions"
        elif m.contains_anchor and 180 in (S,U,V):
            tail=domain.floor(m)
            shoulder_separated=domain.disjoint_shoulders(m,tail.lo,necessary[1].hi)
            if domain.wrist_cover(m)[0] and shoulder_separated:
                grade,lower,upper,claim="ACCEPT",2,2,"closed full turn eliminates the shared branch obstruction"
            elif name=="06" and 180 in (U,V) and open06["passed"]:
                grade,lower,upper,claim="ACCEPT",2,2,"wrist failure patch empty and both-shoulder polar branches join beyond S=170 threshold"
        elif m.contains_anchor and all(stop<180 for stop in (S,U,V)) and name in ("06","10"):
            lo,hi=topology.barrier(m)
            if lo.lo>0 and hi.lo>0:
                lower=4
                if (name=="10" and edges["status"]=="analytic-edge-guards"
                        and all(p["partition"] is not None for p in partitions)):
                    grade,upper,claim="ACCEPT",4,"two separating graphs, connected central band, terminal polar domains"
                elif name=="06" and edges["status"]=="analytic-edge-guards" and open06["passed"]:
                    grade,upper,claim="ACCEPT",4,"uniform barriers and polar survival with a terminal central interval"
                else:
                    claim="two separating graphs and four retained witnesses. Component upper bound open"
        if lower is None and m.contains_anchor:
            lower=2
        result.append({"profile":item.get("profile",item.get("event")), "physical_id":m.identity,
                       "half_ranges":list(map(str,m.half_ranges)),"arm":name,"decision":grade,
                       "mixed_scope":edges,
                       "lower_component_count":lower,"upper_component_count":upper,"reason":claim})
    return roster.seal({"rows":result,"arm10_partitions":partitions,"arm06_opening_box":open06,"anchors":parent})


def _write(path,payload):
    io.write(path,payload)


def stage(stage_id,destination:Path,context:dict):
    kit=Path(context["kit"])
    workers=context["workers"]
    frozen=roster.freeze(kit)
    if stage_id in ("G1","G2"):
        _write(destination/"physical-roster.json",frozen)
        queue=list(jobs(stage_id,frozen))
        with ProcessPoolExecutor(max_workers=workers) as pool:
            io.write_stream(destination/"points.jsonl.gz",pool.map(points.solve,queue,chunksize=10))
        solved=list(io.read_stream(destination/"points.jsonl.gz"))
        summary=overview(solved)
        if stage_id=="G2":
            _write(destination/"event-proofs.json",scalar_rows(frozen))
            previous=Path(context["output"])/"stages/G1/points.jsonl.gz"
            if previous.is_file():
                solved.extend(io.read_stream(previous))
        nested=monotonic(solved,frozen["sweep"])
        _write(destination/"summary.json",roster.seal({"points":summary,"monotonicity":nested,
                                      "request_count":len(queue),"proofs_sha256":io.sha(destination/"points.jsonl.gz")}))
        decision=("REJECT" if nested["conflicts"] or summary["combined"].get("CONFLICT",0) else
                  "PARTIAL" if summary["combined"].get("OPEN",0) else "ACCEPT")
        return {"decision":decision,"summary":{"requests":len(queue),**summary,
                "event_brackets_verified":18 if stage_id=="G2" else 0,"nested":nested},"work":{"point_requests":len(queue)}}
    if stage_id=="G3":
        packet=topology_rows(frozen)
        _write(destination/"topology.json",packet)
        values=Counter(r["decision"] for r in packet["rows"])
        return {"decision":"PARTIAL" if values["PARTIAL"] else "ACCEPT",
                "summary":{"profiles":len(packet["rows"]),"decisions":dict(values),
                           "half_open_10_threshold_proved":all(v["partition"] is not None for v in packet["arm10_partitions"]),
                           "half_open_06_threshold_proved":packet["arm06_opening_box"]["passed"]},
                "work":{"parameter_partitions":sum(row["visited"] for row in packet["arm10_partitions"])+sum(len(s or "") for s in packet["arm06_opening_box"]["covers"].values())}}
    raise ValueError("unknown parameter study stage")


def verify_record(item):
    (physical,tip),row=item
    return points.verify(admits(physical),tuple(map(Q,tip)),row)


def verify(stage_id,destination,context):
    frozen=roster.freeze(Path(context["kit"]))
    if stage_id in ("G1","G2"):
        if io.read(destination/"physical-roster.json")!=frozen:
            return False
        solved=list(io.read_stream(destination/"points.jsonl.gz"))
        queue=list(jobs(stage_id,frozen))
        if len(solved)!=len(queue):
            return False
        with ProcessPoolExecutor(max_workers=context["workers"]) as pool:
            if not all(pool.map(verify_record,zip(queue,solved,strict=True),chunksize=32)):
                return False
        summary=overview(solved)
        if stage_id=="G2":
            if io.read(destination/"event-proofs.json")!=scalar_rows(frozen):
                return False
            previous=Path(context["output"])/"stages/G1/points.jsonl.gz"
            if previous.is_file():
                solved.extend(io.read_stream(previous))
        nested=monotonic(solved,frozen["sweep"])
        return io.read(destination/"summary.json")==roster.seal({"points":summary,"monotonicity":nested,
                      "request_count":len(queue),"proofs_sha256":io.sha(destination/"points.jsonl.gz")})
    packet=io.reopen(io.read(destination/"topology.json"))
    for arm,fact in packet["anchors"].items():
        source=profile(ARMS[arm],BASE)
        if fact["physical"]!=source or reopen_anchor(source,fact["cover"])!=fact["readback"]:
            return False
        for witness in fact["witnesses"]:
            verify_witness(source,witness)
        expected={"positive","negative-central"} if arm=="02" else {
                        "positive","negative-central","negative-upper","negative-lower"}
        if {r["band"] for r in fact["witnesses"]}!=expected or len(fact["witnesses"])!=len(expected):
            return False
    return packet==topology_rows(frozen,parent=packet["anchors"],partitions=packet["arm10_partitions"],
                                 open06=packet["arm06_opening_box"])
