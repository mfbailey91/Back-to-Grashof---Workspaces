#!/usr/bin/env python3
"""Independently read back the complete historical position inventory and its older semantics."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path

from run_uru_02f import request as old_request
from score_uru_02f import verify as old_reopen

from grashof_workspace.pointing_families.uru_02f._predicate_math import PI_LO, projection, sqrt_bounds
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.solver import decide
from grashof_workspace.pointing_families.uru_02f1.strict_math import ExactStops
from grashof_workspace.pointing_families.uru_02f1.verify import reopen


def read(path):
    return json.loads(path.read_bytes())


def file_sha(path):
    with path.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def requirement(ok, failure):
    if not ok:
        raise ValueError(failure)


def verify_release(review, names):
    ledger = {name: checksum for checksum,name in (
        line.split("  ",1) for line in (review/"SHA256SUMS").read_text().splitlines())}
    verified = {}
    for name in names:
        sha = file_sha(review/name)
        requirement(ledger.get(name) == sha,f"historical checksum changed: {name}")
        verified[name] = sha
    return verified


def symmetric_pitch_diagnostic(req, saved):
    """Check the old quadratic exclusion without dispatching its producer.

    The yaw-planar target is the sum of the proximal a-link and vector
    (b+X,V). The lateral target J is the corresponding terminal component.
    Eliminate J² from the triangle constraint using X²+V²+J²=c².
    This report preserves the current policy status and never casts a vote.
    """
    stops = ExactStops.read(req)
    domains = stops.source
    if any(part is not None for part in domains[:4]) or domains[4] is None:
        return None
    cap = max(abs(t) for row in domains[4] for t in row)
    if cap >= (90 if stops.angle_degrees else PI_LO/2):
        return None
    scale = sum(req.query.exact_lengths)
    a,b,c = (q/scale for q in req.query.exact_lengths)
    x,y,z = (q/scale for q in req.query.exact_target)
    r2 = x*x+y*y
    rho2 = r2+z*z
    v2 = c*c*projection(Q(0),Q(1),(-cap,cap),stops.angle_degrees).square().hi
    cut_squared = max(Q(0),c*c-v2)
    split = sqrt_bounds(cut_squared)
    low = sqrt_bounds(max(Q(0),cut_squared-r2)).lo
    C = (rho2-a*a-b*b-c*c)/2
    pieces = ((b*b-a*a,C*C-a*a*(b*b+v2),low,min(c,split.hi)),
              (b*b,C*C-a*a*(b*b+c*c),max(low,split.lo),c))
    minima = []
    for sign in (-1,1):
        linear = -2*sign*b*(C+a*a)
        for quadratic, constant, first, last in pieces:
            if first>last:
                continue
            nominal = [first,last]
            if quadratic>0:
                nominal.append(min(last,max(first,-linear/(2*quadratic))))
            minima.append(min(quadratic*t*t+linear*t+constant for t in nominal))
    exact = {"V2_upper":str(v2),"gaps":list(map(str,minima))}
    return {"receipt":exact,"matches_frozen":exact == saved,
            "strictly_excluded":bool(minima) and min(minima)>0,
            "minimum_quadratic_gap":str(min(minima)) if minima else None}


def compare_record(task):
    inputs, frozen, current, old = task
    key = inputs["id"]
    try:
        if old is not None:
            old_reopen(old_request(inputs),old)
        receipt = current["receipt"]
        req = physical_input(inputs)
        request = receipt["request"]
        requirement(request["physical_id"] == req.identity == frozen["key"],
                    "new receipt does not match the frozen physical request")
        requirement(request["authored"] == {k:v for k,v in inputs.items() if k != "id"},
                    "new receipt changed authorship")
        require = reopen(receipt)
    except (ValueError, ArithmeticError, KeyError, TypeError) as exc:
        return {"id": key, "bank": frozen["bank"], "before": frozen["status"],
                "after": current.get("status","INVALID"),"checked": False,"reason": str(exc)}
    archived = None if old is None else old["combined"]
    residual = None
    if archived and require["status"] == "OPEN" and archived["method"] == "symmetric-pitch":
        residual = symmetric_pitch_diagnostic(req,archived["certificate"])
    return {"id": key, "key": req.identity, "bank": frozen["bank"], "before": frozen["status"],
            "before_rules": frozen["analytic"], "before_02e": frozen["02E"], "after": require["status"],
            "new_rules": receipt["lanes"]["rules"]["status"], "new_f2": receipt["lanes"]["rules_atlas"]["status"],
            "strict": require["strict_status"], "pose": require["pose_status"], "stage":require["source_stage"],
            "method":require["method"], "checked":True, "receipt_sha256": receipt["sha256"],
            "old_critical_reopened": old is not None, "independent_frozen_rule_diagnostic":residual}


def old_critical_row(row):
    return row["bank"] in {"mixed","fresh-candidates"} and row["02E"] == "UNKNOWN"


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["bank"]].append(row)
        if row.get("old_critical_reopened"):
            groups["prior-open/"+row["bank"]].append(row)
    result = {}
    for group, items in sorted(groups.items()):
        stages = [
            ("frozen_02f", "before"), ("new_rules", "new_rules"), ("rules_plus_f2", "new_f2"),
            ("combined", "after"), ("strict_grade", "strict"),
        ]
        result[group] = {"rows":len(items),"physical_keys":len({x.get("key") for x in items}),
                         "reopened":sum(x["checked"] for x in items),
                         "paired":dict(Counter(f'{r["before"]} → {r["after"]}' for r in items))}
        result[group].update({title:dict(Counter(r.get(key,"INVALID") for r in items)) for title,key in stages})
    return result


def shell_margin(req):
    a,b,c = req.query.exact_lengths
    radius = sum(x*x for x in req.query.exact_target)
    return {"radial_squared":str(radius),"minimum_squared":str(max(Q(0),a-b-c,b-a-c,c-a-b)**2),
            "inner_gap":str(max(Q(0),a-b-c,b-a-c,c-a-b)**2-radius)}


def shell_variants(review_e, records, input_by_id):
    old = read(review_e/"evidence/mixed-bank/mixed-comparison.json")
    disputes = [row["index"] for row in old["position_conflicts"]]+[5575]
    requirement(len(disputes) == 11 and len(set(disputes)) == 11,"archived shell dispute inventory differs")
    variants = []
    for i in disputes:
        key = f"mixed/{i}"
        row = input_by_id[key]
        binary = old_request(row)
        reconstructed = {**row, "abc": [str(x) for x in row["abc"]], "p":[str(x) for x in row["p"]]}
        decimal = physical_input(reconstructed)
        # Reinterpreting printed decimals is a new physical request with its own
        # result. The recovery offers no claim that this was the generator input.
        attempt = json.loads(encoded(decide(decimal,authored=reconstructed)))
        checked = reopen(attempt)
        exact_shell_binary = shell_margin(binary)
        exact_shell_decimal = shell_margin(decimal)
        core = ["NO","YES"] if i != 5575 else ["YES","NO"]
        variants.append({"id":key,"archived_binary64":exact_shell_binary,
                         "reconstructed_decimal":exact_shell_decimal,
                         "binary64_outcome":records[key]["after"],"decimal_outcome":checked["status"],
                         "decimal_strict":checked["strict_status"],"required_position":core,
                         "matched":records[key]["after"] == core[0] and checked["status"] == core[1],
                         "decimal_receipt":attempt})
    return variants


def sha_inputs(review_f, review_e):
    first = ["blind-first-frozen-source.zip","blind-first-freeze.json","blind-first/requests.json",
             "blind-first-candidates/seal.json","blind-first-candidates/candidates.json","blind-score.json","first-blind-U5-repair.json"]
    f2 = ["development/requests.json","development/scorer-inputs.json","development-final-score.json",
          "development-final-candidates/candidates.json","development-final-candidates/seal.json"]
    e2 = ["mixed-bank/mixed-comparison.json","rotated-comparison.json","fresh-comparison.json",
          "02e-heading-stop-neighbors.json"]
    return (verify_release(review_f,[f"evidence/{name}" for name in first+f2]),
            verify_release(review_e,[f"evidence/{name}" for name in e2]))


def run(parent_f, parent_e, candidates, workers):
    f_sha,e_sha = sha_inputs(parent_f,parent_e)
    ev = parent_f/"evidence"
    requests = read(ev/"development/requests.json")
    reference = read(ev/"development-final-score.json")
    scoring_inputs = read(ev/"development/scorer-inputs.json")
    baseline = read(ev/"development-final-candidates/candidates.json")
    old_seal = read(ev/"development-final-candidates/seal.json")
    new_rows = read(candidates/"candidates.json")
    new_seal = read(candidates/"seal.json")
    registration = read(candidates/"registration.json")
    request_sha = digest(requests)
    ids = [r["id"] for r in requests]
    requirement(len(ids) == len(set(ids)) == 15510 and
                all([r["id"] for r in rows] == ids for rows in (
                    reference["rows"],scoring_inputs,baseline,new_rows)),
                "historical request/reference/candidate inventory changed")
    requirement(reference["seal"] == old_seal and old_seal["inputs_sha256"] == request_sha
                and old_seal["candidates_sha256"] == digest(baseline), "old candidate seal changed")
    requirement(new_seal["inputs_sha256"] == request_sha and new_seal["candidates_sha256"] == digest(new_rows)
                and new_seal["rows"] == registration["rows"] == len(ids)
                and {k:v for k,v in new_seal.items() if k not in {"candidates_sha256","shards"}} == registration,
                "new candidate seal changed")
    offset = 0
    for name, sha in sorted(new_seal["shards"].items()):
        part = read(candidates/"shards"/name)
        size = len(part["records"])
        requirement(sha == part["sha256"] == digest(part["records"])
                    and part["records"] == new_rows[offset:offset+size]
                    and digest(requests[offset:offset+size]) == part["input_sha256"],
                    f"candidate shard {name} does not match complete seal")
        offset += size
    requirement(offset == len(ids),"missing historical candidate shards")

    work = [(source, known, current, old if old_critical_row(known) else None)
            for source,known,current,old in zip(requests,reference["rows"],new_rows,baseline,strict=True)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        checked = list(pool.map(compare_record,work,chunksize=48))
    groups = summarize(checked)
    expected = {
        "prior-open/mixed":(730,710,{"YES":248,"NO":482}),
        "prior-open/fresh-candidates":(233,233,{"YES":4,"NO":229}),
    }
    preservation = {}
    for cohort,(count,unique,labels) in expected.items():
        data = groups.get(cohort,{})
        preservation[cohort] = data.get("rows") == count and data.get("physical_keys") == unique and data.get("combined") == labels
    flattened = {row["id"]:row for row in checked}
    shell = shell_variants(parent_e,flattened,dict(zip(ids,requests,strict=True)))
    headings = {"rotated":read(parent_e/"evidence/rotated-comparison.json")["conflicts"],
                "fresh":read(parent_e/"evidence/fresh-comparison.json")["conflicts"]}
    requirement(len(headings["rotated"]) == 37 and len(headings["fresh"]) == 9,"heading quarantine counts changed")
    heading_results = {}
    for cohort,prefix in (("rotated","rotated"),("fresh","fresh-candidates")):
        heading_results[cohort] = [
            {"historical": row,
             "separate_position": flattened[f"{prefix}/{row['id']}/{row['profile']}"]["after"]}
            for row in headings[cohort]
        ]
    changes = [r for r in checked if r["before"] != r["after"] or not r["checked"]]
    contradictions = [r for r in changes if r["checked"] and {r["before"],r["after"]} == {"YES","NO"}]
    diagnostics = [r for r in changes if r.get("independent_frozen_rule_diagnostic")]
    report = {
        "schema":"uru.02f1.historical-position-replay.v1","rows":len(checked),"complete":not any(not r["checked"] for r in checked),
        "groups":groups,"scope":"point positions only, old heading quarantines are separate requests",
        "prior_open_counts_preserved":preservation,"position_disagreements":contradictions,"changes":changes,
        "held_rule_diagnostic":{"rows":len(diagnostics),"rechecked":sum(
            r["independent_frozen_rule_diagnostic"]["matches_frozen"] and
            r["independent_frozen_rule_diagnostic"]["strictly_excluded"] for r in diagnostics)},
        "different_authorings":shell,"heading_quarantine":heading_results,"sources":{"02f":f_sha,"02e":e_sha},
        "first_unsuccessful_frozen_run":read(ev/"blind-score.json")["groups"],
        "frozen_source_hash":f_sha["evidence/blind-first-frozen-source.zip"],"result_input_seal":new_seal,
        "gate":"FAIL" if contradictions or any(not r["checked"] for r in checked)
        else "HELD" if changes or not all(preservation.values()) or not all(r["matched"] for r in shell)
        else "PASS",
        "compact_check_index":[[r["id"],r.get("receipt_sha256"),r["after"],r["checked"]] for r in checked],
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent-f","parent-e","candidates","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    args = parser.parse_args()
    result = run(args.parent_f,args.parent_e,args.candidates,args.workers)
    with args.output.open("xb") as output:
        output.write(encoded(result))
    print(json.dumps({k:result[k] for k in ("gate","rows","complete","prior_open_counts_preserved")},sort_keys=True))
    if result["gate"] == "FAIL":
        raise SystemExit(1)
