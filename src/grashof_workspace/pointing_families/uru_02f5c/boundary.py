"""Directed scalar and section readback for the ordered P155 mechanism."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import Request, digest
from ..uru_02f1.request import calibrated_components

P = I.point
LENGTHS = Q(4, 3), Q(2, 3), Q(1, 5)
STOPS = ((-13, 13), (-170, 170), ((-175, -120), (120, 175)), (-165, 165), (-165, 165))
A_LINK, B_LINK, C = LENGTHS
K = A_LINK ** 2 - B_LINK ** 2
ONE = P(1)


def fraction_div(u, v):
    if v.lo <= 0:
        raise ValueError("strictly positive divisor required")
    return u * I(1 / v.hi, 1 / v.lo)


def cos(deg):
    return trig(Q(deg), True)[0]


def sin(deg):
    return trig(Q(deg), True)[1]


def clip(u, lo, hi):
    return I(max(lo, u.lo), min(hi, u.hi))


def nonnegative_root(u):
    return root(I(max(0, u.lo), max(0, u.hi)))


def profile(point=(0, 0, 0)):
    return Request.create(LENGTHS, point, stops=STOPS, units="degrees")


def recognized(q):
    return q.query.exact_lengths == LENGTHS and q.physical_profile.key == profile().physical_profile.key


def cosine_gamma(s):
    # Split the reciprocal and linear terms. The fixed point bounds enclose
    # their common argument, even when the split discards correlation.
    return (s + fraction_div(P(K), s)).scale(1 / (2 * A_LINK))


def parameters(s):
    cb = fraction_div(P(K) - s.square(), s.scale(2 * B_LINK))
    q = clip(cb, 0, 1)
    t = nonnegative_root(ONE - q.square())
    gamma_cos = clip(cosine_gamma(s), 0, 1)
    return q, t, gamma_cos


@lru_cache(maxsize=1)
def scalar_bounds():
    inner2 = P(A_LINK ** 2 + B_LINK ** 2) + cos(175).scale(2 * A_LINK * B_LINK)
    outer = root(P(K))
    h0 = fraction_div(P(C), sin(13))
    s0 = h0 - P(C)
    q, t, cg = parameters(s0)
    d0 = root(h0.square() - P(C * C))
    cut = Q(93, 100)
    height = root((outer - P(C)).square() - h0.square())
    b_min = t * cos(15).square() - q * sin(15)
    sin_gamma_minus = root(ONE - cg.square()) * cos(10) - cg * sin(10)
    bounds = {
        "horizontal_exceeds_finger": h0 - P(C),
        "inner_sphere_redundant": s0 - root(inner2),
        "gamma_max_30_cosine_contact": P(K / (A_LINK ** 2)) - P(Q(3, 4)),
        "gamma_min_above_10": cos(10) - cg,
        "gamma_at_split_above_16": cos(16) - cosine_gamma(P(cut - C)),
        "minimum_planar_forearm_separation_above_40": cos(20) - q,
        "failed_wrist_planar_half_angle_below_20": sin(20) * cos(15).square() - cos(20) * sin(15),
        "failing_negative_wrist_requires_positive_B": b_min,
        "phi_below_15": d0 * sin(15) - cos(15).scale(C),
        "upper_crossing_above_all_heights_below_split": d0 * sin(20) - root(P(cut * cut) - h0.square()),
        "upper_crossing_above_all_heights_above_split": root(P(cut * cut - C * C)) * sin(26) - height,
        "lower_crossing_above_strip": d0 * sin_gamma_minus + (cos(20) * b_min).scale(C) - P(Q(1, 50)),
    }
    for key, value in bounds.items():
        required = value.lo == value.hi == 0 if key == "gamma_max_30_cosine_contact" else value.lo > 0
        if not required:
            raise ValueError(f"insufficient uniform directed margin: {key}, {value}")
    return bounds


def domain(q, scope):
    """Scope is explicit. The continuous packet never claims the whole negative sheet."""
    if not recognized(q) or scope not in ("positive-X", "negative-X-strip", "negative-X-infimum"):
        return None
    body = {"schema": "uru.02f5c.p155-domain.v1", "scope": scope, "profile": q.physical_profile.key,
            "ordered_lengths": list(map(str, LENGTHS)), "grade": "VERIFIED",
            "shell": "r <= sqrt(4/3)-1/5", "yaw": "abs(x)*sin(13°)-abs(y)*cos(13°) >= 1/5",
            "claim": {"positive-X":"equivalence including closed yaw, shell and simultaneous contacts",
                      "negative-X-strip":"equivalence within abs(z) <= 1/50",
                      "negative-X-infimum":"equivalence to abs(z) <= inf of Z_minus over strict wrist failure"}[scope],
            "contacts": ["outer", "yaw", "outer+yaw above plane", "outer+yaw below plane"]
                        if scope == "positive-X" else ["strict failures exclude equality at the infimum"],
            "bounds": {k:v.json() for k,v in scalar_bounds().items()}}
    return {**body, "sha256": digest(body)}


def verify_domain(q, packet, scope):
    # All scalar bounds are independently derived from literal lengths, signed
    # angle components and the exact contact identity in scalar_bounds.
    return recognized(q) and packet == domain(q, scope)


def wrist_frame(r, a_coord):
    a2 = a_coord.square()
    d = root(P(r*r-C*C) + a2.scale(C*C))
    s = d - a_coord.scale(C)
    q, t, cg = parameters(s)
    sg = nonnegative_root(ONE - cg.square())
    cos_delta = cg * cos(10) + sg * sin(10)
    sin_delta = sg * cos(10) - cg * sin(10)
    return a2, d, q, t, cos_delta, sin_delta


def check_strict_pair(r, a_value, b_value):
    """Check an attainable strict failure against both wrist forms."""
    ai, bi = P(a_value), P(b_value)
    _, d, q, t, cd, sd = wrist_frame(r, ai)
    c2 = ONE - ai.square() - bi.square()
    if c2.lo < 0:
        raise ValueError("upper-proof ray is not physically attainable")
    p = q * ai + t * bi
    u = t * ai - q * bi
    # Squared wrist yaw avoids deriving or rounding either inverse angle.
    yaw = p.square() * sin(15).square() - c2 * cos(15).square()
    if p.lo <= 0 or not -sin(15).lo < u.lo <= u.hi < sin(15).lo or yaw.lo <= 0:
        raise ValueError("upper-proof pair does not strictly fail both wrist representations")
    return d * sd + bi.scale(C) * cd


def lower_or_empty(r, ai):
    """Safe minimum at fixed A via original strict-feasibility inequalities."""
    a2, d, q, t, cd, sd = wrist_frame(r, ai)
    if q.lo <= 0 or t.lo <= 0:
        # Subdivision may recover the regular triangle. No claim is made here.
        return False, Q(-1)
    max_b = nonnegative_root(ONE - a2).hi
    max_b = min(max_b, fraction_div(t * ai + sin(15), q).hi)
    min_b = max(Q(0), fraction_div(cos(15).square() - q * ai, t).lo,
                fraction_div(t * ai - sin(15), q).lo)
    if max_b < min_b:
        return True, Q(0)
    # Strict yaw means B is above the increasing part of a quadratic. The
    # root may lie below zero. A negative discriminant admits a safe zero bound.
    tau2 = fraction_div(sin(15).square(), cos(15).square())
    coef = ONE + tau2 * t.square()
    middle = tau2 * q * t * ai
    constant = tau2 * q.square() * a2 + a2 - ONE
    discr = middle.square() - coef * constant
    if discr.lo >= 0:
        minimum_root = fraction_div(root(discr) - middle, coef).lo
        min_b = max(min_b, minimum_root)
    if max_b < min_b:
        return True, Q(0)
    value = d * sd + cd.scale(C * min_b)
    if cd.lo < 0:
        return False, Q(-1)
    return False, value.lo


def check_radius(r):
    h0 = fraction_div(P(C), sin(13))
    outer = root(P(K)) - P(C)
    if not h0.hi < r < outer.lo:
        raise ValueError("section is outside the validated interior radius interval")
    return root(P(r*r) - h0.square())


def verify_partition(r, lower, partition):
    """Independently expand the full A interval and verify every terminal claim."""
    check_radius(r)
    pending = [I(Q(-1), Q(1))]
    for token in partition:
        if not pending:
            raise ValueError("trailing section proof")
        domain = pending.pop()
        if token == "s":
            middle = (domain.lo + domain.hi) / 2
            pending.extend((I(middle, domain.hi), I(domain.lo, middle)))
        else:
            void, lo = lower_or_empty(r, domain)
            if token == "x" and not void or token == "p" and (void or lo < lower) or token not in "xp":
                raise ValueError("invalid section leaf")
    if pending:
        raise ValueError("incomplete section partition")
