#!/usr/bin/env python3
"""Regrade the sealed 02H.1 observations with separate 02H.2A evidence channels."""

import argparse
from collections import Counter
from fractions import Fraction as Q
from itertools import product
from pathlib import Path

import uru_02h1_score as h1

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.triangles import TriangleMesh
from grashof_workspace.pointing_families.uru_02g3.rear_seam import open_wires
from grashof_workspace.pointing_families.uru_02h import challenges, comparison
from grashof_workspace.pointing_families.uru_02h.brep import sections, symbolic

SCHEMA = "uru.02h2a.common-wire-score.v2"


def revised_limits(roster, corrected, graph, cards):
    """Select the corrected finite reference by physical request and bound packet identity."""
    published = {row["request_id"]: row["packet"] for row in h1.read_jsonl(corrected/"limits.jsonl")}
    revised = {}
    disposition = []
    for case, case_rows in roster["cases"].items():
        physical = cards[case]
        for row in case_rows["lines"]:
            if row["source"] != "02H.0-corrective" or row["group"] != "limits":
                continue
            saved = published[row["historical_id"]]
            previous = row["reference"]
            if (saved["start"], saved["finish"], saved["physical_id"]) != (
                previous["start"], previous["finish"], case_rows["physical_id"]
            ) or row["request_id"] != challenges.segment_key(
                saved["physical_id"], saved["start"], saved["finish"],
            ):
                raise ValueError("02H.0 corrective packet is detached from the sealed score roster")
            result = comparison.exact_line(physical, saved["start"], saved["finish"], packet=saved)
            if result != previous:
                independent = sections.line(graph, saved["start"], saved["finish"])
                sections.reopen(graph, independent)
                if (previous["status"] != "PARTIAL" or result["status"] != "ACCEPT"
                        or result["span_count"] != 1 or any(
                            result[key] for key in ("contacts", "two_yes_tangencies", "brackets"))
                        or independent["status"] != "ACCEPT" or len(independent["intervals"]) != 1
                        or independent["contacts"]):
                    raise ValueError("corrected rational reference did not close independently")
                revised[row["request_id"]] = result
                disposition.append({"request_id": row["request_id"], "old_status": "PARTIAL",
                                    "new_status": result["status"], "span_count": 1,
                                    "reader_sha256": result["proof_sha256"],
                                    "independent_brep_sha256": independent["sha256"]})
            else:
                disposition.append({"request_id": row["request_id"], "old_status": previous["status"],
                                    "new_status": result["status"], "unresolved": result["unresolved"]})
    if len(revised) != 1 or len(disposition) != 2:
        raise ValueError("corrected reference and deliberate limit must each retain one registration")
    return revised, disposition


def classify(ref, raw, scale):
    if raw is not None:
        return comparison.line_grade(ref, raw, scale)
    status = ref["status"]
    if status == "PARTIAL":
        status = "REFERENCE_OPEN"
    elif status not in ("INAPPLICABLE", "DUPLICATE"):
        raise ValueError("decisive reference lacks its wire observation")
    return {"grade": status, "incidence_grade": status, "membership_grade": status}


def contact_readback_needed(ref, wire):
    return ref["status"] in ("ACCEPT", "CONTACT") and (
        wire is None or bool(wire["contacts"]) or any(
            ref.get(key) for key in ("contacts", "endpoint_contacts", "two_yes_tangencies")
        )
    )


def compare_candidate(row, case_rows, revised, old, scale, run, frozen):
    old_packet = records.read(records.member(old, h1._tag(row)+".json"))
    previous = records.unseal(old_packet)
    if previous["candidate"] != row or previous["schema"] != h1.COMPARISON_SCHEMA:
        raise ValueError("historical score is detached from the sealed candidate bytes")
    opened = None
    result = {}
    for fmt, observations in previous["formats"].items():
        if row["format_sha256"][fmt] != observations["wire_sha256"]:
            raise ValueError("historical score is detached from the sealed format")
        counts, membership, incidence, transitions = (Counter() for _ in range(4))
        changes = []
        contact_readbacks = 0
        mesh = index = None
        for request, item in zip(case_rows["lines"], observations["lines"], strict=True):
            fields = ("request_id", "source", "group", "historical_id")
            if any(item[key] != request[key] for key in fields):
                raise ValueError("wire observation is out of order or has another request")
            key = item["request_id"]
            ref = revised.get(key, request["reference"])
            raw = item["wire"]
            if contact_readback_needed(ref, raw):
                if opened is None:
                    paths = h1._candidate_roots(row, run, frozen)
                    opened = open_wires(paths["JS"], paths["OBJ"], row["wire"]["key"])
                if mesh is None:
                    mesh = opened[fmt]
                    index = comparison.index_wire(mesh)
                raw = comparison.observe_line(index, mesh, ref)
                contact_readbacks += 1
            score = classify(ref, raw, scale)
            before, after = item["score"]["grade"], score["grade"]
            counts[after] += 1
            membership[score["membership_grade"]] += 1
            incidence[score["incidence_grade"]] += 1
            transitions[f"{before}/{after}"] += 1
            if before != after:
                if key in revised:
                    reason = "The independently closed rational reference now admits an actual wire score."
                elif raw != item["wire"]:
                    reason = "Fresh contact classification and literal coordinate readback changed the wire evidence."
                else:
                    reason = "Separate interval and boundary requirements changed the combined verdict."
                changes.append({**{field: item[field] for field in fields}, "before": item["score"], "after": score,
                                "reason": reason, "previous_wire": item["wire"], "wire": raw})
        result[fmt] = {"wire_sha256": observations["wire_sha256"], "grades": dict(counts),
                       "membership_grades": dict(membership), "incidence_grades": dict(incidence),
                       "transitions": dict(transitions), "changed_verdicts": changes,
                       "contact_or_corrected_reference_readbacks": contact_readbacks}
        TriangleMesh.vertex.cache_clear()
    return records.sealed({"schema": SCHEMA, "id": h1._tag(row), "historical_sha256": old_packet["sha256"],
                           "formats": result})


