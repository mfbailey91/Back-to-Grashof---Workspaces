"""Exact cover excluding even the mixed bands for G-02-170-150-165.

The caller must first establish the monotone shoulder-height lemma by
topology_read.check_geometry.  See ARM02_FAMILY.md for the cap argument.
"""

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import root, trig
from ..uru_02f5g.reader import constants, quotient
from ..uru_02f5g.scope import ARMS
from .topology_read import require

N = I.point
CLEAR = (170, 150, 165)
# Cover the true wrist interval with simple, reproducible external endpoints.
LEFT, RIGHT = Q("0.68"), Q("1.45")


def _physical_constants(model):
    require(model.lengths == ARMS["02"] and model.half_ranges == CLEAR,
            "cap proof outside its declared physical scope")
    a, b, c = model.lengths
    _, M, _, _, h, _ = constants(model)
    require(0 < LEFT < h.lo-c < M.hi < RIGHT, "uncovered wrist radius")
    outer = M-N(c)
    peak = root(outer.square()-h.square())
    C, E = trig(10, True)
    bend, T = trig(15, True)
    p = trig(30, True)[0]*bend
    return a, b, c, h, outer, peak, C, E, p, T


def _strict_tests(bounds, s):
    a, b, c, h, R, Z, C, E, p, T = bounds
    k = a*a-b*b
    # Monotonic t. Convex cos(gamma) has one minimum at sqrt(k).
    t = I((k/s.hi-s.hi)/(2*b), (k/s.lo-s.lo)/(2*b))
    corners = [(v+k/v)/(2*a) for v in (s.lo, s.hi)]
    gamma_lo = root(N(k)).lo/a if s.lo*s.lo <= k <= s.hi*s.hi else min(corners)
    co = I(gamma_lo, max(corners))
    require(0 < co.lo <= co.hi < 1 and t.square().hi < 1, "unsupported auxiliary triangle")
    u = root(N(1)-t.square())
    si = root(N(1)-co.square())
    # beta = gamma - eta is the LOWER shoulder contact.
    sn, cs = si*C-co*E, co*C+si*E
    # P >= p, T_signed >= -T.  Use these two bounds separately.
    Bp, Bt = t*sn+u*cs, u*sn-t*cs
    if min(Bp.lo, Bt.lo, sn.lo, cs.lo) <= 0:
        return {}
    raw = s*sn+(p*Bp-T*Bt).scale(c)
    # A=tP+uT_signed <= max(t,0)+sin(15 degrees) on this cell.
    r2_max = min(R.square().hi, s.hi**2+c*c+2*c*s.hi*(max(t.hi, 0)+T.hi))
    if r2_max < h.lo*h.lo:
        return {"radius": h.lo*h.lo-r2_max}
    cap = root(N(r2_max-h.lo*h.lo))
    if raw.lo > cap.hi:
        return {"direct": raw.lo-cap.hi}
    # At fixed s, eliminate T_signed via A and cap A by the outer radius.
    # The affine lower envelope in A rises more slowly than the yaw cap.
    slope = quotient(Bt, u)
    A_outer = quotient(R.square()-s.square()-N(c*c), s.scale(2*c))
    z_outer = s*sn+(quotient(p*cs, u)+slope*A_outer).scale(c)
    if slope.hi*Z.hi < s.lo and z_outer.lo > Z.hi:
        return {"outer": z_outer.lo-Z.hi}
    return {}


def produce_cover(model):
    bounds = _physical_constants(model)
    cells = []

    def split(l, r, depth):
        tests = _strict_tests(bounds, I(l, r))
        if tests:
            cells.append([str(l), str(r), next(iter(tests))])
            return
        require(depth < 16, "unresolved clipped mixed-band height")
        mid = (l+r)/2
        split(l, mid, depth+1)
        split(mid, r, depth+1)

    split(LEFT, RIGHT, 0)
    return cells


def verify_cover(model, cells):
    """Check exact cell coverage and the proof inequalities without regenerating the partition."""
    bounds = _physical_constants(model)
    end = LEFT
    counts = {}
    margins = {}
    require(isinstance(cells, list) and 1 <= len(cells) <= 65536, "invalid cap cover")
    for l, r, method in cells:
        start, stop = Q(l), Q(r)
        require([l, r] == [str(start), str(stop)] and end == start < stop <= RIGHT,
                "hole, overlap or noncanonical cap cell")
        tests = _strict_tests(bounds, I(start, stop))
        require(method in tests and tests[method] > 0, "unsupported clipped-band claim")
        counts[method] = counts.get(method, 0)+1
        margins[method] = min(margins.get(method, tests[method]), tests[method])
        end = stop
    require(end == RIGHT, "cap cover stops before the final radius")
    floors = {key: Q(v*10**12//1, 10**12) for key, v in margins.items()}
    require(all(v > 0 for v in floors.values()), "uncertain cap margin")
    return {"cells": counts, "strict_lower_bounds": {k: str(v) for k, v in floors.items()}}



def determinant_replay(model):
    """Second derivation. Use a fresh partition in w=s² and the elbow determinant."""
    require(model.lengths == ARMS["02"] and model.half_ranges == CLEAR,
            "determinant check restricted to the registered clear profile")
    a, b, c = model.lengths
    H, K = a*a+b*b, a*a-b*b
    h = quotient(N(c), trig(13, True)[1])
    R2 = (root(N(H-a*b))-N(c)).square()
    Z = root(R2-h.square())
    C, E = trig(10, True)
    cos15, T = trig(15, True)
    P = cos15*root(N(Q(3, 4)))

    def count(w, depth):
        D = root(N((2*a*b)**2)-(w-N(H)).square())
        L = D*C-(w+N(K))*E
        J = (w+N(K))*C+D*E
        A = N(K)-w
        cp = quotient(A*L+D*J, w.scale(4*a*b))
        ct = quotient(D*L-A*J, w.scale(4*a*b))
        if min(cp.lo, ct.lo, J.lo, L.lo) > 0:
            z = L.scale(1/(2*a))+(P*cp-T*ct).scale(c)
            r2 = w.hi+c*c+c/b*(max(0, A.hi)+D.hi*T.hi)
            if z.lo > 0 and z.lo**2+h.lo**2 > min(R2.hi, r2):
                return 1
            # dz/dr² = b*ct/D for the lower height line.
            slope = quotient(ct.scale(b), D)
            outer = (L.scale(1/(2*a))+quotient(P*J, D).scale(c*b/a)
                     +slope*(R2-w-N(c*c)))
            if 2*Z.hi*slope.hi < 1 and outer.lo > Z.hi:
                return 1
        require(depth < 16, "unverified determinant subinterval")
        mid = (w.lo+w.hi)/2
        return count(I(w.lo, mid), depth+1)+count(I(mid, w.hi), depth+1)

    return count(I((h.lo-c)**2, H-a*b), 0)
