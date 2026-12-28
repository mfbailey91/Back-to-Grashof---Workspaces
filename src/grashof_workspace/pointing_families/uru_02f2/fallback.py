"""Bounded existential-position refinement with independently reopened coverage."""
from __future__ import annotations

from fractions import Fraction
from itertools import product
from math import prod

from ..uru_02f._predicate_math import PI_HI
from ..uru_02f.request import digest, encoded
from ..uru_02f.solver import witness_record
from ..uru_02f1.request import Policy, physical_input
from ..uru_02f1.verify import reopen, verify_pose

SCHEMA = "uru.02f2a.position-refinement.v1"
POLICY = Policy(assisted=False)
MAX_CALLS = 40
PIECES = 4


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _domains(q):
    return tuple(
        (None,) if domain is None else tuple(tuple(v["value"] for v in pair) for pair in domain)
        for domain in q.physical_profile.record["domains"]
    )


def _interior(q):
    lengths = q.query.exact_lengths
    radius2 = sum(v*v for v in q.query.exact_target)
    inner = max(Fraction(), 2*max(lengths)-sum(lengths))
    return min(lengths) > 0 and inner**2 < radius2 < sum(lengths)**2


def _slice(q, yaw, pieces):
    """One bounded refinement on literal physical Q1, keeping each seam closed."""
    if yaw is None:
        return ()
    lo, hi = map(Fraction, yaw)
    minimum = Fraction(30) if q.physical_profile.record["units"] == "degrees" else PI_HI/6
    if hi-lo < minimum:
        return ()
    ends = [str(lo+(hi-lo)*i/pieces) for i in range(pieces+1)]
    return tuple(zip(ends[:-1], ends[1:], strict=True))


def _child(source, box, yaw=None):
    domains = (yaw, *box[1:]) if yaw is not None else box
    return {**source, "stops": list(domains)}


def _independent_cover(parent, children):
    if parent is None or not children:
        return False
    lo, hi = map(Fraction, parent)
    ends = [tuple(map(Fraction, child)) for child in children]
    return (ends[0][0] == lo and ends[-1][1] == hi
            and all(a < b for a, b in ends)
            and all(a[1] == b[0] for a, b in zip(ends[:-1], ends[1:], strict=True)))


def _parent(q, prior, policy):
    source = prior["request"]["authored"]
    _require(source is not None and physical_input(source).identity == q.identity
             and prior["request"]["physical_id"] == q.identity
             and prior["calculation"] == policy.record(q), "refinement has a different parent or policy")
    return source


def _child_grade(request, receipt, policy):
    q = physical_input(request)
    _require(receipt["calculation"] == policy.record(q)
             and receipt["request"]["physical_id"] == q.identity
             and encoded(receipt["request"]["authored"]) == encoded(request), "substituted refinement child")
    return reopen(receipt)


def _parent_pose(q, grade):
    if grade["status"] != "YES" or grade["witness"] is None:
        return None
    candidate = grade["witness"]
    pose = witness_record(q, tuple(candidate["source"]), contact=candidate["contact"])
    if pose is not None:
        verify_pose(q, pose)
    return pose


def search(q, prior, solve_child, *, policy=POLICY, max_calls=MAX_CALLS, pieces=PIECES):
    """Return a trial receipt only after the original positional status is OPEN."""
    if prior["lanes"]["combined"]["status"] != "OPEN" or not _interior(q):
        return None
    _require(type(max_calls) is int and 1 <= max_calls <= MAX_CALLS and pieces in {2, PIECES},
             "invalid bounded refinement limits")
    source = _parent(q, prior, policy)
    domains = _domains(q)
    count = prod(map(len, domains))
    if count == 1 and not _slice(q, domains[0][0], pieces):
        return None
    products, subdivisions, pending = [], [], []
    calls, clipped, pose = 0, False, None
    if count == 1:
        pending.append((0, tuple(axis[0] for axis in domains)))
    else:
        for index, box in enumerate(product(*domains)):
            if calls == max_calls:
                clipped = True
                break
            request = _child(source, box)
            receipt = solve_child(request)
            grade = _child_grade(request, receipt, policy)
            products.append(receipt)
            calls += 1
            pose = _parent_pose(q, grade)
            if pose is not None:
                break
            if grade["status"] == "OPEN":
                pending.append((index, box))

    if pose is None and not clipped:
        for index, box in pending:
            slices = _slice(q, box[0], pieces)
            if not slices:
                continue
            children = []
            subdivisions.append({"product": index, "children": children})
            for yaw in slices:
                if calls == max_calls:
                    clipped = True
                    break
                request = _child(source, box, yaw)
                receipt = solve_child(request)
                grade = _child_grade(request, receipt, policy)
                children.append(receipt)
                calls += 1
                pose = _parent_pose(q, grade)
                if pose is not None:
                    break
            if pose is not None or clipped:
                break
    body = {"schema": SCHEMA, "parent_id": q.identity, "parent_receipt": prior["sha256"],
            "max_calls": max_calls, "pieces": pieces, "products": products, "subdivisions": subdivisions,
            "calls": calls, "nodes": calls+1, "max_depth": (bool(products)+bool(subdivisions)),
            "clipped": clipped, "witness": pose}
    proof = {**body, "sha256": digest(body)}
    reopen_fallback(q, prior, proof, policy=policy)
    return proof


