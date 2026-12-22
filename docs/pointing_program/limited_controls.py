"""Standalone checks for chapters 02 and 04. Run with python limited_controls.py.

Inputs are source-frame XYZ, positive a,b, nonnegative c and closed angle
intervals in unwrapped radians. Only the named joints are limited. A false
'full' result can mean either PARTIAL or NONE. This is a numerical prototype,
not an interval verifier. Use ordinary model scales and angles.
"""

import unittest
from fractions import Fraction
from math import (
    asin,
    atan2,
    ceil,
    cos,
    floor,
    hypot,
    isfinite,
    pi,
    radians,
    remainder,
    sin,
    sqrt,
    tau,
)

import numpy as np

EPS = 2e-14  # roundoff allowance for normalized lengths and angles


def check(lengths, p):
    a, b, c = lengths
    if len(p) != 3 or not all(map(isfinite, (*lengths, *p))) or min(a, b) <= 0 or c < 0:
        raise ValueError("invalid geometry")


def interval(bounds):
    low, high = bounds
    if not isfinite(low) or not isfinite(high) or low > high:
        raise ValueError("expected a closed, ordered, lifted interval")
    return low, high


def cosine_range(bounds):
    low, high = interval(bounds)
    values = [cos(low), cos(high)]
    if ceil(low / tau) <= floor(high / tau):
        values.append(1.0)
    if ceil((low - pi) / tau) <= floor((high - pi) / tau):
        values.append(-1.0)
    return min(values), max(values)


def a_full(lengths, p, yaw, elbow):
    """URU full sphere with physical q1 and q3 limits."""
    check(lengths, p)
    lo, hi = interval(yaw)
    a, b, c = lengths
    x, y, _ = p
    rho, r = hypot(*p), hypot(x, y)
    scale = max(a, b, c, rho)
    # Evaluate radial bounds with half-angle factors near the folded elbow.
    qlo, qhi = interval(elbow)
    radii = [hypot(a - b, 2 * sqrt(a * b) * cos(q / 2)) for q in elbow]
    if ceil(qlo / tau) <= floor(qhi / tau):
        radii.append(a + b)
    if ceil((qlo - pi) / tau) <= floor((qhi - pi) / tau):
        radii.append(abs(a - b))
    if abs(rho - c) < min(radii) - EPS * scale or rho + c > max(radii) + EPS * scale:
        return False
    if hi - lo >= pi or r == c == 0:
        return True
    if r <= c:  # at least an open semicircle of bearings
        return False
    distance = abs(remainder(atan2(y, x) - (hi + lo) / 2, pi))
    return distance + asin(c / r) <= (hi - lo) / 2 + EPS


def b_ideal_full(lengths, p):
    """RUU piecewise rule from chapter 03, preserving the isolated inner ring."""
    check(lengths, p)
    # Use exact rational arithmetic on decimal inputs for both branches.
    a, b, c, x, y, z = (Fraction(str(v)) for v in (*lengths, *p))
    r2 = x * x + y * y
    if r2 < c * c:
        return z == 0 and b * b == a * a + c * c - r2 and r2 <= a * a
    # D_minus <= b-c and D_plus >= b+c become two lower bounds on 2*a*r.
    k = r2 + a * a + z * z
    bound = max(0, k - (b - c) ** 2, (b + c) ** 2 - k)
    return b >= c and bound**2 <= 4 * a * a * r2


def b_full(lengths, p, pitch):
    """RUU full sphere with physical q3 limits."""
    lo, hi = interval(pitch)
    if not b_ideal_full(lengths, p):
        return False
    _, b, c = lengths
    smin, smax = cosine_range((lo - pi / 2, hi - pi / 2))
    tol = EPS * max(b, c)
    return -b * smax + c - tol <= p[2] <= -b * smin - c + tol


def degrees(*bounds):
    return tuple(map(radians, bounds))


