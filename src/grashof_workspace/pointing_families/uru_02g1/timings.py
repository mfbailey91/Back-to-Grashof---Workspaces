"""Auditable solo-worker timing tied to exact ordered physical requests."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import ceil, isfinite
from resource import RUSAGE_SELF, getrusage
from statistics import median
from time import perf_counter, process_time
from types import SimpleNamespace

from ..uru_02f.request import FULL_POINTING
from ..uru_02f5e.registry import physical_id
from ..uru_02f5f import baseline as io, campaign
from ..uru_02f5f1 import point, scope, verify_point
from ..uru_02f5h import transfer as inherited
from ..uru_02g_atlas.run_state import environment

from . import prepared, records, transfer
from .archived_point_inputs import open_inputs


MODES = ("reference", "direct", "table", "hybrid")
TRIALS = 3
THRESHOLD = 400
NAMES = ("initial18", "fresh300-baseline", "fresh300-101427", "fresh300-101428",
         "repeat-final-300", "equal-radii", "isolated-hard-contacts", "sparse-holdouts")
COUNTS = (18, 300, 300, 300, 300, 36, 8, 48)
SCHEMA = "uru.02g1.solo-worker-benchmark.v1"


def frozen_schedule(context):
    source = context.parent / "stages/H3/physical.json"
    record = io.reopen(io.read(source))
    archived = record["batches"]
    if tuple((name, len(rows)) for name, rows in archived) != tuple(zip(NAMES, COUNTS, strict=True)):
        raise ValueError("historical benchmark denominator changed")
    if archived[3][1] != archived[4][1]:
        raise ValueError("historical repeat batch changed")
    equal = []
    # Rational rotations of fixed radii. Negative X and a sweep over height
    # stress the mixed-edge proof while keeping all unit and radius ties exact.
    for arm, radius in (("06", Q("1.30")), ("06", Q("1.37")), ("10", Q("1.24"))):
        for j in (0, 7, 11, 15, 19, 22, 25, 28, 31, 34, 37, 40):
            t = Q(j, 100)
            x = -radius * (1 - t*t) / (1 + t*t)
            z = radius * 2*t / (1 + t*t)
            equal.append({"arm": arm, "tip": list(map(str, (x, 0, z)))})
    return [*archived, ["negative-x-equal-radii", equal]]


def state(inputs):
    registry = inputs["release5e"] / "prepared/registry.json"
    top_path = inputs["release5f"] / "topology/topology_package.json"
    return registry, io.read(top_path), campaign.physical_context(inputs["release5e"]), inherited.state(
        registry, top_path)


def target(job, exact):
    if "physical" in job:
        raw = inherited.query(job["physical"], job["tip"])
        return SimpleNamespace(q=raw, reason=None), physical_id(job["physical"]), raw.task_id(FULL_POINTING)
    catalog, profiles = exact
    q = scope.request(profiles[job["arm"]], job["tip"], registry=catalog)
    return q, q.physical_id, q.query_id


def analytic_route(receipt):
    edges = receipt["proof"].get("edges")
    if edges is None:
        return "guards"
    lo, hi = edges["radius_squared"]
    if lo != hi:
        return "table"
    count = sum(map(len, edges["edges"].values()))
    return "refined-radius" if count > 4 else "exact-radius"


def source_receipts(mode, q, job, tables, tops, old_state):
    if mode == "reference":
        return {"reference": campaign.independent_reference(q)}
    if "physical" in job:
        old = inherited.predict(job, old_state)
        if old["grade"] != "OPEN":
            return {"transfer": old}
        supplemental = transfer.produce(job["physical"], job["tip"])
        if supplemental["grade"] == "YES":
            return {"transfer": old, "asymmetric": supplemental}
        return {"transfer": old, "asymmetric": supplemental, "reference": campaign.independent_reference(q)}
    table = tables.get(job["arm"])
    slabs = table.thaw() if table is not None and q.sector < 0 else None
    receipt = point.classify(q, topology=tops["profiles"][job["arm"]]["cover"], slabs=slabs)
    if receipt["grade"] == "OPEN":
        return {"analytical": receipt, "reference": campaign.independent_reference(q)}
    return {"analytical": receipt}


def read_decision(mode, q, job, packet, tables, tops, old_state):
    def reference():
        evidence = packet["reference"]
        if not campaign.verify_reference(q, evidence):
            raise ValueError("timed reference evidence failed")
        return evidence["grade"]

    if mode == "reference":
        if set(packet) != {"reference"}:
            raise ValueError("reference mode contains an unmeasured route")
        return "reference", reference()
    if "physical" in job:
        evidence = packet["transfer"]
        if not inherited.read_prediction(job, evidence, old_state):
            raise ValueError("timed transfer evidence failed")
        if evidence["grade"] != "OPEN":
            if set(packet) != {"transfer"}:
                raise ValueError("extra transfer work outside route")
            return "transfer", evidence["grade"]
        supplemental = packet["asymmetric"]
        if not transfer.verify(job["physical"], job["tip"], supplemental):
            raise ValueError("timed asymmetric transfer evidence failed")
        if supplemental["grade"] == "YES":
            if set(packet) != {"transfer", "asymmetric"}:
                raise ValueError("extra asymmetric transfer work")
            return "asymmetric", "YES"
        if set(packet) != {"transfer", "asymmetric", "reference"}:
            raise ValueError("invalid fallback transfer roster")
        return "fallback", reference()
    receipt = packet["analytical"]
    if not verify_point.verify(q, receipt, topology=tops["profiles"][job["arm"]]["cover"]):
        raise ValueError("timed point evidence failed")
    route = analytic_route(receipt)
    if route == "table":
        table = tables.get(job["arm"])
        if table is None or q.sector >= 0 or not any(
                entry["edge_cover"] == receipt["proof"]["edges"] for entry in table.thaw()):
            raise ValueError("timed interval route has no admitted prepared envelope")
    if receipt["grade"] != "OPEN":
        if set(packet) != {"analytical"}:
            raise ValueError("extra point work outside route")
        return route, receipt["grade"]
    if set(packet) != {"analytical", "reference"}:
        raise ValueError("invalid point fallback roster")
    return "fallback", reference()


def one(mode, trial, schedule, inputs):
    started = perf_counter()
    registry, tops, exact, old_state = state(inputs)
    startup = perf_counter() - started
    preparation, tables, batches, seen = {}, {}, [], set()
    index = 0

    def build(label):
        begin = perf_counter()
        evidence = prepared.prepare(registry, tops)
        made = perf_counter()
        used = prepared.load(evidence, registry, tops)
        end = perf_counter()
        preparation[label] = {"producer_s": made - begin, "readback_s": end - made,
                              "table": evidence["sha256"]}
        return used

    if mode == "table":
        tables = build("cold")
    for batch_index, (name, jobs) in enumerate(schedule):
        begin, cpu = perf_counter(), process_time()
        samples = []
        for ordinal, job in enumerate(jobs):
            index += 1
            if mode == "hybrid" and index == THRESHOLD:
                tables = build(name)
            begin_sample = perf_counter()
            q, physical, request = target(job, exact)
            receipt = source_receipts(mode, q, job, tables, tops, old_state)
            middle = perf_counter()
            route, grade = read_decision(mode, q, job, receipt, tables, tops, old_state)
            end = perf_counter()
            samples.append({"mode": mode, "trial": trial, "batch": batch_index, "ordinal": ordinal,
                            "sequence": index, "request": request, "physical": physical, "grade": grade,
                            "route": route, "repeat": request in seen, "producer_s": middle - begin_sample,
                            "readback_s": end - middle, "evidence": receipt})
            seen.add(request)
        batches.append({"name": name, "batch": batch_index, "wall_s": perf_counter() - begin,
                        "cpu_s": process_time() - cpu, "samples": samples})
    return {"mode": mode, "trial": trial, "startup_s": startup, "preparation": preparation,
            "peak_rss_platform_units": getrusage(RUSAGE_SELF).ru_maxrss, "batches": batches}


def duration(value):
    if type(value) not in (float, int) or not isfinite(value) or value < 0:
        raise ValueError("invalid timing magnitude")


def verify_run(raw, mode, trial, schedule, tables, table_id, states):
    registry, tops, exact, old_state = states
    if (set(raw) != {"mode", "trial", "startup_s", "preparation", "peak_rss_platform_units", "batches"}
            or raw["mode"] != mode or raw["trial"] != trial):
        raise ValueError("wrong timing mode or trial")
    duration(raw["startup_s"])
    duration(raw["peak_rss_platform_units"])
    prepared_batch = next(name for i, (name, jobs) in enumerate(schedule)
                          if sum(len(j) for _, j in schedule[:i]) < THRESHOLD
                          <= sum(len(j) for _, j in schedule[:i]) + len(jobs))
    expected_prep = {"table": {"cold"}, "hybrid": {prepared_batch}}.get(mode, set())
    if set(raw["preparation"]) != expected_prep:
        raise ValueError("wrong preparation schedule")
    for row in raw["preparation"].values():
        if set(row) != {"producer_s", "readback_s", "table"} or row["table"] != table_id:
            raise ValueError("stale prepared table identity")
        duration(row["producer_s"])
        duration(row["readback_s"])
    seen = set()
    index = 0
    for batch_index, ((name, jobs), batch) in enumerate(zip(schedule, raw["batches"], strict=True)):
        if (set(batch) != {"name", "batch", "wall_s", "cpu_s", "samples"} or batch["name"] != name
                or batch["batch"] != batch_index or len(batch["samples"]) != len(jobs)):
            raise ValueError("wrong timing batch or sample count")
        duration(batch["wall_s"])
        duration(batch["cpu_s"])
        for ordinal, (job, sample) in enumerate(zip(jobs, batch["samples"], strict=True)):
            index += 1
            q, physical, identity = target(job, exact)
            expected = {"mode": mode, "trial": trial, "batch": batch_index, "ordinal": ordinal,
                        "sequence": index, "request": identity, "physical": physical, "repeat": identity in seen}
            if (set(sample) != set(expected) | {"grade", "route", "producer_s", "readback_s", "evidence"}
                    or any(sample[k] != value for k, value in expected.items())):
                raise ValueError("timing row detached from ordered physical request")
            seen.add(identity)
            duration(sample["producer_s"])
            duration(sample["readback_s"])
            active = tables if mode == "table" or (mode == "hybrid" and index >= THRESHOLD) else {}
            if (sample["route"], sample["grade"]) != read_decision(mode, q, job, sample["evidence"],
                                                                     active, tops, old_state):
                raise ValueError("timing label detached from underlying evidence")


def report(runs):
    by_mode = {}
    conflicts = []
    for trial in runs:
        ref = trial["measurements"]["reference"]["batches"]
        for mode in MODES[1:]:
            candidate = trial["measurements"][mode]["batches"]
            for a, b in zip(ref, candidate, strict=True):
                for left, right in zip(a["samples"], b["samples"], strict=True):
                    if {left["grade"], right["grade"]} == {"YES", "NO"}:
                        conflicts.append([trial["trial"], mode, left["sequence"], left["request"]])
    for mode in MODES:
        values = []
        for trial in runs:
            raw = trial["measurements"][mode]
            original = [s for b in raw["batches"][:-1] for s in b["samples"]]
            extra = raw["batches"][-1]["samples"]
            totals = sorted(r["producer_s"] + r["readback_s"] for r in original)
            prep = sum(x["producer_s"] + x["readback_s"] for x in raw["preparation"].values())
            wall = sum(b["wall_s"] for b in raw["batches"][:-1])
            # Hybrid preparation is inside the wall of the triggering batch.
            cost = raw["startup_s"] + wall + (prep if mode == "table" else 0)
            values.append({"setup_s": raw["startup_s"] + prep, "service_s": sum(totals), "total_s": cost,
                           "throughput": len(original) / cost if cost > 0 else None,
                           "p95_service_s": totals[ceil(.95 * len(totals)) - 1],
                           "peak_rss_platform_units": raw["peak_rss_platform_units"],
                           "original_grades": dict(Counter(v["grade"] for v in original)),
                           "original_routes": dict(Counter(v["route"] for v in original)),
                           "negative_x_grades": dict(Counter(v["grade"] for v in extra)),
                           "negative_x_routes": dict(Counter(v["route"] for v in extra))})
        by_mode[mode] = {"trials": values, "medians": {
            key: (median(round(row[key], 12) for row in values) if all(row[key] is not None for row in values)
                  else None) for key in
            ("setup_s", "service_s", "total_s", "throughput", "p95_service_s", "peak_rss_platform_units")}}
    for mode in MODES[1:]:
        by_mode[mode]["paired_total_s_delta_from_reference"] = median(
            a["total_s"] - b["total_s"] for a, b in zip(by_mode[mode]["trials"],
                                                        by_mode["reference"]["trials"], strict=True))
    return {"modes": by_mode, "proof_conflict": conflicts, "default": "direct"}


def produce(directory, context, upstream=None):
    schedule = frozen_schedule(context)
    records.write(directory / "timing-schedule.json", records.sealed({"batches": schedule}))
    with open_inputs(context) as inputs:
        registry, tops, _, _ = state(inputs)
        records.write(directory / "prepared-table.json", prepared.prepare(registry, tops))
        trials = []
        for index in range(TRIALS):
            order = MODES[index:] + MODES[:index]
            modes = {}
            for mode in order:
                with ProcessPoolExecutor(max_workers=1) as worker:
                    modes[mode] = worker.submit(one, mode, index + 1, schedule, inputs).result()
            trials.append({"trial": index + 1, "order": list(order), "measurements": modes})
    io.write_stream(directory / "timings.jsonl.gz", trials)
    records.write(directory / "timing-summary.json", records.sealed({
        "schema": SCHEMA, "environment": environment(), "workers": 1, "schedule": records.digest(schedule),
        "report": report(trials)}))


def read(directory, context, upstream=None):
    schedule = frozen_schedule(context)
    if records.unseal(records.read(directory / "timing-schedule.json")) != {"batches": schedule}:
        raise ValueError("benchmark input schedule differs from authenticated source")
    summary = records.unseal(records.read(directory / "timing-summary.json"))
    if (set(summary) != {"schema", "environment", "workers", "schedule", "report"}
            or summary["schema"] != SCHEMA or summary["workers"] != 1 or summary["schedule"] != records.digest(schedule)):
        raise ValueError("wrong benchmark metadata")
    table = records.read(directory / "prepared-table.json")
    trials = list(io.read_stream(directory / "timings.jsonl.gz"))
    with open_inputs(context) as inputs:
        states = state(inputs)
        tables = prepared.load(table, states[0], states[1])
        for index, trial in zip(range(TRIALS), trials, strict=True):
            order = MODES[index:] + MODES[:index]
            if (set(trial) != {"trial", "order", "measurements"} or trial["trial"] != index + 1
                    or trial["order"] != list(order) or set(trial["measurements"]) != set(order)):
                raise ValueError("timing trial roster changed")
            for mode in order:
                verify_run(trial["measurements"][mode], mode, index + 1, schedule, tables, table["sha256"], states)
    expected = report(trials)
    if summary["report"] != expected:
        raise ValueError("summary differs from reopened timing records")
    return expected
