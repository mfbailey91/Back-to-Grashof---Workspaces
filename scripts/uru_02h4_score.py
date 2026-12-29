#!/usr/bin/env python3
"""Draw, reference and compare one sealed 02H.4 physical holdout."""

import argparse
import csv
import resource
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import sqrt
from pathlib import Path
from time import monotonic

import numpy as np
import uru_02h1_score as h1
import uru_02h3_compare as h3

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2 import triangles as vec
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02g2.surface_checks import section, section_area
from grashof_workspace.pointing_families.uru_02h import (
    comparison,
    transfer_area,
    transfer_challenges,
)
from grashof_workspace.pointing_families.uru_02h.brep import sections

STAGE = "02H.4"
FREEZE = "uru.02h4.candidate-freeze.v1"
SCIENCE = "uru.02h4.transfer-comparison.v1"
CASES = ("01-typical90", "02-typical90", "06-typical90")


def emit(path, data, *, verify=False):
    body = records.encoded(records.sealed(data))
    if verify:
        if path.read_bytes() != body:
            raise ValueError(f"reopen changed {path.name}")
    else:
        with path.open("xb") as stream:
            stream.write(body)


def bound_file(root, token, digest):
    path = records.member(root, token)
    if records.sha(path) != digest:
        raise ValueError(f"candidate freeze input changed: {token}")
    return path


def freeze(args):
    root = args.run
    freeze_path = records.member(root, "requests/candidate-freeze.json")
    manifest = records.unseal(records.read(freeze_path))
    if (manifest["schema"] != FREEZE or manifest["stage"] != STAGE
            or manifest["challenge_source_sha256"] != records.sha(Path(transfer_challenges.__file__))):
        raise ValueError("candidate freeze does not bind the locked challenge program")
    baseline_cards = h1.models(args.kit)
    bound_file(args.h1, "results/candidates.json", manifest["historic_candidates_sha256"])
    roster = bound_file(args.h1, "requests/comparison.json", manifest["historic_roster_sha256"])
    archive = records.unseal(records.read(roster))
    card_keys = {case: archive["cases"][case]["physical_id"] for case in CASES}
    historic_seal, historic = h1.candidates(args.h1/"results/candidates.json", baseline_cards, args.h1, args.frozen)
    if historic_seal != archive["candidate_sha256"]:
        raise ValueError("inherited roster is detached from its original wires")
    slots = set()
    graph_paths = {}
    for row in manifest["candidates"]:
        slot = row["case"], row["level"]
        if slot in slots or row["physical_id"] != card_keys[row["case"]]:
            raise ValueError("candidate freeze has duplicate or detached physical slot")
        slots.add(slot)
        if row["status"] == "SEALED":
            for key in ("graph", "candidate", "wire"):
                bound_file(root, row[key], row[key+"_sha256"])
            old = graph_paths.setdefault(row["case"], row["graph"])
            if old != row["graph"]:
                raise ValueError("one arm has multiple parent B-reps")
            packet = records.unseal(records.read(records.member(root, row["wire"])))
            if (packet["physical_id"] != row["physical_id"] or packet["candidate_file_sha256"] != row["candidate_sha256"]
                    or packet["wire"]["level"] != row["level"]):
                raise ValueError("wire is detached from its sealed candidate")
            for fmt, field in (("JS", "mesh"), ("OBJ", "obj")):
                bound_file((root/row["wire"]).parent, packet["wire"][field], packet["format_sha256"][fmt])
        elif row["status"] == "PARTIAL":
            bound_file(root, row["hold"], row["hold_sha256"])
        else:
            raise ValueError("unknown frozen B-rep candidate status")
    if slots != {(case, level) for case in CASES for level in (1, 2, 3)}:
        raise ValueError("freeze must carry all nine B-rep slots, including holds")
    return records.sha(freeze_path), manifest, archive, baseline_cards, historic, graph_paths


