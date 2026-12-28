"""D01 production and independent reopening of exact-task mutation evidence."""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

from ..uru_02f.request import DIRECTED_HEADING, REACH, encoded
from ..uru_02f5f import baseline as io
from ..uru_02f5f1 import point, scope
from ..uru_02f5g.scope import ARMS, BASE, profile
from ..uru_02f5h import transfer as legacy_transfer
from ..uru_02g1 import point_stage, points, prepared, timings, transfer

from . import point_binding, point_evidence, records


def _expect_rejection(call):
    try:
        call()
    except ValueError:
        return True
    raise ValueError("mutated exact request was admitted")


def query_controls(parent):
    """Exercise both failing orders from the real published arm 06 table."""
    authoritative = records.read(parent / "stages/C03/prepared-table.json")
    member = authoritative["profiles"]["06"]
    table = prepared.Table("06", member["physical_id"], encoded(member["entries"]))
    physical = member["physical"]

    def scoped(x, z):
        return scope.request(physical, (x, "0", z), registry=points.CATALOG)

    yes, no = scoped("-1.3", "0.1"), scoped("-1.25", "0.2")
    direct = (scoped("-0.9952734382603", "0.831648834"), scoped("-0.9952538", "0.8320621"))
    rows = []
    for label, supplied, pair in (("table", table, (yes, no)), ("direct", None, direct)):
        for target, stale in (pair, pair[::-1]):
            old = point.classify(target, slabs=supplied.thaw() if supplied else None)
            genuine = point_binding.evaluate(target, supplied)
            if old != genuine:
                raise ValueError("ordinary calibrated result changed")
            duplicate = replace(stale, q=replace(stale.q, coordinates=target.q.coordinates),
                                query_id=target.query_id)
            wrong = point.classify(duplicate, slabs=supplied.thaw() if supplied else None)
            if old["grade"] == wrong["grade"] or old["query_id"] != wrong["query_id"]:
                raise ValueError("archived contradictory exact-tip defect did not reproduce")
            # Check lookup, dispatch, warm cache and proof readback separately.
            if not _expect_rejection(lambda: point_binding.evaluate(duplicate, supplied)):
                raise ValueError("stale target reached a solver")
            if not _expect_rejection(lambda: point_binding.batch((target, duplicate), supplied)):
                raise ValueError("stale target entered mixed batch")
            if point_binding.verify(duplicate, wrong):
                raise ValueError("reader accepted a stale target")
            if not _expect_rejection(lambda: point_binding.evaluate(duplicate, supplied)):
                raise ValueError("warm cache returned a stale target")
            rows.append({"route": label, "request": old["query_id"], "tip": old["tip"],
                         "verified_grade": old["grade"], "old_false_grade": wrong["grade"],
                         "borrowed_tip": wrong["tip"], "lookup": "rejected", "batch": "rejected",
                         "readback": "rejected", "warm": "rejected"})
    receipt = point_binding.evaluate(yes, table)
    receipt["grade"] = "NO"
    detached = point_binding.evaluate(yes, table)
    if detached["grade"] != "YES" or timings.analytic_route(detached) != "table":
        raise ValueError("mutation of returned packet affected next read")
    affected = []
    for field in ("abc", "axes", "stops_deg"):
        substitute = deepcopy(physical)
        if field == "stops_deg":
            substitute[field][5] = ["0", "0"]
        else:
            substitute[field].reverse()
        if point_binding.check_query(replace(yes, physical_wire=encoded(substitute))):
            raise ValueError("detached physical profile admitted")
        affected.append(field)
    first = scope.request(physical, yes.tip, registry=points.CATALOG, task=DIRECTED_HEADING, ray=("1", "2", "3"))
    later = scope.request(physical, yes.tip, registry=points.CATALOG, task=DIRECTED_HEADING, ray=("1", "3", "2"))
    if point_binding.check_query(replace(first, q=later.q)) or point_binding.check_query(replace(first, task=REACH)):
        raise ValueError("detached heading or task admitted")
    affected.extend(("heading", "task"))
    numeric = deepcopy(yes.q)
    object.__setattr__(numeric.query, "normalized_target", (0., 0., 0.))
    if point_binding.check_query(replace(yes, q=numeric)):
        raise ValueError("detached derived numerical chart admitted")
    return {"genuine_table_source": authoritative["sha256"], "paired_orders": rows,
            "modified_physical_fields": affected, "modified_derived_fields": ["normalized_target"],
            "returned_receipt_isolated": True}


