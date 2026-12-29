"""Rational real roots and directed enclosures for analytic wire sections."""

from fractions import Fraction as Q
from functools import lru_cache
from itertools import pairwise
from math import isqrt

from ...uru_02f._predicate_math import Interval as I
from ...uru_02g5.isolation import Root, isolate

P = I.point
RESOLUTION = Q(1, 2**112)


def sqrt_point(q):
    """An exact rational square root when possible, otherwise outward bounds."""
    if q < 0:
        raise ValueError("negative algebraic section radicand")
    q = Q(q)
    n, d = isqrt(q.numerator), isqrt(q.denominator)
    if n*n == q.numerator and d*d == q.denominator:
        return P(Q(n, d))
    scale = 2**320
    lo = isqrt(q.numerator*scale*scale//q.denominator)
    return I(Q(lo, scale), Q(lo+1, scale))


def sqrt_interval(value):
    return I(sqrt_point(max(Q(0), value.lo)).lo, sqrt_point(value.hi).hi)


@lru_cache(maxsize=1)
def yaw():
    """The unique 10° sine in [1/8,1/4] solves 3s-4s³=1/2."""
    lo, hi = Q(1, 8), Q(1, 4)
    for _ in range(314):
        mid = (lo+hi)/2
        if 3*mid - 4*mid**3 < Q(1, 2):
            lo = mid
        else:
            hi = mid
    sine = I(lo, hi)
    return sqrt_interval(P(1)-sine.square()), sine


def _trim(poly):
    p = list(poly)
    while p and not p[-1]:
        p.pop()
    return tuple(p)


def _derivative(poly):
    return tuple(i*q for i, q in enumerate(poly) if i)


def _eval(poly, x):
    value = Q(0)
    for q in reversed(poly):
        value = value*x+q
    return value


def _divide(a, b):
    out = [Q(0)]*max(0, len(a)-len(b)+1)
    value = list(a)
    while value and len(value) >= len(b):
        j = len(value)-len(b)
        scale = value[-1]/b[-1]
        out[j] = scale
        for i, q in enumerate(b, j):
            value[i] -= scale*q
        value = list(_trim(value))
    return _trim(out), tuple(value)


def _sturm(poly):
    # Square-free reduction retains one event for each repeated root.
    a, b = poly, _derivative(poly)
    while b:
        a, b = b, _divide(a, b)[1]
    p, remainder = _divide(poly, a)
    if remainder:
        raise ValueError("invalid rational square-free quotient")
    sequence = [p, _derivative(p)]
    while len(sequence[-1]) > 1:
        sequence.append(tuple(-x for x in _divide(*sequence[-2:])[1]))
    return sequence


def _variation(sequence, x, side):
    signs = []
    for p in sequence:
        word, factor = p, 1
        while not (value := _eval(word, x)):
            word, factor = _derivative(word), factor*side
        signs.append(factor*(1 if value > 0 else -1))
    return sum(a != b for a, b in pairwise(signs))


def _sturm_roots(name, poly, lo, hi, budget):
    sequence = _sturm(poly)
    square_free = sequence[0]
    exact = {x for x in (lo, hi) if _eval(square_free, x) == 0}
    pending = [(lo, hi, _variation(sequence, lo, 1), _variation(sequence, hi, -1))]
    roots = []
    while pending and budget:
        a, b, left, right = pending.pop()
        budget -= 1
        if left <= right:
            continue
        if left-right == 1 and b-a <= RESOLUTION and a not in exact and b not in exact:
            roots.append(Root(name, a, b, True))
            continue
        m = (a+b)/2
        if _eval(square_free, m) == 0:
            exact.add(m)
        pending.extend(((a, m, left, _variation(sequence, m, -1)),
                        (m, b, _variation(sequence, m, 1), right)))
    roots.extend(Root(name, x, x, True) for x in exact)
    roots.extend(Root(name, a, b, False, "rational root budget") for a, b, l, r in pending if l > r)
    return sorted(roots, key=lambda x: (x.lo, x.hi))


def _quadratic(poly):
    if len(poly) == 2:
        return [P(-poly[0]/poly[1])]
    c, b, a = poly
    determinant = b*b-4*a*c
    if determinant < 0:
        return []
    mid, half = P(-b/(2*a)), sqrt_point(determinant).scale(1/(2*abs(a)))
    return [mid] if determinant == 0 else [mid-half, mid+half]


def roots(name, intervals, low, high, budget):
    """Use exact Sturm counts for rational carriers and directed Bernstein otherwise."""
    if not all(c.lo == c.hi for c in intervals):
        return isolate(name, intervals, low, high, RESOLUTION, budget=budget)[0]
    poly = _trim(c.lo for c in intervals)
    if len(poly) < 2:
        return []
    if len(poly) < 4:
        values = _quadratic(poly)
        if all(not (r.lo < low <= r.hi or r.lo <= high < r.hi) for r in values):
            return [Root(name, v.lo, v.hi, True) for v in values if low <= v.lo <= v.hi <= high]
    return _sturm_roots(name, poly, low, high, budget)
