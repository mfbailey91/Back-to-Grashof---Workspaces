"""Independent domain reading using chord lengths and conjugate roots."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from .scope import ARMS


N=I.point


def quotient(X,Y):
    if Y.lo<=0:
        raise ValueError("unproved denominator")
    return X*I(1/Y.hi,1/Y.lo)


def constants(model):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    fold=trig(Q(175,2),True)[0]
    lower=root(N((a-b)**2)+fold.square().scale(4*a*b))
    upper=root(N((a-b)**2+a*b))
    sine77,cosine77=trig(Q(77),True)
    yaw_min=quotient(N(c),sine77)
    if 180 in (U,V):
        needed=lower
    else:
        projected=trig(180-V,True)[0].scale(b)
        x=quotient(N(a*a-b*b),root(N(a*a-b*b)+projected.square())+projected)
        needed=I(max(x.lo,lower.lo),max(x.hi,lower.hi))
    return lower,upper,sine77,cosine77,yaw_min,needed


def prove(model,tip,grade,reason):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    x,y,z=tip
    r2=N(x*x+y*y+z*z)
    r=root(r2)
    m,M,sy,cy,h0,required=constants(model)
    checks={"yaw":sy.scale(abs(x))-cy.scale(abs(y))-N(c),
            "elbow-inner":r2-(m+N(c)).square(),
            "elbow-outer":(M-N(c)).square()-r2,
            "outward-wrist":r2-(required+N(c)).square()}
    if grade=="NO":
        return reason in checks and checks[reason].hi<0
    if grade=="OPEN":
        return (reason.startswith("contact-") and reason[8:] in checks and checks[reason[8:]].lo<0
                or reason in ("double-wrist-exclusion-unproved","negative-mixed-or-both-shoulders"))
    if grade!="YES" or any(gap.lo<0 for gap in checks.values()):
        return False
    t0=max(required.lo,h0.lo-c)
    K=a*a-b*b
    endpoint=lambda s:(K/s-s)/(2*b)
    bound=trig(180-U,True)[0]*trig(180-V,True)[0]
    cover=(180 in (U,V) or (t0>0 and max(endpoint(t0),-endpoint(M.hi))<bound.lo))
    if not cover and model.lengths==ARMS["06"] and 165<=min(U,V):
        # Use widened constants independently of the producer's exact
        # derivative expression. t≥0.93, -t'>1.9, C>0.70 and C'>-6.
        edge=Q("1.05")
        C=quotient((required+N(c)).square()-N(edge**2+c*c),N(2*c*edge))
        cover=(endpoint(edge)<bound.lo and endpoint(M.hi)>=0 and required.hi<edge
               and C.lo>Q(".70") and 1/c+1/required.lo<6
               and bound.lo>Q(".93") and (1+K/(edge*edge))/(2*b)>Q("1.9")
               and Q(".70")*Q(".93")*Q("1.9")>6*(1-Q(".93")**2))
    if not cover:
        return False
    if reason.startswith("signed-positive-"):
        return x>0 and S>=160 and trig(Q(24),True)[0].lo>b/a
    if not reason.startswith("no-simultaneous-"):
        return False
    if S==180:
        return True
    if 180 not in (U,V):
        return False
    low=max(r.lo-c,required.lo,h0.lo-c)
    high=min(r.hi+c,M.hi)
    if not 0<low<=high:
        return False
    # Compare s²+K directly with 2 a s cos(eta) at the two ends of
    # the convex quadratic. The maximum over a compact interval is at an end.
    limit=trig(180-S,True)[0].lo
    return max(s*s+K-2*a*limit*s for s in (low,high))<=0


def read_event(model,event,side):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    m,_,_,_,_,corrected=constants(model)
    if event=="wrist":
        # s0>m iff the outward wrist's threshold polynomial at m is negative.
        sign=m.square()+m.scale(2*b)*trig(180-V,True)[0]-N(a*a-b*b)
        return sign.hi<0 if side=="below" else sign.lo>0
    # For 06 s²<K throughout the elbow band. gamma increases, so the
    # inner radius decides disappearance of the both-shoulder obstruction.
    _,M,*_=constants(model)
    if M.hi**2>=a*a-b*b:
        return False
    cosine=quotient(corrected.square()+N(a*a-b*b),corrected.scale(2*a))
    margin=cosine-trig(180-S,True)[0]
    return margin.lo>0 if side=="below" else margin.hi<0
