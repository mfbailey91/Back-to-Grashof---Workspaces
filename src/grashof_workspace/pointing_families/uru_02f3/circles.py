"""Closed great-circle certificates for the independently supported URU slices."""

from __future__ import annotations

import math
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import trig
from ..uru_02f.request import digest, encoded
from ..uru_02f1.strict_math import ExactStops

SCHEMA = "uru.02f3.circle.v1"


def _azimuth(value):
    if type(value) not in (int, float, str, Q):
        raise ValueError("a circle requires a finite authored azimuth in degrees")
    return Q(value) % 360


def _free_yaw_domain(q):
    x, y, z = q.query.exact_target
    _, _, c = q.query.exact_lengths
    stops = ExactStops.read(q)
    yaw, shoulder, elbow, wrist_yaw, wrist_pitch = stops.source
    if (y or z or x <= c or c <= 0 or not stops.angle_degrees or not yaw or len(yaw) != 1
            or any(axis is not None for axis in (shoulder, wrist_yaw, wrist_pitch))):
        return None
    lower, upper = yaw[0]
    alpha = (upper - lower) / 2
    if not 0 <= alpha < 90 or (lower + upper) % 720:
        return None
    return x, c, alpha, elbow


def _endpoint_radii(q, elbow, component):
    a, b, _ = q.query.exact_lengths
    if elbow is None:
        if component is not None:
            raise ValueError("free elbow requires the global radius endpoints")
        return [I.point((a-b)**2), I.point((a+b)**2)]
    if type(component) is not int or not 0 <= component < len(elbow):
        raise ValueError("elbow component out of range")
    return [I.point(a*a + b*b) + trig(t, True)[0].scale(2*a*b) for t in elbow[component]]


def _encloses_radii(radius, endpoints):
    return min(v.hi for v in endpoints) <= radius.lo and radius.hi <= max(v.lo for v in endpoints)


def _half_terms(alpha, azimuth, x, c, sign):
    c0, s0 = trig(alpha, True)
    c1, s1 = trig(azimuth, True)
    sin_azimuth = I(Q(0) if s1.lo <= 0 <= s1.hi else min(abs(s1.lo), abs(s1.hi)),
                   max(abs(s1.lo), abs(s1.hi)))
    return s0.scale(x), (sin_azimuth * c0 + (c1 * s0).scale(sign)).scale(c)


def _half(alpha, azimuth, x, c, sign):
    numerator, coefficient = _half_terms(alpha, azimuth, x, c, sign)
    ratio = None
    if coefficient.hi <= numerator.lo:
        kind = "closed-full-half"
    elif 0 <= numerator.lo <= numerator.hi < coefficient.lo:
        kind = "arcs-with-closed-contacts"
        ratio = I(numerator.lo / coefficient.hi, numerator.hi / coefficient.lo).json()
    else:
        kind = "open-threshold"
    return {"sign": sign, "kind": kind, "numerator": numerator.json(),
            "coefficient": coefficient.json(), "ratio": ratio}


def _verify_half(alpha, azimuth, x, c, sign, row):
    if row.keys() != {"sign", "kind", "numerator", "coefficient", "ratio"} or row["sign"] != sign:
        return False
    numerator, coefficient = _half_terms(alpha, azimuth, x, c, sign)
    if [row["numerator"], row["coefficient"]] != [numerator.json(), coefficient.json()]:
        return False
    if row["kind"] == "closed-full-half":
        return row["ratio"] is None and coefficient.hi <= numerator.lo
    if row["kind"] == "arcs-with-closed-contacts":
        if not 0 <= numerator.lo <= numerator.hi < coefficient.lo:
            return False
        return row["ratio"] == [(numerator.scale(1 / coefficient.hi)).json()[0],
                                (numerator.scale(1 / coefficient.lo)).json()[1]]
    return (row["kind"] == "open-threshold" and row["ratio"] is None
            and coefficient.hi > numerator.lo and not 0 <= numerator.lo <= numerator.hi < coefficient.lo)


