#!/usr/bin/env python3
"""Reopen every sealed candidate before comparing to the separately held labels."""
from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path

from run_uru_02f1 import read, save

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, projection, sqrt_bounds, trig
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.cache import Prepared
from grashof_workspace.pointing_families.uru_02f1.decision import STAGES
from grashof_workspace.pointing_families.uru_02f1.request import physical_input, physical_key
from grashof_workspace.pointing_families.uru_02f1.verify import reopen, require, rotation_product


def ray(t):
    return (1-t*t)/(1+t*t), 2*t/(1+t*t)


def exact_product(lengths, tangents):
    result = [Q(0)]*3
    basis = [[Q(i == j) for j in range(3)] for i in range(3)]
    for i, (axis, tangent) in enumerate(zip((2, 1, 1, 2, 1), tangents, strict=True)):
        a, b = (axis+1) % 3, (axis+2) % 3
        co, si = ray(tangent)
        for row in basis:
            pa, pb = row[a], row[b]
            row[a], row[b] = co*pa+si*pb, co*pb-si*pa
        if i in (1, 2, 4):
            for j in range(3):
                result[j] += lengths[{1: 0, 2: 1, 4: 2}[i]]*basis[j][0]
    return tuple(result)


def within_arc(t, turn, domains):
    if domains is None:
        return True
    co, si = ray(t)
    estimate = math.degrees(2*math.atan(float(t)))+360*turn
    for lo, hi in domains:
        if hi == lo:
            cos, sin = trig(lo, True)
            if cos == Interval.point(co) and sin == Interval.point(si) and abs(float(lo)-estimate) <= 1e-8:
                return True
        elif hi-lo < 180 and float(lo) < estimate < float(hi):
            # Directed cross products certify two oriented boundary tests.
            first_cos, first_sin = trig(lo, True)
            last_cos, last_sin = trig(hi, True)
            side0 = first_cos.scale(si)-first_sin.scale(co)
            side1 = last_sin.scale(co)-last_cos.scale(si)
            if side0.lo > 0 and side1.lo > 0:
                return True
    return False


def verify_generator(q, label):
    population = label.get("population")
    prepared = Prepared.build(q)
    if population == "YES":
        tangents = tuple(map(Q, label["tangents"]))
        require(exact_product(q.query.exact_lengths, tangents) == q.query.exact_target,
                "incorrect rational FK generator label")
        require(all(within_arc(t, k, bounds) for t, k, bounds in
                    zip(tangents, label["source_turns"], prepared.bounds, strict=True)),
                "generator pose does not satisfy the lifted stops")
        # Leakage check and physical recheck are separate from candidate solving.
        middle = [0. if d is None else math.radians(float((d[0][0]+d[0][1])/2)) for d in prepared.bounds]
        midpoint = rotation_product(q.query.lengths, middle)[0]
        return math.dist(midpoint, q.query.target)/q.query.scale <= 1e-10
    if population not in {"NO", "unlabeled"}:
        return False
    lengths = q.query.exact_lengths
    target = q.query.exact_target
    radius2 = sum(v*v for v in target)
    outer = sum(lengths)
    inner = max(Q(), 2*max(lengths)-outer)
    require(inner*inner < radius2 < outer*outer, "registered challenge exclusion or unlabeled point left the ideal shell")
    if population == "unlabeled":
        require(all(domain and any(lo < hi for lo, hi in domain) for domain in prepared.bounds),
                "unlabeled profile has a free or fixed axis")
        return False
    a, b, c = lengths
    block = label["block"]
    if block in {"strict-lateral", "separated-components"}:
        x, y, _ = target
        require(prepared.bounds[0] is not None and all(
            (lambda r: r.lo > c or r.hi < -c)(projection(y, -x, interval, True))
            for interval in prepared.bounds[0]), "generator lateral components not excluded")
    else:
        constrained = block == "locked-wrist"
        require(not constrained or prepared.bounds[3:] == (((Q(), Q()),), ((Q(), Q()),)),
                "generator wrist is not locked straight")
        distal = b+c if constrained else b
        cosine = max(projection(Q(1), Q(0), bounds, True).hi for bounds in prepared.bounds[2])
        maximum = sqrt_bounds(a*a+distal*distal+2*a*distal*cosine).hi
        require(radius2 > (maximum+(0 if constrained else c))**2, "generator radial label is impossible to certify")
    return False


def one(item):
    raw, label, candidate = item
    row = {"id": raw["id"], "group": label.get("group", label.get("population")),
           "block": label.get("block"), "case": label.get("case"), "expected": label.get("expected"),
           "published": False}
    require(raw["id"] == label["id"] == candidate["id"], "candidate joins differ")
    try:
        q = physical_input(raw)
        record = candidate["receipt"]
        require(record["request"]["physical_id"] == q.identity, "candidate answers a different position")
        require("physical_key" not in label or physical_key(q) == label["physical_key"], "changed challenge key")
        row["midpoint_accepted"] = verify_generator(q, label)
        reopen(record)
        row["receipt_sha256"] = record["sha256"]
        row["lanes"] = {lane: {k: record["lanes"][lane][k] for k in
                             ("status", "strict_status", "source_stage", "method")} for lane in STAGES}
        got = row["lanes"]["combined"]["status"]
        row["published"] = got in {"YES", "NO"} and (row["expected"] is None or got == row["expected"])
        row["wrong_decisive"] = row["expected"] in {"YES", "NO"} and got in {"YES", "NO"} and got != row["expected"]
        row["grade"] = "verified receipt"
    except (ValueError, TypeError, KeyError, ArithmeticError) as error:
        row["grade"] = "rejected receipt"
        row["reason"] = str(error)
        if candidate.get("reason"):
            row["candidate_reason"] = candidate["reason"]
    return row


