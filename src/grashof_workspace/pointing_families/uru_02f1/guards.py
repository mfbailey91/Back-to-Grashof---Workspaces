"""Strict necessary bounds and exact constructions on the original position request."""
from __future__ import annotations

import math
from fractions import Fraction as Q
from itertools import product

from ..uru_02f._predicate_math import Interval, component_list, projection
from ..uru_02f.request import Request
from .strict_math import (
    ExactStops,
    Proof,
    cardinal_admitted,
    cardinal_pose,
    direction_member,
    exact_quarter_position,
    named_member,
    pose,
    quarter_lock,
    quarter_pair,
)


def exact_guards(request: Request) -> tuple[Proof, ...]:
    a, b, c = request.query.exact_lengths
    x, y, z = request.query.exact_target
    radius = x*x + y*y + z*z
    shell_minimum = max(Q(0), a-b-c, b-a-c, c-a-b)
    if radius < shell_minimum**2 or radius > (a+b+c)**2:
        return (Proof("ideal-shell", "NO", {"norm_squared": str(radius),
                                           "radii": [str(shell_minimum), str(a+b+c)]}),)

    stops = ExactStops.read(request)
    if radius == 0 and a == b and c == 0:
        decision = named_member(180, stops.source[2], stops.angle_degrees)
        if decision is not None:
            witness = (pose(request, (0., 0., math.pi, 0., 0.), assembly=0, wrist=0,
                            contact="folded-axis", free=(1, 2, 4, 5)) if decision else None)
            return (Proof("folded-axis", "YES" if decision else "NO", {"odd_half_turn": decision}, witness),)

    evidence = []
    if stops.source[2] is not None:
        radius_records = []
        base = Interval.point(a*a + b*b)
        for row in component_list(stops.source[2]):
            proximal = (base + projection(Q(1), Q(0), row, stops.angle_degrees).scale(2*a*b))
            lower = max(proximal.lo, (a-b)**2)
            upper = min(proximal.hi, (a+b)**2)
            margins = (
                (radius-upper-c*c, 4*upper*c*c),
                (lower-radius-c*c, 4*radius*c*c),
                (c*c-upper-radius, 4*radius*upper),
            )
            strict = next((i for i, (gap, rhs) in enumerate(margins) if gap > 0 and gap*gap > rhs), None)
            if strict is None:
                break
            radius_records.append({"component": [str(v) for v in row] if row else None,
                                   "squared_proximal": [str(lower), str(upper)], "orientation": strict})
        else:
            evidence.append(Proof("elbow-radius", "NO", {"records": radius_records}))
    if evidence:
        return tuple(evidence)

    circle = _locked_circle(request, stops)
    if circle is not None:
        evidence.append(circle)
    if sum(v != 0 for v in (x, y, z)) <= 1 and radius in {
        (a+b+c)**2, (a+b-c)**2, (a-b+c)**2, (-a+b+c)**2,
    }:
        for counts in product(range(4), repeat=5):
            if (exact_quarter_position(request.query.exact_lengths, counts) == (x, y, z)
                    and cardinal_admitted(stops, counts)):
                evidence.append(Proof("cardinal-construction", "YES", {"quarter_turns": list(counts)},
                                      cardinal_pose(request, counts)))
                break
    return tuple(evidence)


def _locked_circle(request: Request, stops: ExactStops) -> Proof | None:
    locks = [quarter_lock(stops.source[i], stops.angle_degrees) for i in (0, 1, 3, 4)]
    if None in locks:
        return None
    u, s, h, v = (int(k) for k in locks if k is not None)
    a, b, c = request.query.exact_lengths
    x, y, z = request.query.exact_target
    cu, su = quarter_pair(u)
    cs, ss = quarter_pair(s)
    ch, sh = quarter_pair(h)
    cv, sv = quarter_pair(v)
    base_forward = cu*x + su*y
    base_side = -su*x + cu*y
    local_x = cs*base_forward - ss*z - a
    local_z = -ss*base_forward - cs*z
    final_x, final_z = b + c*ch*cv, c*sv
    side_error = base_side - c*sh*cv
    circle_error = local_x*local_x + local_z*local_z - final_x*final_x - final_z*final_z
    receipt = {"locked_quarters": [u, s, h, v], "lateral_difference": str(side_error),
               "squared_circle_difference": str(circle_error), "elbow_ray": None}
    if side_error or circle_error:
        return Proof("locked-circle", "NO", receipt)
    dot = local_x*final_x + local_z*final_z
    cross = local_z*final_x - local_x*final_z
    direction = Interval.point(dot), Interval.point(cross)
    receipt["elbow_ray"] = [str(dot), str(cross)]
    collapsed = not final_x and not final_z
    admitted = True if collapsed else direction_member(direction, stops.source[2], stops.angle_degrees)
    if admitted is None:
        return None
    if not admitted:
        return Proof("locked-circle", "NO", receipt)
    e = math.atan2(float(cross), float(dot))
    q1, q2, q4, q5 = (k * (math.pi/2) for k in (u, s, h, v))
    witness = pose(request, (q1, q2, e, q4, q5), assembly=sv if c else 0, wrist=cv if c else 0,
                   contact="locked-circle", free=(3,) if collapsed else ())
    return Proof("locked-circle", "YES", receipt, witness)
