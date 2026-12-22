"""Literal symmetric degree bands and their directed radial shell."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, trig
from ..uru_02f3.rays import sqrt_interval


def paired_band(negative, positive):
    """Extract one closed unsigned band. Do not collapse disconnected domains."""
    lo, hi = map(Q, positive)
    if not 0 <= lo < hi <= 180 or tuple(map(Q, negative)) != (-hi, -lo):
        raise ValueError("expected one mirrored closed elbow band in degrees")
    return lo, hi


def elbow_band(q):
    record = q.physical_profile.record
    signed = record["domains"][2]
    if (record["units"] != "degrees" or signed is None or len(signed) != 2
            or record["signs"][2] != 1 or Q(record["offsets"][2]["value"]) != 0):
        raise ValueError("unsupported elbow calibration or disconnected band")
    negative, positive = ((v["value"] for v in bounds) for bounds in signed)
    return paired_band(negative, positive)


@lru_cache(maxsize=2048)
def shell(a, b, band):
    """Return directed (inner, outer) radii in the supplied length units."""
    lo, hi = band
    c_lo = I.point(Q(-1, 2)) if lo == 120 else trig(lo, True)[0]
    c_hi = I.point(Q(-1, 2)) if hi == 120 else trig(hi, True)[0]
    baseline = I.point(a * a + b * b)
    return tuple(sqrt_interval(baseline + coast.scale(2 * a * b)) for coast in (c_hi, c_lo))