def evidence_controls(parent):
    c02 = parent / "stages/C02"
    positives = zip(io.read_stream(c02 / "blind-candidate.jsonl.gz"),
                    io.read_stream(c02 / "blind-independent.jsonl.gz"), strict=True)
    genuine, evidence = next((a, b) for a, b in positives if a["combined"] == b["disk"]["grade"] == "YES")
    job = genuine["physical"], genuine["tip"]
    if point_evidence.read_archived_blind(job, evidence) != "YES":
        raise ValueError("ordinary blind channels failed")
    duplicated = {**evidence, "heading": {"method": "bounded-variable-disk", "grade": "YES",
                                           "proof": evidence["disk"]}}
    duplicated = points.seal({k: v for k, v in duplicated.items() if k != "sha256"})
    if point_stage.verify_blind(job, duplicated) != "YES":
        raise ValueError("frozen duplicate disk control did not reproduce")
    _expect_rejection(lambda: point_evidence.read_archived_blind(job, duplicated))
    stripped = deepcopy(evidence)
    disk = stripped["disk"]
    disk.update(tree=disk["tree"][:-1], examined=disk["examined"] - 1)
    stripped["disk"] = points.seal({k: v for k, v in disk.items() if k != "sha256"})
    stripped = points.seal({k: v for k, v in stripped.items() if k != "sha256"})
    _expect_rejection(lambda: point_evidence.read_archived_blind(job, stripped))
    c03 = parent / "stages/C03"
    models = {transfer.physical_id(row["physical"]): row["physical"]
              for row in records.read(c03 / "transfer-challenges.json")["jobs"]}
    transferred = next(row for row in io.read_stream(c03 / "transfers.jsonl.gz")
                       if len(row["checks"]) == 2 and row["grade"] == "YES"
                       and row["physical_id"] in models)
    physical = models[transferred["physical_id"]]
    tip = transferred["tip"]
    if not point_evidence.verify_archived_transfer(physical, tip, transferred):
        raise ValueError("ordinary archived transfer failed")
    false_open = deepcopy(transferred)
    row = false_open["checks"][-1]
    row["disk"].update(grade="OPEN", reason="disk-depth-budget", tree="", examined=0)
    row["disk"] = points.seal({k: v for k, v in row["disk"].items() if k != "sha256"})
    false_open["grade"] = "OPEN"
    false_open = points.seal({k: v for k, v in false_open.items() if k != "sha256"})
    if not transfer.verify(physical, tip, false_open) or point_evidence.verify_archived_transfer(physical, tip, false_open):
        raise ValueError("false OPEN was not rejected independently")
    return {
        "duplicate_disk": {"request": evidence["request"], "old_accepted": True, "new": "REJECT"},
        "removed_partition_leaf": {"request": evidence["request"], "new": "REJECT"},
        "zero_work_transfer": {"request": transferred["request"], "old_accepted": True, "new": "REJECT"},
    }


