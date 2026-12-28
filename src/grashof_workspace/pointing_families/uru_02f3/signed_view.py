"""Exact calibrated elbow projection for the signed inspector.

The cover retains the original request and filters its exact inverse
branches. The projection certifies source phases without constructing
an artificial physical profile or discarding collinear contacts.
"""
from __future__ import annotations

import math
from fractions import Fraction

from ..uru_02f._predicate_math import PI_HI, PI_LO
from ..uru_02f.request import Request, digest, encoded
from ..uru_02f1.request import calibrated_components

SCHEMA = "uru.02f3a.signed-elbow.v1"
SIGNS = {"positive": 1, "negative": -1}
CONVENTION = "regular sign of sin(source Q3); sign zero belongs to both closed incident views"
MAX_HALF_TURNS = 512


def _header(q, branch, policy):
    angular = q.physical_profile.record
    if (branch not in SIGNS or not isinstance(policy, dict)
            or set(policy) != {"cells", "depth", "mode"}
            or type(policy["cells"]) is not int or not 6 <= policy["cells"] <= 8192
            or type(policy["depth"]) is not int or not 0 <= policy["depth"] <= 10
            or policy["mode"] not in {"map", "verdict"}):
        raise ValueError("signed elbow projection requires a physical view and cover policy")
    identity = {
        "schema": SCHEMA, "physical_id": q.identity, "profile_id": q.physical_profile.key,
        "branch": branch, "elbow_sign": SIGNS[branch], "policy": dict(policy),
        "collinearity": CONVENTION, "units": angular["units"],
        "calibration": {"sign": angular["signs"][2], "offset": angular["offsets"][2]},
    }
    return {**identity, "view_id": digest(identity)}


def _locate(endpoint, units):
    """Return the half-turn index and seam flag, or abstain on an unproved ordering."""
    if endpoint == 0:
        return 0, True
    if units == "degrees":
        half_turn, residue = divmod(endpoint, 180)
        return half_turn, residue == 0
    lower, upper = sorted((endpoint / PI_LO, endpoint / PI_HI))
    low, high = math.floor(lower), math.floor(upper)
    return None if low != high else (low, False)


def _literal(endpoint, location):
    return {"half_turn": location[0]} if location[1] else {"rational": str(endpoint)}


def _seams(first, last):
    a, starts_at_seam = first
    b, _ = last
    return list(range(a if starts_at_seam else a + 1, b + 1))


def _regular(half_turn):
    return 1 if half_turn % 2 == 0 else -1


def _periodic(elbow_sign):
    return {"kind": "periodic", "admitted_half_turn_parity": 0 if elbow_sign == 1 else 1,
            "integer_turns": "all", "collinear_shared": True}


def _bound_spec(lo, hi, units):
    first, last = _locate(lo, units), _locate(hi, units)
    if first is None or last is None:
        return None, "endpoint-overlaps-directed-pi-seam"
    if last[0] - first[0] > MAX_HALF_TURNS:
        return None, "half-turn-inventory-exceeds-bound"
    return (first, last), None