def draw_case(physical, archived, seed, bound):
    exclude = {r["request_id"] for lane in ("lines", "planes") for r in archived[lane]}
    return transfer_challenges.draw(physical, seed, bound, excluded=exclude)


def roster_body(args, freeze_state, seed):
    bound, _, archived, cards, _, _ = freeze_state
    groups = {case: draw_case(cards[case], archived["cases"][case], seed, bound) for case in CASES}
    return {"schema": transfer_challenges.SCHEMA, "stage": STAGE, "freeze_file_sha256": bound,
            "external_seed": seed, "policy": transfer_challenges.policy(), "cases": groups}


def read_roster(args, freeze_state):
    path = records.member(args.run, "requests/holdout.json")
    packet = records.unseal(records.read(path))
    emit(path, roster_body(args, freeze_state, packet["external_seed"]), verify=True)
    return records.sha(path), packet


def plane_reference(physical, graph, row, historical=False):
    raw = row["plane"]
    plane = Plane.create(raw["normal"], raw["offset"])
    if raw != plane.wire():
        raise ValueError("plane basis differs from the sealed request")
    exact = None
    if graph:
        exact = sections.plane(graph, raw["normal"], raw["offset"])
        sections.reopen(graph, exact)
    if historical:
        inherited, independent = row["reference"], row["independent_reference"]
    else:
        inherited = None
        independent = comparison.independent_area(physical, plane)
    if not plane.normal[2] or (historical and not row["historical_reference_present"]):
        grids = None
    else:
        grids = transfer_area.samples(physical, plane)
    expected = None
    if exact and exact["status"] == "ACCEPT" and plane.normal == (0, 0, 1):
        outer = sum(map(Q, physical["abc"][:2]))-Q(physical["abc"][2])
        if 0 < outer-abs(plane.offset) <= Q(1, 100) and exact["dimension"] == 2:
            expected = 1
    return {"request": row, "analytical_plane": exact, "expected_loops": expected,
            "eligibility": "ELIGIBLE" if independent and independent["status"] == "MEASURED" else "REFERENCE_OPEN",
            "independent_area": independent, "historical_area": inherited, "overlap_grids": grids}


def line_reference(physical, graph, row):
    if row.get("eligibility") == "DUPLICATE":
        return {"request": row, "eligibility": "DUPLICATE", "reason": "Physical request repeats a sealed registration."}
    p, q = row["start"], row["finish"]
    if graph:
        packet = sections.line(graph, p, q)
        sections.reopen(graph, packet)
        if packet["status"] != "ACCEPT":
            return {"request": row, "eligibility": "REFERENCE_OPEN", "analytical": packet}
        if row["family"] == "clipped-seam" and not any(
            event["features"] and not event["request"] for event in packet["events"]
        ):
            return {"request": row, "eligibility": "INAPPLICABLE", "analytical": packet,
                    "reason": "The section found no active interior physical boundary feature."}
        payload = h3.analytical_line(graph, {"direction": [p, q], "tag": row["request_id"]})
    else:
        old = comparison.exact_line(physical, p, q)
        if old["status"] != "ACCEPT":
            return {"request": row, "eligibility": "REFERENCE_OPEN", "analytical": old}
        if row["family"] == "clipped-seam" and not (old["brackets"] or old["contacts"] or old["two_yes_tangencies"]):
            return {"request": row, "eligibility": "INAPPLICABLE", "analytical": old,
                    "reason": "The independent section found no active interior physical boundary feature."}
        direction = vec.subtract(vec.vector(q), vec.vector(p))
        payload = {"finite_scoring_reference": old, "line_length_model_units": sqrt(float(vec.dot(direction, direction))),
                   "span_count": old["span_count"]}
    return {"request": row, "eligibility": "ELIGIBLE", "authority": payload}