def audit_timing(parent, older):
    """Reindex every frozen measurement against its exact scheduled request."""
    sequence = timings.frozen_schedule(SimpleNamespace(parent=older))
    roster = points.CATALOG, {arm: profile(lengths, BASE) for arm, lengths in ARMS.items()}
    if [len(rows) for _, rows in sequence] != [*timings.COUNTS, 36]:
        raise ValueError("unexpected frozen timing schedule")
    expected = []
    for name, group in sequence:
        batch = []
        for job in group:
            q, physical, identity = timings.target(job, roster)
            if "physical" in job:
                target = legacy_transfer.query(job["physical"], job["tip"])
                if not point_binding.verify_request(target, q.q):
                    raise ValueError("archived transfer task rebuilt inconsistently")
            else:
                point_binding.require_query(q)
            batch.append((job, q, physical, identity))
        expected.append((name, batch))
    observed = list(io.read_stream(parent / "stages/C03/timings.jsonl.gz"))
    count = Counter()
    grades = defaultdict(set)
    for index, trial in zip(range(timings.TRIALS), observed, strict=True):
        order = timings.MODES[index:] + timings.MODES[:index]
        if trial["trial"] != index + 1 or trial["order"] != list(order) or set(trial["measurements"]) != set(order):
            raise ValueError("frozen trial order differs")
        count["trials"] += 1
        for mode in order:
            measurement = trial["measurements"][mode]
            if measurement["mode"] != mode or measurement["trial"] != index + 1:
                raise ValueError("detached measurement header")
            seen, ordinal = set(), 0
            for b, (batch, (name, jobs)) in enumerate(zip(measurement["batches"], expected, strict=True)):
                if batch["name"] != name or batch["batch"] != b:
                    raise ValueError("frozen batch order differs")
                for j, (sample, (job, query, physical, identity)) in enumerate(zip(batch["samples"], jobs, strict=True)):
                    ordinal += 1
                    fields = {"mode": mode, "trial": index + 1, "batch": b, "ordinal": j, "sequence": ordinal,
                              "request": identity, "physical": physical, "repeat": identity in seen}
                    if any(sample[k] != value for k, value in fields.items()):
                        raise ValueError("detached timing identity")
                    seen.add(identity)
                    count["bound_samples"] += 1
                    grades[identity].add(sample["grade"])
                    if mode == "reference" or "physical" in job:
                        if "analytical" in sample["evidence"]:
                            raise ValueError("unexpected measured analytical channel")
                        continue
                    receipt = sample["evidence"]["analytical"]
                    if (receipt["query_id"] != identity or receipt["physical_id"] != physical
                            or receipt["task"] != query.task or receipt["tip"] != list(map(str, query.tip))
                            or receipt["physical"] != query.physical):
                        raise ValueError("legacy analytical receipt is detached from exact task")
                    count["bound_analytical"] += 1
                    count["analytical_" + sample["route"]] += 1
    count["distinct_requests"] = len(grades)
    count["opposite_decisive_grades"] = sum({"YES", "NO"} <= grade for grade in grades.values())
    count["binding_failures"] = 0
    return dict(count)


MUTATIONS = (
    ("M03", "REJECT", "both real table orders and warm cache"),
    ("M04", "REJECT", "direct dispatch and mixed batch"),
    ("M05", "REJECT", "lengths, axes, J6, heading and purpose"),
    ("M06", "REJECT", "nested wire and numerical chart"),
    ("M07", "REJECT", "duplicate disk in heading channel"),
    ("M08", "REJECT", "zero-work exhaustion after resealing"),
    ("M09", "BLOCKED", "evaluated on the D07 matched-disk proof roster"),
    ("M10", "REJECT", "removed interior partition leaf"),
)


def evidence(context):
    return {"query": query_controls(context.parent), "proofs": evidence_controls(context.parent),
            "audit": audit_timing(context.parent, context.older)}


def _csv():
    return "id,outcome,reason\n" + "".join(f"{code},{status},{reason}\n" for code, status, reason in MUTATIONS)


def produce(directory, context, upstream):
    verified = evidence(context)
    records.write(directory / "binding.json", {"query": verified["query"], "proofs": verified["proofs"]})
    records.write(directory / "archive_audit.json", verified["audit"])
    (directory / "mutations.csv").write_text(_csv())


def read_stage(directory, context, upstream):
    verified = evidence(context)
    if (records.read(directory / "binding.json") != {"query": verified["query"], "proofs": verified["proofs"]}
            or records.read(directory / "archive_audit.json") != verified["audit"]
            or (directory / "mutations.csv").read_text() != _csv()):
        raise ValueError("D01 saved acceptance differs from exact-task independent readback")
    return records.result("D01", [
        records.claim("exact-target-binding", "ACCEPT", "table, direct, batch, warm and independent readback",
                      proof=("binding.json",)),
        records.claim("semantic-mutations", "ACCEPT", "seven D01 controls reopened. M09 belongs to D07.",
                      proof=("mutations.csv",)),
        records.claim("archive-schedule-binding", "ACCEPT", "every archived measurement bound by exact task and order",
                      proof=("archive_audit.json",)),
    ], verified["audit"])
