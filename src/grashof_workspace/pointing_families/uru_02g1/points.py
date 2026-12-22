"""Exact fixed-tip analytical decisions for the variable-stop URU roster."""
from fractions import Fraction
from functools import lru_cache
from json import loads

from ..uru_02f.request import FULL_POINTING, digest, encoded
from ..uru_02f3.directions import verify_heading
from ..uru_02f5e.registry import physical_id, stop_components
from ..uru_02f5f import topology
from ..uru_02f5f.scope import canonical, vector
from ..uru_02f5f1 import scope as fixed_scope
from ..uru_02f5g import domain, points as old, reader
from ..uru_02f5g.scope import ARMS, admits

from . import fixed_query, headings


SCHEMA = "uru.02g1.analytical-point.v1"
CATALOG = old.CATALOG


def seal(body):
    return {**body, "sha256": digest(body)}


def request(physical, tip):
    """Make the outer record from the exact physical source and nested task."""
    physical = canonical(physical)
    model = admits(physical)
    tip = vector(tip)
    q = model.query(tip)
    if q.query.exact_target != tip or q.query.exact_lengths != model.lengths:
        raise ValueError("variable profile and nested task disagree")
    return {
        "physical_id": physical_id(physical),
        "physical": physical,
        "request": q.task_id(FULL_POINTING),
        "tip": list(map(str, tip)),
        "task": FULL_POINTING,
    }


def stops_include(wider, narrower):
    """Compare closed stop unions for every joint on the same architecture."""
    wider, narrower = canonical(wider), canonical(narrower)
    w, n = wider.pop("stops_deg"), narrower.pop("stops_deg")
    if wider != narrower:
        return False
    for upper, lower in zip(w, n, strict=True):
        merged = []
        for start, end in sorted(tuple(map(Fraction, band)) for band in stop_components(upper)):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        if any(not any(lo <= Fraction(start) <= Fraction(end) <= hi for lo, hi in merged)
               for start, end in stop_components(lower)):
            return False
    return True


@lru_cache(maxsize=3)
def _topology_wire(lengths):
    from ..uru_02f5g.scope import BASE, profile

    return encoded(topology.produce(profile(lengths, BASE)))


def anchor_topology(lengths):
    return loads(_topology_wire(lengths)) if lengths == ARMS["02"] else None


@lru_cache(maxsize=256)
def _anchor_wire(wire, tip):
    physical = loads(wire)
    model = admits(physical)
    q = fixed_scope.request(physical, tip, registry=CATALOG)
    cover = anchor_topology(model.lengths)
    proof = fixed_query.classify(q, topology=cover)
    if not fixed_query.verify(q, proof, topology=cover):
        raise ValueError("independent corrected anchor reader rejected its receipt")
    return encoded(proof)


def anchor_packet(physical, tip):
    return loads(_anchor_wire(encoded(canonical(physical)), vector(tip)))


def analytical(model, tip):
    grade, reason, _ = domain.assessment(model, tip)
    anchor = None
    if grade == "OPEN":
        subset = stops_include(model.physical, model.anchor())
        superset = stops_include(model.anchor(), model.physical)
        if subset or superset:
            anchor = anchor_packet(model.anchor(), tip)
            if anchor["grade"] == "YES" and subset:
                grade, reason = "YES", "admitted-same-tip-anchor-inclusion"
            elif anchor["grade"] == "NO" and superset:
                grade, reason = "NO", "admitted-same-tip-anchor-exclusion"
    return {"grade": grade, "reason": reason, "anchor": anchor}