def historical_line_requests(case, archived):
    if case != "02-typical90":
        return []
    contacts = {"lateral": "historical-connected", "genuine-gap": "historical-true-gap", "false-gap": "historical-false-gap"}
    requests = [
        {"request_id": row["request_id"], "family": contacts[row["group"]],
         "historical_id": row["historical_id"], "start": row["reference"]["start"],
         "finish": row["reference"]["finish"], "kind": "segment"}
        for row in archived["lines"] if row["group"] in contacts
    ]
    if (Counter(row["family"] for row in requests) != {"historical-connected": 32, "historical-true-gap": 4,
                                                      "historical-false-gap": 2}
            or len({row["request_id"] for row in requests}) != len(requests)):
        raise ValueError("Arm 02 longitudinal control roster changed")
    return requests


def case_references(work):
    case, physical, graph_path, archived, drawn = work
    graph = records.unseal(records.read(graph_path))["graph"] if graph_path else None
    old_lines = historical_line_requests(case, archived)
    older = [row for row in archived["planes"] if row["source"] == "02G.5-plane-roster"]
    if len(older) != 33 or sum(r["historical_reference_present"] for r in older) != 20:
        raise ValueError("inherited section area denominator changed")
    lines = [line_reference(physical, graph, r) for r in drawn if r["kind"] == "segment"]
    planes = [(plane_reference(physical, graph, r) if r["eligibility"] != "DUPLICATE" else
               {"request": r, "eligibility": "DUPLICATE"}) for r in drawn if r["kind"] == "plane"]
    return case, {"unseen_lines": lines, "unseen_planes": planes,
                  "historical_lines": [line_reference(physical, graph, r) for r in old_lines],
                  "historical_planes": [plane_reference(physical, graph, r, historical=True) for r in older]}


def references(args, state, roster):
    _, _, archived, cards, _, graphs = state
    roster_sha, body = roster
    work = [(case, cards[case], args.run/graphs[case] if case in graphs else None,
             archived["cases"][case], body["cases"][case]) for case in CASES]
    path = args.run/"requests/holdout-references.json"
    with ProcessPoolExecutor(max_workers=min(args.jobs, len(work))) as workers:
        results = dict(workers.map(case_references, work))
    emit(path, {"schema": SCIENCE, "stage": STAGE, "roster_file_sha256": roster_sha, "cases": results},
         verify=args.action == "verify-references")
    print("Read all three analytical reference cohorts.", flush=True)


def measure_line(mesh, index, item, scale):
    request = item["request"]
    if item["eligibility"] != "ELIGIBLE":
        return {"request_id": request["request_id"], "family": request["family"], "grade": item["eligibility"],
                "observed": None}
    authority = item["authority"]
    observed = h3.measure_line(mesh, index, authority, scale)
    expected = authority["span_count"]
    counts = observed["intervals"]
    grade = observed["score"]["grade"]
    # A topology assertion is only recorded when the independently decoded
    # span roster is decisive. Numerical estimates retain the unchanged gates.
    if grade == "PASS" and counts["status"] != "OBSERVED":
        grade = "WIRE_OPEN"
    if counts.get("span_count") is not None and counts["span_count"] != expected:
        grade = "FAIL"
    return {"request_id": request["request_id"], "family": request["family"], "grade": grade,
            "expected_spans": expected, "observed": observed}


def measure_plane(mesh, item, scale):
    request = item["request"]
    if item["eligibility"] == "DUPLICATE":
        return {"request_id": request["request_id"], "family": request["family"], "status": "DUPLICATE"}
    raw = request["plane"]
    plane = Plane.create(raw["normal"], raw["offset"])
    segments, loops, opens, contacts, coincident = section(mesh, plane)
    observed = section_area(segments, plane.normal)
    independent = item["independent_area"] or {}
    area = comparison.area_grade(observed, independent, scale)
    if item["overlap_grids"] is not None:
        difference = transfer_area.symmetric_difference(
            segments, item["overlap_grids"], area["reference_area_model2"], observed, open_chains=opens,
            analytical_error=independent.get("estimated_error_model2") or 0.,
        )
    else:
        difference = {"status": "REFERENCE_OPEN", "reason": "No numerical slice-chord quadrature in this plane."}
    expected = item["expected_loops"]
    status = "WIRE_OPEN" if opens else item["eligibility"]
    return {"request_id": request["request_id"], "family": request["family"], "status": status,
            "observed_area_model2": observed, **area, "reference_error_estimate_model2": independent.get("estimated_error_model2"),
            "loops": loops, "open_chains": opens, "contacts": contacts, "coincident_strata": coincident,
            "expected_loops": expected, "loop_match": None if expected is None or opens else loops == expected,
            "symmetric_difference": difference}


