#!/usr/bin/env python3
"""Seal physical comparison requests and score both emitted 02H.1 wire formats."""

import argparse
import csv
import json
import resource
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path
from tempfile import mkdtemp
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2 import triangles as vec
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02g3.rear_seam import open_wires
from grashof_workspace.pointing_families.uru_02g5 import surface_controls
from grashof_workspace.pointing_families.uru_02h import challenges, comparison

ORDER = ("02-typical90", "01-typical90", "06-typical90")
FORMATS = ("JS", "OBJ")
METHODS = ("V", "C", "C1")
REQUEST_SCHEMA = "uru.02h1.comparison-roster.v1"
COMPARISON_SCHEMA = "uru.02h1.common-wire-score.v1"
CANDIDATE_SCHEMA = "uru.02h1.candidates.v1"


def _tag(row):
    return f'{row["method"]}-{row["case"]}-{row["variant"]}-L{row["level"]}'


def _peak_megabytes():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss/(1024**2 if sys.platform == "darwin" else 1024)


def models(kit):
    source = records.read(records.member(kit, "inputs/treatment_models.json"))
    result = {}
    for case in ORDER:
        row = source[case]
        physical = make_profile(tuple(map(Q, row["ordered_lengths"])),
                                tuple(tuple(map(Q, r)) for r in row["literal_stops_deg"]))
        if physical_id(physical) != row["physical_id"]:
            raise ValueError("detached comparison mechanism")
        result[case] = physical
    return result


def _candidate_roots(row, run, frozen):
    source = {"run": run, "frozen": frozen}[row["source"]].resolve()
    relative = Path(row["directory"])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("candidate path must be relative to its declared run")
    folder = source / relative
    if not folder.resolve().is_relative_to(source):
        raise ValueError("candidate directory escapes its declared run")
    wire = row["wire"]
    return {fmt: records.member(folder, wire[key]) for fmt, key in zip(FORMATS, ("mesh", "obj"), strict=True)}


def candidates(path, model_cards, run, frozen, *, verify_hash=True):
    packet = records.read(path)
    manifest = records.unseal(packet)
    if manifest["schema"] != CANDIDATE_SCHEMA or not manifest["rows"]:
        raise ValueError("unexpected or empty combined candidate inventory")
    seen = set()
    for row in manifest["rows"]:
        key = _tag(row)
        case, level, method = (row[k] for k in ("case", "level", "method"))
        if (key in seen or not row["variant"] or set(row["variant"]) & set("/\\")
                or method not in METHODS or case not in model_cards or level not in (1, 2, 3)
                or row["physical_id"] != physical_id(model_cards[case])
                or row["wire"]["level"] != level or row["wire"]["triangles"] != row["triangles"]
                or row["wire"]["key"] != f"{case}-FL-L{level}" or not 0 <= row["triangles"] <= 2_000_000
                or (row["source"] == "frozen") != (method == "C")):
            raise ValueError(f"detached mesh identity, budget or duplicate {key}")
        seen.add(key)
        paths = _candidate_roots(row, run, frozen)
        if verify_hash and {fmt: records.sha(path) for fmt, path in paths.items()} != row["format_sha256"]:
            raise ValueError(f"wire bytes changed after seal: {key}")
    return packet["sha256"], manifest["rows"]


def _archived_rows(surface, case):
    path = records.member(surface, f"{case}-line-requests.json")
    return records.unseal(records.read(path))["rows"]


