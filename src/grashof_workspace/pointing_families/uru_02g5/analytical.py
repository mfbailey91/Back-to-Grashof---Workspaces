"""Replay writer and independent reader on immutable analytical requests."""

from collections import Counter
from fractions import Fraction as Q
from itertools import product
import json
from pathlib import Path

from ..uru_02g2 import records, triangles as V
from ..uru_02g4 import fresh, study
from . import boundary, boundary_reader, fidelity, geometry

SCHEMA = "uru.02g5.analytical-study.v1"
EXPECTED = {"registered": 396, "frozen-holdout": 180, "rear-singleton": 4, "oblique-rear": 180,
            "clipped-seam": 36, "arm02-circle": 96, "geometry": 1}
FILES = ("inputs.json", "boundary-patches.json", "boundary-cuts.jsonl", "geometry.json")


def source_requests(previous, integration, kit, brief, g4_run, g5_kit):
    frozen = study.open_study(previous, integration, kit, brief)
    fresh_path = records.member(g4_run, "surface/fresh-roster.json")
    circle_path = records.member(g5_kit, "observed/arm02_circle.json")
    roster = records.unseal(records.read(fresh_path))
    reference = records.read(circle_path)
    profiles = {case: physical for _, case, physical, _ in frozen.units}
    rows = []

    def append(case, stratum, key, p, q, probes, evidence):
        request = {"case": case, "stratum": stratum, "source_request": key,
                   "start": list(map(str,p)), "finish": list(map(str,q)),
                   "probes": [[str(t), grade] for t,grade in probes.items()], "reference": evidence}
        request["request_id"] = physical_request(profiles[case], request)
        rows.append(request)

    for case, physical, stratum, key, (p, q, probes, expected) in study.requests(frozen):
        field = "contact" if stratum == "rear-singleton" else "crossings"
        append(case,stratum,key,p,q,probes,{field:[[str(a),str(b)] for a,b in expected]})
    for case, physical in profiles.items():
        for row in roster[case]["rows"]:
            p,q,probes = fresh.independently_check_probes(physical,row)
            evidence = {"crossings":row["proof"]} if row["stratum"]=="oblique-rear" else {}
            append(case,row["stratum"],row["edge_id"],p,q,probes,evidence)
    for ref, sy, sz, reversed_order in product(reference["controls"], (1,-1), (1,-1), (False,True)):
        x = -Q(ref["X"])
        z = sz*Q(reference["abs_z"])
        p,q = ((x,0,z),(x,sy*Q(3,10),z))
        ends = [[Q(0),Q(0)],[Q(1),Q(1)]]
        exclusion = ref["open_exclusion"]
        if exclusion:
            roots = [[Q(x)*Q(10,3) for x in exclusion[field]] for field in ("lower","upper")]
            if reversed_order:
                roots = [[1-b,1-a] for a,b in roots[::-1]]
            ends[1:1] = roots
        if reversed_order:
            p,q=q,p
        key = f"{ref['X']}:{sy}:{sz}:{int(reversed_order)}"
        append("02-typical90","arm02-circle",key,p,q,{Q(0):"YES",Q(1):"YES"},
               {"intervals":[list(map(str,v)) for v in ends]})
    inputs = {"profiles": profiles, "requests": rows,
              "source_sha256": {"g4-fresh-roster":records.sha(fresh_path),
                                "g5-circle-reference":records.sha(circle_path), **frozen.hashes}}
    validate_inputs(inputs)
    return inputs


def physical_request(physical, row):
    return records.digest({"physical_id":boundary.describe(physical)["physical_id"], "task":"full-pointing",
                           "frame":"shoulder-xyz", "units":"model", "start":row["start"], "finish":row["finish"]})


def validate_inputs(inputs):
    rows, profiles = inputs["requests"], inputs["profiles"]
    counts = Counter(row["stratum"] for row in rows)
    expected = {key:value for key,value in EXPECTED.items() if key!="geometry"}
    if counts!=expected:
        raise ValueError("analytical request roster changed")
    keys = {(row["stratum"],row["request_id"]) for row in rows}
    if len(keys)!=len(rows) or any(row["request_id"]!=physical_request(profiles[row["case"]],row) for row in rows):
        raise ValueError("repeated or detached ordered physical request")


def overlap(expected, got):
    return len(expected)==len(got) and all(max(Q(a),Q(c))<=min(Q(b),Q(d))
                                      for (a,b),(c,d) in zip(expected,got,strict=True))


