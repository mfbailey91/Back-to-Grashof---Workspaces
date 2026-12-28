"""Independent checks for inherited negative evidence on exact source domains.

Shared numerical definitions: directed projection, trig and low-level
Bernstein signs. This module never dispatches an inherited rule or search.
"""
from __future__ import annotations

from fractions import Fraction as Q
from itertools import product
from typing import Any

from ..limited_a_bounds import _PITCH_MAX, _PITCH_MIN, _UNIT, _projection_max, _quadratic_sign
from ..uru_02e.periodic_bounds import padding_proved
from ..uru_02f._predicate_boxes import _contained, _thresholds
from ..uru_02f._predicate_math import (
    PI_LO,
    component_list,
    hull,
    projection,
    root,
    sqrt_bounds,
    trig,
)
from ..uru_02f._predicate_math import (
    Interval as I,
)
from ..uru_02f.predicates import Context, _direction_membership, _range_at_h
from ..uru_02f.request import Request, encoded
from .cache import Prepared


def context(q: Request, prepared: Prepared) -> Context:
    scale = sum(q.query.exact_lengths, Q())
    return Context(q.query, q.profile, prepared.bounds, prepared.degrees,
                   *(v / scale for v in (*q.query.exact_lengths, *q.query.exact_target)), scale)


def eliminate_yaw(p: Context) -> dict[str, Any] | None:
    checks = []
    k = p.rho2 - p.c*p.c
    for u, e in product(component_list(p.domains[0]), component_list(p.domains[2])):
        upper = projection(p.x, p.y, u, p.degrees).square().hi + p.z*p.z
        t = projection(Q(1), Q(0), e, p.degrees).scale(2*p.a*p.b) + I.point(p.a*p.a+p.b*p.b)
        axis = 2*upper-k
        coordinate = min(t.hi, max(t.lo, axis))
        gap = (coordinate-axis)**2 + k*k-axis*axis
        if gap <= 0:
            return None
        checks.append({"g2_upper": str(upper), "t": t.json(), "gap": str(gap)})
    return {"components": checks, "scale": str(p.scale)}


def eliminate_distance(p: Context) -> dict[str, Any] | None:
    checks = []
    for u, s, e in product(*(component_list(domain) for domain in p.domains[:3])):
        h = projection(p.x, p.y, u, p.degrees)
        f = hull([_range_at_h(p, v, s, e) for v in (h.lo, h.hi)])
        if f.lo <= 0 <= f.hi:
            return None
        checks.append({"yaw_projection": h.json(), "squared_residual": f.json(),
                       "component": [None if v is None else list(map(str, v)) for v in (u, s, e)]})
    return {"components": checks, "scale": str(p.scale)}


def eliminate_wrist(p: Context) -> dict[str, Any] | None:
    checks = []
    C = (p.rho2+p.a*p.a-p.b*p.b-p.c*p.c)/2
    for u, h, v in product(*(component_list(p.domains[i]) for i in (0, 3, 4))):
        target_j = projection(p.y, -p.x, u, p.degrees)
        magnitude = projection(Q(1), Q(0), v, p.degrees).scale(p.c)
        X = magnitude * projection(Q(1), Q(0), h, p.degrees)
        distal_j = magnitude * projection(Q(0), Q(1), h, p.degrees)
        lo, hi = max(target_j.lo, distal_j.lo), min(target_j.hi, distal_j.hi)
        if lo > hi:
            checks.append({"cause": "signed-lateral-strip", "gap": str(lo-hi)})
            continue
        gap = (X.scale(p.b)-I.point(C)).square().lo + I(lo, hi).square().lo*p.a*p.a - p.a*p.a*p.rho2
        if gap <= 0:
            return None
        checks.append({"cause": "ellipse-rectangle-relaxation", "gap": str(gap), "X": X.json()})
    return {"component_proofs": checks, "scale": str(p.scale)}