def _physical_rows(case, physical, pre, parent, old):
    physical_hash = physical_id(physical)
    old_lines = _archived_rows(old/"surface", case)
    for row in old_lines:
        yield {
            "case": case, "group": row["group"], "source": "02G.5-line-roster",
            "historical_id": row["id"], "request_id": challenges.segment_key(physical_hash, row["p"], row["q"]),
            "reference": comparison.archived_line(row),
            "legacy_entry": row,
        }

    registered = [row for row in pre["requests"] if row["case"] == case]
    saved = {r["request_id"]: r["packet"] for r in read_jsonl(parent/"results/sections-registered.jsonl")}
    for row in registered:
        ref = comparison.exact_line(
            physical, row["start"], row["finish"], parameters=[Q(t) for t, _ in row["probes"]],
            packet=saved[row["request_id"]],
        )
        yield {
            "case": case, "group": row["stratum"], "source": "02H.0-registered",
            "historical_id": row["request_id"], "request_id": challenges.segment_key(
                physical_hash, row["start"], row["finish"],
            ), "reference": ref,
        }

    for kind in ("review", "limits"):
        for row in read_jsonl(parent/f"results/sections-{kind}.jsonl"):
            body = row["packet"]
            if body["physical_id"] != physical_hash:
                continue
            ref = comparison.exact_line(physical, body["start"], body["finish"], packet=body)
            yield {
                "case": case, "group": kind, "source": "02H.0-corrective",
                "historical_id": row["request_id"],
                "request_id": challenges.segment_key(physical_hash, body["start"], body["finish"]), "reference": ref,
            }
    if case == ORDER[0]:
        for x in ("-0.98175", "-0.9817693"):
            start, finish = (x, 0, "8/5"), (x, "3/10", "8/5")
            ref = comparison.exact_line(physical, start, finish)
            yield {
                "case": case, "group": "false-gap", "source": "02G.5-review-failure",
                "historical_id": None, "request_id": challenges.segment_key(physical_hash, start, finish),
                "reference": ref,
            }


def _planes(rows, cards, kit, *, independent=False):
    kit_rows = records.read(records.member(kit, "inputs/planes.json"))
    inventory = Counter((r["case"], r["historical_request"], r["historical_reference_present"],
                         r["physical_id"], records.digest(r["domain"]), records.digest(r["plane"]))
                        for r in kit_rows)
    plans = {}
    for case, physical in cards.items():
        reviewed = rows[case]
        if len(reviewed) != 33 or sum(r["historical_reference_present"] for r in reviewed) != 20:
            raise ValueError("historical plane area quota has changed")
        entries = []
        for row in reviewed:
            actual_scope = (case, row["historical_request"], row["historical_reference_present"],
                            row["physical_id"], records.digest(row["domain"]), records.digest(row["plane"]))
            if row["physical_id"] != physical_id(physical) or inventory[actual_scope] != 1:
                raise ValueError("detached or repeated exact physical plane")
            inventory[actual_scope] = 0
            plane = Plane.create(row["plane"]["normal"], row["plane"]["offset"])
            if plane.wire() != row["plane"]:
                raise ValueError("detached ordered plane basis")
            rid = challenges.plane_key(row["physical_id"], plane, row["domain"])
            independent_reference = None
            if independent and row["reference"]["status"] == "MEASURED":
                independent_reference = comparison.independent_area(physical, plane)
            entries.append({**row, "request_id": rid, "source": "02G.5-plane-roster",
                            "independent_reference": independent_reference})
        plans[case] = entries
    if any(inventory.values()):
        raise ValueError("incomplete matched plane requests")
    return plans


def read_jsonl(path):
    with path.open() as lines:
        yield from map(json.loads, lines)