def verify_symbolic_controls(graph):
    out = []
    for sy, sz, reverse in product((-1, 1), (-1, 1), (False, True)):
        start, finish = ("3/10", "0") if reverse else ("0", "3/10")
        packet = symbolic.circle_tangent(graph, start, finish, y_sign=sy, z_sign=sz)
        ref = comparison.symbolic_tangent_line(graph, packet)
        if ref["status"] != "ACCEPT" or ref["span_count"] != 1:
            raise ValueError("symbolic tangent lost its exact affirmative span")
        lo, hi = map(Q, ref["two_yes_tangencies"][0])
        midpoint = str((lo + hi)/2)
        outcomes = {}
        cases = (
            ("correct", [midpoint], [], "OK", "PASS"), ("removed", [], [], "OK", "FAIL"),
            ("moved", [str(lo/2)], [], "OK", "FAIL"),
            ("duplicated", [midpoint, midpoint], [], "OK", "FAIL"),
            ("isolated", [], [midpoint], "OK", "FAIL"), ("open", [], [], "OPEN", "WIRE_OPEN"),
        )
        for kind, touches, points, status, grade in cases:
            raw = {"crossings": [], "contacts": points, "endpoint_hits": [], "two_yes_tangencies": touches,
                   "samples": ref["probes"], "status": status, "coplanar_candidates": 0}
            score = comparison.line_grade(ref, raw, 3)
            if score["incidence_grade"] != grade or score["membership_grade"] != ("WIRE_OPEN" if kind == "open" else "PASS"):
                raise ValueError("symbolic touch incidence controls regressed")
            outcomes[kind] = score
        out.append({"analytic_reference": packet, "grading_controls": outcomes,
                    "kind": "symbolic reference and manufactured wire-observation controls"})
    return out


def regrade(kit, run, frozen, corrected, h2, output, *, verify=False):
    def emit(name, packet):
        path = output/name
        if verify:
            if records.encoded(records.read(path)) != records.encoded(packet):
                raise ValueError(f"02H.2A score readback differed for {name}")
        else:
            with path.open("xb") as stream:
                stream.write(records.encoded(packet))

    cards = h1.models(kit)
    seal, candidates = h1.candidates(run/"results/candidates.json", cards, run, frozen)
    roster_packet = records.read(records.member(run, "requests/comparison.json"))
    roster = records.unseal(roster_packet)
    if roster["schema"] != h1.REQUEST_SCHEMA or roster["candidate_sha256"] != seal:
        raise ValueError("candidate and challenge commitments must match")
    graph = records.unseal(records.read(records.member(h2, "results/arm/graph.json")))["graph"]
    revised, disposition = revised_limits(roster, corrected, graph, cards)
    before = run/"results/comparison"
    source_inventory = records.inventory(before, exclude=("timing.json",))
    if set(source_inventory) != {"plane-errors.csv", "summary.json", *(
        h1._tag(row)+".json" for row in candidates
    )}:
        raise ValueError("incomplete historical scientific score inventory")
    totals, membership, incidence = (Counter() for _ in range(3))
    verified_outputs = {}
    for row in candidates:
        case = row["case"]
        scale = sum(map(Q, cards[case]["abc"]))
        result = compare_candidate(row, roster["cases"][case], revised, before, scale, run, frozen)
        ident = result["id"]
        emit(ident+".json", result)
        verified_outputs[ident] = result["sha256"]
        for fmt in result["formats"].values():
            totals.update(fmt["transitions"])
            membership.update(fmt["membership_grades"])
            incidence.update(fmt["incidence_grades"])
    controls = verify_symbolic_controls(graph)
    emit("symbolic-tangencies.json", records.sealed({"schema": SCHEMA, "controls": controls}))
    summary = records.sealed({
        "schema": SCHEMA, "roster_sha256": roster_packet["sha256"],
        "historical_inventory": source_inventory, "changed_candidate_files": verified_outputs,
        "membership_grades": dict(membership), "incidence_grades": dict(incidence),
        "overall_transitions": dict(totals), "rational_limits": disposition,
        "signed_symbolic_tangencies": len(controls),
        "plane_scores": "Retained without change from the hash-bound historical observations.",
    })
    emit("summary.json", summary)
    print(f'{"Verified" if verify else "Wrote"} {len(candidates)} versioned scores from '
          f'{len(source_inventory)} historical science files and {sum(totals.values())} line verdicts.')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    for name in ("kit", "h1", "frozen", "h0-review", "h2", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "build":
        args.output.mkdir()
    regrade(args.kit, args.h1, args.frozen, args.h0_review, args.h2, args.output, verify=args.action == "verify")


if __name__ == "__main__":
    main()
