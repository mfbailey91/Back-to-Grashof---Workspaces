"""Closed signed yaw/shoulder box exclusions with rational proof readback.

Only named-degree profiles with three positive lengths enter this bound.
The angular roots preserve the full periodic image of the authored domains.
An absent certificate leaves the position decision open.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction as Q
from typing import Any

from ..uru_02e.bounds import Interval as I
from ..uru_02e.bounds import rational_interval as outward
from ..uru_02f._predicate_math import Interval as Exact
from ..uru_02f._predicate_math import root, trig
from ..uru_02f.request import Request, digest
from .cache import Prepared

SCHEMA = "uru.02f1.signed-angular-boxes.v1"
MAX_BOXES = 4096
MAX_DEPTH = 32
MAX_COMPONENTS = 128

Angle = tuple[Q, Q]
Box = tuple[Q, Q, Q, Q]


def _pieces(lo: Q, hi: Q, width: int):
    count = max(1, math.ceil((hi - lo) / width))
    for j in range(count):
        yield lo + (hi - lo) * j / count, lo + (hi - lo) * (j + 1) / count


def _full(domain) -> bool:
    return domain is None or any(hi - lo >= 360 for lo, hi in domain)


def _roots(domain) -> tuple[Angle, ...]:
    if _full(domain):
        return tuple(_pieces(Q(-180), Q(180), 90))
    result = []
    for lo, hi in domain:
        shift = 360 * math.floor((180 - lo) / 360)
        result.extend(_pieces(lo + shift, hi + shift, 90))
    return tuple(result)


def _arcs(domain) -> tuple[Angle, ...] | None:
    if _full(domain):
        return None
    return tuple(arc for low, high in domain for arc in _pieces(low, high, 180))


@dataclass(frozen=True, slots=True)
class Domain:
    lengths: tuple[Q, ...]
    target: tuple[Q, ...]
    boxes: tuple[Box, ...]
    distal: tuple[tuple[Angle, ...] | None, ...]


def _domain(q: Request, prepared: Prepared, maximum: int) -> Domain | None:
    if not prepared.degrees or len(prepared.lengths) != 3 or min(prepared.lengths) <= 0 or not q.query.ideal_reachable:
        return None
    if any(row is not None and len(row) > MAX_COMPONENTS for row in prepared.bounds):
        return None
    yaw, shoulder = (_roots(row) for row in prepared.bounds[:2])
    if not yaw or not shoulder or len(yaw) * len(shoulder) > maximum:
        return None
    length = sum(prepared.lengths)
    # The proposer squares quantities divided by the middle link. Abstain
    # before a ratio approaches the binary64 exponent limit.
    if prepared.lengths[1] / length < Q(1, 1 << 500):
        return None
    return Domain(
        tuple(v / length for v in prepared.lengths),
        tuple(v / length for v in q.query.exact_target),
        tuple((u0, u1, s0, s1) for u0, u1 in yaw for s0, s1 in shoulder),
        tuple(_arcs(row) for row in prepared.bounds[2:]),
    )


def _exact_range(lo: Q, hi: Q) -> tuple[Exact, Exact]:
    # Sine and cosine have only quarter-turn stationary points.
    bearings = (lo, hi, *(Q(k * 90) for k in range(math.ceil(lo / 90), math.floor(hi / 90) + 1)))
    values = [trig(v, True) for v in bearings]
    return tuple(Exact(min(v[i].lo for v in values), max(v[i].hi for v in values)) for i in (0, 1))


def _float_interval(value: Exact) -> I:
    return I(outward(value.lo).lo, outward(value.hi).hi)


def _ray(angle: Q) -> tuple[I, I]:
    c, s = trig(angle, True)
    return _float_interval(c), _float_interval(s)


def _cones(arcs: tuple[Angle, ...] | None):
    return None if arcs is None else tuple((_ray(a), _ray(b), _ray((a + b) / 2)) for a, b in arcs)


def _miss(cones, x: I, y: I) -> bool:
    if cones is None:
        return False
    return all((c0*y-s0*x).hi < 0 or (s1*x-c1*y).hi < 0 or (cm*x+sm*y).hi < 0
               for (c0, s0), (c1, s1), (cm, sm) in cones)


@dataclass(slots=True)
class Proposer:
    a: I
    b: I
    c2: I
    x: I
    y: I
    z: I
    offset: I
    ratio: I
    stops: tuple[Any, ...]
    angles: dict[Angle, tuple[I, I]] = field(default_factory=dict)

    @classmethod
    def make(cls, domain: Domain) -> Proposer:
        a, b, c = domain.lengths
        x, y, z = domain.target
        offset = (x*x + y*y + z*z + a*a - b*b - c*c) / (2*b)
        return cls(outward(a), outward(b), outward(c*c), outward(x), outward(y), outward(z),
                   outward(offset), outward(a/b), tuple(_cones(row) for row in domain.distal))

    def bearing(self, lo: Q, hi: Q) -> tuple[I, I]:
        key = lo, hi
        if key not in self.angles:
            c, s = _exact_range(lo, hi)
            self.angles[key] = _float_interval(c), _float_interval(s)
        return self.angles[key]

    def reject(self, box: Box) -> str | None:
        u0, u1, s0, s1 = box
        cu, su = self.bearing(u0, u1)
        horizontal = self.x*cu + self.y*su
        lateral = self.y*cu - self.x*su
        lateral2 = lateral.sq()
        if lateral2.lo > self.c2.hi:
            return "lateral"
        cs, ss = self.bearing(s0, s1)
        axial = horizontal*cs - self.z*ss
        tangent = -horizontal*ss - self.z*cs
        terminal = self.offset - self.ratio*axial
        wrist2 = terminal.sq() + lateral2
        vertical2 = self.c2 - wrist2
        if vertical2.hi < 0:
            return "terminal"
        amplitude = I(max(0, vertical2.lo), vertical2.hi).sqrt()
        wrist_mag = I(max(0, wrist2.lo), wrist2.hi).sqrt()
        longer, shift = self.b + terminal, axial - self.a
        elbow, yaw, pitch = self.stops
        yaw_miss = (_miss(yaw, terminal, lateral), _miss(yaw, -terminal, -lateral))
        evidence = []
        for vertical in (amplitude, -amplitude):
            if _miss(elbow, shift*longer + tangent*vertical, tangent*longer - shift*vertical):
                evidence.extend(("e", "e"))
                continue
            for wrong_yaw, wrist in zip(yaw_miss, (wrist_mag, -wrist_mag), strict=True):
                if wrong_yaw:
                    evidence.append("h")
                elif _miss(pitch, wrist, vertical):
                    evidence.append("v")
                else:
                    return None
        return "".join(evidence)


def _split(box: Box) -> tuple[Box, Box]:
    lo, hi, s0, s1 = box
    if hi - lo >= s1 - s0:
        mid = (lo + hi) / 2
        return (lo, mid, s0, s1), (mid, hi, s0, s1)
    mid = (s0 + s1) / 2
    return (lo, hi, s0, mid), (lo, hi, mid, s1)


def angular_box_rule(
    q: Request, prepared: Prepared, *, max_boxes: int = MAX_BOXES, max_depth: int = MAX_DEPTH,
) -> dict[str, Any] | None:
    """Find a finite, wholly excluded binary partition, or abstain."""
    if not 0 < max_boxes <= MAX_BOXES or not 0 <= max_depth <= MAX_DEPTH:
        raise ValueError("signed angular box budget outside the supported limits")
    domain = _domain(q, prepared, max_boxes)
    if domain is None:
        return None
    try:
        proposer = Proposer.make(domain)
        visited = 0
        leaves = []
        for index, box in enumerate(domain.boxes):
            frontier = [("", box)]
            while frontier:
                key, bounds = frontier.pop()
                visited += 1
                if visited > max_boxes:
                    return None
                proof = proposer.reject(bounds)
                if proof is not None:
                    leaves.append([index, key, proof])
                    continue
                if len(key) >= max_depth:
                    return None
                left, right = _split(bounds)
                frontier.extend(((key + "1", right), (key + "0", left)))
    except (OverflowError, ArithmeticError):
        return None
    certificate = {"schema": SCHEMA, "status": "NO", "request_id": q.identity, "prepared_key": prepared.key,
                   "max_boxes": max_boxes, "max_depth": max_depth, "visited": visited, "leaves": leaves}
    return {**certificate, "sha256": digest(certificate)}


def _exact_cones(arcs):
    return None if arcs is None else tuple((trig(a, True), trig(b, True), trig((a+b)/2, True)) for a,b in arcs)


def _excluded_arc(cones, xx: Exact, yy: Exact) -> bool:
    # A nonzero vector on an admitted closed arc satisfies these three
    # half-planes. A zero vector cannot be excluded, preserving free axes.
    if cones is None:
        return False
    for start, finish, middle in cones:
        from_start = start[0] * yy - start[1] * xx
        to_finish = finish[1] * xx - finish[0] * yy
        forward = middle[0] * xx + middle[1] * yy
        if min(from_start.hi, to_finish.hi, forward.hi) >= 0:
            return False
    return True


def _rational_leaf(domain: Domain, bounds: Box, reason: str, arcs) -> bool:
    # Read back the two proximal angles independently of the proposing
    # arithmetic. Project the target using exact-rational interval operations.
    a,b,c = domain.lengths
    x,y,z = domain.target
    cu,su = _exact_range(*bounds[:2])
    J = cu.scale(y) - su.scale(x)
    if reason == "lateral":
        return J.square().lo > c*c
    H = cu.scale(x) + su.scale(y)
    cs,ss = _exact_range(*bounds[2:])
    P = H*cs - ss.scale(z)
    T = -H*ss - cs.scale(z)
    distance = x*x + y*y + z*z
    X = (Exact.point(distance + a*a - b*b - c*c) - P.scale(2*a)).scale(1/(2*b))
    horizontal_square = X.square() + J.square()
    height_square = Exact.point(c*c) - horizontal_square
    if reason == "terminal":
        return height_square.hi < 0
    if len(reason) != 4 or set(reason) - {"e","h","v"}:
        return False
    if height_square.hi < 0:
        return True
    nonnegative = Exact(max(Q(0),height_square.lo), height_square.hi)
    V = root(nonnegative)
    W = root(horizontal_square)
    u = Exact.point(b) + X
    d = P - Exact.point(a)
    for index, rule in enumerate(reason):
        sign_v = (1 if index < 2 else -1)
        sign_w = (1 if index % 2 == 0 else -1)
        if rule == "e":
            v = V.scale(sign_v)
            if not _excluded_arc(arcs[0], d*u + T*v, T*u - d*v):
                return False
        elif rule == "h":
            if not _excluded_arc(arcs[1], X.scale(sign_w), J.scale(sign_w)):
                return False
        elif not _excluded_arc(arcs[2], W.scale(sign_w), V.scale(sign_v)):
            return False
    return True


def verify_angular_box(q: Request, prepared: Prepared, certificate: dict[str, Any]) -> bool:
    """Require complete closed partition coverage and exact leaf rejection."""
    try:
        fields = dict(certificate)
        sha = fields.pop("sha256")
        if fields.keys() != {"schema","status","request_id","prepared_key","max_boxes","max_depth","visited","leaves"}:
            return False
        if (digest(fields) != sha or certificate["schema"] != SCHEMA or certificate["status"] != "NO" or certificate["request_id"] != q.identity or
                certificate["prepared_key"] != prepared.key or prepared != Prepared.build(q)):
            return False
        cap, depth, visited = (certificate[k] for k in ("max_boxes","max_depth","visited"))
        if (any(type(v) is not int for v in (cap,depth,visited)) or not 0 < cap <= MAX_BOXES
                or not 0 <= depth <= MAX_DEPTH or not 0 < visited <= cap):
            return False
        domain = _domain(q, prepared, cap)
        if domain is None:
            return False
        leaves = certificate["leaves"]
        if not 0 < len(leaves) <= cap:
            return False
        inventory = {}
        parents = set()
        for index,key,reason in leaves:
            if (type(index) is not int or not 0 <= index < len(domain.boxes) or not isinstance(key,str)
                    or len(key) > depth or set(key)-{"0","1"} or (index,key) in inventory
                    or not isinstance(reason,str)):
                return False
            inventory[index,key] = reason
            parents.update((index,key[:i]) for i in range(len(key)))
        if inventory.keys() & parents or visited != len(inventory) + len(parents):
            return False
        todo = [(i,"",box) for i,box in enumerate(domain.boxes)]
        cones = tuple(_exact_cones(row) for row in domain.distal)
        seen = set()
        while todo:
            index,path,bounds = todo.pop()
            key = index,path
            if key in inventory:
                if not _rational_leaf(domain,bounds,inventory[key],cones):
                    return False
                seen.add(key)
            elif key in parents:
                left,right = _split(bounds)
                todo.extend(((index,path+"0",left),(index,path+"1",right)))
            else:
                return False
        return seen == inventory.keys()
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return False