def eliminate_zero(p: Context) -> dict[str, Any] | None:
    if p.c:
        return None
    cos_e = (p.rho2-p.a*p.a-p.b*p.b)/(2*p.a*p.b)
    if abs(cos_e) > 1:
        return {"cos_elbow": str(cos_e), "reason": "exact proximal radius"}
    sine = sqrt_bounds(1-cos_e*cos_e)
    radial = sqrt_bounds(p.r2)
    rows = []
    for bearing, elbow in product((1, -1) if p.r2 else (0,), (1, -1) if sine.hi else (0,)):
        A = I.point(p.a+p.b*cos_e)
        B = sine.scale(p.b*elbow)
        H = radial.scale(bearing)
        sx = H*A-B.scale(p.z)
        sy = H*B.scale(-1)-A.scale(p.z)
        checks = (
            _direction_membership(I.point(bearing*p.x), I.point(bearing*p.y), p.domains[0], p.degrees)
            if p.r2 else True,
            _direction_membership(sx, sy, p.domains[1], p.degrees) if p.rho2 else True,
            _direction_membership(I.point(cos_e), sine.scale(elbow), p.domains[2], p.degrees),
        )
        if False not in checks:
            return None
        rows.append({"bearing_sign": bearing, "elbow_sign": elbow, "source_membership": checks,
                     "shoulder_direction": [sx.json(), sy.json()]})
    return {"cos_elbow": str(cos_e), "branches": rows}


def eliminate_fixed_pitch(p: Context) -> dict[str, Any] | None:
    stops = p.domains[4]
    if any(not domain is None for domain in p.domains[:4]) or not stops or len(stops) != 1:
        return None
    lo, hi = stops[0]
    if lo != hi:
        return None
    v = lo % 360 if p.degrees else lo
    a, b, c = p.a, p.b, p.c
    if p.degrees and v in (90, 270):
        terminal_squared = b*b+c*c
        discriminant = 4*a*a*terminal_squared-(p.rho2-a*a-terminal_squared)**2
        if discriminant < 0:
            return {"radial_discriminant": str(discriminant), "pitch_semantics": "named pole"}
        return None
    if v != 0:
        return None
    critical = {Q(-1), Q(1)}
    for edge in (b+a, b-a):
        if edge*c:
            x = (p.rho2-edge*edge-c*c)/(2*c*edge)
            if -1 <= x <= 1:
                critical.add(x)
    factors = {}
    for x in critical:
        lateral = c*c*(1-x*x)
        axial = b+c*x
        determinant = 4*a*a*axial*axial-(p.rho2-lateral-a*a-axial*axial)**2
        if lateral <= p.r2 and determinant >= 0:
            return None
        factors[str(x)] = [str(lateral), str(determinant)]
    return {"zero_pitch_factors": factors}


def continuous_leaves(rows):
    leaf = {path: item for path, *item in rows}
    if len(leaf) != len(rows):
        raise ValueError("duplicate coverage leaf")
    prefixes = {p[:i] for p in leaf for i in range(len(p))}
    if prefixes.intersection(leaf):
        raise ValueError("overlapping coverage leaves")
    return leaf, prefixes


def validate_coupled(p: Context, cert: dict[str, Any]) -> bool:
    elbow, pitch = p.domains[2], p.domains[4]
    half = Q(180) if p.degrees else PI_LO
    quarter = half/2
    if not elbow or not pitch or any(lo <= 0 or hi >= half for lo, hi in elbow):
        return False
    if any(lo < -half or hi >= quarter for lo, hi in pitch):
        return False
    V = max(Q(), trig(max(b for _, b in pitch), p.degrees)[1].hi)*p.c
    if V >= p.c or cert["positive_terminal_vertical_upper"] != str(V):
        return False
    X = sqrt_bounds(p.c*p.c-V*V).hi
    leaf, prefixes = continuous_leaves(cert["leaves"])
    pending = [(str(i), x, y) for i, (x, y) in enumerate(elbow)]
    seen = set()
    while pending:
        key, lo, hi = pending.pop()
        if key in prefixes:
            mid = (lo+hi)/2
            pending.extend(((key+"0", lo, mid), (key+"1", mid, hi)))
            continue
        if key not in leaf:
            return False
        kind, given = leaf[key]
        cosine = projection(Q(1), Q(0), (lo, hi), p.degrees)
        radius2 = I.point(p.a*p.a+p.b*p.b)+cosine.scale(2*p.a*p.b)
        if kind == "radius":
            gap = radius2.lo-(sqrt_bounds(p.rho2).hi+p.c)**2
        elif kind == "angular-radius":
            vertical = root(I.point(1)-cosine.square()).scale(p.a)
            along = I.point(p.b)+cosine.scale(p.a)
            B = max(abs(along.lo), abs(along.hi))
            if vertical.lo*p.c < V*sqrt_bounds(max(Q(), radius2.hi)).hi:
                return False
            gap = radius2.lo+p.c*p.c-2*(B*X+vertical.hi*V)-p.rho2
        else:
            return False
        if gap <= 0 or str(gap) != given:
            return False
        seen.add(key)
    return seen == leaf.keys()