def draw(run, frozen, parent, kit, candidate_path, external_seed):
    """Common physical roster, drawn only once from the sealed actual-wire inventory."""
    cards = models(kit)
    seal, _ = candidates(candidate_path, cards, run, frozen)
    pre = records.unseal(records.read(records.member(frozen, "analytical/inputs.json")))
    prior_areas = records.unseal(records.read(records.member(frozen, "surface/paired-plane-requests.json")))
    planes = _planes(prior_areas, cards, kit, independent=True)
    rows = {}
    for case, physical in cards.items():
        print(f"binding physical comparison requests for {case}", flush=True)
        lines = list(_physical_rows(case, physical, pre, parent, frozen))
        exclusions = [r["request_id"] for r in lines+planes[case]]
        challenge = challenges.draw(physical, external_seed, seal, excluded=exclusions)
        for item in challenge:
            if item["kind"] == "segment":
                if item["eligibility"] == "DUPLICATE":
                    ref = {"status": "DUPLICATE"}
                else:
                    try:
                        ref = comparison.exact_line(physical, item["start"], item["finish"])
                    except (ArithmeticError, ValueError) as exc:
                        ref = {"status": "PARTIAL", "reason": str(exc)}
                    if (item["family"] == "clipped-seam" and ref["status"] == "ACCEPT"
                            and not (ref["brackets"] or ref["contacts"] or ref["two_yes_tangencies"])):
                        ref["status"] = "INAPPLICABLE"
                        ref["reason"] = "No active clipped crossing or contact on proposed chord."
                lines.append({
                    "case": case, "group": item["family"], "source": "post-seal",
                    "historical_id": None, "request_id": item["request_id"], "reference": ref, "challenge": item,
                })
            else:
                plane = Plane.create(item["plane"]["normal"], item["plane"]["offset"])
                ref = {"status": "DUPLICATE"} if item["eligibility"] == "DUPLICATE" else comparison.axial_estimate(
                    physical, plane,
                )
                integrated = comparison.independent_area(physical, plane) if ref["status"] == "MEASURED" else None
                planes[case].append({**item, "case": case, "stratum": item["family"],
                                     "source": "post-seal", "reference": ref,
                                     "independent_reference": integrated})
        rows[case] = {"physical_id": physical_id(physical), "lines": lines, "planes": planes[case]}
    return records.sealed({
        "schema": REQUEST_SCHEMA, "candidate_sha256": seal, "external_seed": external_seed,
        "policy": challenges.SCHEMA, "cases": rows,
    })


def _legacy_line(archived, matched, scale):
    if not matched or archived["id"] != matched["id"] or archived["group"] != matched["group"]:
        raise ValueError("inherited mesh observation is detached from its registered request")
    stored = matched["measurement"]
    if stored is None:
        if archived["reference"] != "INAPPLICABLE":
            raise ValueError("missing inherited observation")
        return None, None
    cut = surface_controls.Cut(
        archived["group"], archived["id"], vec.vector(archived["p"]), vec.vector(archived["q"]),
        {Q(t): g for t, g in archived["probes"]}, tuple(tuple(map(Q, b)) for b in archived["brackets"]),
        archived["reference"], archived["detail"],
    )
    expected = surface_controls.grade(cut, stored["wire"], scale)
    if records.encoded(stored) != records.encoded(expected):
        raise ValueError("legacy line score does not replay under its original policy")
    return stored["wire"], stored["pass"]


def _line_summary(rows):
    grouped = defaultdict(Counter)
    for row in rows:
        key = f'{row["source"]}/{row["group"]}'
        grouped[key]["attempted"] += 1
        grouped[key][row["score"]["grade"]] += 1
        grouped[key]["contacts_missed"] += row["score"].get("missed_contacts", 0)
        if row["inherited_pass"] is not None:
            grouped[key]["original_pass"] += row["inherited_pass"]
            grouped[key]["common_pass"] += row["score"]["grade"] == "PASS"
            grouped[key]["changed"] += row["inherited_pass"] != (row["score"]["grade"] == "PASS")
    return {key: dict(value) for key, value in grouped.items()}


def _grade_line(row, raw, scale):
    ref = row["reference"]
    if raw is not None:
        return comparison.line_grade(ref, raw, scale)
    if ref["status"] not in ("DUPLICATE", "INAPPLICABLE", "PARTIAL"):
        raise ValueError("no emitted line observation to score")
    return {"grade": ref["status"] if ref["status"] != "PARTIAL" else "REFERENCE_OPEN"}


