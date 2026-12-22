"""Analytical consequences of shell, yaw and exact wrist stop geometry."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root, trig
from .scope import ARMS


N=I.point


def ratio(num, den):
    if den.lo<=0:
        raise ValueError("no strictly positive denominator")
    return num*I(1/den.hi,1/den.lo)


def minmax(a,b):
    return I(max(a.lo,b.lo),max(a.hi,b.hi))


@lru_cache(maxsize=128)
def dimensions(lengths):
    a,b,c=lengths
    m=root(N(a*a+b*b)+trig(Q(175),True)[0].scale(2*a*b))
    M=root(N(a*a+b*b-a*b))
    co,si=trig(Q(13),True)
    return m,M,co,si,ratio(N(c),si)


def free_wrist(w4,w5):
    return w4==180 or w5==180


def floor(model):
    a,b,c=model.lengths
    _,w4,w5=model.half_ranges
    m,_,_,_,_=dimensions(model.lengths)
    if free_wrist(w4,w5):
        return m
    co,si=trig(180-w5,True)
    s0=root(N(a*a)-si.square().scale(b*b))-co.scale(b)
    return minmax(m,s0)


def back(s, lengths):
    a,b,_=lengths
    return ratio(N(a*a-b*b)-s.square(),s.scale(2*b))


def disjoint_shoulders(model,lo,hi):
    a,b,_=model.lengths
    shoulder=model.half_ranges[0]
    if shoulder==180:
        return True
    if lo<=0 or hi<lo:
        return False
    cos_eta=trig(180-shoulder,True)[0]
    # (s+K/s)/(2a) is convex for K>0. The maximum is on the ends.
    return max((s*s+a*a-b*b)/(2*a*s) for s in (lo,hi))<=cos_eta.lo


@lru_cache(maxsize=128)
def wrist_cover(model):
    """Uniform sufficient condition on the entire corrected elbow domain."""
    a,b,c=model.lengths
    _,w4,w5=model.half_ranges
    m,M,_,_,h0=dimensions(model.lengths)
    if free_wrist(w4,w5):
        return True,"original-full-turn-representations"
    cv,sv=trig(180-w5,True)
    threshold=trig(180-w4,True)[0]*cv
    s0=floor(model)
    low=max(s0.lo,h0.lo-c)
    if low>0 and max(back(N(low),model.lengths).hi,-back(N(M.hi),model.lengths).lo)<threshold.lo:
        return True,"projected-wrist-angle-separation"
    if model.lengths==ARMS["06"] and min(w4,w5)>=165:
        # For hypothetical simultaneous failure t>threshold, monotonic t
        # bounds s by 1.05. With r at the corrected floor, C_min(s) is
        # positive there. The derivative of C_min sqrt(1-t²) is positive.
        cut=Q(21,20)
        tcut=back(N(cut),model.lengths)
        cm=ratio((s0+N(c)).square()-N(cut*cut+c*c),N(2*c*cut))
        # C'_min= -1/c-C_min/s >= -1/c-1/s_min.
        t_low=threshold.lo
        t_prime=(1+(a*a-b*b)/(cut*cut))/(2*b)
        derivative= -(1/c+1/s0.lo)*(1-t_low*t_low)+cm.lo*t_low*t_prime
        if (tcut.hi<threshold.lo and back(N(M.hi),model.lengths).lo>=0
                and s0.hi<cut and cm.lo>0 and derivative>0):
            return True,"corrected-06-stationary-double-wrist-exclusion"
    return False,"double-wrist-exclusion-unproved"


def assessment(model,tip):
    a,b,c=model.lengths
    S,_,_=model.half_ranges
    x,y,z=tip
    r2=N(x*x+y*y+z*z)
    r=root(r2)
    m,M,co,si,h0=dimensions(model.lengths)
    lo=floor(model)
    common={"yaw":si.scale(abs(x))-co.scale(abs(y))-N(c),
            "elbow-inner":r2-(m+N(c)).square(),
            "elbow-outer":(M-N(c)).square()-r2,
            "outward-wrist":r2-(lo+N(c)).square()}
    for key,interval in common.items():
        if interval.hi<0:
            return "NO",key,common
    for key,interval in common.items():
        if interval.lo<0:
            return "OPEN","contact-"+key,common
    covered,why=wrist_cover(model)
    if not covered:
        return "OPEN",why,common
    if x>0 and trig(Q(66),True)[1].lo>b/a and 90+66<S:
        return "YES","signed-positive-shoulders+"+why,common
    if disjoint_shoulders(model,max(r.lo-c,lo.lo,h0.lo-c),min(r.hi+c,M.hi)) and (
            S==180 or free_wrist(*model.half_ranges[1:])):
        return "YES","no-simultaneous-branch-obstruction+"+why,common
    return "OPEN","negative-mixed-or-both-shoulders",common
