"""Point/heading decisions on the fixed-prefix slice of the admitted KUKA arm."""

from fractions import Fraction as Q
from math import isqrt

import numpy as np

from ..uru_02f._predicate_math import Interval, root, trig
from . import mdh, model
from .lifts import lifts

A, B = model.LENGTHS_MM
FLOOR_SQUARED = A*A+B*B-A*B
_WRIST_COSINE, _ = trig(Q(130), True)


def rational_vector(values):
    vector = tuple(Q(value) for value in values)
    if len(vector) != 3:
        raise ValueError("a Cartesian vector requires three components")
    return vector


def heading(values):
    """Return a scale-invariant rational ray and an enclosure of its norm."""
    vector = rational_vector(values)
    anchor = next((abs(value) for value in vector if value), None)
    if anchor is None:
        raise ValueError("heading must be nonzero")
    ray = tuple(value/anchor for value in vector)
    return ray, square_root(Interval.point(sum(value*value for value in ray)))


def square_root(value):
    # Preserve rational roots exactly, including those off the dyadic grid.
    if value.lo == value.hi and value.lo >= 0:
        numerator = isqrt(value.lo.numerator)
        denominator = isqrt(value.lo.denominator)
        if (numerator*numerator, denominator*denominator) == (
            value.lo.numerator, value.lo.denominator
        ):
            return Interval.point(Q(numerator, denominator))
    return root(value)


def divide(numerator, denominator):
    if denominator.lo <= 0 <= denominator.hi:
        raise ValueError("interval denominator contains zero")
    return numerator*Interval(1/denominator.hi, 1/denominator.lo)


def midpoint(value):
    return float((value.lo+value.hi)/2)


def dot(left, right):
    return sum((x*y for x, y in zip(left, right, strict=True)), start=Interval.point(0))


def _branch(sign, wx, wz, radius_sq, k, disc, wrist, direction, radius3_sq, rotation, prefix, c):
    cross = square_root(disc).scale(sign)
    ex = divide(k*wx-cross*wz, radius_sq)
    ez = divide(k*wz+cross*wx, radius_sq)
    elbow = (ex, Interval.point(0), ez)
    forearm = tuple((w-e).scale(Q(1, B)) for w, e in zip(wrist, elbow, strict=True))
    wrist_cosine = dot(forearm, direction)
    shoulder_margin = ez+Interval.point(Q(A, 2))
    wrist_margin = wrist_cosine-_WRIST_COSINE
    point = [midpoint(value) for value in elbow]
    row = {
        "sign": sign,
        "elbow_local_mm": point,
        "proof": {"shoulder_mm": shoulder_margin.json(), "wrist_cosine": wrist_margin.json()},
        "lift": None,
    }
    if shoulder_margin.hi < 0:
        return dict(row, grade="NO", reason="shoulder-stop")
    if wrist_margin.hi < 0:
        return dict(row, grade="NO", reason="wrist-cone")
    if shoulder_margin.lo < 0 or wrist_margin.lo < 0:
        return dict(row, grade="OPEN", reason="stop-contact-unresolved")
    exact = []
    if shoulder_margin.lo == shoulder_margin.hi == 0:
        exact.append("shoulder-contact")
    if radius3_sq.lo == radius3_sq.hi == FLOOR_SQUARED:
        exact.append("elbow-contact")
    if radius3_sq.lo == radius3_sq.hi == (A+B)**2:
        exact.append("elbow-zero")
    if wrist_cosine.lo == wrist_cosine.hi == 1:
        exact.append("wrist-zero")
    lift = lifts(
        prefix, rotation@point, rotation@np.array(tuple(map(midpoint, wrist))),
        rotation@np.array(tuple(map(midpoint, direction))), tool_mm=c, certified=tuple(exact),
    )
    if lift["status"] != "YES":
        return dict(row, grade="OPEN", reason="physical-lift-unresolved", lift=lift)
    return dict(row, grade="YES", reason="physical-lift", lift=lift)


def unit_direction(direction):
    ray, length = heading(direction)
    return tuple(divide(Interval.point(v), length) for v in ray)


def _solve_local_intervals(tip, unit, prefix, c):
    wrist = tuple(p-v.scale(c) for p, v in zip(tip, unit, strict=True))
    wx, wy, wz = wrist
    planar_sq = wx.square()+wz.square()
    spatial_sq = planar_sq+wy.square()
    k = (spatial_sq+Interval.point(A*A-B*B)).scale(Q(1, 2))
    disc = planar_sq.scale(A*A)-k.square()
    proof = {"projection_squared_mm2": planar_sq.json(), "wrist_squared_mm2": spatial_sq.json(),
             "circle_discriminant_mm4": disc.json()}
    result = {"branches": [], "proof": proof}
    if planar_sq.hi == 0:
        # k is strictly positive because a > b. The whole arc cannot survive.
        return dict(result, grade="NO", reason="empty-projected-axis")
    if spatial_sq.hi < FLOOR_SQUARED:
        return dict(result, grade="NO", reason="elbow-floor")
    if disc.hi < 0:
        return dict(result, grade="NO", reason="circle-disjoint")
    if planar_sq.lo <= 0 or disc.lo < 0 or spatial_sq.lo < FLOOR_SQUARED:
        return dict(result, grade="OPEN", reason="intersection-or-elbow-contact-unresolved")
    rotation = mdh.rotation_z(float(prefix))
    signs = (0,) if disc.hi == 0 else (-1, 1)
    if disc.lo == 0 and disc.hi > 0:
        return dict(result, grade="OPEN", reason="circle-contact-unresolved")
    rows = [
        _branch(sign, wx, wz, planar_sq, k, disc, wrist, unit, spatial_sq, rotation, float(prefix), float(c))
        for sign in signs
    ]
    if any(row["grade"] == "YES" for row in rows):
        grade, reason = "YES", "witnessed-elbow"
    elif all(row["grade"] == "NO" for row in rows):
        grade, reason = "NO", "all-elbows-excluded"
    else:
        grade, reason = "OPEN", "elbow-alternatives-unresolved"
    return dict(result, grade=grade, reason=reason, branches=rows)


def _settings(q1_deg, tool_mm):
    prefix, tool = Q(q1_deg), Q(tool_mm)
    low, high = model.STOPS_DEG[0]
    if not low <= prefix <= high:
        raise ValueError("fixed J1 is outside its closed travel")
    if tool < 0:
        raise ValueError("negative inline offset")
    return prefix, tool


def solve(tip_mm, direction, *, q1_deg=0, tool_mm=118):
    """Evaluate a normalized heading at a prefix-local tip.

    Frame coordinates are specified before the immutable Rz(q1) rotation.
    Proof intervals apply in that frame. Returned physical joints are world
    shoulder motor positions with the literal signed prefix.
    """
    prefix, tool = _settings(q1_deg, tool_mm)
    local_tip = tuple(map(Interval.point, rational_vector(tip_mm)))
    return _solve_local_intervals(local_tip, unit_direction(direction), prefix, tool)


def solve_world(tip_mm, direction, *, q1_deg=0, tool_mm=118):
    """Evaluate the same exact world-frame request at a selected signed prefix."""
    prefix, tool = _settings(q1_deg, tool_mm)
    cosine, sine = trig(prefix, True)

    def inverse_rotate(vector):
        x, y, z = vector
        return cosine*x+sine*y, cosine*y-sine*x, z

    world_tip = tuple(map(Interval.point, rational_vector(tip_mm)))
    local_tip = inverse_rotate(world_tip)
    local_unit = inverse_rotate(unit_direction(direction))
    return _solve_local_intervals(local_tip, local_unit, prefix, tool)
