"""C02 production and independent reopening of spatial point cohorts."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from itertools import product
from math import cos, radians, sin, sqrt
from random import Random

from ..uru_02f5f import baseline as io
from ..uru_02f5f.scope import vector
from ..uru_02f5f1 import campaign
from ..uru_02f5g import disk_cover, points as previous
from ..uru_02f5g.scope import admits

from . import headings, points, records
from .archived_point_inputs import open_inputs


SEED = 2026122302
BLIND_BUDGET = 768
BLIND_DEPTH = 18


def original_jobs(roster):
    for group in ("G1", "G2"):
        for row in roster["sweep"]:
            anchor_test = row["stage"] in {"anchor", "one-axis", "edge-limit"}
            if anchor_test == (group == "G1"):
                for _, _, tip in roster["tips"][row["arm"]]:
                    yield row["physical"], tip


def blind_jobs(roster):
    """Draw held physical cases across both sides of a contact in every octant."""
    rng = Random(SEED)
    for row in roster["sweep"]:
        physical = row["physical"]
        model = admits(physical)
        a, b, c = map(float, model.lengths)
        cos_yaw, sin_yaw = cos(radians(13)), sin(radians(13))
        limit = sqrt(a * a + b * b - a * b) - c
        inner = c / sin_yaw
        for sx, sy, sz, side, kind in product((-1, 1), (-1, 1), (-1, 1), (-1, 1), ("yaw", "radial")):
            delta = 10 ** -rng.uniform(3, 5)
            y = rng.uniform(.005, .013) * (limit - inner)
            x = (c + cos_yaw * y) / sin_yaw
            if kind == "yaw":
                x += side * delta
                z = rng.uniform(.2, .8) * sqrt(limit * limit - x * x - y * y)
            else:
                x += rng.uniform(.35, .75) * (limit - x)
                radius = limit + side * delta
                z = sqrt(radius * radius - x * x - y * y)
            tip = [str(Q(round(value * 10**12), 10**12))
                   for value in (sx * x, sy * y, sz * z)]
            yield physical, tip
        # Two exact in-plane representations per signed sheet. Random octants
        # use nonzero Y and Z, so these cases are recorded as a separate subset.
        for sx, sz in product((-1, 1), repeat=2):
            x = (inner + limit) / 2
            z = .4 * sqrt(limit * limit - x * x)
            yield physical, [str(Q(round(sx*x*10**12), 10**12)), "0",
                             str(Q(round(sz*z*10**12), 10**12))]


def independent(job):
    physical, tip = job
    exact = points.request(physical, tip)
    model, tip = admits(physical), vector(tip)
    heading = headings.search(model, tip)
    disk = disk_cover.propose(model, tip, budget=BLIND_BUDGET, max_depth=BLIND_DEPTH)
    return points.seal({"request": exact["request"], "physical_id": exact["physical_id"],
                        "tip": exact["tip"], "heading": heading, "disk": disk})


def verify_blind(job, row):
    physical, tip = job
    exact = points.request(physical, tip)
    model, tip = admits(physical), vector(tip)
    if (points.seal({k: v for k, v in row.items() if k != "sha256"}) != row
            or any(row[k] != exact[k] for k in ("request", "physical_id", "tip"))
            or row["disk"]["work_budget"] != BLIND_BUDGET or row["disk"]["depth_budget"] != BLIND_DEPTH
            or not points.verify_comparison(model, tip, row["heading"])
            or not points.verify_comparison(model, tip, {
                "method": "bounded-variable-disk", "grade": row["disk"]["grade"], "proof": row["disk"]})):
        raise ValueError(f"invalid blind observation at {exact['request']}")
    return previous.combine(row["heading"]["grade"], row["disk"]["grade"])


def reopen_candidate(pair):
    job, row = pair
    if not points.verify(*job, row):
        raise ValueError(f"invalid C02 candidate at {row.get('request')}")
    return row


def reopen_blind(pair):
    return verify_blind(*pair)


def monotonic(rows):
    by_tip = defaultdict(dict)
    for row in rows:
        model = admits(row["physical"])
        group = by_tip[model.lengths, tuple(row["tip"])]
        if model.identity in group:
            raise ValueError("duplicate nested comparison cohort request")
        group[model.identity] = (model, row)
    pairs, conflicts = 0, []
    for group in by_tip.values():
        for left, row in group.values():
            if row["combined"] != "YES":
                continue
            for right, other in group.values():
                if (left.identity == right.identity or other["combined"] not in {"YES", "NO"}
                        or not points.stops_include(right.physical, left.physical)):
                    continue
                pairs += 1
                if other["combined"] == "NO":
                    conflicts.append([row["request"], other["request"]])
    return pairs, conflicts


def old_history(context):
    source = context.parent / "stages"
    roster = io.reopen(io.read(source / "G1/physical-roster.json"))
    if roster != io.reopen(io.read(source / "G2/physical-roster.json")):
        raise ValueError("historical rosters disagree")
    return source, roster


def parent_addendum(source, roster):
    historical = io.reopen(io.read(source / "02G.release/proofs/near-turn-addendum.json"))
    models = {r["physical_id"]: admits(r["physical"]) for r in roster["sweep"]}
    original = {r["request"]: r for r in io.read_stream(source / "G1/points.jsonl.gz")}
    if len(historical["rows"]) != 43:
        raise ValueError("incomplete historical supplement")
    seen = set()
    for packet in historical["rows"]:
        if io.reopen(packet)["request"] in seen:
            raise ValueError("duplicate historical supplement")
        seen.add(packet["request"])
        old = original[packet["request"]]
        model = models[packet["physical_id"]]
        tip = vector(packet["tip"])
        exact = points.request(model.physical, tip)
        if (old["combined"] != "OPEN" or packet["origin"] != old["sha256"]
                or old["physical_id"] != packet["physical_id"] or old["tip"] != packet["tip"]
                or exact["request"] != packet["request"] or packet["grade"] != "NO"
                or not points.verify_comparison(model, tip,
                    {"grade": "NO", "method": "exact-directed", **packet["attempt"]})):
            raise ValueError("detached historical supplemental NO")
    return seen


def statistics(original, blind, references, historical, verified_addendum):
    totals = Counter(row["combined"] for row in original)
    anchors, unique, heading_gaps, disagreements = Counter(), set(), [], []
    for row, expected in zip(original, historical, strict=True):
        if row["request"] != expected["request"] or row["physical_id"] != expected["physical_id"]:
            raise ValueError("historical and successor physical registrations differ")
        old = "NO" if expected["request"] in verified_addendum else expected["combined"]
        if row["combined"] != old:
            disagreements.append({"request": row["request"], "tip": row["tip"], "before": old,
                                  "after": row["combined"], "physical_id": row["physical_id"]})
        claim = row["analytical"]
        if claim["reason"] in {"admitted-same-tip-anchor-inclusion", "admitted-same-tip-anchor-exclusion"}:
            anchors[claim["grade"]] += 1
            unique.add(claim["anchor"]["query_id"])
            if claim["grade"] == "NO" and all(
                    not proof or proof["method"] != "exact-directed"
                    for proof in (row["first"], row["supplemental"])):
                heading_gaps.append(row["request"])
    paired, nested_conflicts = monotonic(original)
    conflicts, unresolved, cells = [], [], Counter()
    for row, comparison in zip(blind, references, strict=True):
        grade = row["combined"]
        cells[grade, comparison] += 1
        if (grade, comparison) == ("OPEN", "OPEN"):
            unresolved.append({"physical_id": row["physical_id"], "request": row["request"],
                               "tip": row["tip"], "guard": row["analytical"]["reason"]})
        if "CONFLICT" in (grade, comparison) or previous.combine(grade, comparison) == "CONFLICT":
            conflicts.append({"physical_id": row["physical_id"], "request": row["request"], "tip": row["tip"]})
    # These are deliberately false labels, observed by opposing untouched
    # independent evidence, never inserted into either production stream.
    wrong = {grade: next((r["request"] for r, v in zip(blind, references, strict=True)
                         if v == opposing and previous.combine(grade, v) == "CONFLICT"), None)
             for grade, opposing in (("YES", "NO"), ("NO", "YES"))}
    return {"original": dict(totals), "anchor_transfers": dict(anchors), "anchor_requests": len(unique),
            "heading_gaps": heading_gaps, "prior_disagreements": disagreements, "strict_nested": paired,
            "nested_conflicts": nested_conflicts, "blind": [[*key, count] for key, count in sorted(cells.items())],
            "blind_conflicts": conflicts, "wrong_label_controls": wrong,
            "blind_open_both": unresolved}


def produce(directory, context, upstream):
    source, roster = old_history(context)
    original, blind = list(original_jobs(roster)), list(blind_jobs(roster))
    reference_roster = points.seal({"seed": SEED, "heading": headings.policy(), "disk_budget": BLIND_BUDGET,
                                    "disk_depth": BLIND_DEPTH, "requests": [points.request(*job) for job in blind]})
    io.write(directory / "blind-roster.json", reference_roster)
    with ProcessPoolExecutor(max_workers=context.workers) as pool:
        io.write_stream(directory / "original.jsonl.gz", pool.map(points.solve, original, chunksize=12))
        io.write_stream(directory / "blind-candidate.jsonl.gz", pool.map(points.solve, blind, chunksize=12))
    with ProcessPoolExecutor(max_workers=context.workers) as pool:
        io.write_stream(directory / "blind-independent.jsonl.gz", pool.map(independent, blind, chunksize=12))
    with open_inputs(context) as inputs:
        grid = directory / "grid"
        grid.mkdir()
        campaign.produce(inputs["release5e"], inputs["release5f"], grid, context.workers)


def read_stage(directory, context, upstream):
    source, roster = old_history(context)
    original, blind = list(original_jobs(roster)), list(blind_jobs(roster))
    old_keys = {points.request(*job)["request"] for job in original}
    new_keys = {points.request(*job)["request"] for job in blind}
    if (len(original) != 5760 or len(blind) != 3240 or len(old_keys) != len(original)
            or len(new_keys) != len(blind) or old_keys & new_keys
            or io.reopen(io.read(directory / "blind-roster.json")) != points.seal({
                "seed": SEED, "heading": headings.policy(), "disk_budget": BLIND_BUDGET,
                "disk_depth": BLIND_DEPTH, "requests": [points.request(*job) for job in blind]})):
        raise ValueError("wrong physical point cohort")
    verified_addendum = parent_addendum(source, roster)
    historical = [row for group in ("G1", "G2") for row in io.read_stream(source / group / "points.jsonl.gz")]
    with ProcessPoolExecutor(max_workers=context.workers) as pool:
        original_rows = list(pool.map(reopen_candidate,
            zip(original, io.read_stream(directory / "original.jsonl.gz"), strict=True), chunksize=12))
        blind_rows = list(pool.map(reopen_candidate,
            zip(blind, io.read_stream(directory / "blind-candidate.jsonl.gz"), strict=True), chunksize=12))
        comparison = list(pool.map(reopen_blind,
            zip(blind, io.read_stream(directory / "blind-independent.jsonl.gz"), strict=True), chunksize=12))
    summary = statistics(original_rows, blind_rows, comparison, historical, verified_addendum)
    with open_inputs(context) as inputs:
        grid = campaign.compare(inputs["release5e"], inputs["release5f"], directory / "grid", context.workers)
    old_ok = (summary["original"] == {"YES": 3711, "NO": 2049} and not summary["prior_disagreements"]
              and summary["anchor_requests"] == 68 and summary["anchor_transfers"] == {"NO": 224, "YES": 112}
              and not summary["heading_gaps"] and summary["strict_nested"] == 25358)
    grid_ok = (grid["registrations"] == 47034 and grid["distinct"] == 46950
               and grid["grades"] == {"NO": 41563, "YES": 5471} and not grid["conflicts"] and not grid["unresolved"])
    claims = [
        records.claim("corrected-grid-orders", "ACCEPT" if grid_ok else "PARTIAL",
                      "Corrected 5F.1 receipts replayed in both cold orders.",
                      proof=("grid/forward.jsonl.gz", "grid/reverse.jsonl.gz")),
        records.claim("original-variable-stop-sweep", "ACCEPT" if old_ok else "PARTIAL",
                      "Corrected analytical receipts and independently checked target-stop headings.",
                      proof=("original.jsonl.gz",)),
        records.claim("independent-challenge", "REJECT" if summary["blind_conflicts"] or summary["nested_conflicts"]
                      else "PARTIAL" if summary["blind_open_both"] or not all(summary["wrong_label_controls"].values())
                      else "ACCEPT", "Independently scheduled heading and disk checks at all held physical requests.",
                      proof=("blind-roster.json", "blind-candidate.jsonl.gz", "blind-independent.jsonl.gz"),
                      detail={"unresolved": summary["blind_open_both"]}),
    ]
    return records.result("C02", claims, {**summary, "grid": grid, "historical_supplemental": len(verified_addendum)})