def historical_planes(mesh, item, scale):
    results = []
    for reference in item["historical_planes"]:
        request = reference["request"]
        if not request["historical_reference_present"]:
            results.append({"request_id": request["request_id"], "status": "NO_HISTORICAL_AREA_REFERENCE"})
            continue
        raw = request["plane"]
        plane = Plane.create(raw["normal"], raw["offset"])
        measured = comparison.observe_plane(mesh, plane, request["reference"], scale)
        results.append({"request_id": request["request_id"], "status": "OBSERVED", **measured})
    return results


def archival_planes(fmt, archived_candidate, references, inventory):
    measured = archived_candidate["formats"][fmt]
    if measured["wire_sha256"] != inventory["format_sha256"][fmt]:
        raise ValueError("historical area observation is detached from its actual wire")
    prior = {r["request_id"]:r for r in measured["planes"] if r["source"] == "02G.5-plane-roster"}
    results = []
    for reference in references["historical_planes"]:
        request = reference["request"]
        exam = prior[request["request_id"]]
        if exam["plane"] != request["plane"] or exam["reference"] != request["reference"]:
            raise ValueError("historical area observation binds a different scientific request")
        if not request["historical_reference_present"]:
            results.append({"request_id": request["request_id"], "status": "NO_HISTORICAL_AREA_REFERENCE"})
        else:
            results.append({"request_id": request["request_id"], "status": "RETAINED_HASH_BOUND", **exam["measurement"]})
    return results


def score_format(mesh, fmt, references, scale, archival, provenance):
    index = comparison.index_wire(mesh)
    unseen = [measure_line(mesh, index, item, scale) for item in references["unseen_lines"]]
    history = [measure_line(mesh, index, item, scale) for item in references["historical_lines"]]
    planes = [measure_plane(mesh, item, scale) for item in references["unseen_planes"]]
    prior = (historical_planes(mesh, references, scale) if archival is None else
             archival_planes(fmt, archival, references, provenance))
    numerical = [r for r in planes if r["status"] == "ELIGIBLE"]
    return {"format": fmt, "status": "MEASURED", "unseen_lines": unseen, "historical_lines": history,
            "unseen_planes": planes, "historical_planes": prior,
            "unseen_area_summary": comparison.area_summary(numerical),
            "historical_area_summary": comparison.area_summary(r for r in prior if "relative_error" in r)}


