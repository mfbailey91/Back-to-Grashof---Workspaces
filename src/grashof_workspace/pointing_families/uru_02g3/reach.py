"""RL only. Directed box tests for Typical90 and Narrow positional reach.

See docs/pointing_program/02g3/REACH.md for the collinear-shell argument.
The floating vector operations here always propagate outward bounds.
"""

from dataclasses import dataclass
from fractions import Fraction as Q

import numpy as np

from ..uru_02f._predicate_math import Interval, root, trig
from ..uru_02f5c.verify_reach import TWO, ZERO, Bound, trig_bounds
from ..uru_02f5e import narrow, typical_verify
from ..uru_02f5e.registry import physical_id

P = Interval.point
B = Bound.rational
YES, NO, OPEN = 1, -1, 0
LABEL = {YES: "YES", NO: "NO", OPEN: "OPEN"}


def _narrow_guards(lengths):
    a, b, c = lengths
    if not a >= b > 0 or c <= 0:
        raise ValueError("ordered positive lengths required")
    m = root(P((a - b) ** 2) + (P(1) + trig(Q(175), True)[0]).scale(2 * a * b))
    M = root(P(a * a + b * b - a * b))
    # cos(gamma) is convex and the signed forearm projection increases in s.
    # Check the interval endpoints with rational outward enclosures.
    K = a * a - b * b
    g = max((s + K / s) / (2 * a) for s in (m.lo, M.hi))

    # Prefer s=rho+D. In that case X=-(D/c)u(s) so large negative u
    # points FORWARD. The second endpoint is needed only when rho+D>M.
    def u(s):
        return (s - K / s) / (2 * b)

    switch_floor = max(m.lo, M.lo - 2 * c)
    worst_backward = max(Q(0), u(M.hi), -u(switch_floor))
    return {
        "wrist_min": m.json(),
        "wrist_max": M.json(),
        "thickness_slack": str(M.lo - m.hi - 2 * c),
        "shoulder_cosine_slack": str(trig(Q(10), True)[0].lo - g),
        "wrist_projection_slack": str(trig(Q(15), True)[0].lo ** 2 - worst_backward),
        "near_endpoint_floor": str(switch_floor),
        "former_absolute_margin": str(trig(Q(15), True)[0].lo ** 2 - max(abs(u(m.lo)), abs(u(M.hi)))),
    }


@dataclass(frozen=True)
class Chart:
    identity: str
    variant: str
    lengths: tuple
    shell_exact: bool

    @classmethod
    def bind(cls, physical):
        lengths = tuple(map(Q, physical["abc"]))
        if narrow.describe(physical) is not None:
            checks = _narrow_guards(lengths)
            exact = all(Q(v) > 0 for k, v in checks.items() if k.endswith("_slack"))
            return cls(physical_id(physical), "narrow", lengths, exact)
        if typical_verify.good_scope(physical) is None:
            raise ValueError("out of calibrated scope for positional reach")
        return cls(physical_id(physical), "typical90", lengths, False)

    def guards(self):
        return _narrow_guards(self.lengths) if self.variant == "narrow" else {}

    def classify(self, xyz):
        if len(xyz) != 3 or any(
            np.any(~np.isfinite(t.lo) | ~np.isfinite(t.hi) | (t.lo > t.hi)) for t in xyz
        ):
            raise ValueError("expected three ordered finite coordinate intervals")
        a, b, c = map(B, self.lengths)
        tests = (
            _narrow(self.shell_exact, a, b, c, *xyz)
            if self.variant == "narrow"
            else _typical(a, b, c, *xyz)
        )
        proved, excluded = tests
        if np.any(proved & excluded):
            raise ValueError("opposing RL cell certificates")
        return np.where(proved, YES, np.where(excluded, NO, OPEN)).astype(np.int8)

    def point(self, tip):
        return LABEL[int(self.classify(tuple(B(Q(t)) for t in tip)))]


def _narrow(exact, a, b, c, x, y, z):
    ca, sa = trig_bounds(Q(13))
    m = (a.square() + b.square() + TWO * a * b * trig_bounds(Q(175))[0]).sqrt_nonnegative()
    M = (a.square() + b.square() - a * b).sqrt_nonnegative()
    normal = (y.abs() * ca - x.abs() * sa).maximum(ZERO)
    r2 = x.square() + y.square() + z.square()
    rho = (r2 - normal.square()).sqrt_nonnegative()
    gap = (m - rho).maximum(rho - M).maximum(ZERO)
    cost = gap.square() + normal.square()
    out = cost.lo > c.square().hi
    inside = cost.hi <= c.square().lo
    if exact:
        return inside, out

    # Nearest signed plane, fixed terminal length. Pick the greatest
    # intersection radius up to the elbow limit on the planar tip circle.
    disk = (c.square() - normal.square()).sqrt_nonnegative()
    low = (rho - disk).abs().maximum(m)
    s = (rho + disk).minimum(M)
    circle = (normal.hi <= c.lo) & (low.hi <= s.lo)
    with np.errstate(invalid="ignore", divide="ignore"):
        cg = (s.square() + a.square() - b.square()).divide(TWO * a * s)
        forearm = (s.square() + b.square() - a.square()).divide(TWO * b * s)
        heading = (r2 - s.square() - c.square()).divide(TWO * c * s)
    # At s=rho+disk the wrist is collinear with the projected tip.
    # Its elevation alone may place the midpoint of the two shoulders
    # outside the open 20-degree forbidden arc.
    ca10, sa10 = trig_bounds(Q(10))
    elevated = (rho.lo > 0) & ((rho + disk).hi <= M.lo) & (z.abs().lo > (rho * sa10).hi)
    shoulder = (cg.hi < ca10.lo) | elevated
    lateral = normal.lo >= (c * trig_bounds(Q(15))[1]).hi
    # Two unit vectors separated from the same wrist radius by angles in
    # [0,pi/2] have nonnegative dot product if cos²(A)+cos²(B) >= 1.
    forward = (forearm.lo >= 0) & (heading.lo >= 0) & ((forearm.square() + heading.square()).lo >= 1)
    return circle & shoulder & (lateral | forward), out


def _typical(a, b, c, x, y, z):
    """Interval extension of the six-feature meridian distance predicate."""
    y, z = y.abs(), z.abs()
    co, si = trig_bounds(Q(10))
    m = (a.square() + b.square() - a * b * TWO.sqrt_nonnegative()).sqrt_nonnegative()
    u = b.divide(TWO.sqrt_nonnegative())
    v = a - u
    h2 = x.square() + y.square()
    r2 = h2 + z.square()
    h, r = h2.sqrt_nonnegative(), r2.sqrt_nonnegative()
    polar = (h2 + (z - a).square()).sqrt_nonnegative()
    side = (-si * x - co * y).maximum(ZERO)
    projected = (r2 - side.square()).sqrt_nonnegative()
    radial = (m - projected).maximum(projected - (a + b)).maximum(ZERO)
    axial = (m - z).maximum(z - (a + b)).maximum(ZERO)
    # A feature is admissible if ALL its residuals are nonnegative.
    features = (
        (c.square() - side.square() - radial.square(),),
        (r - m, b - polar),
        (c.square() - (h - u).square() - (z - v).square(),),
        (c.square() - h2 - axial.square(),),
        (m * z - v * r, c - (r - m).abs()),
        (b * (z - a) + u * polar, c - (polar - b).abs()),
    )
    yes = np.logical_or.reduce([np.logical_and.reduce([q.lo >= 0 for q in f]) for f in features])
    no = np.logical_and.reduce([np.logical_or.reduce([q.hi < 0 for q in f]) for f in features])
    return yes, no