def score(manifest, expected, candidates, inputs, output, workers=7):
    spec, labels, raw = read(manifest), read(expected), read(inputs)
    led, answers = read(candidates / "seal.json"), read(candidates / "candidates.json")
    require(led["inputs_sha256"] == digest(raw) and led["candidates_sha256"] == digest(answers),
            "candidate seal mismatch")
    if "inputs_sha256" in spec:
        require(spec["inputs_sha256"] == digest(raw) and spec["expected_sha256"] == digest(labels),
                "fresh input or cohort seal differs")
        require(spec["rows"] == 6528 and len(raw) == 6528 and spec["duplicate_keys"] == 0,
                "fresh challenge population differs")
    elif "sha256" in spec:
        import hashlib

        for key, path in (("requests.json", inputs), ("expected.json", expected)):
            require(hashlib.sha256(path.read_bytes()).hexdigest() == spec["sha256"][key], "development input seal differs")
    require(len(labels) == len(raw) == len(answers) and len({row["id"] for row in labels}) == len(labels),
            "missing or duplicate inventory members")
    if "inputs_sha256" in spec:
        groups = Counter((r["population"], r["block"]) for r in labels)
        require(len(groups) == 24 and sum(len([r for r in labels if r["population"] == k]) for k in
                    ("YES", "NO", "unlabeled", "contacts")) == 6528, "fresh groups changed")
        for (group, _), count in groups.items():
            require(count == {"YES": 256, "NO": 256, "unlabeled": 512, "contacts": 48}[group],
                    "incorrect fresh cohort size")
    tupled = zip(raw, labels, answers, strict=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(one, tupled, chunksize=16))
    blocks = defaultdict(Counter)
    gains = defaultdict(Counter)
    for row in rows:
        block = f"{row['group']}/{row['block']}" if row["block"] else row["group"]
        total = blocks[block]
        total["rows"] += 1
        total["published"] += row["published"]
        if row["grade"] != "verified receipt":
            total["invalid_or_unchecked"] += 1
            continue
        total["wrong_decisive"] += row["wrong_decisive"]
        total["midpoint_accepted"] += row["midpoint_accepted"]
        lanes = row["lanes"]
        for key in STAGES:
            state = lanes[key]["status"]
            total[f"{key}_{state}"] += 1
            total[f"{key}_eligible"] += state in {"YES", "NO"} and row["expected"] in (None, state)
        total["atlas_opportunities"] += lanes["rules"]["status"] == "OPEN"
        if lanes["rules"]["status"] == "OPEN" and lanes["rules_atlas"]["status"] in {"YES", "NO"}:
            total["incremental_atlas"] += 1
            gains[block][lanes["rules_atlas"]["source_stage"]] += 1
        total["combined_strict_" + lanes["combined"]["strict_status"]] += 1
        if lanes["combined"]["source_stage"] in {"02E", "02C"}:
            total["recovered_" + lanes["combined"]["source_stage"]] += 1
    wrong = sum(row.get("wrong_decisive", False) for row in rows)
    bad = sum(row["grade"] != "verified receipt" for row in rows)
    conflicts = sum(row.get("lanes", {}).get("combined", {}).get("status") == "CONFLICT" for row in rows)
    report = {"schema": "uru.02f1.score.v1", "rows": rows, "blocks": blocks, "incremental_sources": gains,
              "totals": {"rows": len(rows), "wrong_decisive": wrong, "unchecked": bad, "conflicts": conflicts,
                         "published": sum(r["published"] for r in rows)}}
    if "inputs_sha256" in spec:
        gates = {}
        for scope, floor, per, untarget, unper in (("YES", 1014, 244, 1000, 235),
                                                    ("NO", 1014, 244, 1000, 235),
                                                    ("unlabeled", 4056, 502, 4000, 480)):
            selected = [v for k, v in blocks.items() if k.startswith(scope + "/")]
            combined = sum(x["combined_eligible"] for x in selected)
            unassisted = sum(x["rules_atlas_eligible"] for x in selected)
            gates[scope] = {"combined_checked": combined, "unassisted_checked": unassisted,
                            "combined": "PASS" if combined >= floor and all(x["combined_eligible"] >= per for x in selected) else "HELD",
                            "unassisted": "PASS" if unassisted >= untarget and all(x["rules_atlas_eligible"] >= unper for x in selected) else "HELD"}
        report["gates"] = gates
    else:
        report["gates"] = {"development": "PASS" if all(r["published"] for r in rows if r["expected"] in {"YES", "NO"}) else "HELD"}
    report["gate"] = "FAIL" if wrong or bad or conflicts else ("PASS" if all(
        all(v[k] == "PASS" for k in ("combined", "unassisted")) if isinstance(v, dict) else v == "PASS"
        for v in report["gates"].values()) else "HELD")
    save(output, report)
    print(report["gate"], report["totals"], report["gates"], flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "expected", "candidates", "inputs", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--workers", type=int, default=7)
    args = p.parse_args()
    score(args.manifest, args.expected, args.candidates, args.inputs, args.output, args.workers)


if __name__ == "__main__":
    main()