def _box_valid(bounds, lengths, target, limits, kind):
    h0, h1, t0, t1 = bounds
    a, b, c = lengths
    x, y, z = target
    r2 = x*x+y*y
    Jlo = max(0, r2-max(h0*h0, h1*h1))
    if kind == "lateral-distance":
        return Jlo > c*c
    Jhi = r2-(0 if h0 <= 0 <= h1 else min(h0*h0, h1*h1))
    rho2 = r2+z*z
    for left, right in ((t0, t0), (t0, t1), (t1, t1)):
        denominator = _UNIT*_UNIT+left*right
        C = _UNIT*_UNIT-left*right
        S = _UNIT*(left+right)
        for H in (h0, h1):
            ax = C*H-S*z
            tang = -S*H-C*z
            offset = (rho2+a*a+b*b-c*c)*denominator-2*a*ax
            span = 2*b*(a*denominator-ax)
            if kind in {"distance-positive", "distance-negative"}:
                sign = _quadratic_sign(offset-span, -2*b*tang, offset+span)
                if sign*(1 if kind == "distance-positive" else -1) <= 0:
                    return False
            elif kind == "wrist-sheets" and limits is not None:
                yaw, pitch = limits
                X = (b*b+c*c-rho2-a*a)*denominator+2*a*ax
                factor = 2*b*denominator
                if not (X > 0 and factor > 0 and Jhi*factor*factor*_UNIT < X*X*yaw
                        and (Jlo*factor*factor+X*X)*_UNIT > c*c*factor*factor*pitch):
                    return False
            else:
                return False
    return True


def validate_boxes(q: Request, prepared: Prepared, cert: dict[str, Any], wrist: bool) -> bool:
    if cert["status"] != "NO" or not padding_proved() or prepared.lengths[2] <= 0:
        return False
    if not all(_contained(comp, lo, hi, prepared.degrees) for comp, (lo, hi) in
               zip(prepared.bounds[:3], ((-60, 60), (-135, 120), (15, 145)), strict=True)):
        return False
    scale = cert["dyadic_unit"]
    if type(scale) is not int or scale <= 0:
        return False
    scaled = tuple(v*scale for v in (*prepared.lengths, *q.query.exact_target))
    if any(v.denominator != 1 for v in scaled):
        return False
    a, b, c, x, y, z = map(int, scaled)
    pad = (abs(x)+abs(y)+_UNIT-1)//_UNIT
    initial = (-_projection_max(-x, y)-pad, _projection_max(x, y)+pad, _PITCH_MIN, _PITCH_MAX)
    limits = _thresholds(prepared.bounds, prepared.degrees) if wrist else None
    if tuple(cert["root"]) != initial or encoded(cert["wrist_thresholds"]) != encoded(limits):
        return False
    leaf, prefixes = continuous_leaves(cert["leaves"])
    pending = [("", initial)]
    seen = set()
    while pending:
        key, box = pending.pop()
        if key in leaf:
            if len(leaf[key]) != 1 or not _box_valid(box, (a, b, c), (x, y, z), limits, leaf[key][0]):
                return False
            seen.add(key)
            continue
        if key not in prefixes:
            return False
        h0, h1, t0, t1 = box
        if h1-h0 > 1 and (t1-t0 <= 1 or (h1-h0)*_UNIT > (t1-t0)*a):
            m = (h0+h1)//2
            pending.extend(((key+"0", (h0, m, t0, t1)), (key+"1", (m, h1, t0, t1))))
        elif t1-t0 > 1:
            m = (t0+t1)//2
            pending.extend(((key+"0", (h0, h1, t0, m)), (key+"1", (h0, h1, m, t1))))
        else:
            return False
    return seen == leaf.keys() and cert["visited"] == 2*len(leaf)-1


def verify_no(q: Request, prepared: Prepared, method: str, cert: dict[str, Any]) -> bool:
    if method == "symmetric-pitch":
        from .pitch_verify import verify_symmetric_pitch

        return verify_symmetric_pitch(q, cert)
    if method in {"five-stop-boxes", "first-three-boxes"}:
        return validate_boxes(q, prepared, cert, method == "five-stop-boxes")
    p = context(q, prepared)
    if method == "coupled-elbow-pitch":
        return validate_coupled(p, cert)
    verifier = {"yaw-elbow": eliminate_yaw, "first-three-distance": eliminate_distance,
                "base-wrist-ellipse": eliminate_wrist, "zero-terminal-proximal": eliminate_zero,
                "fixed-wrist-pitch": eliminate_fixed_pitch}.get(method)
    computed = verifier(p) if verifier else None
    return computed is not None and encoded(cert) == encoded(computed)
