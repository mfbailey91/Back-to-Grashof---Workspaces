"""Produce exact outward fixed-point evidence for a full directional disk."""
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import isqrt

from ..uru_02f._predicate_math import trig
from ..uru_02f.request import digest
from .disk_geometry import geometry, map_ray, margins


SCHEMA = "uru.02f5c.direction-disk.v1"
PRECISION = 60
UNIT = 1 << PRECISION
DEFAULT_BUDGET = 12_000
DEFAULT_DEPTH = 24
TESTS = tuple((sign, shoulder, wrist) for sign in (1, -1)
              for shoulder in ("forward", "sine") for wrist in ("forward", "pitch", "yaw"))
TOKENS = dict(zip(TESTS, "abcdefghijkl", strict=True))


@dataclass(frozen=True, slots=True)
class Dyadic:
    lo: int
    hi: int

    @classmethod
    def exact(cls, value):
        value = Fraction(value) * UNIT
        return cls(value.numerator // value.denominator, -(-value.numerator // value.denominator))

    def __add__(self, other):
        return Dyadic(self.lo + other.lo, self.hi + other.hi)

    def __sub__(self, other):
        return Dyadic(self.lo - other.hi, self.hi - other.lo)

    def __neg__(self):
        return Dyadic(-self.hi, -self.lo)

    def __mul__(self, other):
        products = (self.lo*other.lo, self.lo*other.hi, self.hi*other.lo, self.hi*other.hi)
        return Dyadic(min(products)//UNIT, -(-max(products)//UNIT))

    def square(self):
        return Dyadic(self.minimum_abs()**2//UNIT, -(-max(self.lo**2, self.hi**2)//UNIT))

    def minimum_abs(self):
        return max(self.lo, -self.hi, 0)

    def root(self):
        # Each radicand is known nonnegative on the physical subset of the box.
        if self.hi < 0:
            raise ArithmeticError("empty nonnegative radicand")
        lower, upper = isqrt(max(self.lo, 0)*UNIT), isqrt(self.hi*UNIT)
        return Dyadic(lower, upper + (upper*upper != self.hi*UNIT))

    def halves(self):
        split = (self.lo + self.hi)//2
        return (Dyadic(self.lo, split), Dyadic(split, self.hi))

    def wire(self):
        return [str(Fraction(bound, UNIT)) for bound in (self.lo, self.hi)]


ONE = Dyadic(UNIT, UNIT)
AXIS = Dyadic(-UNIT, UNIT)


@lru_cache(maxsize=128)
def constants(degrees):
    c, s = trig(Fraction(degrees), True)

    def enclose(bound):
        return Dyadic(Dyadic.exact(bound.lo).lo, Dyadic.exact(bound.hi).hi)

    # Rational values at multiples of 30° are exact even at a closed contact.
    exact_cos = {0: 1, 60: Fraction(1, 2), 90: 0, 120: Fraction(-1, 2), 180: -1}
    exact_sin = {0: 0, 30: Fraction(1, 2), 90: 1, 150: Fraction(1, 2), 180: 0}
    d = abs(degrees)
    return (Dyadic.exact(exact_cos[d]) if d in exact_cos else enclose(c),
            Dyadic.exact(exact_sin[d]) if d in exact_sin and degrees >= 0 else enclose(s))


class Cover:
    def __init__(self, model):
        a, b, c = model.lengths
        x, y, z = model.tip
        self.a, self.b, self.c = map(Dyadic.exact, (2*a, 2*b, c))
        self.c2 = Dyadic.exact(c*c)
        self.h2 = Dyadic.exact(x*x+y*y)
        self.r2 = Dyadic.exact(x*x+y*y+z*z)
        self.base = Dyadic.exact(x*x+y*y+z*z-c*c)
        self.z = Dyadic.exact(z)
        self.zc = Dyadic.exact(z*c)
        self.displacement = Dyadic.exact(a*a-b*b)
        self.max_length2 = Dyadic.exact((a+b)**2)
        self.min_length2 = Dyadic.exact((a-b)**2)
        self.sheet = model.sheet
        angle_cos, angle_sin = constants(model.yaw)
        wedge = Dyadic.exact(abs(x))*angle_sin - Dyadic.exact(abs(y))*angle_cos
        radial = self.r2.root()
        arm = Dyadic.exact(a*a+b*b)
        joined = Dyadic.exact(2*a*b)
        m2 = arm + joined*constants(model.band[1])[0]
        M2 = arm + joined*constants(model.band[0])[0]
        self.guards = {
            "wedge": wedge.lo >= self.c.hi,
            "nonzero_horizontal": self.h2.lo > self.c2.hi,
            "inner_elbow": (radial-self.c).lo > 0 and (radial-self.c).square().lo >= m2.hi,
            "outer_elbow": (radial+self.c).square().hi <= M2.lo,
        }
        self.sin10 = constants(10)[1]
        self.sin15 = constants(15)[1]
        self.ss15 = self.sin15.square()
        self.cc15 = constants(15)[0].square()
        self.span = lru_cache(maxsize=512)(self._span)
        self.angles = lru_cache(maxsize=512)(self._angles)

    def _span(self, tick):
        v = Dyadic(tick, tick)
        return (self.base+self.c2*v.square()).root()-self.c*v

    def _angles(self, A):
        diagonal2 = self.base+self.c2*A.square()
        # d(s)/dA = c² A / D - c < 0 because r > c.
        radius = Dyadic(self.span(A.hi).lo, self.span(A.lo).hi)
        distance2 = radius.square()
        beta = distance2-self.displacement
        gamma = distance2+self.displacement
        cross = ((self.max_length2-distance2)*(distance2-self.min_length2)).root()
        return diagonal2, diagonal2.root(), radius, beta, gamma, cross

    def classify(self, A, B):
        side2 = ONE - A.square() - B.square()
        if side2.hi < 0:
            return ".", None
        side2 = Dyadic(max(0, side2.lo), min(UNIT, side2.hi))
        diagonal2, diagonal, radius, beta, gamma, cross = self.angles(A)
        axis = (self.h2-self.c2*side2).root()
        radial = diagonal*axis + self.zc*B
        vertical = diagonal*self.z - axis*self.c*B
        projected_norm = diagonal2 + self.c2*B.square()
        q2_den = projected_norm*self.a*radius
        q5_den = self.b*radius
        shoulder_cut = self.sin10*q2_den
        pitch_cut = self.sin15*q5_den
        available_side = side2*q5_den.square()*self.cc15
        failed = {}
        for sign, orient in ((1, cross), (-1, -cross)):
            shoulder_radial = radial*gamma + vertical*orient
            if self.sheet < 0:
                shoulder_radial = -shoulder_radial
            shoulder_vertical = vertical*gamma - radial*orient
            forearm_radial = A*beta + B*orient
            forearm_vertical = B*beta - A*orient
            q2 = {"forward": (shoulder_radial.lo, shoulder_radial.hi),
                  "sine": (shoulder_vertical.minimum_abs()-shoulder_cut.hi,
                           max(abs(shoulder_vertical.lo), abs(shoulder_vertical.hi))-shoulder_cut.lo)}
            yaw_cut = forearm_radial.square()*self.ss15
            wrist = {"forward": (forearm_radial.lo, forearm_radial.hi),
                     "pitch": (forearm_vertical.minimum_abs()-pitch_cut.hi,
                               max(abs(forearm_vertical.lo), abs(forearm_vertical.hi))-pitch_cut.lo),
                     "yaw": (available_side.lo-yaw_cut.hi, available_side.hi-yaw_cut.lo)}
            chosen_q2 = next((name for name, (lo, _) in q2.items() if lo >= 0), None)
            chosen_wrist = next((name for name, (lo, _) in wrist.items() if lo >= 0), None)
            if chosen_q2 and chosen_wrist:
                return TOKENS[(sign, chosen_q2, chosen_wrist)], None
            failed[str(sign)] = {"shoulder_scaled_margins": q2, "wrist_scaled_margins": wrist}
        return None, failed


def split(A, B):
    left, right = A.halves()
    bottom, top = B.halves()
    return ((left,bottom), (right,bottom), (left,top), (right,top))


def unresolved(A, B, address, reason, margins=None):
    return {"address": address, "bounds": [A.wire(), B.wire()], "reason": reason,
            "margins": margins}


def produce(q, *, budget=DEFAULT_BUDGET, depth=DEFAULT_DEPTH):
    if not (type(budget) is int and type(depth) is int and 1 <= budget <= 120_000 and 0 <= depth <= 28):
        raise ValueError("invalid closed disk work policy")
    model = geometry(q)
    payload = {"schema": SCHEMA, "physical_id": q.identity, "question": "universal-pointing",
               "method": "simultaneous-direction-disk", "precision_bits": PRECISION,
               "root": [[-1, 1], [-1, 1]], "policy": {"budget":budget, "depth":depth},
               "geometry": None if model is None else model.wire(), "tree": "", "unresolved": [],
               "strict_status": "OPEN", "visited": 0, "maximum_depth": 0, "outcome": "UNSUPPORTED",
               "guards": None}
    if model is not None:
        cover = Cover(model)
        payload["guards"] = cover.guards
        payload["outcome"] = "GUARD_OPEN"
        if all(cover.guards.values()):
            addresses = [(AXIS, AXIS, "")]
            tree = []
            examined = 0
            deepest = 0
            stopped = False
            while addresses:
                A, B, address = addresses.pop()
                deepest = max(deepest, len(address))
                if stopped:
                    tree.append("_")
                    payload["unresolved"].append(unresolved(A, B, address, "unvisited-after-limit"))
                    continue
                token, margin = cover.classify(A, B)
                examined += 1
                if token is not None:
                    tree.append(token)
                    if examined >= budget and addresses:
                        stopped = True
                elif examined >= budget or len(address) >= depth:
                    tree.append("?")
                    reason = "work-limit" if examined >= budget else "depth-limit"
                    payload["unresolved"].append(unresolved(A, B, address, reason, margin))
                    stopped = True
                else:
                    tree.append("/")
                    addresses.extend((u, v, address+str(i))
                                     for i, (u,v) in reversed(tuple(enumerate(split(A, B)))))
            payload["visited"] = examined
            payload["maximum_depth"] = deepest
            payload["tree"] = "".join(tree)
            if payload["unresolved"]:
                payload["outcome"] = "INCOMPLETE"
            else:
                payload["strict_status"], payload["outcome"] = "YES", "COVERED"
    # Round-trip container classes so the canonical object is identical when read.
    for item in payload["unresolved"]:
        if item["margins"] is not None:
            item["margins"] = {sign: {name: {test: list(bounds) for test, bounds in checks.items()}
                                      for name, checks in terms.items()}
                               for sign, terms in item["margins"].items()}
    return {**payload, "sha256": digest(payload)}


def disk_coordinates(q, A, B, C_sign):
    model = geometry(q)
    return None if model is None else map_ray(model, A, B, C_sign)


def disk_margins(q, A, B):
    model = geometry(q)
    return None if model is None else margins(model, A, B)
