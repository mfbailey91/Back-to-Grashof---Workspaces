"""Forced contact at an attained lateral distance of one terminal length."""
from __future__ import annotations

import math
from fractions import Fraction as Q
from typing import Any

from ..uru_02f._predicate_math import PI_LO, Interval, sqrt_bounds
from ..uru_02f.request import Request
from .strict_math import (
    ExactStops,
    Proof,
    direction_member,
    endpoint_projection,
    lateral_endpoint_kind,
    named_member,
    pose,
)


def forced_contact(request: Request) -> Proof | None:
    """Exclude strict lateral excess or inspect all candidate boundary branches.

    For a sub-half-turn yaw component of one strictly signed trigonometric
    projection, the sign cannot change between same-sign endpoints. On that
    component abs(J) is strictly concave, so its minimum is at an endpoint.
    An endpoint whose enclosure has not closed at or beyond c leaves the
    general signed search responsible for the request.
    """
    stops = ExactStops.read(request)
    yaw = stops.source[0]
    if yaw is None or request.query.exact_lengths[2] == 0:
        return None
    scale = sum(request.query.exact_lengths)
    a, b, c = (v/scale for v in request.query.exact_lengths)
    x, y, z = (v/scale for v in request.query.exact_target)
    minima = []
    components = []
    for i, (lo, hi) in enumerate(yaw):
        if hi-lo >= (180 if stops.angle_degrees else PI_LO):
            return None
        records = []
        sign = 0
        for side, endpoint in enumerate(dict.fromkeys((lo, hi))):
            j = endpoint_projection(y, -x, endpoint, stops.angle_degrees)
            kind = lateral_endpoint_kind(j, c)
            if kind is None or (sign and sign != kind[0]):
                return None
            sign, equality = kind
            records.append({"endpoint": str(endpoint), "range": j.json(), "sign": sign, "equality": bool(equality)})
            if equality:
                minima.append((i, side, endpoint, sign))
        components.append(records)

    if not minima:
        return Proof("lateral-bound", "NO", {"components": components})
    h2 = x*x + y*y - c*c
    if h2 < 0:
        return None
    horizontal = sqrt_bounds(h2)
    sites: list[dict[str, Any]] = []
    first_witness = None
    winner = None
    for i, side, endpoint, sign in minima:
        h = endpoint_projection(x, y, endpoint, stops.angle_degrees)
        if h2 and h.lo <= 0 <= h.hi:
            return None
        if h.hi < 0:
            h = -horizontal
        else:
            h = horizontal
        co = (h2 + z*z - a*a - b*b)/(2*a*b)
        if abs(co) > 1:
            sites.append({"identity": [i, side], "cos_elbow": str(co), "feasible": False})
            continue
        sin_abs = sqrt_bounds(1-co*co)
        for elbow_sign in (-1, 1) if sin_abs.hi > 0 else (0,):
            sin_e = sin_abs.scale(elbow_sign)
            elbow = (Interval.point(co), sin_e)
            elbow_ok = direction_member(elbow, stops.source[2], stops.angle_degrees)
            forward = a + b*co
            shoulder = (h.scale(forward) - sin_e.scale(b*z),
                        -(sin_e*h).scale(b) - Interval.point(z*forward))
            collapsed = not h2 and not z
            shoulder_ok = (True if collapsed else direction_member(shoulder, stops.source[1], stops.angle_degrees))
            for wrist in (-1, 1):
                heading = sign*wrist*90
                pitch = 0 if wrist == 1 else 180
                yaw_ok = named_member(heading, stops.source[3], stops.angle_degrees)
                pitch_ok = named_member(pitch, stops.source[4], stops.angle_degrees)
                membership = [shoulder_ok, elbow_ok, yaw_ok, pitch_ok]
                site = [i, side, elbow_sign, wrist]
                feasible = False if False in membership else None if None in membership else True
                sites.append({"identity": site, "cos_elbow": str(co), "stop_membership": membership,
                              "free_shoulder": collapsed, "feasible": feasible})
                if feasible is not True:
                    continue
                if winner is None:
                    winner = site
                if first_witness is None:
                    u = math.radians(float(endpoint)) if stops.angle_degrees else float(endpoint)
                    e = math.atan2(float((sin_e.lo + sin_e.hi)/2), float(co))
                    s = (0. if collapsed else math.atan2(float((shoulder[1].lo + shoulder[1].hi)/2),
                                                         float((shoulder[0].lo + shoulder[0].hi)/2)))
                    first_witness = pose(request, (u, s, e, math.radians(heading), math.radians(pitch)),
                                         assembly=0, wrist=wrist, contact="lateral-contact",
                                         free=(2,) if collapsed else ())
                    if first_witness is not None:
                        winner = site
    receipt = {"components": components, "spatial_scale": str(scale), "horizontal_squared": str(h2),
               "sites": sites, "positive_site": winner}
    if winner is not None:
        return Proof("lateral-contact", "YES", receipt, first_witness)
    if all(row["feasible"] is False for row in sites):
        return Proof("lateral-contact", "NO", receipt)
    return None
