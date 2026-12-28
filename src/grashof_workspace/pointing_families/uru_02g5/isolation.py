"""Directed Bernstein isolation on finite rational segment parameters."""

from dataclasses import dataclass
from fractions import Fraction as Q
from math import comb

from ..uru_02f._predicate_math import Interval as I
from .patches import clipped_sqrt

P = I.point
MAX_BOXES = 8192
MAX_DEPTH = 115


@dataclass(frozen=True)
class Root:
    event: str
    lo: Q
    hi: Q
    unique: bool
    reason: str | None = None


def plus(a, b):
    return tuple((a[i] if i < len(a) else P(0)) + (b[i] if i < len(b) else P(0))
                 for i in range(max(len(a), len(b))))


def scale(poly, val):
    val = val if isinstance(val, I) else P(val)
    return tuple(coef*val for coef in poly)


def product(a, b):
    coeffs = [P(0)]*(len(a)+len(b)-1)
    for i, aa in enumerate(a):
        for j, bb in enumerate(b):
            coeffs[i+j] += aa*bb
    return tuple(coeffs)


def horner(poly, value):
    acc = P(0)
    for c in reversed(poly):
        acc = acc*value + c
    return acc


def trimmed(poly):
    while len(poly)>1 and poly[-1] == P(0):
        poly = poly[:-1]
    return poly


def sign(value):
    return 1 if value.lo > 0 else -1 if value.hi < 0 else 0


def coefficients(poly, lo, hi):
    """Convert a polynomial to Bernstein coordinates on the requested slab."""
    n = len(poly)-1
    power = [P(0)]*(n+1)
    span = hi-lo
    for k, c in enumerate(poly):
        for j in range(k+1):
            power[j] += c.scale(comb(k,j)*lo**(k-j)*span**j)
    bernstein = []
    for i in range(n+1):
        value = P(0)
        for j in range(i+1):
            value += power[j].scale(Q(comb(i,j),comb(n,j)))
        bernstein.append(value)
    return tuple(bernstein)


def half(coeffs):
    left, right = [], []
    row = coeffs
    while row:
        left.append(row[0])
        right.append(row[-1])
        row = tuple((a+b).scale(Q(1,2)) for a,b in zip(row,row[1:]))
    return tuple(left), tuple(reversed(right))


def reciprocal(value):
    if value.lo <= 0 <= value.hi:
        raise ValueError("uncertain polynomial denominator")
    return I(1/value.hi, 1/value.lo)


def small_degree(event, poly, start, finish):
    if len(poly) == 1:
        # A coincident polynomial has no isolated event. Interval
        # constants that enclose zero can represent either side.
        if poly[0] == P(0) or sign(poly[0]):
            return []
        return [Root(event,start,finish,False,"unresolved constant sign")]
    if not sign(poly[-1]):
        return None
    if len(poly) == 2:
        values = [-poly[0]*reciprocal(poly[1])]
    elif len(poly) == 3:
        c, b, a = poly
        discriminant = b.square()-(a*c).scale(4)
        if discriminant.hi < 0:
            return []
        if discriminant.lo < 0 or discriminant.lo == 0 < discriminant.hi:
            return None
        span = clipped_sqrt(discriminant)
        mul = reciprocal(a.scale(2))
        if discriminant == P(0):
            values = [(-b)*mul]
        else:
            values = [(-b-span)*mul, (-b+span)*mul]
    else:
        return None
    accepted = []
    for value in values:
        if value.hi < start or value.lo > finish:
            continue
        if start <= value.lo <= value.hi <= finish:
            accepted.append(Root(event,value.lo,value.hi,True))
        else:
            # A narrow algebraic interval still crossing a requested bound
            # needs a domain proof. Bernstein isolation checks endpoints.
            return None
    if len(accepted)==2 and max(a.lo for a in accepted) <= min(a.hi for a in accepted):
        return None
    return accepted


def isolate(event, poly, left, right, width, budget=MAX_BOXES):
    poly = trimmed(poly)
    small = small_degree(event, poly, left, right)
    if small is not None:
        return small, 1
    pending = [(left, right, coefficients(poly,left,right), 0)]
    found = []
    work = 0
    while pending and work<budget:
        lo,hi,curve,depth = pending.pop()
        work += 1
        if all(x.lo > 0 for x in curve) or all(x.hi < 0 for x in curve):
            continue
        diffs = tuple(b-a for a,b in zip(curve,curve[1:]))
        monotone = all(x.lo>0 for x in diffs) or all(x.hi<0 for x in diffs)
        low,high = sign(curve[0]),sign(curve[-1])
        if monotone:
            if low==high and low:
                continue
            if curve[0] == P(0):
                found.append(Root(event,lo,lo,True))
                continue
            if curve[-1] == P(0):
                found.append(Root(event,hi,hi,True))
                continue
            if low*high < 0 and hi-lo <= width:
                found.append(Root(event,lo,hi,True))
                continue
        if depth>=MAX_DEPTH:
            found.append(Root(event,lo,hi,False,"unseparated polynomial root"))
            continue
        # For roots with a repeated contact, retain unresolved if monotonic
        # isolation cannot close. If possible signs remain in only a few
        # cells near a valid exact event, keep the smallest actual cell.
        a,b = half(curve)
        mid = (lo+hi)/2
        pending.extend(((mid,hi,b,depth+1),(lo,mid,a,depth+1)))
    found.extend(Root(event,lo,hi,False,"root-box budget") for lo,hi,_,_ in pending)
    return sorted(set(found), key=lambda v:(v.lo,v.hi,v.event)),work
