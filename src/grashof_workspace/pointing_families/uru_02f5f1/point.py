"""Produce query-sensitive narrow-profile certificates using detached caches."""
from fractions import Fraction as Q
from functools import lru_cache
from json import loads

from ..uru_02f.request import digest, encoded
from ..uru_02f5f import domain, receipts, shoulders
from ..uru_02f5f.edge_math import NAMES, UNIT, coordinate, model
from ..uru_02f5f.edges import SCHEMA as EDGE_SCHEMA
from ..uru_02f5f.mixed import leaf

from .scope import check
from .contract import METHOD, PROOF_FIELDS, policy_value
from .verify_point import admitted_whole_sheet, read_edge_cached, read_edge


def _classify_band(height, bounds):
    lower_near, lower_far = map(Q, bounds["L"])
    upper_near, upper_far = map(Q, bounds["U"])
    if lower_far < height < upper_near:
        return "INSIDE"
    return "OUTSIDE" if height <= lower_near or height >= upper_far else "OPEN"


def signed_decision(z, edges, bound):
    values = {}
    if bound is not None:
        lower, upper = map(Q, bound)
        h = abs(z)
        values["double-shoulder"] = "INSIDE" if h < lower else "OUTSIDE" if h >= upper else "OPEN"
    if edges is not None:
        values.update(mixed=_classify_band(z, edges), **{"reflected-mixed": _classify_band(-z, edges)})
    for label in ("double-shoulder", "mixed", "reflected-mixed"):
        if values.get(label) == "INSIDE":
            return "NO", label, values
    if len(values) == 3 and all(item == "OUTSIDE" for item in values.values()):
        return "YES", "all-three-open-failure-bands-avoided", values
    for label in ("double-shoulder", "mixed", "reflected-mixed"):
        if values.get(label) != "OUTSIDE":
            return "OPEN", "unresolved-" + label, values


def _try_leaf(lengths, radii, name, address):
    try:
        return leaf(lengths, radii, name, *coordinate(address))
    except ArithmeticError:
        return None


def _enclosure(work):
    values = [shape for cells in work.values() for shape in cells.values()]
    if any(value is None for value in values):
        return None
    return {
        "L": (Q(min(v[0][0].lo for v in values), UNIT), Q(min(v[1][0] for v in values), UNIT)),
        "U": (Q(max(v[1][1] for v in values), UNIT), Q(max(v[0][1].hi for v in values), UNIT)),
    }


def _uncertain_ends(z, envelope):
    if envelope is None:
        return {"L", "U"}
    return {end for end in ("L", "U") if any(Q(envelope[end][0]) <= h <= Q(envelope[end][1])
                                            for h in (z, -z))}


def _refinement(work, fast, targets, depth):
    queue = []
    for name, cells in work.items():
        for address, value in cells.items():
            if len(address) == depth:
                continue
            if value is None:
                priority = 4 * UNIT
            elif fast is None:
                priority = 0
            else:
                lo = fast["L"][1] * UNIT - value[0][0].lo if "L" in targets else 0
                hi = value[0][1].hi - fast["U"][0] * UNIT if "U" in targets else 0
                priority = max(0, lo, hi)
            queue.append((priority, -len(address), name, address))
    pick = max(queue, default=None)
    return None if pick is None or pick[0] <= 0 else pick[2:]


def _packet(lengths, radii, z, budget, work):
    body = {"schema": EDGE_SCHEMA, "ordered_lengths": list(map(str, lengths)),
            "radius_squared": list(map(str, radii)), "height_priority": str(abs(z)),
            "leaf_budget": budget, "edges": {name: sorted(addresses) for name, addresses in work.items()}}
    return {**body, "sha256": digest(body)}


