"""The arm-06 scalar zeros and exact interpretation of their closed sides."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from . import domain
from .scope import ARMS


N=I.point


def value(model, event):
    if model.lengths!=ARMS["06"] or model.half_ranges[1]!=165:
        raise ValueError("scalar-event equation outside verified conditions")
    a,b,c=model.lengths
    S,_,W5=model.half_ranges
    if W5==180:
        raise ValueError("full wrist turn removes the strict failure patch")
    cos_deficit=trig(180-W5,True)[0]
    s0=root(N(a*a-b*b)+cos_deficit.square().scale(b*b))-cos_deficit.scale(b)
    m,_,_,_,_=domain.dimensions(model.lengths)
    if event=="wrist" and S==170:
        return s0-m
    if event in ("shoulder165","shoulder175") and W5==int(event[-3:]):
        s=domain.minmax(m,s0)
        return s.square()+N(a*a-b*b)-s.scale(2*a)*trig(180-S,True)[0]
    raise ValueError("event stop is unsupported")


def meaning(event,side):
    if event=="wrist":
        return "wrist-floor-active" if side=="below" else "elbow-floor-active"
    return "double-shoulder-nonempty-at-inner-floor" if side=="below" else "double-shoulder-empty"