def _observe_lines(rows, index, mesh, scale, inherited):
    results = []
    archived = iter(()) if inherited is None else iter(inherited["rows"])
    cached = {}
    for row in rows:
        ref = row["reference"]
        lane, old_pass = "fresh-decoded-wire", None
        if inherited is not None and row["source"] == "02G.5-line-roster":
            raw, old_pass = _legacy_line(row["legacy_entry"], next(archived, None), scale)
            lane = "hash-verified-frozen-observation"
        elif ref["status"] in ("DUPLICATE", "INAPPLICABLE", "PARTIAL"):
            raw = None
        else:
            key = records.digest({k: ref[k] for k in ("start", "finish", "probes", "contacts", "endpoint_contacts")})
            if key not in cached:
                cached[key] = comparison.observe_line(index, mesh, ref)
            raw = cached[key]
        results.append({
            "request_id": row["request_id"], "historical_id": row["historical_id"], "source": row["source"],
            "group": row["group"], "observation_source": lane,
            "wire": raw, "score": _grade_line(row, raw, scale), "inherited_pass": old_pass,
        })
    if next(archived, None) is not None:
        raise ValueError("unmatched historical measurement rows")
    return results


def _observe_planes(rows, mesh, scale, inherited, digest):
    observations = []
    archived = iter(()) if inherited is None else iter(inherited["observations"])
    for row in rows:
        plane = Plane.create(row["plane"]["normal"], row["plane"]["offset"])
        reference, lane = row["reference"], "fresh-decoded-wire"
        if inherited is not None and row["source"] == "02G.5-plane-roster":
            before = next(archived, None)
            scope = before["request"]
            if (scope["plane"] != plane.wire() or scope["source"] != digest
                    or scope["physical_id"] != row["physical_id"] or scope["domain"] != row["domain"]
                    or before["historical_request"] != row["historical_request"]
                    or before["reference"] != reference):
                raise ValueError("historical area observation is detached from emitted wire or plane")
            area = before["mesh_area_model2"]
            score = comparison.area_grade(area, reference, scale)
            if score["relative_error"] != before["relative_error"]:
                raise ValueError("original historical area error did not replay")
            measurement = {
                "observed_area_model2": area, **score, "loops": before["loops"], "segments": before["segments"],
                "open_chains": before["open_ends"], "contacts": before["contacts"],
                "coincident_strata": before["coincident_strata"],
                "closure": "OPEN" if before["open_ends"] else "CLOSED-OR-EMPTY",
            }
            lane = "hash-verified-frozen-observation"
        elif reference["status"] == "DUPLICATE":
            measurement = None
        else:
            measurement = comparison.observe_plane(mesh, plane, reference, scale)
        observations.append({
            "request_id": row["request_id"], "source": row["source"], "historical_request": row.get("historical_request"),
            "plane": row["plane"], "stratum": row["stratum"], "reference": reference, "measurement": measurement,
            "independent_reference": row["independent_reference"],
            "observation_source": lane,
        })
    if next(archived, None) is not None:
        raise ValueError("unmatched historical plane observations")
    historical = comparison.area_summary([row["measurement"] for row in observations
                                          if row["historical_request"] and row["measurement"]])
    if inherited is not None and (
        historical["compared"], historical["maximum_relative"], historical["p95_nearest_rank"],
        historical["within_historical_limits"],
    ) != (
        inherited["historical_compared"], inherited["prior_maximum"], inherited["prior_p95_nearest_rank"],
        inherited["prior_area_pass"],
    ):
        raise ValueError("original historical plane summary did not replay")
    return observations, historical


