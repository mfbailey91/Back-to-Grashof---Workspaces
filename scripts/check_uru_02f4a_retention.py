#!/usr/bin/env python3
"""Exercise evidence retention across bounded imports, policy changes and cold state."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from unittest.mock import patch

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3 import evidence
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.directions import heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, verify_full
from serve_uru_02f4 import AtlasPointwise

WEAK = FullPolicy(cells=24, use_family=False, use_obstructions=False,
                  use_probes=False, auto_refine=False)
NARROW = {"abc":[1,1,.25],"p":["517/500",0,0],
          "stops":[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def readback(value):
    return json.loads(encoded(value))


def authored(row):
    return {key:value for key,value in row.items() if key != "heading"}


def claims(engine, row, rays):
    _, q = engine.problem(row, True)
    return [{"kind":"selected","proof":heading(q, ray)} for ray in rays]


def bundle(engine, row, items):
    normalized, q = engine.problem(row, True)
    return evidence.merge(q, engine.full_record(q), engine.position_packet(normalized), items)


def trace(packet):
    return {
        "grade":packet["strict_status"],
        "base_grade":packet["base"]["strict_status"],
        "base_id":packet["base_calculation_id"],
        "effective_id":packet["calculation_id"],
        "claims":len(packet["claims"]),
        "claim_ids":[digest(claim) for claim in packet["claims"]],
    }


def clear(engine, row):
    record, _ = engine.point(row,True)
    checked = reopen_point(row,readback(record),binary64=True)
    require(checked["heading"] is None,"cleared selection unexpectedly carries a pose")
    return checked


def test_obstruction_and_orders(r):
    raw = r["request"]
    bare = authored(raw)
    source = Pointwise(WEAK)
    initial = clear(source,bare)["effective_full"]
    record = source.point(raw,True)[0]
    strong = record["effective_full"]
    weak_claims = claims(source,bare,([0,i,100] for i in range(24)))
    weak = bundle(source,bare,weak_claims)
    require([initial["strict_status"],strong["strict_status"],weak["strict_status"]]
            == ["OPEN","NO","OPEN"],"required OPEN, excluded ray and weak controls changed")
    missing = next(c for c in strong["claims"] if c["proof"]["strict_status"]=="NO")
    all_distinct = [missing,*weak_claims]
    progress = []
    groups = [
        ("strong-then-weak",[[missing],weak_claims]),
        ("weak-then-strong",[weak_claims,[missing]]),
        ("23-24-25",[all_distinct[:23],all_distinct[23:24],all_distinct[24:]]),
        ("reversed-regrouped-duplicates",[
            [*weak_claims[12:],weak_claims[-1]],
            [missing,*reversed(weak_claims[:12]),weak_claims[1]],
        ]),
    ]
    terminal=[]
    for label,batches in groups:
        engine=Pointwise(WEAK)
        seen=set()
        steps=[]
        for supplied in batches:
            seen.update(digest(item) for item in supplied)
            packet=bundle(source,bare,supplied)
            result=engine.import_evidence(bare,True,readback(packet))
            steps.append({**trace(result),"incoming":len(supplied),"packet_unique":len(packet["claims"]),
                          "cumulative_unique":len(seen)})
        after=clear(engine,bare)["effective_full"]
        restored=Pointwise(WEAK).import_evidence(bare,True,readback(after))
        require(encoded(after)==encoded(restored),"cold import changed canonical retained evidence")
        require(restored["strict_status"]=="NO","an obstruction was dropped")
        terminal.append(after)
        progress.append({"sequence":label,"steps":steps,"after_clear":trace(after),"cold":trace(restored)})
    require(len({encoded(packet) for packet in terminal})==1,"batching or permutation changed canonical evidence")
    return bare, initial, strong, weak, terminal[0], progress


def test_resealed_discard(bare, weak, retained):
    engine=Pointwise(WEAK)
    source=copy.deepcopy(weak)
    engine.import_evidence(bare,True,readback(retained))
    prior=clear(engine,bare)["effective_full"]
    retained_ids={digest(item) for item in prior["claims"]}
    index=next(i for i,item in enumerate(source["claims"]) if digest(item) not in retained_ids)
    before=source["claims"][index]
    original_id=digest(before)
    ceiling=max(digest(item) for item in prior["claims"] if item["proof"]["strict_status"]==before["proof"]["strict_status"])
    for attempt in range(256):
        candidate=copy.deepcopy(before)
        candidate["proof"]["physical_id"]=digest(("wrong parent",attempt))
        if digest(candidate)>ceiling:
            break
    else:
        raise ValueError("failed to construct a rejected mutation outside the retained rank")
    source["claims"][index]=candidate
    source["claims"].sort(key=digest)
    base=source["base"]
    source["calculation_id"]=digest((source["schema"],source["physical_id"],base["calculation_id"],
          base["sha256"],source["position"]["record"]["evidence_hash"],[digest(c) for c in source["claims"]]))
    body={k:v for k,v in source.items() if k not in {"sha256","calculation_id"}}
    source["sha256"]=digest((body,source["calculation_id"]))
    try:
        engine.import_evidence(bare,True,readback(source))
    except ValueError as exc:
        after=clear(engine,bare)["effective_full"]
        require(encoded(after)==encoded(prior),"rejected import mutated the active evidence")
        return {"stage":"semantic validation with recomputed calculation ID and packet seal",
                "incoming":len(source["claims"]),"rejected":1,"rejected_reason":str(exc),
                "discarded_authentic_claim":original_id,"malformed_claim":digest(candidate),
                "before":trace(prior),"after":trace(after)}
    raise ValueError("resealed malformed candidate outside retained rank was accepted")


def test_cross_policy(bare, weak):
    producer=Pointwise()
    strong=clear(producer,bare)["effective_full"]
    before=clear(Pointwise(WEAK),bare)["effective_full"]
    require(strong["base"]["strict_status"]=="NO" and before["base"]["strict_status"]=="OPEN",
            "cross-policy base control lacks an independent decisive proof")
    traces=[]
    for batch in ((strong,weak),(weak,strong)):
        reader=Pointwise(WEAK)
        for incoming in batch:
            reader.import_evidence(bare,True,readback(incoming))
        packet=clear(reader,bare)["effective_full"]
        require(packet["base_calculation_id"]==before["base_calculation_id"],"foreign base became the clean base")
        require(packet["strict_status"]=="NO" and any(
            claim["kind"]=="full" and claim["proof"]["calculation_id"]==strong["base_calculation_id"]
            for claim in packet["claims"]),"cross-policy independent contribution was dropped")
        restored=Pointwise(WEAK).import_evidence(bare,True,readback(packet))
        require(encoded(packet)==encoded(restored),"cross-policy readback changed contributors")
        traces.append(trace(packet))
    require(traces[0]==traces[1],"cross-policy order changed effective evidence")
    return {"producer":trace(strong),"initial":trace(before),"both_orders":traces}



def test_production_and_stale_query(bare, strong, weak):
    records=[]
    for order in ((strong,weak),(weak,strong)):
        engine=Pointwise()
        initial=clear(engine,bare)["effective_full"]
        updates=[trace(engine.import_evidence(bare,True,readback(packet))) for packet in order]
        result=clear(engine,bare)["effective_full"]
        require(initial["base"]["strict_status"]==result["strict_status"]=="NO",
                "production policy did not retain independently valid NO")
        changed=copy.deepcopy(bare)
        changed["stops"][0][0]+=1
        try:
            engine.import_evidence(changed,True,readback(result))
        except ValueError as exc:
            require(encoded(clear(engine,bare)["effective_full"])==encoded(result),
                    "a stale physical receipt mutated the valid query")
            records.append({"updates":updates,"final":trace(result),"stale_query_rejection":str(exc)})
        else:
            raise ValueError("same-tip receipt crossed different calibrated stop domains")
    require(records[0]["final"]==records[1]["final"],"production import order changed the retained sphere")
    return records

def test_conflict_fixture(bare, strong):
    engine=Pointwise(WEAK)
    _, q=engine.problem(bare,True)
    counterfactual={**strong["base"],"status":"YES","strict_status":"YES","certificate":None}
    require(not verify_full(q,counterfactual),"real validator accepted the counterfactual packet")
    artificial={"kind":"full","proof":counterfactual}
    real=strong["claims"][0]
    fake_bytes=encoded(counterfactual)
    def fixture(query, packet):
        return encoded(packet)==fake_bytes or verify_full(query,packet)
    packets=[]
    with patch.object(evidence,"verify_full",fixture):
        for order in ((real,artificial),(artificial,real)):
            packet=bundle(engine,bare,order)
            require(packet["strict_status"]=="CONFLICT","independently admitted opposite facts were hidden")
            require(evidence.verify_effective(q,readback(packet)),"conflict fixture did not reopen")
            packets.append(packet)
    require(len({encoded(p) for p in packets})==1,"conflicting evidence depends on order")
    require(not evidence.verify_effective(q,packets[0]),"fixture packet escaped into the real reader")
    return {"test_double_only":True,"contradictory_fixture":trace(packets[0]),
            "rejected_by_real_validator":True}


def test_spatial_duplicate():
    source=AtlasPointwise(WEAK)
    _,q=source.problem(NARROW,True)
    first=clear(source,NARROW)["effective_full"]
    packet=bundle(source,NARROW,[
        *source.derived_claims(q),*claims(source,NARROW,([0,i,100] for i in range(23)))
    ])
    imported=source.import_evidence(NARROW,True,readback(packet))
    second=clear(source,NARROW)["effective_full"]
    require(packet["strict_status"]=="YES" and first["strict_status"]=="YES","spatial base lost proof")
    require(encoded(imported)==encoded(second)==encoded(packet),"duplicate derived packet consumed capacity")
    require(len(packet["claims"])==24 and sum(item["kind"]=="spatial" for item in packet["claims"])==1,
            "unexpected deduplicated spatial packet inventory")
    return {"incoming":24,"joint_with_derived":25,"first":trace(first),"imported":trace(imported),
            "next_query":trace(second)}


def test_position_support(r):
    raw=r["request"]
    bare=authored(raw)
    engine=Pointwise(WEAK)
    active=engine.point(raw,True)[0]
    require(active["heading"]["strict_status"]=="YES" and active["heading"]["witness"] is not None,
            "position support is not a checked legal heading")
    cleared=clear(engine,bare)
    packet=cleared["effective_full"]
    require(cleared["position_evidence"]["strict_status"]=="YES" and packet["strict_status"]!="YES",
            "clearing lost the independently verified position or promoted one ray")
    cold=Pointwise(WEAK)
    cold.import_evidence(bare,True,readback(packet))
    restored=clear(cold,bare)
    require(encoded(cleared)==encoded(restored),"selected support did not survive in a cold reader")
    return {"heading":"YES","witness_id":active["heading"]["witness"]["witness_id"],
            "initial_position_grade":active["checked_position"]["strict_status"],
            "cleared_position":cleared["position_evidence"],"cold":trace(restored["effective_full"])}


def test_union_refinement(r):
    bare=authored(r["request"])
    engine=Pointwise(FullPolicy(auto_refine=False))
    before=clear(engine,bare)["effective_full"]
    mapped=engine.map(bare,True,"union",{"cells":768,"depth":7})
    after=clear(engine,bare)["effective_full"]
    require(before["base"]["strict_status"]=="OPEN" and mapped["status"]=="YES"
            and after["strict_status"]=="YES" and after["base"]["strict_status"]=="OPEN",
            "an effective cover failed to preserve the clean OPEN base")
    require(before["base_calculation_id"]==after["base_calculation_id"],"union changed clean identity")
    return {"before":trace(before),"after":trace(after),"map":mapped["certificate"]["sha256"]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    inputs={row["id"]:row for row in json.loads(args.requests.read_bytes())}
    bare, initial, strong, weak, retained, progress=test_obstruction_and_orders(inputs["R009"])
    result={"grade":"PASS","initial":trace(initial),"A2.1_and_A2.3":progress,
            "cross_policy":test_cross_policy(bare,weak),
            "production_and_stale_query":test_production_and_stale_query(bare,strong,weak),
            "A2.2":test_spatial_duplicate(),
            "A2.4":test_resealed_discard(bare,weak,retained),
            "A2.5":test_conflict_fixture(bare,strong),
            "A2.6":{"positions":{key:test_position_support(inputs[key]) for key in ("R003","R004")},
                    "union":{key:test_union_refinement(inputs[key]) for key in ("R007","R008")}}}
    with args.output.open("xb") as stream:
        stream.write(encoded(result))
    print("Passed retained evidence, bounded update, and clean replay challenge sequences.")


if __name__=="__main__":
    main()
