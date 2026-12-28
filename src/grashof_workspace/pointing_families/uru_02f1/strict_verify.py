"""Independent interpretation of strict URU receipts from authored geometry."""
from __future__ import annotations

from fractions import Fraction as Q
from itertools import product
from typing import Any

from ..uru_02f._predicate_math import PI_LO, Interval, projection, sqrt_bounds
from ..uru_02f.request import Request
from .strict_math import (
    ExactStops,
    cardinal_admitted,
    direction_member,
    endpoint_projection,
    exact_quarter_position,
    lateral_endpoint_kind,
    named_member,
    quarter_lock,
    quarter_pair,
)


def need(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError("strict proof: " + reason)


def verify_strict(request: Request, method: str, status: str, certificate: dict[str, Any]) -> None:
    """Reopen a strict receipt without invoking rules, chart search or saved votes."""
    need(status in {"YES", "NO"}, "invalid grade")
    a, b, c = request.query.exact_lengths
    x, y, z = request.query.exact_target
    r2 = x*x + y*y + z*z
    stops = ExactStops.read(request)
    if method == "ideal-shell":
        outer = a+b+c
        inner = max(Q(0), 2*max(a,b,c)-outer)
        need(status == "NO" and not inner**2 <= r2 <= outer**2, "point remains in ideal shell")
        need(certificate == {"radii": [str(inner), str(outer)], "norm_squared": str(r2)}, "shell ledger changed")
    elif method == "elbow-radius":
        _elbow_radius((a,b,c), r2, stops, status, certificate)
    elif method == "folded-axis":
        need(a == b and c == 0 and r2 == 0, "not an isolated folded-axis request")
        member = named_member(180, stops.source[2], stops.angle_degrees)
        need(member is (status == "YES"), "odd-half-turn does not prove reported grade")
        need(certificate == {"odd_half_turn": member}, "fold ledger changed")
    elif method == "cardinal-construction":
        counts = certificate.get("quarter_turns")
        need(status == "YES" and set(certificate) == {"quarter_turns"}
             and isinstance(counts, list) and len(counts) == 5
             and all(type(k) is int and 0 <= k < 4 for k in counts), "invalid cardinal proof")
        need(cardinal_admitted(stops, tuple(counts))
             and exact_quarter_position((a, b, c), tuple(counts)) == (x, y, z), "cardinal pose does not admit")
    elif method == "locked-circle":
        _circle((a,b,c), (x,y,z), stops, status, certificate)
    elif method in {"lateral-bound", "lateral-contact"}:
        _contact((a,b,c), (x,y,z), stops, method, status, certificate)
    else:
        need(False, "unsupported method")


def _elbow_radius(lengths, r2, stops, status, cert):
    a, b, c = lengths
    components = stops.source[2]
    records = cert.get("records", ())
    need(status == "NO" and components is not None and len(records) == len(components), "elbow cover missing")
    for row, record in zip(components, records, strict=True):
        raw = projection(Q(1), Q(0), row, stops.angle_degrees)
        lower = max((a-b)**2, a*a+b*b+2*a*b*raw.lo)
        upper = min((a+b)**2, a*a+b*b+2*a*b*raw.hi)
        orientation = record["orientation"]
        need(type(orientation) is int and orientation in (0, 1, 2), "unknown radial inequality")
        r2_large, r2_left, r2_right = ((r2, upper, c*c), (lower, r2, c*c), (c*c, r2, upper))[orientation]
        remaining = r2_large - r2_left - r2_right
        need(remaining > 0 and remaining**2 > 4*r2_left*r2_right, "elbow bound does not exclude")
        need(record == {"component": list(map(str, row)), "orientation": orientation,
                        "squared_proximal": [str(lower), str(upper)]}, "elbow ledger changed")
    need(set(cert) == {"records"}, "unexpected elbow ledger")


def _circle(lengths, xyz, stops, status, cert):
    a, b, c = lengths
    x, y, z = xyz
    locks = [quarter_lock(stops.source[i], stops.angle_degrees) for i in (0,1,3,4)]
    need(None not in locks and cert.get("locked_quarters") == locks, "invalid locked axes")
    u, s, h, v = (q for q in locks if q is not None)
    cu, su = quarter_pair(u)
    cs, ss = quarter_pair(s)
    ch, sh = quarter_pair(h)
    cv, sv = quarter_pair(v)
    r, transverse = x*cu+y*su, y*cu-x*su
    along = r*cs-z*ss-a
    up = -z*cs-r*ss
    radius_x, radius_y = b+c*ch*cv, c*sv
    dy = transverse-c*sh*cv
    dr = along*along+up*up-(radius_x*radius_x+radius_y*radius_y)
    if dy or dr:
        actual, ray = False, None
    else:
        dot = radius_x*along+radius_y*up
        cross = radius_x*up-radius_y*along
        ray = [str(dot), str(cross)]
        actual = (True if not radius_x and not radius_y
                  else direction_member((Interval.point(dot), Interval.point(cross)),
                                        stops.source[2], stops.angle_degrees))
    need(actual is (status == "YES"), "locked-circle grade is unsupported")
    need(cert == {"locked_quarters": locks, "lateral_difference": str(dy),
                  "squared_circle_difference": str(dr), "elbow_ray": ray}, "circle ledger changed")


def _contact(lengths, xyz, stops, method, status, cert):
    scale = sum(lengths)
    a, b, c = (v/scale for v in lengths)
    x, y, z = (v/scale for v in xyz)
    yaw = stops.source[0]
    need(c > 0 and yaw is not None and len(cert.get("components", ())) == len(yaw), "incomplete yaw cover")
    endpoints = []
    for i, (component, receipt) in enumerate(zip(yaw or (), cert["components"], strict=True)):
        lo, hi = component
        need(hi-lo < (180 if stops.angle_degrees else PI_LO), "long yaw arc cannot use endpoint argument")
        values = tuple(dict.fromkeys((lo,hi)))
        need(len(receipt) == len(values), "missing source endpoint")
        directions = set()
        for side, (angle, record) in enumerate(zip(values, receipt, strict=True)):
            range_j = endpoint_projection(y, -x, angle, stops.angle_degrees)
            relationship = lateral_endpoint_kind(range_j, c)
            need(relationship is not None, "lateral comparison unproved")
            sign, equality = relationship
            directions.add(sign)
            need(record == {"endpoint": str(angle), "range": range_j.json(), "sign": sign,
                            "equality": bool(equality)}, "lateral endpoint ledger changed")
            if equality:
                endpoints.append((i,side,angle,sign))
        need(len(directions) == 1, "yaw arc crosses zero")
    if method == "lateral-bound":
        need(not endpoints and status == "NO" and set(cert) == {"components"}, "lateral bound includes equality")
        return

    h2 = x*x+y*y-c*c
    need(bool(endpoints) and h2 >= 0 and str(h2) == cert.get("horizontal_squared")
         and str(scale) == cert.get("spatial_scale"), "incorrect equality geometry")
    records = []
    admitted = []
    co = (h2+z*z-a*a-b*b)/(2*a*b)
    for i, side, angle, sign in endpoints:
        if not -1 <= co <= 1:
            records.append({"identity": [i,side], "cos_elbow": str(co), "feasible": False})
            continue
        cos_h = endpoint_projection(x,y,angle,stops.angle_degrees)
        need(not h2 or not cos_h.lo <= 0 <= cos_h.hi, "horizontal sign is unresolved")
        hx = sqrt_bounds(h2).scale(-1 if cos_h.hi < 0 else 1)
        sine = sqrt_bounds(1-co*co)
        esigns = (0,) if sine.hi == 0 else (-1,1)
        for elbow_sign, wrist in product(esigns, (-1,1)):
            si = sine.scale(elbow_sign)
            rcos = a+b*co
            ss = hx.scale(b)*si
            sc = si.scale(-b*z)
            sreal, simag = hx.scale(rcos)+sc, Interval.point(-z*rcos)-ss
            collapsed = not h2 and not z
            flags = [True if collapsed else direction_member((sreal,simag), stops.source[1], stops.angle_degrees),
                     direction_member((Interval.point(co),si), stops.source[2], stops.angle_degrees),
                     named_member(sign*wrist*90, stops.source[3], stops.angle_degrees),
                     named_member(0 if wrist == 1 else 180, stops.source[4], stops.angle_degrees)]
            feasible = False if False in flags else True if all(v is True for v in flags) else None
            identity = [i,side,elbow_sign,wrist]
            records.append({"identity": identity, "cos_elbow": str(co), "stop_membership": flags,
                            "free_shoulder": collapsed, "feasible": feasible})
            if feasible is True:
                admitted.append(identity)
    need(cert["sites"] == records and set(cert) == {"sites", "components", "spatial_scale",
                                                    "horizontal_squared", "positive_site"}, "contact branch ledger changed")
    if status == "YES":
        need(bool(admitted) and cert["positive_site"] in admitted, "no exact admitted contact site")
    else:
        need(not admitted and cert["positive_site"] is None and all(r["feasible"] is False for r in records),
             "contact exclusion has an unresolved or admitted branch")