def _scoring_worker(job):
    row, case_data, scale, run, frozen, target = job
    start = perf_counter()
    paths = _candidate_roots(row, run, frozen)
    actual = {fmt: records.sha(path) for fmt, path in paths.items()}
    if actual != row["format_sha256"]:
        raise ValueError("fresh score process observed different wire hashes")
    wire = open_wires(paths["JS"], paths["OBJ"], row["wire"]["key"])
    if any(len(value.faces) != row["triangles"] for value in wire.values()):
        raise ValueError("triangle count differs after decoding both formats")
    read_seconds = perf_counter() - start
    inherit = None
    if row["method"] == "C":
        prior = records.unseal(records.read(records.member(frozen/"surface", f'{row["case"]}-measurements.json')))
        item = f'{row["variant"]}/{row["wire"]["key"]}'
        seal = records.unseal(records.read(records.member(frozen, "surface/wire-seal.json")))
        if seal[item]["physical_id"] != row["physical_id"] or seal[item]["format_sha256"] != actual:
            raise ValueError("frozen chart observation detached from original sealed bytes")
        inherit = prior[item]
    scores, clocks = {}, {}
    for fmt, mesh in wire.items():
        measure_start = perf_counter()
        prior = inherit[fmt] if inherit is not None else None
        index = comparison.index_wire(mesh)
        reference = next(r["reference"] for r in case_data["lines"] if r["reference"]["status"] == "ACCEPT")
        before = perf_counter()
        first = comparison.observe_line(index, mesh, reference)
        first_seconds = perf_counter() - before
        before = perf_counter()
        if first != comparison.observe_line(index, mesh, reference):
            raise ValueError("wire first and repeat query differ")
        repeat_seconds = perf_counter() - before
        lines = _observe_lines(case_data["lines"], index, mesh, scale, prior["lines"] if prior else None)
        observations, historical = _observe_planes(
            case_data["planes"], mesh, scale, prior["sections"] if prior else None, actual[fmt],
        )
        scores[fmt] = {
            "status": "FINITE-DIAGNOSTIC", "line_summary": _line_summary(lines), "lines": lines,
            "historical_area": historical, "planes": observations,
            "wire_sha256": actual[fmt],
        }
        clocks[fmt] = {"first_line_after_index_s": first_seconds, "repeat_line_s": repeat_seconds,
                       "line_and_plane_scores_s": perf_counter() - measure_start}
        vec.TriangleMesh.vertex.cache_clear()
    ident = _tag(row)
    output = records.sealed({
        "schema": COMPARISON_SCHEMA, "candidate": row, "case": row["case"], "id": ident, "formats": scores,
    })
    records.write(target/f"{ident}.json", output)
    overview = {fmt: {"line_summary": value["line_summary"], "historical_area": value["historical_area"]}
                for fmt, value in scores.items()}
    result = {"id": ident, "case": row["case"], "level": row["level"], "method": row["method"],
              "variant": row["variant"], "status": row["status"], "triangles": row["triangles"],
              "summary": overview, "sha256": output["sha256"]}
    timing = {"id": ident, "cold_wire_hash_and_read_s": read_seconds, "format_timings": clocks,
              "process_peak_rss_mib": _peak_megabytes()}
    return result, timing


def _pairs(rows):
    def matching(a, b):
        top = max(a["triangles"], b["triangles"])
        return {"comparison": b["id"], "level": b["level"], "triangles": b["triangles"],
                "triangle_ratio": min(a["triangles"], b["triangles"])/top if top else 1.0,
                "poor_match": abs(a["triangles"]-b["triangles"]) > .2*top}

    def nominal(rows, a, method):
        variants = [r for r in rows if r["method"] == method and r["level"] == a["level"]]
        return [matching(a, r) for r in variants]

    results = []
    for a in rows:
        others = [r for r in rows if r["case"] == a["case"] and r["method"] != a["method"]]
        pairs = {method: {
            "nominal": nominal(others, a, method),
            "closest": matching(a, min((r for r in others if r["method"] == method),
                                       key=lambda v: (abs(v["triangles"]-a["triangles"]), v["id"])))
                        if any(r["method"] == method for r in others) else None,
        } for method in METHODS if method != a["method"]}
        results.append({"id": a["id"], "triangles": a["triangles"], "pairs": pairs})
    return results