def evaluate(physical, row, candidate):
    if V.vector(candidate["start"])!=V.vector(row["start"]) or V.vector(candidate["finish"])!=V.vector(row["finish"]):
        raise ValueError("serialized cut detached from the exact ordered request")
    packet = boundary_reader.reopen(physical,candidate)
    if packet["status"]!="ACCEPT":
        raise ValueError("physical cut unresolved")
    evidence = row["reference"]
    if evidence.keys()=={"crossings"} and not overlap(evidence["crossings"],fidelity.roots(packet)):
        raise ValueError("independent frozen crossing enclosures disagree")
    if evidence.keys()=={"intervals"}:
        current = [item[side] for item in packet["intervals"] for side in ("start","finish")]
        if packet["contacts"] or not overlap(evidence["intervals"], current):
            raise ValueError("independent equatorial spans disagree")
    if evidence.keys()=={"contact"} and (packet["intervals"]
            or [item["parameter"] for item in packet["contacts"]]!=evidence["contact"]):
        raise ValueError("exact contact stratum lost")
    if any(fidelity.grade_at(physical, packet, Q(t))!=grade for t,grade in row["probes"]):
        raise ValueError("detached independent point grade")


def disposition(physical, row, candidate):
    try:
        evaluate(physical,row,candidate)
    except (ArithmeticError, KeyError, TypeError, ValueError) as error:
        return {"status":"PARTIAL","reason":str(error)}
    return {"status":"ACCEPT","reason":None}


def check_ledger(output, inputs, *, create):
    profiles, rows = inputs["profiles"], inputs["requests"]
    counts = Counter()
    missing = []
    path = output / "boundary-cuts.jsonl"
    with path.open("xb" if create else "rb") as stream:
        for row in rows:
            physical = profiles[row["case"]]
            if create:
                packet = boundary.cut(physical,row["start"],row["finish"])
                saved = {"request_id":row["request_id"],"packet":packet}
            else:
                raw = stream.readline()
                saved = json.loads(raw)
                packet = saved["packet"]
                if saved["request_id"]!=row["request_id"] or records.encoded(saved)!=raw:
                    raise ValueError("detached row or noncanonical cut wire")
            state = disposition(physical,row,packet)
            if create:
                stream.write(records.encoded({**saved,**state}))
            elif state != {name:saved[name] for name in ("status","reason")}:
                raise ValueError("stored cut disposition differs from independent readback")
            if state["status"]=="ACCEPT":
                counts[row["stratum"]]+=1
            else:
                missing.append({"request_id": row["request_id"], "source_request": row["source_request"],
                                "stratum": row["stratum"], "reason": state["reason"]})
        if not create and stream.read(1):
            raise ValueError("extra request in recorded cut ledger")
    challenge = profiles["02-typical90"]
    if create:
        try:
            result = {"status":"ACCEPT","proof":geometry.controls(challenge)}
        except (ArithmeticError, KeyError, TypeError, ValueError) as error:
            result = {"status":"PARTIAL","reason":str(error)}
        records.write(output/"geometry.json",result)
    else:
        result = records.read(output/"geometry.json")
        if result["status"]=="ACCEPT":
            geometry.controls(challenge,saved=result["proof"])
        elif result["status"]!="PARTIAL" or not result["reason"]:
            raise ValueError("invalid held geometry disposition")
    if result["status"]=="ACCEPT":
        counts["geometry"]+=1
    else:
        missing.append({"stratum":"geometry","reason":result["reason"]})
    files = {name: records.sha(records.member(output,name)) for name in FILES}
    return {"schema":SCHEMA,"status":"ACCEPT" if counts==EXPECTED else "PARTIAL","checked":dict(counts),
            "expected":EXPECTED,"missing":missing,"file_sha256":files,
            "scope":"calibrated Typical90 analytical cuts and closed strata"}


def produce(previous, integration, kit, brief, g4_run, g5_kit, output):
    previous,integration,kit,brief,g4_run,g5_kit,output = map(Path,(previous,integration,kit,brief,g4_run,g5_kit,output))
    inputs = source_requests(previous,integration,kit,brief,g4_run,g5_kit)
    output.mkdir(exist_ok=True)
    for name,value in (("inputs.json",inputs),("boundary-patches.json",
                       {case:boundary.describe(physical) for case,physical in inputs["profiles"].items()})):
        with (output/name).open("xb") as stream:
            stream.write(records.encoded(records.sealed(value)))
    report = check_ledger(output,inputs,create=True)
    with (output/"summary.json").open("xb") as stream:
        stream.write(records.encoded(records.sealed(report)))
    return report


def verify(output, *, source=None):
    """Read every serialized analytical result; optional source rebinds the frozen roster."""
    output = Path(output)
    summary = records.unseal(records.read(records.member(output,"summary.json")))
    if set(summary["file_sha256"])!=set(FILES) or any(
            records.sha(records.member(output,name))!=value for name,value in summary["file_sha256"].items()):
        raise ValueError("analytical stage file identity changed")
    inputs = records.unseal(records.read(output/"inputs.json"))
    expected = {case:boundary.describe(physical) for case,physical in inputs["profiles"].items()}
    if expected!=records.unseal(records.read(output/"boundary-patches.json")):
        raise ValueError("clipped primitive inventory changed")
    validate_inputs(inputs)
    if source is not None and inputs!=source_requests(*map(Path,source)):
        raise ValueError("local requests differ from authenticated frozen inputs")
    checked = check_ledger(output,inputs,create=False)
    if checked!=summary:
        raise ValueError("summarized analytical decisions changed")
    return checked
