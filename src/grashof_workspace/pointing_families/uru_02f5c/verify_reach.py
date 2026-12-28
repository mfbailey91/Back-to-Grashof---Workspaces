"""Independent directed reader for the 02F.5C position construction and relaxation."""
from fractions import Fraction
import numpy as np

from ..uru_02f3.directions import verify_heading
from ..uru_02f3.inner_alignment import reopen_position
from .reach_geometry import (
    CIRCLE_START, FALLBACK, RADIUS_WEIGHTS, YAW_FACTORS, directed_trig, profile_scope, triples, unpack_code,
)


def down(value):
    return np.nextafter(value, -np.inf)


def up(value):
    return np.nextafter(value, np.inf)


class Bound:
    """Outward binary64 arithmetic over finite real intervals."""

    __slots__ = ("lo", "hi")

    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi

    @classmethod
    def rational(cls, value):
        number = float(value)
        compared = Fraction(number)
        lo = down(number) if compared > value else number
        hi = up(number) if compared < value else number
        return cls(lo, hi)

    def __neg__(self):
        return Bound(-self.hi, -self.lo)

    def __add__(self, other):
        return Bound(down(self.lo + other.lo), up(self.hi + other.hi))

    def __sub__(self, other):
        return self + -other

    def __mul__(self, other):
        terms = (self.lo * other.lo, self.lo * other.hi, self.hi * other.lo, self.hi * other.hi)
        return Bound(down(np.minimum.reduce(np.broadcast_arrays(*terms))),
                     up(np.maximum.reduce(np.broadcast_arrays(*terms))))

    def divide(self, other):
        # Divisions with uncertain or zero denominators never justify a proof.
        lo = np.where(other.lo > 0, other.lo, np.nan)
        hi = np.where(other.lo > 0, other.hi, np.nan)
        return self * Bound(down(1 / hi), up(1 / lo))

    def square(self):
        ab = self.abs()
        return Bound(down(ab.lo * ab.lo).clip(min=0), up(ab.hi * ab.hi))

    def abs(self):
        return Bound(np.maximum(0, np.maximum(self.lo, -self.hi)), np.maximum(self.hi, -self.lo))

    def sqrt_nonnegative(self):
        # The formulas call this only for known nonnegative exact quantities
        # or additionally gate the derivation on an independently positive lower bound.
        return Bound(np.maximum(0, down(np.sqrt(np.maximum(0, self.lo)))),
                     up(np.sqrt(np.maximum(0, self.hi))))

    def maximum(self, other):
        return Bound(np.maximum(self.lo, other.lo), np.maximum(self.hi, other.hi))

    def minimum(self, other):
        return Bound(np.minimum(self.lo, other.lo), np.minimum(self.hi, other.hi))


ZERO, ONE, TWO = (Bound.rational(Fraction(i)) for i in range(3))


def trig_bounds(angle):
    return tuple(Bound(Bound.rational(lo).lo, Bound.rational(hi).hi) for lo, hi in directed_trig(angle))


def coordinate_bounds(numerators, denominator):
    floating = triples(numerators, denominator)
    x = tuple(Bound(down(floating[:, i]), up(floating[:, i])) for i in range(3))
    return x


def shell(a, b, lower, upper):
    core = a.square() + b.square()
    twice = TWO * a * b
    small = (core + twice * trig_bounds(upper)[0]).sqrt_nonnegative()
    large = (core + twice * trig_bounds(lower)[0]).sqrt_nonnegative()
    return small, large


def definite_no(lengths, scope, points):
    """The signed yaw wedge is a union of unoriented vertical planes.

    In the best plane the orthogonal offset is delta. Any wrist at radius s
    is at least sqrt(delta^2+(rho-s)^2) away from the tip.
    """
    a, b, c = lengths
    x, y, z = points
    yaw, lower, upper = scope
    cosine, sine = trig_bounds(yaw)
    delta = (y.abs() * cosine - x.abs() * sine).maximum(ZERO)
    # Recompute the in-plane length using the planar structure. When the
    # horizontal bearing lies inside the wedge this is its full norm.
    h = (x.square() + y.square()).sqrt_nonnegative()
    edge = x.abs() * cosine + y.abs() * sine
    outside = (y.abs() * cosine - x.abs() * sine)
    projected_h = Bound(np.where(outside.hi <= 0, h.lo, edge.lo),
                        np.where(outside.lo >= 0, edge.hi, h.hi))
    rho = (projected_h.square() + z.square()).sqrt_nonnegative()
    m, M = shell(a, b, lower, upper)
    gap = (m - rho).maximum(rho - M).maximum(ZERO)
    nearest_squared = delta.square() + gap.square()
    return nearest_squared.lo > c.square().hi


