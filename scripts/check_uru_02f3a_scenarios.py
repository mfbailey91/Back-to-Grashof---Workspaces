#!/usr/bin/env python3
"""Replay the corrective contracts with physically isolated candidate inputs."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import time
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy

MAP = {"cells":768,"depth":7}
SCENARIOS = "uru.02f4a.scenario-candidates.v2"
INITIAL = {"rotation", "heading-obstruction", "union-refinement"}


def roster(rows, count):
    """Build a one-to-one join and reject omissions, surplus and duplicate IDs."""
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError(f"expected {count} physical records")
    by_id = {}
    for row in rows:
        key = row["id"]
        if not isinstance(key, str) or not key or key in by_id:
            raise ValueError("invalid or duplicate scenario ID")
        by_id[key] = row
    return by_id


def policy_for(kind):
    if kind == "union-refinement":
        return FullPolicy(auto_refine=False)
    if kind == "heading-obstruction":
        return FullPolicy(cells=24, use_family=False, use_obstructions=False,
                          use_probes=False, auto_refine=False)
    return FullPolicy()



def read(path):
    return json.loads(path.read_bytes())


def write(path, result):
    with path.open("xb") as output:
        output.write(encoded(result))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cell(map_record, display):
    """Inspect the known cardinal/regular ray in the rendered closed partition."""
    axis=max(range(3),key=lambda i:abs(display[i]))
    face=2*axis+(display[axis]<0)
    xy=[(v/abs(display[axis])+1)/2 for i,v in enumerate(display) if i!=axis]
    rows={r["path"]:r["state"] for r in map_record["certificate"]["leaves"] if r["face"]==face}
    name=""
    for _ in range(12):
        if name in rows:
            return rows[name]
        a,b=[int(v>.5) for v in xy]
        name+=str(a+2*b)
        xy=[2*xy[0]-a,2*xy[1]-b]
    raise ValueError("ray cube cell is missing")


def strip(request):
    return {key:value for key,value in request.items() if key!="heading"}


def run(row):
    kind,raw=row["scenario"],row["request"]
    binary64=kind!="rotation"
    position=strip(raw)
    policy=policy_for(kind)
    engine=Pointwise(policy)
    start=time.perf_counter()
    initial=None
    first_circle=None
    if kind=="circle_first":
        authored,q=engine.problem(position,binary64)
        effective=engine.effective(q,engine.position_packet(authored))
        first_circle=circle(q,row["azimuth"],effective)
        if not verify_circle(q,row["azimuth"],first_circle,effective):
            raise ValueError("circle-first packet did not reopen")
    if kind in INITIAL:
        initial,_=engine.point(position,binary64)
        reopen_point(position,initial,binary64=binary64)
    active,_=engine.point(raw,binary64)
    reopen_point(raw,active,binary64=binary64)
    extra={}
    checks={
        "position":active["position_evidence"]["strict_status"],
        "effective_full":active["full_pointing"]["strict_status"],
    }
    if active["heading"] is not None:
        checks["heading"]=active["heading"]["strict_status"]
    if kind=="branch-inspection":
        signed=engine.map(position,binary64,row["branch"],MAP)
        union=engine.map(position,binary64,"union",MAP)
        proof=signed["projection"]
        assert proof["status"]=="READY"
        witnesses=[active["heading"]["witness"],*active["heading"]["alternatives"]]
        sign=1 if row["branch"]=="positive" else -1
        w=next((w for w in witnesses if w and w["elbow_sign"]==sign),None)
        found=cell(signed,active["heading"]["normalized"])
        checks.update(heading_elbow=row["branch"] if w else None,branch_admits_selected=bool(w) and found!="EXCLUDED",
                      all_elbows_one_sign=proof["entire_elbow_domain"],full_after_union_map=union["status"])
        if proof["entire_elbow_domain"] and signed["status"]!=union["status"]:
            raise ValueError("an equivalent signed view changed the union grade")
        extra.update(signed=signed,union=union,witness=w,selected_cell=found)
    if kind in {"union-refinement","heading-obstruction"}:
        if kind=="union-refinement":
            if initial["base_full"]["strict_status"]!="OPEN":
                raise ValueError("test did not establish an OPEN clean base with auto refinement off")
            extra["union_map"]=engine.map(position,binary64,"union",MAP)
            checked,_=engine.point(raw,binary64)
            reopen_point(raw,checked,binary64=binary64)
            checks["effective_full"]=checked["full_pointing"]["strict_status"]
            checks["position"]=checked["position_evidence"]["strict_status"]
            extra["before_map"]=active
            active=checked
            auto,_=Pointwise().point(position,binary64)
            extra["automatic"]=auto
        else:
            assert initial["base_full"]["strict_status"]=="OPEN"
        cleared,_=engine.point(position,binary64)
        assert cleared["heading"] is None
        checks["after_clear"]=cleared["full_pointing"]["strict_status"]
        cold=Pointwise(policy)
        cold.import_evidence(position,binary64,cleared["effective_full"])
        restored,_=cold.point(position,binary64)
        reopen_point(position,restored,binary64=binary64)
        assert restored["heading"] is None
        checks["after_reimport"]=restored["full_pointing"]["strict_status"]
        extra.update(cleared=cleared,restored=restored)
    if kind in {"pin_first","circle_first"}:
        authored,q=engine.problem(position,binary64)
        effective=engine.effective(q,engine.position_packet(authored))
        result=circle(q,row["azimuth"],effective)
        if not verify_circle(q,row["azimuth"],result,effective):
            raise ValueError("circle packet did not reopen")
        if first_circle is not None and encoded(first_circle)!=encoded(result):
            raise ValueError("circle changed with request order")
        checks.update(circle=result["strict_status"],trace=result["trace_status"])
        extra["circle"]=result
        if first_circle is not None:
            extra["before_point_circle"]=first_circle
    if kind=="inner-lock":
        opposite={**position,"heading":[-v for v in raw["heading"]]}
        other,_=engine.point(opposite,binary64)
        reopen_point(opposite,other,binary64=binary64)
        checks["opposite_heading"]=other["heading"]["strict_status"]
        extra["opposite"]=other
    if kind=="rotation":
        checks["clean_full"]=initial["base_full"]["strict_status"]
    return {"id":row["id"], "case":row, "binary64":binary64, "checks":checks,
            "record":active, "initial":initial, "additional":extra,
            "seconds":time.perf_counter()-start}



def _reopen_map(q, record, branch):
    from grashof_workspace.pointing_families.uru_02f3.evidence import verify_map

    if (record["branch"] != branch or
            record["certificate"]["policy"] != {**MAP, "mode": "map"} or
            not verify_map(q, record)):
        raise ValueError("scenario map proof, branch or policy did not reopen")
    return record


def _contains_claim(record, kind, proof):
    return any(
        claim["kind"] == kind and encoded(claim["proof"]) == encoded(proof)
        for claim in record["effective_full"]["claims"]
    )


def read_receipts(row, candidate):
    """Reconstruct every graded observation from the supplied proof bytes."""
    if encoded(row) != encoded(candidate["case"]):
        raise ValueError("candidate substituted the pinned physical case or actions")
    if set(candidate) != {"id", "case", "binary64", "checks", "record", "initial", "additional", "seconds"}:
        raise ValueError("unexpected scenario receipt fields")
    kind, raw = row["scenario"], row["request"]
    binary64 = kind != "rotation"
    if candidate["binary64"] is not binary64:
        raise ValueError("candidate changed numeric convention")
    position = strip(raw)
    _, q = Pointwise.problem(position, binary64)
    policy = policy_for(kind)

    def check(request, answer, use_policy=policy):
        checked = reopen_point(request, answer, binary64=binary64)
        if checked["base_full"]["policy"] != asdict(use_policy):
            raise ValueError("scenario receipt changed full-pointing policy")
        return checked

    active=check(raw,candidate["record"])
    initial=candidate["initial"]
    if kind in INITIAL:
        initial=check(position,initial)
        if initial["effective_full"]["claims"]:
            raise ValueError("initial scenario state was not clean")
        if kind != "rotation" and initial["base_full"]["strict_status"] != "OPEN":
            raise ValueError("weak initial sphere did not remain OPEN")
    elif initial is not None:
        raise ValueError("unexpected initial scenario receipt")

    actual={
        "position":active["position_evidence"]["strict_status"],
        "effective_full":active["full_pointing"]["strict_status"],
    }
    if active["heading"] is not None:
        actual["heading"]=active["heading"]["strict_status"]
    extra=candidate["additional"]
    inventories={
        "branch-inspection":{"signed","union","witness","selected_cell"},
        "union-refinement":{"union_map","before_map","automatic","cleared","restored"},
        "heading-obstruction":{"cleared","restored"},
        "pin_first":{"circle"},
        "circle_first":{"circle","before_point_circle"},
        "inner-lock":{"opposite"},
    }
    if set(extra) != inventories.get(kind,set()):
        raise ValueError("missing or substituted intermediate scenario receipt")

    if kind == "branch-inspection":
        signed=_reopen_map(q,extra["signed"],row["branch"])
        union=_reopen_map(q,extra["union"],"union")
        proof=signed["projection"]
        if proof["status"] != "READY":
            raise ValueError("required signed scope is unavailable")
        selected=active["heading"]
        sign=1 if row["branch"]=="positive" else -1
        offered=[selected["witness"],*selected["alternatives"]]
        w=next((w for w in offered if w and w["elbow_sign"]==sign),None)
        found=cell(signed,selected["normalized"])
        if encoded(extra["witness"]) != encoded(w) or extra["selected_cell"] != found:
            raise ValueError("displayed signed witness or face differs from its proof")
        if proof["entire_elbow_domain"] and signed["status"] != union["status"]:
            raise ValueError("equivalent signed scope changed the union grade")
        actual.update(heading_elbow=row["branch"] if w else None,
                      branch_admits_selected=bool(w) and found!="EXCLUDED",
                      all_elbows_one_sign=proof["entire_elbow_domain"],
                      full_after_union_map=union["status"])
    if kind in {"union-refinement","heading-obstruction"}:
        if kind=="union-refinement":
            before=check(raw,extra["before_map"])
            union=_reopen_map(q,extra["union_map"],"union")
            check(position,extra["automatic"],FullPolicy())
            if (before["full_pointing"]["strict_status"] != "OPEN" or
                    not _contains_claim(active,"union-map",union)):
                raise ValueError("union receipt did not refine the clean scenario")
        else:
            proof=active["heading"]["checked_heading"]
            if not _contains_claim(active,"selected",proof):
                raise ValueError("blocked ray is absent from effective sphere")
        cleared=check(position,extra["cleared"])
        restored=check(position,extra["restored"])
        for checked in (cleared,restored):
            if encoded(checked["effective_full"]) != encoded(active["effective_full"]):
                raise ValueError("clear or cold replay changed the effective sphere proof")
        actual.update(after_clear=cleared["full_pointing"]["strict_status"],
                      after_reimport=restored["full_pointing"]["strict_status"])
    if kind in {"pin_first","circle_first"}:
        record=extra["circle"]
        if not verify_circle(q,row["azimuth"],record,active["effective_full"]):
            raise ValueError("ordered circle did not reopen")
        if kind=="circle_first" and encoded(extra["before_point_circle"]) != encoded(record):
            raise ValueError("circle changed across the point query")
        actual.update(circle=record["strict_status"],trace=record["trace_status"])
    if kind=="inner-lock":
        opposite={**position,"heading":[-v for v in raw["heading"]]}
        actual["opposite_heading"]=check(opposite,extra["opposite"])["heading"]["strict_status"]
    if kind=="rotation":
        actual["clean_full"]=initial["base_full"]["strict_status"]
    if actual != candidate["checks"]:
        raise ValueError("declared scenario grades differ from the reopened evidence")
    return actual


def solve(args):
    rows=read(args.inputs)
    roster(rows,43)
    args.output.mkdir()
    candidates=[]
    for row in rows:
        try:
            candidates.append(run(row))
        except (ArithmeticError, AssertionError, AttributeError, KeyError, TypeError, ValueError) as problem:
            candidates.append({"id":row["id"],"error":str(problem),"checks":{}})
    path=args.output/"candidates.json"
    write(path,candidates)
    write(args.output/"seal.json",{"schema":SCENARIOS,
          "requests":sha(args.inputs),"candidates":sha(path),"rows":43})


def read_score_inventory(args):
    base=args.candidates
    seal=read(base/"seal.json")
    rows=read(base/"candidates.json")
    expected=read(args.expected)
    physical=roster(read(args.inputs),43)
    joined=roster(rows,43)
    if seal != {"schema":SCENARIOS,"requests":sha(args.inputs),
                "candidates":sha(base/"candidates.json"),"rows":43}:
        raise ValueError("scenario evidence inventory or seal changed")
    if physical.keys() != joined.keys() or physical.keys() != expected.keys():
        raise ValueError("scenario receipt, grading and input rosters do not form a one-to-one join")
    return physical, joined, expected


def score_row(row, candidate, checks):
    id_=row["id"]
    try:
        actual=read_receipts(row,candidate)
        failures={k:[v,actual.get(k)] for k,v in checks.items() if actual.get(k)!=v}
        return {"id":id_,"actual":actual,"expected":checks,"failures":failures}
    except (ArithmeticError, AssertionError, AttributeError, KeyError, TypeError, ValueError) as problem:
        return {"id":id_,"actual":{},"expected":checks,"failures":{},"error":str(problem)}


def score(args):
    physical, joined, expected=read_score_inventory(args)
    result=[score_row(row,joined[id_],expected[id_]["checks"]) for id_,row in physical.items()]
    failed=[r["id"] for r in result if r["failures"] or "error" in r]
    summary={"gate":"HELD" if failed else "PASS","rows":len(result),"failed":failed,"results":result}
    write(args.output,summary)
    print(summary["gate"],len(result),failed)
    if failed:
        raise SystemExit(1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    groups=p.add_subparsers(dest="command",required=True)
    for name,options in (("solve",("inputs","output")),("score",("inputs","expected","candidates","output"))):
        g=groups.add_parser(name)
        for option in options:
            g.add_argument("--"+option,type=Path,required=True)
    args=p.parse_args()
    (solve if args.command=="solve" else score)(args)
