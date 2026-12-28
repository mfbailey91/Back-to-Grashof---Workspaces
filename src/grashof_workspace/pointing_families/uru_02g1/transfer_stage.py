"""C03 transfer replay, geometric challenges and paired benchmark admission."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import asin, radians, sin, sqrt
from types import SimpleNamespace

from ..uru_02f5f import baseline as io, campaign
from ..uru_02f5h import transfer as old

from . import records, timings, transfer
from .archived_point_inputs import open_inputs
from .points import seal


def _reopened_jobs(context):
    stage = context.parent / "stages/H1"
    physical = io.reopen(io.read(stage / "physical.json"))["rows"]
    ledger = io.reopen(io.read(stage / "summary.json"))["rows"]
    for job, row in zip(physical, ledger, strict=True):
        if any(job[key] != row[key] for key in ("arm", "physical_id", "tip", "request")):
            raise ValueError("misaligned 02G transfer ledger")
    before = Counter(r["combined"] for r in ledger)
    if before != {"YES": 422, "NO": 333, "OPEN": 13}:
        raise ValueError("historical H1 population changed")
    return stage, physical, ledger, before


def challenges(jobs):
    """Mirror former OPEN requests and straddle the added-arc inequality."""
    profiles = {}
    for job in jobs:
        profiles.setdefault(job["physical_id"], job["physical"])
        x, y, z = map(Q, job["tip"])
        yield {"physical": job["physical"], "tip": list(map(str, (x, y, -z))), "cohort": "mirror-z"}
    for physical in profiles.values():
        a, b, c = (float(Q(v)) for v in physical["abc"])
        yaw = c / sin(radians(13))
        cutoff = sqrt(a*a+b*b-a*b) - c
        x = -(yaw + (cutoff - yaw) * .25)
        ratio = sin(asin(b/a) - radians(8))
        lo, hi = c, max(a+b+c, c+1)
        for _ in range(56):
            z = (lo + hi) / 2
            if (z-c)/(sqrt(x*x+z*z)+c) > ratio:
                hi = z
            else:
                lo = z
        for side in (-1, 1):
            tip = [str(Q(round(v*10**12), 10**12)) for v in (x, 0, (lo+hi)/2 + side*1e-8)]
            yield {"physical": physical, "tip": tip, "cohort": "arc-contact", "side": side}


def send(job):
    return transfer.produce(job["physical"], job["tip"])


def challenge(job):
    physical, tip = job["physical"], job["tip"]
    candidate = transfer.produce(physical, tip)
    q = old.query(physical, tip)
    reference = campaign.independent_reference(SimpleNamespace(q=q, reason=None))
    return seal({"candidate": candidate, "reference": reference})


def produce_transfer(directory, context):
    _, jobs, prior, _ = _reopened_jobs(context)
    pending = [job for job, row in zip(jobs, prior, strict=True) if row["combined"] == "OPEN"]
    held = list(challenges(pending))
    records.write(directory / "transfer-challenges.json", records.sealed({"jobs": held}))
    with ProcessPoolExecutor(max_workers=context.workers) as pool:
        io.write_stream(directory / "transfers.jsonl.gz", pool.map(send, pending))
        io.write_stream(directory / "transfer-challenges.jsonl.gz", pool.map(challenge, held))


def read_transfer(directory, context):
    stage, physical, ledger, before = _reopened_jobs(context)
    with open_inputs(context) as inputs:
        historical = old.verify(stage, inputs)
    pending = [job for job, row in zip(physical, ledger, strict=True) if row["combined"] == "OPEN"]
    after = before.copy()
    methods = Counter()
    disposition = []
    for job, proof in zip(pending, io.read_stream(directory / "transfers.jsonl.gz"), strict=True):
        if not transfer.verify(job["physical"], job["tip"], proof):
            raise ValueError(f"invalid H1 asymmetric transfer at {job['request']}")
        grade = proof["grade"]
        after["OPEN"] -= 1
        after[grade] += 1
        method = proof["checks"][-1]["relation"] if proof["checks"] else "unsupported"
        methods[method, grade] += 1
        disposition.append({"request": job["request"], "physical_id": job["physical_id"],
                            "tip": job["tip"], "grade": grade, "method": method})
    expected = list(challenges(pending))
    if records.unseal(records.read(directory / "transfer-challenges.json")) != {"jobs": expected}:
        raise ValueError("changed physical transfer challenges")
    comparisons, conflicts, unresolved = Counter(), [], []
    for job, row in zip(expected, io.read_stream(directory / "transfer-challenges.jsonl.gz"), strict=True):
        body = io.reopen(row)
        candidate, reference = body["candidate"], body["reference"]
        q = old.query(job["physical"], job["tip"])
        if not transfer.verify(job["physical"], job["tip"], candidate) or not campaign.verify_reference(
                SimpleNamespace(q=q, reason=None), reference):
            raise ValueError("transfer challenge proof mismatch")
        left, right = candidate["grade"], reference["grade"]
        comparisons[job["cohort"], left, right] += 1
        identity = {"request": candidate["request"], "physical_id": candidate["physical_id"],
                    "tip": candidate["tip"], "cohort": job["cohort"]}
        if {left, right} == {"YES", "NO"}:
            conflicts.append(identity)
        if left == right == "OPEN":
            unresolved.append({**identity, "first_failure": candidate["checks"][-1]["relation"]
                               if candidate["checks"] else "unsupported-shoulder",
                               "independent_guard": reference["method"]})
    return {"historical_replay": historical, "before": dict(before), "after": dict(after),
            "new_methods": [[*key, n] for key, n in sorted(methods.items())],
            "individual_dispositions": disposition, "challenge_conflicts": conflicts,
            "challenge_unresolved": unresolved,
            "challenge_counts": [[*key, n] for key, n in sorted(comparisons.items())]}


def produce(directory, context, upstream):
    produce_transfer(directory, context)
    timings.produce(directory, context, upstream)


def read_stage(directory, context, upstream):
    shoulder = read_transfer(directory, context)
    timing = timings.read(directory, context, upstream)
    shoulder_status = ("REJECT" if shoulder["historical_replay"]["conflicts"] else
                       "PARTIAL" if shoulder["after"].get("OPEN") else "ACCEPT")
    challenge_status = ("REJECT" if shoulder["challenge_conflicts"] else
                        "PARTIAL" if shoulder["challenge_unresolved"] else "ACCEPT")
    extra = [trial["negative_x_routes"] for trial in timing["modes"]["table"]["trials"]]
    exercised = all(r.get("table", 0) > 0 and r.get("refined-radius", 0) > 0 for r in extra)
    timing_status = "REJECT" if timing["proof_conflict"] else "ACCEPT" if exercised else "PARTIAL"
    claims = [
        records.claim("shoulder-transfer-replay", shoulder_status,
                      "All historical requests reopened with supplemental same-tip disk and added-arc proofs.",
                      proof=("transfers.jsonl.gz", "transfer-challenges.json", "transfer-challenges.jsonl.gz")),
        records.claim("asymmetric-boundary-challenges", challenge_status,
                      "Mirrored and near-contact tips retained with separate comparison evidence.",
                      proof=("transfer-challenges.json", "transfer-challenges.jsonl.gz"),
                      detail={"unresolved": shoulder["challenge_unresolved"]}),
        records.claim("paired-one-worker-performance", timing_status,
                      "Ordered timing rows reopened against physical evidence and full setup costs.",
                      proof=("timing-schedule.json", "timings.jsonl.gz", "timing-summary.json", "prepared-table.json"),
                      detail={"negative_x_routes_exercised": exercised, "default": "direct"}),
    ]
    timing_counts = {
        mode: [{key: row[key] for key in ("original_grades", "original_routes",
                                          "negative_x_grades", "negative_x_routes")}
               for row in entry["trials"]]
        for mode, entry in timing["modes"].items()
    }
    compatibility = {"before": {"YES": 422, "NO": 333, "OPEN": 13},
                     "reviewed_supplement_total": {"YES": 435, "NO": 333, "OPEN": 0},
                     "observed_after": shoulder["after"]}
    return records.result("C03", claims, {
        "shoulder": shoulder, "archived_count_comparison": compatibility, "timing_counts": timing_counts,
        "timing_decisive_conflicts": timing["proof_conflict"], "timing_report": "timing-summary.json",
        "default": timing["default"]})
