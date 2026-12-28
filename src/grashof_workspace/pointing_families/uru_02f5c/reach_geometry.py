"""Exact scope and compact algebraic witness encodings for 02F.5C reach."""
from functools import lru_cache
from fractions import Fraction
import numpy as np

from ..uru_02f._predicate_math import trig

CIRCLE_START = 16
FALLBACK = 65535
YAW_FACTORS = (None, 0, 1, -1, Fraction(1, 2), Fraction(-1, 2),
               Fraction(3, 4), Fraction(-3, 4), Fraction(1, 4), Fraction(-1, 4))
RADIUS_WEIGHTS = tuple(Fraction(i, 32) for i in (16, 8, 24, 4, 28, 2, 30, 1, 31, 0, 32))
WITNESS_SCOPE = "exact-yaw-plane-circle-branch"


def pack_code(yaw, weight, bend, elbow, form):
    return CIRCLE_START + 8 * (yaw * len(RADIUS_WEIGHTS) + weight) + bend * 4 + elbow * 2 + form


def unpack_code(code):
    code, form = divmod(int(code) - CIRCLE_START, 2)
    code, elbow = divmod(code, 2)
    code, bend = divmod(code, 2)
    yaw, weight = divmod(code, len(RADIUS_WEIGHTS))
    if not 0 <= yaw < len(YAW_FACTORS):
        raise ValueError("invalid circle witness code")
    return yaw, weight, bend, elbow, form


def profile_scope(profile):
    record = profile.record
    stops = profile.source_degrees
    if (stops is None or record["signs"] != [1] * 5
            or any(Fraction(zero["value"]) != 0 for zero in record["offsets"])):
        return None
    yaw, shoulder, elbow, wrist, pitch = stops
    if (yaw is None or len(yaw) != 1 or yaw[0][0] != -yaw[0][1] or not 0 < yaw[0][1] < 90
            or shoulder != ((-170, 170),) or wrist != ((-165, 165),) or pitch != wrist
            or elbow is None or len(elbow) != 2):
        return None
    lo, hi = elbow[1]
    if not 0 < lo < hi < 180 or elbow[0] != (-hi, -lo):
        return None
    return yaw[0][1], lo, hi


@lru_cache
def directed_trig(angle):
    cosine, sine = trig(angle, True)
    return ((cosine.lo, cosine.hi), (sine.lo, sine.hi))


def triples(numerators, denominator):
    if not isinstance(denominator, int) or not 0 < denominator <= 2**53:
        raise ValueError("registered ratio denominator is outside the exact binary64 integer range")
    points = np.asarray(numerators)
    if points.ndim != 2 or points.shape[1] != 3 or not np.issubdtype(points.dtype, np.signedinteger):
        raise ValueError("signed exact x,y,z integral numerators required")
    if np.any(points > 2**53) or np.any(points < -(2**53)):
        raise ValueError("registered position exceeds exact binary64 integer range")
    return points.astype(np.float64) / denominator