def reopen_fallback(q, prior, proof, *, policy=POLICY):
    """Verify each receipt, its exact subdomain, cover cardinality and final grade."""
    body = {key: value for key, value in proof.items() if key != "sha256"}
    _require(proof["schema"] == SCHEMA and proof["sha256"] == digest(body)
             and proof["parent_id"] == q.identity and proof["parent_receipt"] == prior["sha256"],
             "refinement seal or parent changed")
    source = _parent(q, prior, policy)
    original = reopen(prior)
    _require(original["status"] == "OPEN" and _interior(q), "refinement requires an interior OPEN position")
    domains = _domains(q)
    count = prod(map(len, domains))
    max_calls, pieces = proof["max_calls"], proof["pieces"]
    _require(type(max_calls) is int and 1 <= max_calls <= MAX_CALLS and pieces in {2, PIECES},
             "invalid verified refinement budgets")
    products, subdivisions = proof["products"], proof["subdivisions"]
    _require(len(products) <= min(max_calls, count) and (count > 1 or not products),
             "invalid component inventory")
    pending, exclusions, completed = {}, [], set()
    pose = None
    if count == 1:
        pending[0] = tuple(axis[0] for axis in domains)
    for index, (receipt, box) in enumerate(zip(products, product(*domains))):
        request = _child(source, box)
        _require(pose is None, "extra product after verified witness")
        grade = _child_grade(request, receipt, policy)
        pose = _parent_pose(q, grade)
        if grade["strict_status"] == "NO":
            completed.add(index)
            exclusions.append(request)
        elif grade["status"] == "OPEN":
            pending[index] = box

    eligible = [(i, box) for i, box in pending.items() if _slice(q, box[0], pieces)]
    _require(not subdivisions or (pose is None and (count == 1 or len(products) == count)),
             "interval work preceded completion of component pass")
    _require(len(subdivisions) <= len(eligible), "unexpected subdivision")
    calls = len(products)
    previous_complete = True
    for record, (index, box) in zip(subdivisions, eligible):
        _require(previous_complete and pose is None and record["product"] == index,
                 "duplicate, skipped or misordered subdivision")
        children = record["children"]
        slices = _slice(q, box[0], pieces)
        _require(len(children) <= len(slices), "too many subdivision children")
        all_negative = True
        child_domains = []
        for leaf, yaw in zip(children, slices):
            request = _child(source, box, yaw)
            _require(pose is None, "extra subdivision after verified witness")
            grade = _child_grade(request, leaf, policy)
            pose = _parent_pose(q, grade)
            calls += 1
            child_domains.append(_domains(physical_input(leaf["request"]["authored"]))[0][0])
            if grade["strict_status"] == "NO":
                exclusions.append(request)
            else:
                all_negative = False
        previous_complete = len(children) == len(slices)
        if all_negative and previous_complete:
            _require(_independent_cover(box[0], child_domains), "incomplete closed interval cover")
            completed.add(index)

    has_remaining = ((count > 1 and len(products) < count) or len(subdivisions) < len(eligible)
                     or not previous_complete)
    _require(calls <= max_calls and proof["calls"] == calls and proof["nodes"] == calls+1
             and proof["max_depth"] == bool(products)+bool(subdivisions)
             and proof["clipped"] == (pose is None and has_remaining and calls == max_calls),
             "altered refinement accounting")
    _require(encoded(pose) == encoded(proof["witness"]), "changed unsplit verification witness")
    if pose is not None:
        _require(not any(physical_input(row).profile.admits_literal(tuple(pose["source"]))
                         for row in exclusions), "verified pose contradicts a strict child exclusion")
        return {**original, "status": "YES", "pose_status": "VERIFIED_NUMERIC",
                "method": "component-refinement-pose", "source_stage": "02F2A-refinement",
                "reason": "independently verified parent pose from a child profile", "witness": pose}
    if len(completed) == count:
        return {**original, "status": "NO", "strict_status": "NO",
                "method": "component-refinement-cover", "source_stage": "02F2A-refinement",
                "reason": "every allowed joint-domain component and closed subdivision is strictly excluded"}
    return original
