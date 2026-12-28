"""Independent rational reader for closed direction-disk covers.

The verifier never invokes the producer and reconstructs every dyadic box.
Branch admission is determined from normalized direction and arm components,
rather than the producer's scaled triangle determinants.
"""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import decode_scalar, digest


SCHEMA = "uru.02f5c.direction-disk.v1"
BRANCH_TESTS = dict(zip("abcdefghijkl",
                       ((s, a, w) for s in (1, -1) for a in ("forward", "sine")
                        for w in ("forward", "pitch", "yaw")), strict=True))
ONE = I.point(1)
ZERO = Q(0)
LIMIT = 1 << 70
GUARDS = {"wedge", "nonzero_horizontal", "inner_elbow", "outer_elbow"}
FIELDS = {"schema", "physical_id", "question", "method", "precision_bits", "root", "policy",
          "geometry", "tree", "unresolved", "strict_status", "visited", "maximum_depth",
          "outcome", "guards", "sha256"}


def _exact(values):
    return tuple(Q(decode_scalar(entry)) for entry in values)


def _scope(q):
    profile = q.physical_profile.record
    if q.requested_heading is not None or (profile["units"], profile["signs"]) != ("degrees", [1]*5):
        return None
    if _exact(profile["offsets"]) != (0,)*5:
        return None
    components = tuple(tuple(_exact(branch) for branch in region) if region else None
                       for region in profile["domains"])
    yaw, shoulder, elbow, q4, q5 = components
    if (yaw is None or len(yaw) != 1 or not 0 < yaw[0][1] < 90
            or yaw[0][0] + yaw[0][1] != 0 or shoulder != ((-170, 170),)
            or q4 != ((-165, 165),) or q5 != ((-165, 165),)
            or elbow is None or len(elbow) != 2):
        return None
    (negative_low, negative_high), (lower, upper) = elbow
    if not (0 < lower < upper < 180 and negative_high == -lower and negative_low == -upper):
        return None
    lengths = _exact(q.coordinates["lengths"])
    tip = _exact(q.coordinates["target"])
    if min(lengths) <= 0 or tip[0] == 0:
        return None
    unit = lengths[0] + lengths[1]
    return {"abc": [str(v/unit) for v in lengths], "p": [str(v/unit) for v in tip],
            "scale": str(unit), "yaw": str(yaw[0][1]), "elbow": [str(lower), str(upper)],
            "sheet": 1 if tip[0] > 0 else -1}


def _clip(t, low=-1, high=1):
    a, b = max(t.lo, Q(low)), min(t.hi, Q(high))
    if a > b:
        raise ArithmeticError("inconsistent physical bound")
    return I(a, b)