def worker(job):
    label, candidate, references, scale, run, historical, frozen, verify, refs_sha = job
    target = run/"results/holdout"/(label+".json")
    started = monotonic()
    clocks = {}
    if candidate["method"] == "B" and candidate["status"] == "PARTIAL":
        result = {"label": label, "status": "PARTIAL", "candidate": candidate, "formats": {},
                  "hold": records.read(records.member(run, candidate["hold"]))}
    else:
        if candidate["method"] == "B":
            root = (run/candidate["wire"]).parent
            wire = records.unseal(records.read(records.member(run, candidate["wire"])))
            descriptor = wire["wire"]
            paths = {"JS": records.member(root, descriptor["mesh"]), "OBJ": records.member(root, descriptor["obj"])}
            archival = None
            provenance = {**candidate, "format_sha256": wire["format_sha256"], "triangles": descriptor["triangles"]}
        else:
            paths = h1._candidate_roots(candidate, historical, frozen)
            descriptor = candidate["wire"]
            archival = records.unseal(records.read(records.member(historical, f"results/comparison/{label}.json")))
            if archival["candidate"] != candidate:
                raise ValueError("historical measurements bind another candidate")
            provenance = candidate
        if {fmt: records.sha(path) for fmt, path in paths.items()} != provenance["format_sha256"]:
            raise ValueError("format wire changed before comparison")
        formats = {}
        for fmt in ("JS", "OBJ"):
            before = monotonic()
            mesh = vec.wire_mesh(paths[fmt], descriptor["key"]) if fmt == "JS" else vec.obj_mesh(paths[fmt], "FL")
            if mesh is None or len(mesh.faces) != provenance["triangles"]:
                raise ValueError("decoded triangle count differs from frozen descriptor")
            decoded = monotonic()
            formats[fmt] = score_format(mesh, fmt, references, scale, archival, provenance)
            clocks[fmt] = {"decode_wall_s": decoded-before, "queries_wall_s": monotonic()-decoded}
            vec.TriangleMesh.vertex.cache_clear()
        if candidate["method"] == "B":
            before = monotonic()
            source = records.unseal(records.read(records.member(run, candidate["candidate"])))
            mesh = vec.TriangleMesh(np.asarray(source["vertices"], dtype=float),
                                    np.asarray(source["triangles"], dtype=np.int64), np.empty((0, 3)))
            decoded = monotonic()
            formats["binary64"] = score_format(mesh, "binary64", references, scale, None, provenance)
            clocks["binary64"] = {"decode_wall_s": decoded-before, "queries_wall_s": monotonic()-decoded}
            vec.TriangleMesh.vertex.cache_clear()
        result = {"label": label, "status": "MEASURED", "candidate": provenance, "formats": formats}
    emit(target, {"schema": SCIENCE, "stage": STAGE, "references_file_sha256": refs_sha, **result}, verify=verify)
    if not verify:
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        emit(target.with_name(label+".timing.json"), {"schema": SCIENCE, "stage": STAGE, "candidate": label,
             "isolated_process_peak_rss_bytes": peak if sys.platform == "darwin" else peak*1024,
             "combined_wall_s": monotonic()-started, "formats": clocks})
    return label, result["status"]


def read_refs(args, roster):
    reference_path = records.member(args.run, "requests/holdout-references.json")
    body = records.unseal(records.read(reference_path))
    if body["schema"] != SCIENCE or body["stage"] != STAGE or body["roster_file_sha256"] != roster[0]:
        raise ValueError("comparison references bind a changed physical roster")
    return records.sha(reference_path), body["cases"]


def model_jobs(state):
    _, candidates, _, cards, history, _ = state
    historical = [(h1._tag(row), row) for row in history]
    candidate = [(f'B-{row["case"]}-L{row["level"]}', {**row, "method": "B", "variant": "B-rep"})
                 for row in candidates["candidates"]]
    return candidate+sorted(historical, key=lambda x: (("V", "C1", "C").index(x[1]["method"]),
                                                        x[1]["level"], x[1]["case"], x[0])), cards


def score_all(args, state, roster):
    refs_sha, cohort = read_refs(args, roster)
    jobs, cards = model_jobs(state)
    target = args.run/"results/holdout"
    target.mkdir(exist_ok=True)
    selected = set(args.only or (label for label, _ in jobs))
    if selected - {label for label, _ in jobs}:
        raise ValueError("requested score label is outside the frozen candidate inventory")
    verify = args.action == "verify-score"
    work = []
    for label, row in jobs:
        if label not in selected:
            continue
        path = target/(label+".json")
        if not verify and path.exists():
            raise FileExistsError(path)
        case = row["case"]
        work.append((label, row, cohort[case], sum(map(Q, cards[case]["abc"])), args.run,
                     args.h1, args.frozen, verify, refs_sha))
    start = monotonic()
    with ProcessPoolExecutor(max_workers=args.jobs, max_tasks_per_child=1) as workers:
        for label, status in workers.map(worker, work):
            print(label, status, flush=True)
    print(f"{len(work)} candidate comparisons completed in {monotonic()-start:.2f} s.", flush=True)