def _free_certificate(q, azimuth):
    data = _free_yaw_domain(q)
    if data is None:
        return None
    x, c, alpha, elbow = data
    radii = I((x-c)**2, (x+c)**2)
    for component in (None,) if elbow is None else range(len(elbow)):
        endpoints = _endpoint_radii(q, elbow, component)
        if _encloses_radii(radii, endpoints):
            return {"yaw_half_width_degrees": str(alpha), "elbow_component": component,
                    "radius_squared": radii.json(), "elbow_endpoints_squared": [r.json() for r in endpoints],
                    "halves": [_half(alpha, azimuth, x, c, sign) for sign in (1, -1)]}
    return None


def _verify_free(q, azimuth, proof):
    data = _free_yaw_domain(q)
    if data is None or proof.keys() != {"yaw_half_width_degrees", "elbow_component", "radius_squared",
                                        "elbow_endpoints_squared", "halves"}:
        return False
    x, c, alpha, elbow = data
    radii = I((x-c)**2, (x+c)**2)
    endpoints = _endpoint_radii(q, elbow, proof["elbow_component"])
    if (proof["yaw_half_width_degrees"] != str(alpha) or proof["radius_squared"] != radii.json()
            or proof["elbow_endpoints_squared"] != [r.json() for r in endpoints]
            or not _encloses_radii(radii, endpoints)):
        return False
    return all(_verify_half(alpha, azimuth, x, c, sign, row)
               for sign, row in zip((1, -1), proof["halves"], strict=True))


def _arcs(proof):
    admitted, excluded, open_intervals = [], [], []
    contacts = {}
    for i, row in enumerate(proof["halves"]):
        start, stop = i * math.pi, (i + 1) * math.pi
        if row["kind"] == "closed-full-half":
            admitted.append([start, stop])
        elif row["kind"] == "open-threshold":
            open_intervals.append([start, stop])
        else:
            lo, hi = (Q(v) for v in row["ratio"])
            boundary = math.asin(float((lo + hi) / 2))
            near, far = start + boundary, stop - boundary
            if boundary:
                admitted.extend([[start, near], [far, stop]])
            excluded.append([near, far])
            for beta, endpoint in ((near, "entry"), (far, "exit")):
                exact = {"type": "closed-yaw-contact", "half_sign": row["sign"], "endpoint": endpoint,
                         "sin_magnitude": "numerator/coefficient", "sin_enclosure": row["ratio"]}
                contacts.setdefault(beta % math.tau, {"beta": beta % math.tau, "status": "YES", "exact": exact})
    if len(admitted) == 2 and not (excluded or open_intervals):
        admitted = [[0.0, math.tau]]
    verdict = "NO" if excluded else "OPEN" if open_intervals else "YES"
    trace = "OPEN" if open_intervals else "PARTIAL" if excluded else "FULL"
    return verdict, trace, admitted, excluded, open_intervals, sorted(contacts.values(), key=lambda row: row["beta"])


def _uniform(grade):
    period = [[0.0, math.tau]]
    return (grade, {"YES":"FULL", "NO":"EMPTY", "OPEN":"OPEN"}[grade],
            period if grade == "YES" else [], period if grade == "NO" else [],
            period if grade == "OPEN" else [], [])


def _isolated_obstruction(azimuth, full):
    ray = full.get("missing_ray")
    shown = full.get("missing_direction")
    if full["strict_status"] != "NO" or ray is None or shown is None:
        return None
    if ray["schema"] == "uru.02f3.signed-squares.v1":
        zero = [Q(v) == 0 for v in ray["squares"][:2]]
    elif ray["schema"] == "uru.02f3.quadratic-ray.v1":
        zero = [Q(a) == Q(b) == 0 for a, b in zip(ray["rational"][:2], ray["radical"][:2], strict=True)]
    else:
        return None
    if not all(zero) and not (azimuth % 180 == 0 and zero[1] or azimuth % 180 == 90 and zero[0]):
        return None
    horizontal = 0.0 if all(zero) else shown[0] if azimuth % 180 == 0 else shown[1]
    if azimuth >= 180:
        horizontal = -horizontal
    beta = math.atan2(horizontal, shown[2]) % math.tau
    contact = {"beta": beta, "status": "NO", "exact": {"type": "checked-sphere-missing-ray", "ray": ray}}
    return "NO", "OPEN", [], [], [[0.0, math.tau]], [contact]