class Controls(unittest.TestCase):
    def test_uru_same_radius(self):
        for target, expected in [((1, 0, 0), True), ((-1, 0, 0), True), ((0, 1, 0), False)]:
            self.assertEqual(
                a_full((1, 1, 0.25), target, degrees(-15, 15), degrees(80, 140)), expected
            )
        self.assertFalse(a_full((1, 1, 0.25), (1, 0, 0), degrees(-14, 14), degrees(80, 140)))
        self.assertTrue(a_full((1, 1, 0.25), (1, 0, 0), degrees(345, 375), degrees(80, 140)))
        self.assertFalse(a_full((1, 1, 0.25), (1, 0, 0), degrees(-15, 15), degrees(80, 120)))

    def test_uru_contacts(self):
        self.assertTrue(a_full((1, 1, 0), (0, 0, 0), (0, 0), (pi, pi)))
        self.assertTrue(a_full((1, 1, 0), (0, 0, 2), (1, 1), (-0.1, 0.1)))
        self.assertFalse(a_full((1, 1, 1), (1, 0, 0), (0, pi - 0.01), (0, pi)))
        self.assertTrue(a_full((1, 1, 1), (1, 0, 0), (0, pi), (0, pi)))
        self.assertRaises(ValueError, a_full, (1, 1, 1), (0, 0, 0), (1, -1), (0, pi))

    def test_ruu_height(self):
        for width, expected in [(radians(10), False), (asin(0.2), True), (radians(12), True)]:
            self.assertEqual(b_full((0.5, 1, 0.2), (0.8, 0, 0), (-width, width)), expected)
        self.assertFalse(b_full((0.5, 1, 0.2), (0.8, 0, 0), degrees(0, 90)))
        self.assertTrue(b_full((0.5, 1, 0.2), (0.8, 0, 0), degrees(90, 270)))

    def test_ruu_isolated_rings(self):
        for r in (1, 7):
            self.assertTrue(b_full((5, 7, 5), (r, 0, 0), (-pi, pi)))
            for dr in (-1e-8, 1e-8):
                self.assertFalse(b_full((5, 7, 5), (r + dr, 0, 0), (-pi, pi)))
        self.assertFalse(b_full((5, 7, 5), (1, 0, 1e-12), (-pi, pi)))

    def test_alternate_uru_and_uur_witnesses(self):
        # Directly multiply the five physical rotations and same-frame offsets.
        for axes, slots, c, poses, target, heading, stops in [
            (
                "zyyzy",
                (1, 2, 4),
                0.25,
                [(0, -60, 120, 0, -60), (0, -60, 120, 180, -120)],
                (1.25, 0, 0),
                (1, 0, 0),
                {3: (170, 190), 4: (-130, -110)},
            ),
            (
                "zyzyy",
                (1, 3, 4),
                0.5,
                [(0, 150, 0, -120, 60), (0, 30, 0, 120, -60)],
                (0, 0, -1.5),
                (0, 0, -1),
                {4: (-65, -55)},
            ),
        ]:
            for q, accepted in zip(poses, [False, True]):
                frame, p = np.eye(3), np.zeros(3)
                offsets = dict(zip(slots, (1, 1, c)))
                for i, (axis, t) in enumerate(zip(axes, degrees(*q))):
                    u, v = cos(t), sin(t)
                    frame = frame @ np.array(
                        [[u, -v, 0], [v, u, 0], [0, 0, 1]]
                        if axis == "z"
                        else [[u, 0, v], [0, 1, 0], [-v, 0, u]]
                    )
                    p += offsets.get(i, 0) * frame[:, 0]
                np.testing.assert_allclose(p, target, atol=1e-14, rtol=0)
                np.testing.assert_allclose(frame[:, 0], heading, atol=1e-14, rtol=0)
                self.assertEqual(all(lo <= q[i] <= hi for i, (lo, hi) in stops.items()), accepted)


if __name__ == "__main__":
    unittest.main(verbosity=2)