def corrected_geometry(args):
    path = records.member(args.corrected, "results/timing-comparison.json")
    handoff = records.read(records.member(args.corrected, "handoff.json"))
    expected, = (row["sha256"] for row in handoff["evidence"] if row["path"] == "results/timing-comparison.json")
    if records.sha(path) != expected:
        raise ValueError("corrected geometry dispositions differ from their verified archive")
    return {(row["case"], row["method"], row["variant"], row["level"]): row for row in records.read(path)["rows"]}


def geometry_status(args, candidate, fmt, old):
    if candidate["method"] != "B":
        row = old[(candidate["case"], candidate["method"], candidate["variant"], candidate["level"])]
        return row["geometric_status"], row["geometry_proofs"], "verified corrected wire-pair gate"
    case, level = candidate["case"], candidate["level"]
    format_name = "source" if fmt == "binary64" else fmt
    key = f"verification/{case}-L{level}-wires-{format_name}.json"
    if not (args.run/key).is_file():
        return "PARTIAL", [], "A matching independent per-format audit is unavailable."
    raw = records.unseal(records.read(records.member(args.run, key)))
    if ((raw["case"], raw["level"], raw["physical_id"], raw["candidate_file_sha256"], raw["format_sha256"])
            != (case, level, candidate["physical_id"], candidate["candidate_sha256"], candidate["format_sha256"])):
        raise ValueError("wire geometry audit does not match the candidate and actual representation")
    check = raw["records"][format_name]
    if check["exact_geometry"]["checked_faces"] != candidate["triangles"]:
        raise ValueError("wire audit triangle denominator changed")
    return check["status"], [{"path": key, "sha256": records.sha(args.run/key)}], "independent per-format gate"


def findings(item, *, expected_controls):
    """Grade against required frozen IDs and keep missing controls visible."""
    line = Counter(row["grade"] for row in item["unseen_lines"])
    received = {}
    for row in item["historical_lines"]:
        key = row["request_id"]
        if key in received or key not in expected_controls:
            raise ValueError("historical line request is duplicate or outside the frozen case roster")
        if row["family"] != expected_controls[key]:
            raise ValueError("historical line family differs from the frozen request")
        received[key] = row["grade"]
    required = {
        "expected": len(expected_controls),
        "missing": sorted(expected_controls.keys() - received.keys()),
        "failed": sorted(key for key, grade in received.items() if grade == "FAIL"),
        "unresolved": sorted(key for key, grade in received.items() if grade not in ("PASS", "FAIL")),
    }
    legacy_line = Counter((expected_controls[key], grade) for key, grade in received.items())
    plane = Counter(row["status"] for row in item["unseen_planes"])
    loop_misses = sum(row.get("loop_match") is False for row in item["unseen_planes"])
    reference_ready = sum(plane.values()) - plane["DUPLICATE"] == plane["ELIGIBLE"]
    historical = item["historical_area_summary"]
    unseen = item["unseen_area_summary"]
    observed_bias = [r["signed_error_model2"] for r in item["unseen_planes"]
                     if r.get("signed_error_model2") is not None]
    observed_xor = [r["symmetric_difference"]["model2_estimate"] for r in item["unseen_planes"]
                    if r.get("symmetric_difference", {}).get("model2_estimate") is not None]
    refuted = (line["FAIL"] or loop_misses or required["failed"]
               or (historical["compared"] and not historical["within_historical_limits"])
               or (unseen["compared"] and not unseen["within_historical_limits"]))
    if refuted:
        scientific = "FAIL"
    elif (required["missing"] or required["unresolved"] or not reference_ready
          or line["WIRE_OPEN"] or line["REFERENCE_OPEN"] or historical["compared"] != 20):
        scientific = "PARTIAL"
    else:
        scientific = "PASS"
    return {
        "scientific_fitness": scientific, "unseen_line_attempts": len(item["unseen_lines"]),
        "unseen_line_grades": dict(line), "unseen_plane_attempts": len(item["unseen_planes"]),
        "unseen_plane_grades": dict(plane), "known_loop_mismatches": loop_misses,
        "historical_area": historical, "unseen_area": unseen,
        "connected_history_pass": legacy_line["historical-connected", "PASS"],
        "true_gap_history_pass": legacy_line["historical-true-gap", "PASS"],
        "historical_false_gaps_pass": legacy_line["historical-false-gap", "PASS"],
        "historical_control_requirements": required,
        "mean_signed_area_bias_model2": sum(observed_bias)/len(observed_bias) if observed_bias else None,
        "maximum_symmetric_difference_model2_estimate": max(observed_xor, default=None),
    }


