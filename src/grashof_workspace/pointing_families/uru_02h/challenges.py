"""Post-seal physical requests for the V, C and C1 comparison."""

import re
from fractions import Fraction as Q
from hashlib import sha256
from itertools import product
from math import isqrt

from ..uru_02f5e.registry import physical_id
from ..uru_02g2 import records
from ..uru_02g2 import triangles as vec
from ..uru_02g2.sections.wire import Plane

SCHEMA = "uru.02h1.holdout.v1"
MODEL_TASK = {"task": "full-pointing", "frame": "shoulder XYZ", "units": "model"}
_ROOT_GRID = 10**16


def segment_key(identity, p, q):
    left, right = sorted((vec.vector(p), vec.vector(q)))
    if len(left) != 3 or len(right) != 3 or left == right:
        raise ValueError("challenge line needs two distinct XYZ endpoints")
    return records.digest({
        **MODEL_TASK, "physical_id": identity, "kind": "segment",
        "endpoints": [list(map(str, point)) for point in (left, right)],
    })


def plane_key(identity, plane, domain):
    return records.digest({
        **MODEL_TASK, "physical_id": identity, "kind": "plane",
        "plane": plane.wire(), "domain": [list(map(str, vec.vector(p))) for p in domain],
    })


def _unit_circle(t):
    return (1 - t*t)/(1 + t*t), 2*t/(1 + t*t)


def _root_below(value):
    if value < 0:
        raise ValueError("negative challenge carrier")
    square = value * _ROOT_GRID**2
    return Q(isqrt(square.numerator // square.denominator), _ROOT_GRID)


def _chord(middle, direction, span):
    return tuple(vec.add(middle, vec.scale(direction, sign * span)) for sign in (-1, 1))


def _segments(a, radius, c, outer, jitter):
    for u, angle, depth, sz in product(
        map(Q, ("0.253", "0.317", "0.443")), map(Q, ("-0.028", "0.041")),
        (Q(1, 98000), Q(1, 220000)), (-1, 1),
    ):
        co, si = _unit_circle(angle + jitter / 1000)
        h, v = _unit_circle(u)
        normal = (-h*co, h*si, sz*v)
        meridian, azimuth = (v*co, -v*si, sz*h), (si, co, 0)
        direction = vec.add(vec.scale(meridian, Q(24, 25)), vec.scale(azimuth, Q(7, 25)))
        depth *= 1 + jitter
        middle = vec.add((0, 0, sz*a), vec.scale(normal, radius*(1-depth)))
        yield ("rear-oblique", _chord(middle, direction, Q(11, 73)*radius),
               {"signed_z": sz, "relative_depth": str(depth)})

    for zh, depth, sz in product(map(Q, ("0.31", "0.49", "0.59")), (Q(1, 80), Q(1, 170)), (-1, 1)):
        r = radius * _root_below(1 - zh*zh)
        xx = r * (1 - depth*(1+jitter))
        z = sz * (a + radius*zh)
        # The y bracket straddles the admitted 10-degree signed azimuth seam.
        # The independent reader decides whether the proposed chord is useful.
        yield ("clipped-seam", ((-xx, xx*Q(1, 14), z), (-xx, xx*Q(2, 7), z)),
               {"signed_z": sz, "relative_depth": str(depth*(1+jitter))})

    for depth, sy, sz in product((Q(1, 5300), Q(1, 41000), Q(1, 310000)), (-1, 1), (-1, 1)):
        depth *= 1 + jitter
        height = outer * (1 - depth)
        width = _root_below((outer-height)*(outer+height))
        center = (0, sy * width * Q(1, 131), sz * height)
        direction = (1, sy*Q(1, 23), sz*width*Q(1, 41)/(a+c))
        yield ("polar-chord", _chord(center, direction, 2*width),
               {"signed_z": sz, "relative_depth": str(depth)})


def draw(physical, external_seed, candidate_seal, *, excluded=()):
    """Draw once after the candidate seal. Record duplicate attempts without redrawing."""
    if not isinstance(external_seed, str) or not external_seed.strip():
        raise ValueError("an external challenge seed is required")
    if not isinstance(candidate_seal, str) or not re.fullmatch("[0-9a-f]{64}", candidate_seal):
        raise ValueError("a candidate byte inventory seal is required")
    identity = physical_id(physical)
    draw_hash = sha256(records.encoded([SCHEMA, identity, external_seed, candidate_seal])).digest()
    jitter = Q(int.from_bytes(draw_hash[:4], "big") - 2**31, 2**40)
    a, b, c = vec.vector(physical["abc"])
    scale, outer = a+b+c, a+b-c
    seen = set(excluded)

    def receive(key, family, kind, fields, settings):
        status = "DUPLICATE" if key in seen else "PENDING"
        seen.add(key)
        return {
            **MODEL_TASK, "physical_id": identity, "family": family, "kind": kind,
            "request_id": key, "eligibility": status, **fields, "controls": settings,
        }

    rows = []
    for kind, (p, q), settings in _segments(a, b-c, c, outer, jitter):
        key = segment_key(identity, p, q)
        fields = {"start": list(map(str, p)), "finish": list(map(str, q))}
        rows.append(receive(key, kind, "segment", fields, settings))
    domain = [[str(-scale)]*3, [str(scale)]*3]
    for denominator, signed_z in product((103, 370, 1300, 4600, 16000, 56000, 200000, 710000), (-1, 1)):
        depth = (1 + jitter) / denominator
        plane = Plane.create((0, 0, 1), signed_z * outer * (1 - depth))
        fields = {"plane": plane.wire(), "domain": domain}
        settings = {"signed_z": signed_z, "relative_depth": str(depth)}
        rows.append(receive(plane_key(identity, plane, domain), "polar-plane", "plane", fields, settings))
    return rows