def _error_map(path, target, comparisons):
    with path.open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("candidate", "case", "method", "variant", "format", "request_id", "stratum", "offset",
                         "expected_area_model2", "observed_area_model2", "signed_error_model2",
                         "absolute_error_model2", "relative_error", "loops", "open_chains", "observation_source",
                         "independent_area_model2", "independent_error_estimate_model2", "independent_status"))
        for result in comparisons:
            data = records.unseal(records.read(target/f'{result["id"]}.json'))
            for fmt in FORMATS:
                for obs in data["formats"][fmt]["planes"]:
                    measured = obs["measurement"] or {}
                    independent = obs["independent_reference"] or {}
                    writer.writerow((result["id"], result["case"], result["method"], result["variant"], fmt,
                                     obs["request_id"], obs["stratum"], obs["plane"]["offset"],
                                     *(measured.get(field) for field in (
                                         "reference_area_model2", "observed_area_model2", "signed_error_model2",
                                         "absolute_error_model2", "relative_error", "loops", "open_chains",
                                     )), obs["observation_source"], independent.get("area_model2"),
                                     independent.get("estimated_error_model2"), independent.get("status")))


def build(args, checked, candidates_by_case, target):
    case_data = checked["cases"]
    model_cards = models(args.kit)
    timing = []
    out = []
    by_tag = set()
    jobs = []
    for row in candidates_by_case:
        if args.only and _tag(row) not in args.only:
            continue
        ident = _tag(row)
        by_tag.add(ident)
        case = row["case"]
        scale = sum(map(Q, model_cards[case]["abc"]))
        jobs.append((row, case_data[case], scale, args.run, args.frozen_run, target))
    if not jobs or args.only and by_tag != set(args.only):
        raise ValueError("a requested candidate does not exist")
    with ProcessPoolExecutor(max_workers=args.jobs, max_tasks_per_child=1) as workers:
        for result, clock in workers.map(_scoring_worker, jobs):
            out.append(result)
            timing.append(clock)
            print(f'scored {result["id"]}', flush=True)
    records.write(target/"summary.json", records.sealed({
        "schema": COMPARISON_SCHEMA, "roster_sha256": checked["sha256"],
        "qualified_scientific_solid": False, "observations": out, "triangle_pairing": _pairs(out),
    }))
    records.write(target/"timing.json", {"rows": timing,
                  "rss_note": "Peak process RSS includes retained interpreter state and both decoded formats."})
    _error_map(target/"plane-errors.csv", target, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("draw", "build", "verify"))
    for field in ("run", "frozen-run", "parent-run", "kit", "candidates", "roster", "output"):
        parser.add_argument(f"--{field}", type=Path, required=field != "output")
    parser.add_argument("--seed")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    if args.jobs < 1 or (args.operation == "draw" and not args.seed):
        parser.error("draw requires --seed and --jobs must be positive")
    if args.operation == "draw":
        checked = draw(args.run, args.frozen_run, args.parent_run, args.kit, args.candidates, args.seed)
        with args.roster.open("xb") as stream:
            stream.write(records.encoded(checked))
        return

    if args.output is None:
        parser.error("build and verify require --output")
    checked = records.read(args.roster)
    body = records.unseal(checked)
    seal, rows = candidates(args.candidates, models(args.kit), args.run, args.frozen_run)
    if body["candidate_sha256"] != seal or body["schema"] != REQUEST_SCHEMA:
        raise ValueError("comparison roster is detached from the combined candidate seal")
    if args.operation == "verify":
        reopened = draw(args.run, args.frozen_run, args.parent_run, args.kit, args.candidates, body["external_seed"])
        if records.encoded(reopened) != records.encoded(checked):
            raise ValueError("scientific roster changed after sealing")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.operation == "build" and args.output.exists():
        raise FileExistsError(args.output)
    target = Path(mkdtemp(prefix=args.output.name+"-attempt-", dir=args.output.parent))
    build(args, checked, rows, target)
    if args.operation == "build":
        target.rename(args.output)
        return
    expected = records.inventory(args.output, exclude=("timing.json",))
    actual = records.inventory(target, exclude=("timing.json",))
    if actual != expected:
        raise ValueError(f"independent score replay differs. Retained attempt at {target}")
    records.write(target/"verification.json", {"verified": len(actual), "roster_sha256": checked["sha256"]})
    print(f"independently matched {len(actual)} score outputs including actual wire hash bindings", flush=True)


if __name__ == "__main__":
    main()