def smallest_mismatch(label, fmt, measurements, indexed):
    best = None
    for row in measurements:
        if row["grade"] != "FAIL" or row["observed"] is None:
            continue
        section_row = row["observed"]["intervals"]
        spans = section_row.get("span_count")
        if spans is None or spans == row["expected_spans"]:
            continue
        widths = section_row["gap_width_model_unit_estimates"] or section_row["span_width_model_unit_estimates"]
        if not widths:
            continue
        scale = min(widths)
        if scale > 0 and (best is None or scale < best["smallest_observed_feature_model_unit_estimate"]):
            best = {"candidate": label, "format": fmt, "request": indexed[row["request_id"]],
                    "smallest_observed_feature_model_unit_estimate": scale, "row": row}
    return best


def summarize(args, state, roster):
    refs_sha, references = read_refs(args, roster)
    jobs, _ = model_jobs(state)
    old = corrected_geometry(args)
    archived = state[2]["cases"]
    required_controls = {
        case: {row["request_id"]: row["family"] for row in historical_line_requests(case, archived[case])}
        for case in CASES
    }
    directory = args.run/"results/holdout"
    output_root = args.summary_output or args.run/"results"
    output_root.mkdir(exist_ok=True)
    output = []
    timings = {}
    rejected = []
    smallest = None
    for label, row in jobs:
        path = directory/(label+".json")
        if not path.exists():
            rejected.append({"candidate": label, "status": "SCORE_UNAVAILABLE",
                             "reason": "The requested common-roster score file is absent."})
            continue
        score = records.unseal(records.read(path))
        candidate = score["candidate"]
        if (score["references_file_sha256"] != refs_sha or score["label"] != label
                or any(candidate[k] != row[k] for k in ("case", "method", "variant", "level", "physical_id"))):
            raise ValueError("comparison file is detached from its frozen slot or roster")
        if not score["formats"]:
            rejected.append({"candidate": label, "status": "CONSTRUCTION_PARTIAL", "reason": candidate["hold"]})
            continue
        timing = records.unseal(records.read(records.member(directory, label+".timing.json")))
        timings[label] = timing
        keys = ("method", "variant", "case", "level", "triangles")
        for fmt, item in score["formats"].items():
            geo, proofs, geo_scope = geometry_status(args, candidate, fmt, old)
            measured = findings(item, expected_controls=required_controls[row["case"]])
            qualified = geo == "ACCEPT" and measured["scientific_fitness"] == "PASS"
            output.append({"candidate": label, "format": fmt, **{k: candidate[k] for k in keys},
                           "geometry": geo, "geometry_proofs": proofs, "geometry_scope": geo_scope,
                           "qualified": qualified, **measured, "score_file_sha256": records.sha(path)})
            if row["method"] == "B":
                index = {r["request"]["request_id"]: r["request"] for r in references[row["case"]]["unseen_lines"]}
                found = smallest_mismatch(label, fmt, item["unseen_lines"], index)
                field = "smallest_observed_feature_model_unit_estimate"
                if found and (smallest is None or found[field] < smallest[field]):
                    smallest = found
    proportions = {}
    for label, row in jobs:
        if row["method"] != "B" or row["status"] != "SEALED":
            continue
        source = records.unseal(records.read(directory/(label+".json"))) if (directory/(label+".json")).is_file() else None
        if source is None:
            continue
        tris = source["candidate"]["triangles"]
        peers = [(other, peer) for other, peer in jobs if peer["case"] == row["case"] and peer["method"] != "B"]
        near = {}
        for method in ("V", "C", "C1"):
            choices = [row for row in peers if row[1]["method"] == method]
            other, peer = min(choices, key=lambda row: (abs(row[1]["triangles"]-tris), row[0]))
            near[method] = {"nearest": other, "ratio": min(tris, peer["triangles"])/max(tris, peer["triangles"]),
                            "nominal_level": [label for label, item in choices if item["level"] == source["candidate"]["level"]]}
        proportions[label] = near
    emit(output_root/"holdout-summary.json", {
        "schema": SCIENCE, "stage": STAGE, "references_file_sha256": refs_sha,
        "expected_candidates": len(jobs), "observed_candidates": len(timings),
        "scoped_unavailable_candidates": rejected, "representations": output,
        "geometry_counts": dict(Counter(row["geometry"] for row in output)),
        "scientific_fitness_counts": dict(Counter(row["scientific_fitness"] for row in output)),
        "qualified_representations": sum(row["qualified"] for row in output),
        "smallest_recorded_unseen_b_mesh_topology_mismatch": smallest, "matching_triangle_budgets": proportions,
    })
    emit(output_root/"holdout-timings.json", {"schema": SCIENCE, "stage": STAGE, "rows": timings})
    first = ("candidate", "method", "variant", "case", "level", "triangles", "format", "geometry",
             "scientific_fitness", "qualified", "unseen_line_attempts", "unseen_plane_attempts",
             "connected_history_pass", "true_gap_history_pass", "historical_false_gaps_pass",
             "known_loop_mismatches", "mean_signed_area_bias_model2", "maximum_symmetric_difference_model2_estimate")
    with (output_root/"holdout-summary.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow((*first, "line_pass", "line_fail", "line_open", "line_inapplicable",
                         "area_scored", "area_open", "historical_area_scored",
                         "historical_max_relative", "historical_p95_relative", "unseen_max_relative",
                         "unseen_p95_relative"))
        for row in output:
            line, plane, history, unseen = (row[k] for k in ("unseen_line_grades", "unseen_plane_grades",
                                                             "historical_area", "unseen_area"))
            writer.writerow([*(row[k] for k in first), line.get("PASS", 0), line.get("FAIL", 0),
                             line.get("WIRE_OPEN", 0)+line.get("REFERENCE_OPEN", 0), line.get("INAPPLICABLE", 0),
                             unseen["compared"], plane.get("WIRE_OPEN", 0)+plane.get("REFERENCE_OPEN", 0),
                             history["compared"], history["maximum_relative"], history["p95_nearest_rank"],
                             unseen["maximum_relative"], unseen["p95_nearest_rank"]])
    print(f"Compared {len(timings)}/{len(jobs)} candidates and {len(output)} individual representations.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("draw", "verify-draw", "references", "verify-references", "score", "verify-score", "summarize"))
    for name in ("run", "h1", "frozen", "corrected", "kit"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--seed-file", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--summary-output", type=Path)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    state = freeze(args)
    if args.action == "draw":
        if not args.seed_file:
            parser.error("draw requires its externally supplied seed file")
        emit(args.run/"requests/holdout.json", roster_body(args, state, args.seed_file.read_text().strip()))
        print("Drew 216 physical holdout attempts once from the verified freeze.", flush=True)
        return
    roster = read_roster(args, state)
    if args.action == "verify-draw":
        print("All three holdout rosters reopened with the saved external seed.", flush=True)
    elif args.action in ("references", "verify-references"):
        references(args, state, roster)
    elif args.action in ("score", "verify-score"):
        score_all(args, state, roster)
    else:
        summarize(args, state, roster)


if __name__ == "__main__":
    main()