def _outward(t):
    return I(Q((t.lo*LIMIT)//1, LIMIT), -Q((-t.hi*LIMIT)//1, LIMIT))


def _division(num, den):
    if den.lo <= 0:
        raise ArithmeticError("positive normalization denominator was not proved")
    return _outward(num * I(1/den.hi, 1/den.lo))


@lru_cache(maxsize=128)
def _trig(deg):
    if deg in (Q(30), Q(150)):
        return trig(deg, True)[0], I.point(Q(1,2))
    if deg in (Q(60), Q(120)):
        return I.point(Q(1,2) if deg == 60 else Q(-1,2)), trig(deg, True)[1]
    return trig(deg, True)


def _guard(model):
    a, b, c = map(Q, model["abc"])
    x, y, z = map(Q, model["p"])
    h2 = x*x+y*y
    r = root(I.point(h2+z*z))
    cy, sy = _trig(Q(model["yaw"]))
    lo, hi = map(Q, model["elbow"])

    def length2(e):
        # The sum of two links is reconstructed as a half-angle chord.
        return I.point((a-b)**2) + _trig(e/2)[0].square().scale(4*a*b)

    # Cos(120 deg) has a rational exact value whereas the half-angle of
    # other special endpoint values can have a non-rational cosine.
    def radius_sqr(e):
        if e in (Q(60), Q(90), Q(120)):
            return I.point(a*a+b*b) + _trig(e)[0].scale(2*a*b)
        return length2(e)

    return (h2 > c*c and (sy.scale(abs(x))-cy.scale(abs(y))).lo >= c
            and r.lo > c and (r.lo-c)**2 >= radius_sqr(hi).hi
            and (r.hi+c)**2 <= radius_sqr(lo).lo)


def _triangle(radius, near, opposite):
    gap = near*near - opposite*opposite
    low, high = radius.lo, radius.hi
    if low <= 0:
        raise ArithmeticError("degenerate triangle")
    first, last = (low+gap/low)/(2*near), (high+gap/high)/(2*near)
    minimum = min(first, last)
    if low*low <= gap <= high*high:
        minimum = root(I.point(gap)).lo / near
    cosine = _clip(_outward(I(minimum, max(first, last))))
    return cosine, root(ONE-cosine.square())


class Reader:
    def __init__(self, model):
        self.a, self.b, self.c = map(Q, model["abc"])
        x, y, self.z = map(Q, model["p"])
        self.h2 = x*x+y*y
        self.r2 = self.h2 + self.z*self.z
        self.base = self.r2 - self.c*self.c
        self.sheet = model["sheet"]
        self.s10 = _trig(Q(10))[1]
        self.c15, self.s15 = _trig(Q(15))
        self.span = lru_cache(maxsize=512)(self._span)
        self.triangle_data = lru_cache(maxsize=512)(self._triangle_data)

    def _span(self, coordinate):
        # Rationalized positive quadratic root.
        denominator = root(I.point(self.base+(self.c*coordinate)**2))+I.point(self.c*coordinate)
        return _division(I.point(self.base), denominator)

    def _triangle_data(self, A):
        span = I(self.span(A.hi).lo, self.span(A.lo).hi)
        return (_triangle(span,self.a,self.b), _triangle(span,self.b,self.a),
                root(I.point(self.base)+A.square().scale(self.c*self.c)))

    def accepts(self, A, B, branch):
        sign, shoulder, wrist = branch
        lateral2 = ONE-A.square()-B.square()
        lateral2 = _clip(lateral2, 0, 1)
        ((gamma, sine_gamma), (beta, sine_beta), diagonal) = self.triangle_data(A)
        proj_radius2 = I.point(self.r2) - lateral2.scale(self.c*self.c)
        axial = root(I.point(self.h2) - lateral2.scale(self.c*self.c))
        cosine = _clip(_division(axial*diagonal+B.scale(self.c*self.z), proj_radius2))
        sine = _clip(_division(diagonal.scale(self.z)-(axial*B).scale(self.c), proj_radius2))
        sine_gamma, sine_beta = sine_gamma.scale(sign), sine_beta.scale(sign)
        if shoulder == "forward":
            legal_shoulder = ((cosine*gamma+sine*sine_gamma).scale(self.sheet)).lo >= 0
        else:
            legal_shoulder = _absolute_lower(sine*gamma-cosine*sine_gamma) >= self.s10.hi
        if not legal_shoulder:
            return False
        forward = _clip(A*beta+B*sine_beta)
        if wrist == "forward":
            return forward.lo >= 0
        if wrist == "pitch":
            return _absolute_lower(_clip(B*beta-A*sine_beta)) >= self.s15.hi
        return (root(lateral2)*self.c15+forward*self.s15).lo >= 0

    def checks_leaf(self, A, B, branch, refine=3):
        # Independent enclosures need not have the same sharpness as the
        # submitted determinants. Subpartitioning retains the chosen sign.
        if (A.square()+B.square()).lo > 1 or self.accepts(A, B, branch):
            return True
        return refine > 0 and all(self.checks_leaf(a, b, branch, refine-1)
                                  for a, b in _split(A, B))


def _absolute_lower(t):
    return max(t.lo, -t.hi, ZERO)


def _split(A, B):
    u, v = (A.lo+A.hi)/2, (B.lo+B.hi)/2
    return ((I(A.lo,u), I(B.lo,v)), (I(u,A.hi), I(B.lo,v)),
            (I(A.lo,u), I(v,B.hi)), (I(u,A.hi), I(v,B.hi)))


def _check_open_leaf(item, symbol, address, a, b, used, policy):
    if (set(item) != {"address","bounds","reason","margins"}
            or item["address"] != address or item["bounds"] != [a.json(), b.json()]):
        return False
    if symbol == "_":
        return item["reason"] == "unvisited-after-limit" and item["margins"] is None
    if item["reason"] == "work-limit":
        if used != policy["budget"]:
            return False
    elif item["reason"] == "depth-limit":
        if len(address) != policy["depth"]:
            return False
    else:
        return False
    margins = item["margins"]
    if not isinstance(margins, dict) or set(margins) != {"1","-1"}:
        return False
    for values in margins.values():
        if not isinstance(values, dict) or set(values) != {"shoulder_scaled_margins","wrist_scaled_margins"}:
            return False
        for key, keys in (("shoulder_scaled_margins",{"forward","sine"}),
                          ("wrist_scaled_margins",{"forward","pitch","yaw"})):
            bounds = values[key]
            if not isinstance(bounds, dict) or set(bounds) != keys:
                return False
            for pair in bounds.values():
                if (not isinstance(pair,list) or len(pair) != 2
                        or any(type(v) is not int for v in pair) or pair[0] > pair[1]):
                    return False
    return True


def _verify(q, p):
    if (not isinstance(p,dict) or set(p) != FIELDS or p["schema"] != SCHEMA
            or p["sha256"] != digest({name:value for name,value in p.items() if name != "sha256"})
            or p["physical_id"] != q.identity or p["question"] != "universal-pointing"
            or p["method"] != "simultaneous-direction-disk" or p["precision_bits"] != 60
            or p["root"] != [[-1,1],[-1,1]]):
        return False
    policy = p["policy"]
    if (not isinstance(policy,dict) or set(policy) != {"budget","depth"}
            or any(type(i) is not int for i in policy.values())
            or not 1 <= policy["budget"] <= 120_000 or not 0 <= policy["depth"] <= 28):
        return False
    model = _scope(q)
    if p["geometry"] != model or not isinstance(p["tree"],str) or not isinstance(p["unresolved"],list):
        return False
    if not p["tree"]:
        if p["unresolved"] or p["strict_status"] != "OPEN" or p["visited"] != 0 or p["maximum_depth"] != 0:
            return False
        if model is None:
            return p["outcome"] == "UNSUPPORTED" and p["guards"] is None
        return (p["outcome"] == "GUARD_OPEN" and isinstance(p["guards"],dict)
                and set(p["guards"]) == GUARDS and all(type(v) is bool for v in p["guards"].values())
                and not all(p["guards"].values()))
    if (model is None or p["guards"] != dict.fromkeys(GUARDS,True) or not _guard(model)):
        return False

    reader = Reader(model)
    pending = [(I(Q(-1),Q(1)), I(Q(-1),Q(1)), "")]
    used = deepest = failed = 0
    stopped = False
    for symbol in p["tree"]:
        if not pending:
            return False
        A, B, address = pending.pop()
        deepest = max(deepest, len(address))
        if symbol != "_":
            if stopped:
                return False
            used += 1
            if used > policy["budget"]:
                return False
        if symbol == "/":
            if len(address) >= policy["depth"] or used >= policy["budget"]:
                return False
            pending.extend((a,b,address+str(i)) for i,(a,b) in reversed(tuple(enumerate(_split(A,B)))))
        elif symbol == ".":
            if (A.square()+B.square()).lo <= 1:
                return False
        elif symbol in BRANCH_TESTS:
            if not reader.checks_leaf(A,B,BRANCH_TESTS[symbol]):
                return False
        elif symbol in "?_":
            if (failed >= len(p["unresolved"]) or
                    not _check_open_leaf(p["unresolved"][failed],symbol,address,A,B,used,policy)):
                return False
            if symbol == "_" and not stopped and used != policy["budget"]:
                return False
            stopped = True
            failed += 1
        else:
            return False
    if pending or used != p["visited"] or deepest != p["maximum_depth"] or failed != len(p["unresolved"]):
        return False
    expected = ("OPEN","INCOMPLETE") if failed else ("YES","COVERED")
    return (p["strict_status"],p["outcome"]) == expected


def verify(q, packet):
    try:
        return _verify(q, packet)
    except (ArithmeticError, ValueError, KeyError, TypeError, AttributeError):
        return False