def _component(lo, hi, first, last, component, sides, elbow_sign):
    start, end = _literal(lo, first), _literal(hi, last)
    seams = _seams(first,last)
    inner = [k for k in seams if {"half_turn": k} not in (start,end)]
    points = [start, *({"half_turn": k} for k in inner), end]
    spans = []
    if lo != hi or not first[1]:
        for lower, upper in zip(points, points[1:]):
            h = lower.get("half_turn",first[0])
            sign = _regular(h)
            spans.append({"start": lower, "end": upper,
                          "closed": ["rational" in lower, "rational" in upper], "half_turn": h,
                          "turn": h // 2, "sign": sign, "admitted": sign == elbow_sign})
    return {"component_id": component, "source": [str(lo),str(hi)],
            "physical_endpoint_sides": list(sides), "spans": spans, "collinear_half_turns": seams}


def _pack(header, status, reason, components, entire):
    body = {**header, "status": status, "reason": reason, "components": components,
            "entire_elbow_domain": entire}
    return {**body, "sha256": digest(body)}


def project_elbow(q: Request, branch: str, policy: dict):
    """Bind a source-half-turn partition to one immutable physical request."""
    header = _header(q,branch,policy)
    elbow = tuple(calibrated_components(q))[2]
    if elbow is None:
        return _pack(header,"READY","periodic-unrestricted-elbow",_periodic(header["elbow_sign"]),False)
    components = []
    for lo,hi,_,component,low_side,high_side in sorted(elbow,key=lambda row:row[3]):
        bounds, problem = _bound_spec(lo,hi,header["units"])
        if problem:
            return _pack(header,"UNCOMPUTED",problem,None,False)
        first,last = bounds
        components.append(_component(lo,hi,first,last,component,(low_side,high_side),header["elbow_sign"]))
    entire = all(span["admitted"] for component in components for span in component["spans"])
    return _pack(header,"READY","calibrated-source-half-turns",components,entire)


def _verify_component(proof, original, units, elbow_sign):
    """Check ownership and adjacency directly against an original physical component."""
    component_id, physical, sign, offset = original
    sides = [0,1] if sign == 1 else [1,0]
    lo,hi = [sign * (Fraction(physical[i]["value"]) - offset) for i in sides]
    bounds, problem = _bound_spec(lo,hi,units)
    if problem:
        raise ValueError("unverified endpoint in reconstructed source component")
    first,last = bounds
    head,tail = _literal(lo,first), _literal(hi,last)
    seams = _seams(first,last)
    fixed = {"component_id":component_id,"source":[str(lo),str(hi)],
             "physical_endpoint_sides":sides,"collinear_half_turns":seams}
    if (set(proof) != {*fixed,"spans"}
            or any(encoded(proof[k]) != encoded(v) for k,v in fixed.items())):
        raise ValueError("incorrect parent component metadata")
    internal = {k for k in seams if {"half_turn":k} not in (head,tail)}
    spans = proof["spans"]
    if not isinstance(spans,list):
        raise ValueError("signed spans must be a sequence of interval records")
    if lo == hi and first[1]:
        if spans:
            raise ValueError("a collinear lock contributes only its shared contact")
        return True
    if len(spans) != len(internal) + 1:
        raise ValueError("missing or duplicated elbow interval")
    whole = True
    prior = head
    for i,row in enumerate(spans):
        if set(row) != {"start","end","closed","half_turn","turn","sign","admitted"} or row["start"] != prior:
            raise ValueError("gap or malformed signed interval")
        half = prior.get("half_turn",first[0])
        sine_sign = _regular(half)
        last_span = i == len(spans)-1
        end = tail if last_span else {"half_turn":half+1}
        wanted = {"start":prior,"end":end,"closed":["rational" in prior,"rational" in end],
                  "half_turn":half,"turn":half//2,"sign":sine_sign,"admitted":sine_sign==elbow_sign}
        if (not last_span and half+1 not in internal) or encoded(row)!=encoded(wanted):
            raise ValueError("incorrect phase, ownership or admission in signed interval")
        prior = end
        whole &= row["admitted"]
    return whole


def verify_projection(q: Request, proof, branch: str, policy: dict) -> bool:
    """Check all original bounds and source phases without invoking the projector."""
    try:
        header = _header(q,branch,policy)
        body = {k:v for k,v in proof.items() if k!="sha256"}
        expected_fields = {*header, "status", "reason", "components", "entire_elbow_domain"}
        if (set(body)!=expected_fields or digest(body)!=proof["sha256"]
                or any(encoded(proof[k])!=encoded(v) for k,v in header.items())):
            return False
        angular = q.physical_profile.record
        physical = angular["domains"][2]
        selected = proof["components"]
        if physical is None:
            return (proof["status"]=="READY" and proof["reason"]=="periodic-unrestricted-elbow"
                    and encoded(selected)==encoded(_periodic(header["elbow_sign"]))
                    and proof["entire_elbow_domain"] is False)
        sign, offset = angular["signs"][2], Fraction(angular["offsets"][2]["value"])
        for pair in physical:
            lo,hi = sorted(sign*(Fraction(end["value"])-offset) for end in pair)
            _, problem = _bound_spec(lo,hi,header["units"])
            if problem:
                return (proof["status"]=="UNCOMPUTED" and proof["reason"]==problem
                        and selected is None and proof["entire_elbow_domain"] is False)
        if (proof["status"]!="READY" or proof["reason"]!="calibrated-source-half-turns"
                or not isinstance(selected,list) or len(selected)!=len(physical)):
            return False
        whole = True
        for i,(item,pair) in enumerate(zip(selected,physical,strict=True)):
            whole &= _verify_component(item,(i,pair,sign,offset),header["units"],header["elbow_sign"])
        return proof["entire_elbow_domain"] is whole
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
