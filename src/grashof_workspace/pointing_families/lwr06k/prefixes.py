"""Nested grounded reference union for one exact shoulder-frame request."""

from fractions import Fraction as Q
from itertools import pairwise

from ..uru_02f._predicate_math import Interval, interval_projection
from ..uru_02g2 import records
from . import grounded, model

A, B = model.LENGTHS_MM
FLOOR = A*A+B*B-A*B


def partitions(levels):
    """Closed partitions of the actual signed range, with its midpoint at every level."""
    if not 1 <= levels <= 7:
        raise ValueError("the reference needs between one and seven prefix levels")
    low, high = map(Q, model.STOPS_DEG[0])
    return tuple(
        tuple(low+(high-low)*i/(2**level) for i in range(2**level+1))
        for level in range(1, levels+1)
    )


def wrist_bound(tip_mm, direction, tool_mm):
    unit = grounded.unit_direction(direction)
    wrist = tuple(Interval.point(p)-v.scale(tool_mm)
                  for p, v in zip(tip_mm, unit, strict=True))
    squared = sum((v.square() for v in wrist), start=Interval.point(0))
    plane_ratio = (squared+Interval.point(A*A-B*B)).scale(Q(1, 2*A))
    return wrist, squared, squared-plane_ratio.square()


def normal_projection_squared(wrist, low, high):
    wx, wy, _ = wrist
    return interval_projection(wy, -wx, (low, high), True).square()


def _active_windows(wrist, limit, stations):
    windows = pairwise(stations)
    return tuple((low, high) for low, high in windows
                 if normal_projection_squared(wrist, low, high).lo <= limit.hi)


def _ground_sample(oracle, point, ray, prefix, tool):
    packet = oracle(point, ray, q1_deg=prefix, tool_mm=tool)
    entry = {"q1_deg": str(prefix), "grade": packet["grade"], "reason": packet["reason"],
             "grounded_sha256": records.digest(packet)}
    if packet["grade"] == "YES":
        entry["witness"] = next(branch["lift"] for branch in packet["branches"] if branch["grade"] == "YES")
    return entry


def compare_prefixes(tip_mm, direction, *, tool_mm=118, levels=4, oracle=grounded.solve_world):
    """An exact confirmed station suffices. Exclusion needs proof over the closed prefix range."""
    tip = grounded.rational_vector(tip_mm)
    ray = grounded.rational_vector(direction)
    tool = Q(tool_mm)
    if tool < 0:
        raise ValueError("negative inline offset")
    if not any(ray):
        raise ValueError("heading must be nonzero")
    roster = partitions(levels)
    wrist, radius_sq, limit = wrist_bound(tip, ray, tool)
    if radius_sq.hi < FLOOR:
        excluded = "entire-prefix-elbow-floor"
    elif limit.hi < 0:
        excluded = "empty-elbow-circle"
    else:
        excluded = None

    samples, receipts = {}, []
    witness = None
    for stations in roster:
        if witness is not None:
            active = None
            grade, reason = "YES", "retained-prefix-witness"
        elif excluded is not None:
            active = ()
            grade, reason = "NO", excluded
        else:
            active = _active_windows(wrist, limit, stations)
            eligible = {v for window in active for v in window}
            for prefix in sorted(eligible-samples.keys(), key=lambda q: (abs(q), q)):
                sample = _ground_sample(oracle, tip, ray, prefix, tool)
                samples[prefix] = sample
                if sample["grade"] == "YES":
                    witness = sample
                    break
            if witness:
                grade, reason = "YES", "fixed-prefix-witness"
            elif not active:
                grade, reason = "NO", "all-closed-prefix-intervals-geometrically-excluded"
            else:
                grade, reason = "OPEN", "surviving-prefix-intervals"
        receipts.append({
            "grade": grade, "reason": reason, "scheduled_prefixes": len(stations),
            "evaluated_prefixes": len(samples),
            "unexcluded_windows_deg": [list(map(str, w)) for w in active] if active is not None else None,
        })

    return {
        "physical_id": model.physical_id(), "tool_mm": str(tool),
        "tip_mm": list(map(str, tip)), "direction": list(map(str, ray)),
        "grade": receipts[-1]["grade"], "reason": receipts[-1]["reason"],
        "wrist_squared_mm2": radius_sq.json(), "normal_squared_limit_mm2": limit.json(),
        "levels": receipts, "samples": list(samples.values()), "witness": witness,
        "scope": "Point and heading only. Unvisited surviving prefix intervals remain open.",
    }


def angular_annulus_bound(tip_mm, tool_mm):
    """Continuous directional measure bounded using only the necessary wrist annulus.

    Coefficients multiply pi steradians. When the projected tip is zero, or
    its full radius is rational, the surviving cosine band is exact. Other
    cases retain the trivial whole-sphere upper bound in this implementation.
    """
    tip = grounded.rational_vector(tip_mm)
    tool = Q(tool_mm)
    if tool < 0:
        raise ValueError("negative inline offset")
    spatial_sq = sum(v*v for v in tip)
    radius = grounded.square_root(Interval.point(spatial_sq))
    band = None
    if not tool or not spatial_sq:
        corrected = spatial_sq+tool*tool
        coefficient = 4 if FLOOR <= corrected <= (A+B)**2 else 0
    elif radius.lo != radius.hi:
        coefficient = 4
    else:
        center = spatial_sq+tool*tool
        denominator = 2*tool*radius.lo
        low = max(Q(-1), (center-(A+B)**2)/denominator)
        high = min(Q(1), (center-FLOOR)/denominator)
        coefficient = 2*max(Q(0), high-low)
        if low <= high:
            band = [str(low), str(high)]

    return {
        "wrist_annulus_nonexcluded_cosine_band": band,
        "continuous_unresolved_area_upper_over_pi_sr": str(coefficient),
        "continuous_excluded_area_lower_over_pi_sr": str(4-coefficient),
        "scope": "Analytical necessary wrist annulus. Sampled areas do not tighten this bound.",
    }


def strict_ideal_origin(tool_mm=118):
    """Verify the ideal strict inclusion at the origin using the wrist triangle."""
    tool = Q(tool_mm)
    if not A-B < tool < B:
        raise ValueError("the ideal origin control requires a-b < c < b")
    return {
        "tip_mm": ["0", "0", "0"], "tool_mm": str(tool),
        "fixed_prefix_full_pointing": False, "free_prefix_full_pointing": True,
        "stopped_origin_reaches_any_heading": tool*tool >= FLOOR,
        "fixed_obstruction": "The heading normal to any fixed elbow plane puts the wrist on its excluded axis.",
        "free_construction": "Pick a vertical elbow plane containing w=-c*d. The strict wrist triangle then closes.",
        "scope": "Unlimited shoulder, elbow and wrist stops for the inclusion. Stopped contrast uses only the elbow floor.",
    }
