"""Exact integer exclusions over an enclosing URU shoulder and elbow domain.

These are sufficient NO tests for the Family A axes z,y,y,z,y (+x tool).
Only use for the shipped five stops or verified subsets. Parameters are
finite binary64 lengths and world-frame Cartesian coordinates taken as
exact reals. The call returns inconclusive on exhausted resources, endpoint
contact, or any other unexcluded box. It never establishes a YES.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TypeAlias

Triple: TypeAlias = tuple[float, float, float]

# Outward rational enclosures for the reviewed angle endpoints in radians,
# including rounding from authored degrees. t = tan(q2/2), e = tan(q3/2).
# tan(-67.5°) = -1 - sqrt(2), tan(60°) = sqrt(3). The bounds on tan(7.5°)
# and tan(72.5°) can be checked by the alternating sine/cosine series.
_UNIT = 10**12
_PITCH_MIN, _PITCH_MAX = -2_414_213_562_374, 1_732_050_807_569
_ELBOW_MIN, _ELBOW_MAX = 131_652_497_587, 3_171_594_802_364
# tan²(15°) = 7 - 4 sqrt(3), cos²(15°) = (2 + sqrt(3))/4.
_TAN2_LO, _COS2_HI = 71_796_769_724, 933_012_701_893


@dataclass(frozen=True, slots=True)
class BoxAudit:
    """A complete partition is mandatory for exclusion."""

    excluded: bool
    boxes: int
    distance_leaves: int
    wrist_leaves: int
    max_depth: int


def _projection_max(x: int, y: int) -> int:
    """Upper bound on x cos(yaw) + y sin(yaw) for |yaw| <= 60°."""

    if x >= 0 and 3 * x * x >= y * y:
        # The bearing itself lies in the closed sector.
        return math.isqrt(x * x + y * y) + 1
    # Otherwise the maximum lies at an endpoint.
    return (x + math.isqrt(3 * y * y) + 2) // 2


def _quadratic_sign(a: int, b: int, c: int) -> int:
    """Strict sign of a e² + 2 b e + c over the entire elbow interval."""

    lo, hi, q = _ELBOW_MIN, _ELBOW_MAX, _UNIT
    start = (a * lo + 2 * b * q) * lo + c * q * q
    end = (a * hi + 2 * b * q) * hi + c * q * q
    if start > 0 and end > 0:
        if a * lo < -b * q < a * hi and a * c <= b * b:
            return 0
        return 1
    if start < 0 and end < 0:
        if a * hi < -b * q < a * lo and a * c <= b * b:
            return 0
        return -1
    return 0


def exclude_five_stop_boxes(lengths: Triple, target: Triple, *, max_boxes: int = 8192) -> BoxAudit:
    """Exclude a target using shoulder subdivision, without wrist sampling.

    H = x cos(q1) + y sin(q1) is the signed planar projection. Use t and e
    for the half-angle tangents. In the shoulder frame the projection of p
    is (G,J) = Rot(-q2)(H,-z). The wrist-center distance squared minus c² is

      |p|² + a² + b² - c² - 2aG + 2b[(a-G)cos(q3) - J sin(q3)].

    Multiply by the positive factor (1+t²)(1+e²). The result is affine in H
    and quadratic in each tangent. A common strict sign at both H endpoints
    for all three Bernstein coefficients in t excludes the entire box. Each
    coefficient is a quadratic in e checked on the full interval, including
    any interior extremum. All calculations below use integers.
    """

    # Exact common dyadic length unit with at least 52 bits of resolution
    # relative to the largest input. Angles have their own rational unit.
    values = (*lengths, *target)
    if min(lengths) <= 0.0 or not all(map(math.isfinite, values)):
        return BoxAudit(False, 0, 0, 0, 0)
    ratios = [float(value).as_integer_ratio() for value in values]
    scale = max(1 << 52, *(den for _, den in ratios))
    a, b, c, x, y, z = [num * (scale // den) for num, den in ratios]
    rho2 = x * x + y * y
    p2 = rho2 + z * z
    # A 1e-12 radian extension also covers the authored-to-binary64
    # conversion of the yaw interval by |dH/dq1| <= |x|+|y|.
    yaw_pad = (abs(x) + abs(y) + _UNIT - 1) // _UNIT
    low = -_projection_max(-x, y) - yaw_pad
    high = _projection_max(x, y) + yaw_pad
    boxes = distance = wrist = depth = 0
    stack = [(low, high, _PITCH_MIN, _PITCH_MAX, 0)]
    while stack and boxes < max_boxes:
        h0, h1, t0, t1, level = stack.pop()
        boxes += 1
        depth = max(depth, level)
        v2_lo = max(0, rho2 - max(h0 * h0, h1 * h1))
        v2_hi = rho2 - (0 if h0 <= 0 <= h1 else min(h0 * h0, h1 * h1))
        # For every admissible direction (u,v,w) in the forearm frame,
        # c² v² = x²+y²-H². Reject if even its minimum exceeds c².
        if v2_lo > c * c:
            distance += 1
            continue
        positive = negative = forbidden = True
        for l, r in ((t0, t0), (t0, t1), (t1, t1)):
            # Bernstein coefficient of the denominator, cosine numerator
            # and sine numerator respectively after clearing t denominators.
            d = _UNIT * _UNIT + l * r
            co = _UNIT * _UNIT - l * r
            si = _UNIT * (l + r)
            for h in (h0, h1):
                g, j = co * h - si * z, -si * h - co * z
                base = (p2 + a * a + b * b - c * c) * d - 2 * a * g
                shift = 2 * b * (a * d - g)
                sign = _quadratic_sign(base - shift, -2 * b * j, base + shift)
                positive &= sign > 0
                negative &= sign < 0
                # The axial tool component follows from the elbow distance.
                # -cu = (b²+c²-|p-A|²)/(2b). If the denominator Bernstein
                # coefficients are positive, the ratio lies in the convex
                # hull of their coefficient ratios. For u<0 both wrist
                # sheets fail if v²<u²tan²15° and u²+v²>cos²15°.
                num, den = (b * b + c * c - p2 - a * a) * d + 2 * a * g, 2 * b * d
                if forbidden:
                    forbidden = (
                        num > 0
                        and den > 0
                        and v2_hi * den * den * _UNIT < num * num * _TAN2_LO
                        and (v2_lo * den * den + num * num) * _UNIT > c * c * den * den * _COS2_HI
                    )
        if positive or negative:
            distance += 1
            continue
        if forbidden:
            wrist += 1
            continue
        if t1 - t0 <= 1 and h1 - h0 <= 1:
            return BoxAudit(False, boxes, distance, wrist, depth)
        # Split in the coordinate with the larger approximate spatial span.
        # Both child boxes include the common boundary.
        if h1 - h0 > 1 and (t1 - t0 <= 1 or (h1 - h0) * _UNIT > (t1 - t0) * a):
            mid = (h0 + h1) // 2
            stack.extend(((h0, mid, t0, t1, level + 1), (mid, h1, t0, t1, level + 1)))
        else:
            mid = (t0 + t1) // 2
            stack.extend(((h0, h1, t0, mid, level + 1), (h0, h1, mid, t1, level + 1)))
    return BoxAudit(not stack, boxes, distance, wrist, depth)