def _pack(q, azimuth, method, proof, values):
    grade, trace, admitted, excluded, opened, contacts = values
    body = {"schema": SCHEMA, "physical_id": q.identity, "azimuth_degrees": str(azimuth),
            "calculation_id": digest((SCHEMA, q.identity, str(azimuth), method, digest(proof))), "status": grade,
            "strict_status": grade, "trace_status": trace, "method": method, "certificate": proof,
            "intervals": admitted, "excluded_intervals": excluded, "open_intervals": opened,
            "contacts": contacts, "period": math.tau, "seam_owner": 0,
            "contact_ownership": "admitted includes contacts; arc exclusions omit their checked contacts"}
    return {**body, "sha256": digest(body)}


def circle(q, degree_azimuth, full=None):
    """Classify a named great-circle without borrowing ideal axial symmetry."""
    from .evidence import packet_grade

    azimuth = _azimuth(degree_azimuth)
    if full is not None:
        if not packet_grade(q,full):
            raise ValueError("attached sphere packet did not reopen")
        if full["method"]=="position-exclusion":
            return _pack(q,azimuth,"checked-position-exclusion",full,_uniform("NO"))
    proof = _free_certificate(q, azimuth)
    if proof is not None:
        return _pack(q, azimuth, "free-yaw-meridian-events", proof, _arcs(proof))
    if full is not None:
        if full["strict_status"] == "YES":
            return _pack(q, azimuth, "checked-full-sphere", full, _uniform("YES"))
        if full["method"] == "position-exclusion":
            return _pack(q, azimuth, "checked-position-exclusion", full, _uniform("NO"))
        point = _isolated_obstruction(azimuth, full)
        if point is not None:
            return _pack(q, azimuth, "isolated-sphere-obstruction", full, point)
    return _pack(q, azimuth, "uncomputed-circle-patches", None, _uniform("OPEN"))


def verify_circle(q, degree_azimuth, record, full=None):
    """Read back exact event inequalities and the complete display partition."""
    from .evidence import packet_grade

    try:
        if full is not None and not packet_grade(q,full):
            return False
        azimuth = _azimuth(degree_azimuth)
        proof, method = record["certificate"], record["method"]
        if full is not None and full["method"]=="position-exclusion" and method!="checked-position-exclusion":
            return False
        if method == "free-yaw-meridian-events":
            if not _verify_free(q, azimuth, proof):
                return False
            values = _arcs(proof)
        elif method == "checked-full-sphere":
            if not packet_grade(q, proof) or proof["strict_status"] != "YES":
                return False
            values = _uniform("YES")
        elif method == "checked-position-exclusion":
            if not packet_grade(q, proof) or proof["method"] != "position-exclusion":
                return False
            values = _uniform("NO")
        elif method == "isolated-sphere-obstruction":
            if not packet_grade(q, proof):
                return False
            values = _isolated_obstruction(azimuth, proof)
            if values is None:
                return False
        elif method == "uncomputed-circle-patches" and proof is None:
            if (_free_certificate(q,azimuth) is not None or full is not None
                    and (full["strict_status"]=="YES" or _isolated_obstruction(azimuth,full) is not None)):
                return False
            values = _uniform("OPEN")
        else:
            return False
        if full is not None and method in {"checked-full-sphere", "checked-position-exclusion", "isolated-sphere-obstruction"}:
            if encoded(full) != encoded(proof):
                return False
        return encoded(record) == encoded(_pack(q, azimuth, method, proof, values))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