@lru_cache(maxsize=256)
def _cached_cover(physical_id, task, sector, lengths, r2, z, shoulder, policy_wire):
    policy = loads(policy_wire)
    radii = (r2, r2)
    try:
        model(lengths, radii)
    except ValueError:
        return encoded((None, None, "edge-range-unresolved"))
    work = {name: {"": _try_leaf(lengths, radii, name, "")} for name in NAMES}
    checked = packet = None
    budget = policy["edge_budget"]
    independent_needed = False
    for count in range(4, budget + 1):
        fast = _enclosure(work)
        if independent_needed or (fast is not None and signed_decision(z, fast, shoulder)[0] != "OPEN") or count == budget:
            packet = _packet(lengths, radii, z, budget, work)
            checked = read_edge_cached(physical_id, task, sector, lengths, policy_wire, encoded(packet))
            if checked is not None and signed_decision(z, checked, shoulder)[0] != "OPEN":
                return encoded((packet, checked, "decisive"))
            independent_needed = True
        if count == budget:
            break
        targets = _uncertain_ends(z, checked or fast)
        chosen = _refinement(work, fast, targets or {"L", "U"}, policy["edge_depth"])
        if chosen is None:
            # An inconclusive producer envelope may have no useful active leaf.
            # Reopen the current partition rather than manufacture a grade.
            packet = _packet(lengths, radii, z, budget, work)
            checked = read_edge_cached(physical_id, task, sector, lengths, policy_wire, encoded(packet))
            if checked is None:
                return encoded((None, None, "edge-range-unresolved"))
            stop = "decisive" if signed_decision(z, checked, shoulder)[0] != "OPEN" else "edge-depth-or-contact"
            return encoded((packet, checked, stop))
        name, address = chosen
        del work[name][address]
        for child in (address + "0", address + "1"):
            work[name][child] = _try_leaf(lengths, radii, name, child)
    if checked is None:
        return encoded((None, None, "edge-range-unresolved"))
    return encoded((packet, checked, "edge-budget"))


def checked_edges(query, r2, z, bound, policy=None):
    """Cover at this exact physical request. Deserialization detaches every return."""
    bound = None if bound is None else tuple(bound)
    return loads(_cached_cover(query.physical_id, query.task, query.sector, query.lengths,
                                     r2, z, bound, encoded(policy_value(policy))))


checked_edges.cache_clear = _cached_cover.cache_clear


def reusable_envelope(query, r2, z, bound, slabs, policy):
    for row in slabs or ():
        lo, hi = map(Q, row["radius_squared"])
        if not lo <= r2 <= hi:
            continue
        packet = row["edge_cover"]
        if packet["radius_squared"] != [str(lo), str(hi)]:
            raise ValueError("detached slab range")
        if (packet["leaf_budget"] > policy["edge_budget"]
                or max(len(address) for part in packet["edges"].values()
                       for address in part) > policy["edge_depth"]):
            continue
        verified = read_edge(query, encoded(packet), policy=policy)
        if verified is None:
            raise ValueError("bad reusable edge enclosure")
        if signed_decision(z, verified, bound)[0] != "OPEN":
            return loads(encoded(packet)), verified
    return None, None


def classify(query, *, topology=None, policy=None, slabs=None):
    policy = policy_value(policy)
    if not check(query):
        raise ValueError("detached calibrated request")
    initial = domain.produce(query)
    grade, reason = initial["grade"], initial["reason"]
    details = {key: None for key in PROOF_FIELDS}
    details.update(domain=initial, stop="domain")
    if grade == "OPEN" and not query.reason and initial["proof"].get("inside", False):
        proof = topology.get("sha256") if topology is not None else None
        if proof and admitted_whole_sheet(query, topology, proof):
            grade, reason = "YES", "whole-negative-sheet-guard"
            details.update(topology=proof, stop="topology")
        else:
            r2 = sum(v*v for v in query.tip)
            z = query.tip[2]
            shoulder = shoulders.propose_query(query.lengths, r2)
            bound = shoulder["height"]
            details["shoulder_case"] = shoulder["case"]
            grade, reason, values = signed_decision(z, None, bound)
            stop = "decisive"
            if grade != "NO":
                packet, envelope = reusable_envelope(query, r2, z, bound, slabs, policy)
                if packet is None:
                    packet, envelope, stop = checked_edges(query, r2, z, bound, policy)
                grade, reason, values = signed_decision(z, envelope, bound)
                details["edges"] = packet
            details.update(failure_bands=values, stop=stop)
    return loads(encoded(receipts.seal(query, METHOD, policy, grade, reason, details)))