def shoulder_no(lengths, yaw_scope, points):
    """Exclude a negative sheet when tilt plus elbow deviation is below 10°."""
    a, b, c = lengths
    x, _, z = points
    # x_w is strictly negative, so a real yaw in ±90° puts the wrist on
    # the negative radial sheet. The forearm-free shoulder deviation
    # is bounded by asin(b/a) + atan((|z|+c)/(-x-c)).
    horizontal = -x - c
    ratio = b.divide(a)
    cosine_gamma = (ONE - ratio.square()).sqrt_nonnegative()
    tilt = (z.abs() + c).divide(horizontal)
    cosine_10, sine_10 = trig_bounds(Fraction(10))
    # tan(10°-gamma) in a denominator-free strict comparison.
    limit = sine_10 * cosine_gamma - cosine_10 * ratio
    factor = cosine_10 * cosine_gamma + sine_10 * ratio
    return ((horizontal.lo > 0) & (ratio.hi < 1) & (limit.lo > 0)
            & ((factor * tilt).hi < limit.lo))


def independent_circle(lengths, scope, points, code, *, return_vector=False):
    a, b, c = lengths
    x, y, z = points
    max_yaw, lower, upper = scope
    yaw, weight, bend, elbow, form = unpack_code(code)
    yaw_factor = YAW_FACTORS[yaw]
    if yaw_factor is None:
        horizontal = (x.square() + y.square()).sqrt_nonnegative()
        # Both signs represent the same plane. Select the angle near zero.
        sign = np.where(x.hi < 0, -1., 1.)
        sign = Bound(sign, sign)
        cu, su = (x * sign).divide(horizontal), (y * sign).divide(horizontal)
        cy, sy = trig_bounds(max_yaw)
        yaw_ok = ((np.logical_or(x.lo > 0, x.hi < 0))
                  & ((y.abs() * cy).hi <= (x.abs() * sy).lo))
        px, py = horizontal * sign, ZERO
    else:
        cu, su = trig_bounds(max_yaw * yaw_factor)
        px, py = x * cu + y * su, y * cu - x * su
        yaw_ok = True
    dz2 = c.square() - py.square()
    delta = dz2.sqrt_nonnegative()
    rho2 = px.square() + z.square()
    rho = rho2.sqrt_nonnegative()
    inner, outer = shell(a, b, lower, upper)
    low = (rho - delta).abs().maximum(inner)
    high = (rho + delta).minimum(outer)
    scalar = Bound.rational(RADIUS_WEIGHTS[weight])
    radius = (ONE - scalar) * low + scalar * high
    rsq = radius.square()
    intersection = (rho2 + rsq - dz2).divide(TWO * rho)
    perpendicular2 = rsq - intersection.square()
    transverse = perpendicular2.sqrt_nonnegative()
    if not bend:
        transverse = -transverse
    # The orthogonal circle intersection is an exact construction. The
    # independent reader derives the forearm first and the upper arm by subtraction.
    wx = (intersection * px - transverse * z).divide(rho)
    wz = (intersection * z + transverse * px).divide(rho)
    elbow_cos = (rsq - a.square() - b.square()).divide(TWO * a * b)
    elbow_sin = (ONE - elbow_cos.square()).sqrt_nonnegative()
    if not elbow:
        elbow_sin = -elbow_sin
    projection = b + a * elbow_cos
    rot = a * elbow_sin
    cf = (wx * projection + wz * rot).divide(rsq)
    sf = (wx * rot - wz * projection).divide(rsq)
    shoulder_cos = (wx - b * cf).divide(a)
    dx = (px - wx).divide(c)
    dy = py.divide(c)
    dz = (z - wz).divide(c)
    local_x = cf * dx - sf * dz
    local_z = sf * dx + cf * dz
    cw, sw = trig_bounds(Fraction(15))
    yaw_slope = dy.square() * cw.square()
    proved = (yaw_ok & (dz2.lo > 0) & (high.lo > low.hi) & (rho.lo > 0)
              & (perpendicular2.lo > 0)
              & (elbow_cos.lo >= trig_bounds(upper)[0].hi)
              & (elbow_cos.hi <= trig_bounds(lower)[0].lo)
              & (shoulder_cos.lo >= trig_bounds(Fraction(170))[0].hi))
    if form == 0:
        proved = proved & ((local_x.lo >= 0) | (yaw_slope.lo >= (local_x.square() * sw.square()).hi))
    else:
        proved = proved & (local_x.hi < 0) & (local_z.abs().lo >= sw.hi)
    if return_vector:
        def middle(bound):
            return (bound.lo + bound.hi) / 2
        return proved, tuple(map(middle, (cu, su, shoulder_cos, cf, sf, elbow_cos, elbow_sin,
                                         local_x, dy, local_z, wx, wz)))
    return proved


