"""Replay the 66 inset and 1,024 near-stop development cohorts."""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path

from run_uru_02f import request as historical_request
from run_uru_02f1 import position_run, read

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02e.lifts import independent_position
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.atlas import search_atlas
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import verify_site
from grashof_workspace.pointing_families.uru_02f1.request import Policy, physical_input
from grashof_workspace.pointing_families.uru_02f1.verify import reopen


def save(path, value):
    with path.open("xb") as out:
        out.write(encoded(value))


def parents(directory):
    physical = read(directory / "blind/requests.json")
    score = read(directory / "blind-repair-score.json")["rows"]
    pairs = list(zip(physical, score, strict=True))
    if any(p["id"] != q["id"] for p, q in pairs):
        raise ValueError("mismatched archived blind request alignment")
    return pairs


def inset_task(item):
    original, two = item
    physical = historical_request(original)
    output = []
    for degrees, raw in two:
        candidate_request = historical_request(raw)
        amount = Fraction(str(degrees))
        for original_component, inset_component in zip(
            physical.physical_profile.record["domains"],
            candidate_request.physical_profile.record["domains"],
            strict=True,
        ):
            lower, upper = (Fraction(r["value"]) for r in original_component[0])
            a, b = (Fraction(r["value"]) for r in inset_component[0])
            if a-lower != amount or upper-b != amount:
                raise ValueError("registered stop contraction changed")
        candidate = search_atlas(candidate_request)
        checked = None
        if candidate["status"] == "YES":
            checked = verify_site(candidate_request, candidate)
            q = tuple(candidate["witness"]["source"])
            r = physical.query
            errors = [math.dist(fk("A",r.lengths,q).position,r.target)/r.scale,
                      math.dist(independent_position(r.lengths,q),r.target)/r.scale]
            source_margin = min(
                min(j.physical_value(v)-math.radians(float(d[0])), math.radians(float(d[1]))-j.physical_value(v))
                for j,v,d in zip(physical.profile.joints,q,original["stops"],strict=True)
            )
            if not physical.profile.admits_literal(q) or not all(math.isfinite(e) and e<=1e-10 for e in errors):
                raise ValueError("inset witness does not satisfy its original profile and inset margin")
            checked = {**checked,"original_fk_errors":errors,"original_margin_rad":source_margin}
        output.append({"inset_degrees":degrees,"candidate":candidate,"checked":checked,
                       "inset_physical":candidate_request.as_dict()})
    return {"original_reference":original["id"],"original":physical.as_dict(),"attempts":output}


def inset(directory, output, workers):
    inputs = []
    for source, score in parents(directory):
        if score["bank"]!="unlabelled" or score["analytic"]!="OPEN":
            continue
        variants = []
        if source.get("angles", {}).get("units", "degrees") != "degrees":
            raise ValueError("registered inset source must use named degrees")
        for inset_degrees in (.1,.001):
            row = copy.deepcopy(source)
            amount = Fraction(str(inset_degrees))
            for domain in row["stops"]:
                lower, upper = (Fraction(str(v)) for v in domain)
                if upper-lower <= 2*amount:
                    raise ValueError("registered inset profile cannot be contracted")
                domain[:] = [str(lower+amount),str(upper-amount)]
            row["id"] = digest({k:v for k,v in row.items() if k!="id"})
            variants.append([inset_degrees,row])
        inputs.append((source,variants))
    if len(inputs)!=66:
        raise ValueError("expected 66 previously assisted points")
    save(output/"registered-inset-inputs.json",inputs)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(inset_task, inputs))
    both = {}
    best = Counter()
    for rec in records:
        accepted = [trial["inset_degrees"] for trial in rec["attempts"] if trial["checked"]]
        best[str(max(accepted)) if accepted else "OPEN"] += 1
        for attempt in rec["attempts"]:
            both.setdefault(str(attempt["inset_degrees"]),Counter())[attempt["candidate"]["status"]] += 1
    save(output/"inset-proof-receipts.json", records)
    report = {"schema":"uru.02f1.development-insets.v1","distinct_requests":66,"inset_attempts":132,
              "independent_counts":both,"best":best,
              "discrepancies":[r["original_reference"] for r in records
                               if all(a["checked"] is None for a in r["attempts"])]}
    save(output/"inset-summary.json",report)
    print(json.dumps(report,sort_keys=True),flush=True)


def near(directory, output, workers):
    rng = random.Random(50118325)
    inputs = []
    construction_checks = {}
    for source, score in parents(directory):
        if score["bank"] != "known_yes":
            continue
        row, parent = copy.deepcopy(source), historical_request(source)
        seed_pose = []
        for joint, stop in zip(parent.profile.joints,row["stops"],strict=True):
            interval = stop[0] if isinstance(stop[0],list) else stop
            mid = (interval[0]+interval[1])/2
            radius = (interval[1]-interval[0])/2
            seed_pose.append(joint.source_value(math.radians(mid)))
            perturbation = rng.choice([-1,1])*radius*rng.uniform(.999,.9999)
            interval[0] += perturbation
            interval[1] += perturbation
        row["id"] = digest({k:v for k,v in row.items() if k!="id"})
        q = physical_input(row)
        error = math.dist(q.query.target, independent_position(q.query.lengths,tuple(seed_pose)))/q.query.scale
        if not q.profile.admits_literal(tuple(seed_pose)) or not math.isfinite(error) or error>1e-10:
            raise ValueError("invalid archived near-stop construction")
        inputs.append(row)
        construction_checks[row["id"]] = {"old_id":source["id"],"block":score["block"],
                                          "independent_construction_error":error}
    if len(inputs)!=1024 or len(construction_checks)!=1024:
        raise ValueError("expected 1,024 distinct near-stop positions")
    save(output/"registered-near-stop-inputs.json", inputs)
    save(output/"near-stop-construction-checks.json",construction_checks)
    candidates = output/"near-stop-public"
    position_run(output/"registered-near-stop-inputs.json",candidates,Policy(),workers)
    stages = {mode: Counter() for mode in ("rules","rules_atlas","combined")}
    blocks = {}
    unresolved = []
    for entry in read(candidates/"candidates.json"):
        evaluation = entry.get("receipt")
        if evaluation is None:
            unresolved.append({"id":entry["id"],"reason":entry.get("reason","missing public receipt")})
            continue
        reopen(evaluation)
        for mode, counts in stages.items():
            counts[evaluation["lanes"][mode]["status"]] += 1
        meta = construction_checks[entry["id"]]
        last = evaluation["lanes"]["combined"]
        blocks.setdefault(str(meta["block"]),Counter())[last["status"]] += 1
        if last["status"] != "YES":
            unresolved.append({"id":entry["id"],"old_id":meta["old_id"],"status":last["status"],"reason":last["reason"]})
    report = {"schema":"uru.02f1.near-stop-replay.v1","expected":1024,"lanes":stages,"blocks":blocks,
              "unresolved":unresolved}
    save(output/"near-stop-summary.json",report)
    print(json.dumps(report,sort_keys=True),flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-evidence",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--study",choices=("inset","near"),required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    (inset if args.study=="inset" else near)(args.parent_evidence,args.output,args.workers)


if __name__ == "__main__":
    main()
