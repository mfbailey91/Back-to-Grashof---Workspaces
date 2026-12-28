"""Recognize the exact calibrated source domains for the ordered-link theorem."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f1.strict_math import ExactStops


@dataclass(frozen=True, slots=True)
class Domain:
    ordered: tuple[Q, Q, Q]
    alpha: Q
    elbow_band: tuple[Q, Q]
    elbows: tuple[int, ...]
    shoulder: Q
    wrist_yaw: Q
    wrist_pitch: Q

    @property
    def free_axes(self):
        return self.shoulder == self.wrist_yaw == self.wrist_pitch == 180


def _centered(domain):
    """Return the centered travel radius modulo a single literal closed lift."""
    if domain is None:
        return Q(180)
    if len(domain) != 1:
        return None
    low, high = domain[0]
    middle = (low+high)/2
    radius=(high-low)/2
    return radius if middle % 360 == 0 and radius<=180 else None


@lru_cache(maxsize=1024)
def _recognize(ordered, source):
    yaw, shoulder, elbow, wrist_yaw, wrist_pitch = source
    if elbow is None or yaw is None:
        return None
    alpha = _centered(yaw)
    shoulder, wrist_yaw, wrist_pitch = map(_centered,(shoulder,wrist_yaw,wrist_pitch))
    if (alpha is None or not 0<alpha<90 or shoulder is None or shoulder<=0
            or wrist_yaw is None or wrist_pitch is None
            or min(wrist_yaw,wrist_pitch)<90):
        return None
    signs = {}
    for low, high in elbow:
        turn = ((low+180)//360)*360
        start,end = low-turn,high-turn
        if -180<start<end<0:
            sign,band = -1,(-end,-start)
        elif 0<start<end<180:
            sign,band = 1,(start,end)
        else:
            return None
        if sign in signs:
            return None
        signs[sign]=band
    if len(set(signs.values()))!=1:
        return None
    result=Domain(ordered,alpha,next(iter(signs.values())),tuple(sorted(signs)),
                  shoulder,wrist_yaw,wrist_pitch)
    return result if result.free_axes or set(signs)=={-1,1} else None


def prepare(q):
    """Return a normalized, ordered theorem domain and its dimensional scale."""
    lengths=q.query.exact_lengths
    stops=ExactStops.read(q)
    if min(lengths)<=0 or not stops.angle_degrees:
        return None,Q(0)
    scale=lengths[0]+lengths[1]
    return _recognize(tuple(v/scale for v in lengths),stops.source),scale