def read_codes(lengths, profile, numerators, denominator, codes):
    """Reconstruct certified direct reach. Positive and negative evidence are disjoint."""
    result = np.full(len(codes), ord("O"), dtype=np.uint8)
    scope = profile_scope(profile)
    if scope is None or min(lengths) <= 0:
        if np.any((codes != 0) & (codes != FALLBACK)):
            raise ValueError("circle or position relaxation applied outside its scope")
        return result
    lengths = tuple(Bound.rational(v) for v in lengths)
    with np.errstate(divide="ignore", invalid="ignore"):
        for code in np.unique(codes):
            if code in (0, FALLBACK):
                continue
            chosen = np.flatnonzero(codes == code)
            points = coordinate_bounds(numerators[chosen], denominator)
            if code == 1:
                accepted = definite_no(lengths, scope, points)
            elif code == 2:
                accepted = shoulder_no(lengths, scope, points)
            elif code >= CIRCLE_START:
                accepted = independent_circle(lengths, scope, points, code)
            else:
                raise ValueError("unknown position method")
            if not np.all(accepted):
                i = chosen[np.flatnonzero(~accepted)[0]]
                raise ValueError(f"position certificate did not reopen: {i}, code={code}, point={numerators[i]}")
            result[chosen] = ord("Y" if code >= CIRCLE_START else "N")
    return result


def read_fallback(q, raw, record):
    if set(record) == {"ray", "heading"}:
        if verify_heading(q, record["ray"], record["heading"]) and record["heading"]["strict_status"] == "YES":
            return "Y"
    elif set(record) == {"position"}:
        result = reopen_position(raw, record["position"])
        grade = result["strict_status"]
        if grade in ("YES", "NO"):
            return grade[0]
    else:
        raise ValueError("unknown fallback provenance")
    raise ValueError("fallback does not establish the claimed exact position")


def recover_angles(lengths, profile, numerators, denominator, code):
    """Return a display representative of each independently accepted construction."""
    scope = profile_scope(profile)
    if scope is None or min(lengths) <= 0:
        raise ValueError("requested circle pose outside its admitted physical scope")
    _, _, _, _, form = unpack_code(code)
    with np.errstate(divide="ignore", invalid="ignore"):
        admitted, values = independent_circle(tuple(map(Bound.rational,lengths)),scope,
                                               coordinate_bounds(numerators,denominator),code,
                                               return_vector=True)
    if not np.all(admitted):
        raise ValueError("display pose would not reopen")
    cu, su, c2, cf, sf, ce, se, lx, ly, lz, _, _ = values
    size = len(numerators)
    def same(a):
        return np.broadcast_to(a,(size,))
    s2 = sf*ce-cf*se
    yaw = np.arctan2(same(su),same(cu))
    q2 = np.arctan2(s2,c2)
    q3 = np.arctan2(se,ce)
    sign = -1 if form else 1
    q4 = np.arctan2(sign*ly,sign*lx)
    q5 = np.arctan2(-lz,sign*np.hypot(lx,ly))
    return np.stack((yaw,q2,q3,q4,q5),axis=-1)
