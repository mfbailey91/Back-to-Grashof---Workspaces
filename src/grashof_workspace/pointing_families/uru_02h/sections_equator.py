"""Resolve rational lines near the equatorial middle-lateral tangency.

At |z|=a and h>0 the inner circle has centre (b cos 10°, b sin 10°)
in X=-x, Y=|y|. Use the circle only inside its physical clips. A symbolic
double root has a separate representation in sections_circle.
"""

from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I
from ..uru_02g5 import partition, patches

P = I.point


@lru_cache(maxsize=2)
def _angles(reader):
    # Independent monotone isolations using 3*10°=30°. On [7/8,1]
    # 4x^3-3x is positive, so squaring the cosine adds no branch.
    bits = 640 if reader else 512
    lo, hi = (Q(1, 8), Q(1, 4)) if reader else (Q(7, 8), Q(1))
    for _ in range(bits):
        m = (lo + hi) / 2
        test = 6 * m - 8 * m**3 - 1 if reader else 4 * (4 * m**3 - 3 * m) ** 2 - 3
        if test < 0:
            lo = m
        else:
            hi = m
    first = I(lo, hi)
    second = patches.clipped_sqrt(P(1) - first.square(), grid=2**bits)
    return (second, first) if reader else (first, second)


def _roots(b, c, X, start, finish, *, reader):
    C, S = _angles(reader)
    center = S.scale(b)
    if reader:
        # Complete the square in Y^2 - 2b S Y + X^2 + b^2 - 2b C X - c^2.
        delta = center.square() - P(X * X + b * b - c * c) + C.scale(2 * b * X)
    else:
        delta = P(c * c) - (P(X) - C.scale(b)).square()
    if delta.hi < 0:
        return ()
    if delta.lo <= 0:
        return None
    spread = patches.clipped_sqrt(delta, grid=2 ** (640 if reader else 512))
    left, right = center - spread, center + spread
    # A gap and both crossings must be on the active lateral branch.
    band = I(left.lo, right.hi)
    if (C * band - S.scale(X)).lo <= 0 or X * X + band.lo**2 <= (b - c) ** 2:
        return None
    roots = sorted(
        ((r - P(start)).scale(1 / (finish - start)) for r in (left, right)), key=lambda r: r.lo
    )
    if not 0 < roots[0].lo <= roots[0].hi < roots[1].lo <= roots[1].hi < 1:
        return None
    if any(r.hi - r.lo > partition.WRITER_WIDTH for r in roots):
        return None
    return tuple(roots)


def near_tangent(profile, p, q, *, reader):
    """Return zero or two certified crossings, or defer to the general isolator."""
    a, b, c = profile.lengths
    if p[0] != q[0] or p[0] >= 0 or p[2] != q[2] or abs(p[2]) != a or p[1] * q[1] < 0:
        return None
    X, start, finish = -p[0], abs(p[1]), abs(q[1])
    C, S = patches.rear_angles()
    delta = P(c * c) - (P(X) - C.scale(b)).square()
    # This is a dispatch criterion only. Neither sign nor multiplicity
    # is ever assigned by comparing the gap to a tolerance.
    resolution = ((finish - start) * partition.WRITER_WIDTH) ** 2
    if delta.lo > resolution or delta.hi < -resolution:
        return None
    Y = I(*sorted((start, finish)))
    r2 = P(X * X + a * a) + Y.square()
    if r2.lo <= profile.inner.square().hi or r2.hi >= profile.outer**2:
        return None
    # At d<=0 the radius is at most X/C < b-c, hence u>c. Else h<b,
    # d<c and u>0 make the inner circle sign sufficient on the middle.
    if (
        X >= C.lo * (b - c)
        or (C.scale(X) + S * Y).hi >= b
        or (C * Y - S.scale(X)).hi >= c
        or X * X + Y.hi**2 >= b * b + c * c
    ):
        return None
    # Admit a shortcut only if both enclosures separate and nest. A precision
    # exhaustion must send both directions of replay down the same route.
    outer = _roots(b, c, X, start, finish, reader=False)
    inner = _roots(b, c, X, start, finish, reader=True)
    if outer is None or inner is None or len(outer) != len(inner):
        return None
    if any(not x.lo <= y.lo <= y.hi <= x.hi for x, y in zip(outer, inner, strict=True)):
        return None
    return inner if reader else outer
