"""Exact equatorial tangent of the Arm 02 trimmed middle support."""

from fractions import Fraction as Q

from ...uru_02f._predicate_math import Interval as I
from ...uru_02g2 import records
from ...uru_02g5 import geometry, patches
from . import arm02

SCHEMA = "uru.02h2.equatorial-circle-section.v1"


def circle_tangent(graph, start_y, finish_y, *, y_sign=1, z_sign=1):
    """Cut at x=c-b*cos(10 degrees), |z|=a, for y on one signed side.

    The transformed torus residual factors exactly as (Y-b*sin(10))^2.
    Rear-cap membership is strictly satisfied through the yaw seam.
    """
    if any(type(sign) is not int or abs(sign) != 1 for sign in (y_sign, z_sign)):
        raise ValueError("literal unit reflection signs are required")
    p, q = Q(start_y), Q(finish_y)
    lo, hi = sorted((p, q))
    if not 0 <= lo < hi <= Q(3, 10):
        raise ValueError("outside the exact equatorial tangent window")
    physical = graph["model"]["physical"]
    if graph["model"]["kind"] != "arm02-typical90":
        raise ValueError("the archived equatorial tangent request binds the Arm 02 graph")
    arm02.reopen(graph, physical)
    profile = patches.bind(physical)
    a, b, c = profile.lengths
    C, S = geometry.independent_angles()
    X, tangent_y = C.scale(b)-I.point(c), S.scale(b)
    Y = I(lo, hi)
    d = C*Y-S*X
    u = (I.point(b*b+c*c)-X.square()-Y.square()).scale(1/(2*b))
    h = C*X+S*Y
    radius2 = X.square()+Y.square()+I.point(a*a)
    cap_clearance = C.scale(b-c)-X
    tangent_d = C*tangent_y-S*X
    tangent_u = (I.point(b*b+c*c)-X.square()-tangent_y.square()).scale(1/(2*b))
    if not (X.lo > 0 and h.lo > 0 and u.lo > 0 and d.hi < c
            and radius2.lo > profile.inner.square().hi and radius2.hi < profile.outer**2
            and cap_clearance.lo > 0 and 0 < tangent_d.lo <= tangent_d.hi < c
            and 0 < tangent_u.lo <= tangent_u.hi < c):
        raise ValueError("equatorial tangent left its closed physical chart")
    support = f"middle-{'p' if z_sign > 0 else 'n'}-{'p' if y_sign > 0 else 'n'}"
    if support not in {face["id"] for face in graph["faces"]}:
        raise ValueError("the tangent's clipped owner is missing")
    parameter = (tangent_y-I.point(p)).scale(1/(q-p))
    touches, unresolved = [], []
    if 0 < parameter.lo <= parameter.hi < 1:
        touches.append({"dimension": 0, "isolated": False, "support": support,
                        "parameter": parameter.json(), "left": "YES", "point": "YES", "right": "YES"})
    elif not (parameter.hi < 0 or parameter.lo > 1):
        unresolved.append({"parameter": [str(max(0, parameter.lo)), str(min(1, parameter.hi))],
                           "reason": "contact placement overlaps an exact request endpoint",
                           "dimension": 0})
    request = {"start_y": str(p), "finish_y": str(q), "y_sign": y_sign, "z_sign": z_sign,
               "x": "c-b*cos(10deg)", "z": str(z_sign*a)}
    return records.sealed({
        "schema": SCHEMA, "physical_id": profile.identity, "graph_sha256": records.digest(graph),
        "request_id": records.digest([profile.identity, SCHEMA, request]), "request": request,
        "status": "PARTIAL" if unresolved else "ACCEPT", "spans": [["0", "1"]], "contacts": [],
        "touches": touches, "unresolved": unresolved,
        "proof": {"residual": "(Y-b*sin(10deg))^2", "negative_x_enclosure": (-X).json(),
                  "absolute_tangent_y_enclosure": tangent_y.json(), "rear_clearance": cap_clearance.json(),
                  "middle_d_at_contact": tangent_d.json(), "middle_u_at_contact": tangent_u.json(),
                  "contact_description": "tangent point belongs to the middle support; both adjacent cells belong to FL"},
    })


def reopen(graph, packet):
    body = records.unseal(packet)
    r = body["request"]
    expected = circle_tangent(graph, r["start_y"], r["finish_y"], y_sign=r["y_sign"], z_sign=r["z_sign"])
    if records.encoded(packet) != records.encoded(expected):
        raise ValueError("equatorial tangent receipt differs from its analytical readback")
    return packet
