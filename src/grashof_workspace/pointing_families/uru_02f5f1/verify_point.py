"""Read corrected fixed-tip receipts without importing their producer."""
from fractions import Fraction as Q
from functools import lru_cache
from json import loads

from ..uru_02f.request import encoded
from ..uru_02f5f.receipts import verify_binding
from ..uru_02f5f.verify_domain import verify as verify_domain
from ..uru_02f5f.verify_edges import check as verify_edges
from ..uru_02f5f.verify_shoulders import shoulder_bound
from ..uru_02f5f.verify_topology import reopen as verify_topology

from .scope import check
from .contract import METHOD, POLICY, PROOF_FIELDS, policy_value


@lru_cache(maxsize=512)
def _edge_cache(physical_id, task, sheet, lengths, policy_wire, wire):
    packet = loads(wire)
    radii = tuple(map(Q, packet["radius_squared"]))
    checked = verify_edges(lengths, radii, packet)
    return encoded(checked) if checked is not None else None


def read_edge_cached(physical_id, task, sector, lengths, policy_wire, wire):
    value = _edge_cache(physical_id, task, sector, lengths, policy_wire, wire)
    return None if value is None else loads(value)


def read_edge(query, wire, *, policy=None):
    """Return a detached copy of the exact-radius or radial-slab enclosure."""
    return read_edge_cached(query.physical_id, query.task, query.sector, query.lengths,
                            encoded(policy_value(policy)), wire)


read_edge.cache_clear = _edge_cache.cache_clear


@lru_cache(maxsize=12)
def _topology_facts(identity, task, sector, physical, packet):
    verified = verify_topology(loads(physical), loads(packet))
    return verified["physical_id"], verified["proof"], verified["negative_sheet"]


def admitted_whole_sheet(query, packet, proof):
    if packet is None or proof != packet.get("sha256"):
        return False
    return _topology_facts(query.physical_id, query.task, query.sector, query.physical_wire,
                           encoded(packet)) == (query.physical_id, proof, "whole-shell-and-wedge")


def _band(x, lower, upper):
    a0, a1 = map(Q, lower)
    b0, b1 = map(Q, upper)
    if a0 > a1 or b0 > b1:
        raise ValueError("shuffled enclosure")
    if x <= a0 or b1 <= x:
        return "OUTSIDE"
    if a1 < x < b0:
        return "INSIDE"
    return "OPEN"


def verified_union(z, mixed, shoulder):
    values = {}
    if shoulder is not None:
        values["double-shoulder"] = _band(z, (-shoulder.hi, -shoulder.lo),
                                           (shoulder.lo, shoulder.hi))
    if mixed is not None:
        ll, lh = map(Q, mixed["L"])
        ul, uh = map(Q, mixed["U"])
        values["mixed"] = _band(z, (ll, lh), (ul, uh))
        values["reflected-mixed"] = _band(z, (-uh, -ul), (-lh, -ll))
    for name in ("double-shoulder", "mixed", "reflected-mixed"):
        if values.get(name) == "INSIDE":
            return "NO", name, values
    if tuple(values.values()) == ("OUTSIDE", "OUTSIDE", "OUTSIDE"):
        return "YES", "all-three-open-failure-bands-avoided", values
    pending = next(name for name in ("double-shoulder", "mixed", "reflected-mixed")
                   if values.get(name) != "OUTSIDE")
    return "OPEN", "unresolved-" + pending, values


def _read_partition(query, packet, policy, r2):
    lo, hi = map(Q, packet["radius_squared"])
    if (not lo <= r2 <= hi or packet["leaf_budget"] > policy["edge_budget"]
            or packet["height_priority"] not in (None, str(abs(query.tip[2])))
            or max(len(address) for part in packet["edges"].values()
                   for address in part) > policy["edge_depth"]):
        raise ValueError("partition exceeds the numerical policy for this query")
    enclosure = read_edge(query, encoded(packet), policy=policy)
    if enclosure is None:
        raise ValueError("bad edge packet")
    return enclosure


def verify(query, packet, *, topology=None, policy=None):
    try:
        policy = policy_value(policy)
        if not check(query) or not verify_binding(query, packet, method=METHOD, policy=policy):
            return False
        proof = packet["proof"]
        if set(proof) != PROOF_FIELDS:
            return False
        domain = proof["domain"]
        if not verify_domain(query, domain):
            return False
        blank = ("shoulder_case", "edges", "topology", "failure_bands")
        if domain["grade"] != "OPEN" or query.reason or not domain["proof"].get("inside", False):
            return (packet["grade"] == domain["grade"] and packet["reason"] == domain["reason"]
                    and proof["stop"] == "domain" and all(proof[k] is None for k in blank))
        if query.sector != -1:
            return False
        if proof["topology"] is not None:
            return (proof["stop"] == "topology" and admitted_whole_sheet(query, topology, proof["topology"])
                    and packet["grade"] == "YES" and packet["reason"] == "whole-negative-sheet-guard"
                    and all(proof[k] is None for k in ("shoulder_case", "edges", "failure_bands")))
        r2 = sum(v*v for v in query.tip)
        mode, shoulder = shoulder_bound(query.lengths, r2)
        if proof["shoulder_case"] != mode:
            return False
        edge_packet = proof["edges"]
        enclosure = None if edge_packet is None else _read_partition(query, edge_packet, policy, r2)
        grade, reason, values = verified_union(query.tip[2], enclosure, shoulder)
        stop = proof["stop"]
        if grade == "OPEN":
            if stop == "edge-budget":
                if (edge_packet is None or enclosure is None
                        or enclosure["checked_leaves"] != policy["edge_budget"]):
                    return False
            elif stop == "edge-depth-or-contact":
                if edge_packet is None:
                    return False
            elif stop != "edge-range-unresolved" or edge_packet is not None:
                return False
        elif stop != "decisive":
            return False
        return (packet["grade"] == grade and packet["reason"] == reason
                and proof["failure_bands"] == values)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