def verify_analytical(model, tip, item):
    try:
        if set(item) != {"grade", "reason", "anchor"}:
            return False
        grade, reason, proof = item["grade"], item["reason"], item["anchor"]
        if proof is not None:
            q = fixed_scope.request(model.anchor(), tip, registry=CATALOG)
            if not fixed_query.verify(q, proof, topology=anchor_topology(model.lengths)):
                return False
            if proof["grade"] == "YES" and stops_include(model.physical, model.anchor()):
                return grade == "YES" and reason == "admitted-same-tip-anchor-inclusion"
            if proof["grade"] == "NO" and stops_include(model.anchor(), model.physical):
                return grade == "NO" and reason == "admitted-same-tip-anchor-exclusion"
        elif grade == "OPEN" and (stops_include(model.physical, model.anchor()) or
                                  stops_include(model.anchor(), model.physical)):
            return False
        if grade == "OPEN":
            # The independent reader checks the admitted class of unresolved guards.
            # Recompute priority to reject a relabeled decisive analytical result.
            expected, why, _ = domain.assessment(model, tip)
            if (expected, why) != (grade, reason):
                return False
        return reader.prove(model, tip, grade, reason)
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def verify_comparison(model, tip, body):
    try:
        if body["method"] == "exact-directed":
            return (body["grade"] == body["proof"]["strict_status"] == "NO"
                    and verify_heading(model.query(tip), body["ray"], body["proof"]))
        if body["method"] == "bounded-variable-disk":
            from ..uru_02f5g import disk_cover

            proof = body["proof"]
            if body["grade"] != proof["grade"] or not disk_cover.verify(model, tip, proof):
                return False
            return (proof["grade"] != "OPEN" or proof == disk_cover.propose(
                model, tip, budget=proof["work_budget"], max_depth=proof["depth_budget"]))
        return (body["grade"] == "OPEN" and body["method"] == "no-strict-directed-proof"
                and body.get("attempts") == headings.policy() and body == headings.search(model, tip))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def compare(model, tip, claim):
    original = old.reference(model, tip, claim)
    supplemental = None
    if original["grade"] == "OPEN":
        supplemental = headings.search(model, tip)
        if supplemental["grade"] == "OPEN" and claim["grade"] == "NO" and claim["anchor"] is not None:
            supplemental = headings.anchor_ray(model, tip, claim["anchor"], CATALOG) or supplemental
    return original, supplemental


def solve(job):
    physical, tip = job
    exact = request(physical, tip)
    model, tip = admits(physical), vector(tip)
    claim = analytical(model, tip)
    first, supplemental = compare(model, tip, claim)
    active = first["grade"] if supplemental is None or supplemental["grade"] == "OPEN" else supplemental["grade"]
    grade = old.combine(claim["grade"], active)
    row = seal({"schema": SCHEMA, **exact, "analytical": claim, "first": first,
                "supplemental": supplemental, "combined": grade})
    if not verify(physical, tip, row):
        raise ValueError(f"successor point proof did not reopen at {exact['request']}")
    return row


def verify(physical, tip, item):
    try:
        exact = request(physical, tip)
        model, tip = admits(physical), vector(tip)
        fields = set(exact) | {"schema", "sha256", "analytical", "first", "supplemental", "combined"}
        if (set(item) != fields or item["schema"] != SCHEMA
                or any(item[key] != value for key, value in exact.items())
                or seal({key: value for key, value in item.items() if key != "sha256"}) != item
                or not verify_analytical(model, tip, item["analytical"])):
            return False
        first, supplemental = item["first"], item["supplemental"]
        if first["method"] == "no-strict-directed-proof":
            # The inherited cheap search publishes only its status. This is
            # an attempt record and cannot support a decisive claim.
            if first != {"grade": "OPEN", "method": "no-strict-directed-proof"} or supplemental is None:
                return False
        elif not verify_comparison(model, tip, first):
            return False
        if supplemental is not None:
            if first["grade"] != "OPEN" or not verify_comparison(model, tip, supplemental):
                return False
        elif first["grade"] == "OPEN":
            return False
        effective = first["grade"] if supplemental is None else supplemental["grade"]
        return item["combined"] == old.combine(item["analytical"]["grade"], effective)
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
