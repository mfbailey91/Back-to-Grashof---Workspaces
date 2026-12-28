"""Independent shoulder-bound reader using meridional distances."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval, root, trig


P=Interval.point
LENGTHS={(Q("8/5"),Q("6/5"),Q("1/5")), (Q("19/10"),Q("9/10"),Q("1/5")),
         (Q("31/20"),Q("7/5"),Q("1/20"))}
ARM=(Q("19/10"),Q("9/10"),Q("1/5"))


def ratio(n,d):
    if d.lo<=0:
        raise ValueError("bad wrist radius in shoulder reader")
    return n*Interval(1/d.hi,1/d.lo)


def sqrt(n):
    if n.hi<0:
        raise ValueError("impossible square in shoulder reader")
    return root(Interval(max(0,n.lo),n.hi))


@lru_cache
def limits():
    a,b,c=ARM
    cosine,sine=trig(Q(10),True)
    # Use the conjugate form of the small root of the shoulder quadratic.
    gap=sqrt(P(b*b)-sine.square().scale(a*a))
    return cosine,sine,ratio(P(a*a-b*b),cosine.scale(a)+gap)


def gamma(a,b,w2,w):
    cosine=ratio(w2+P(a*a-b*b),w.scale(2*a))
    return cosine,sqrt(P(1)-cosine.square())


def distance_height(radius2,w2,mode):
    a,b,c=ARM
    co,si,_=limits()
    w=sqrt(w2)
    ca,sa=gamma(a,b,w2,w)
    correction_s=si*ca-co*sa
    correction_c=co*ca+si*sa
    if mode=="lower":
        return root(P(radius2))*correction_s
    along=ratio(w2+P(radius2-c*c),w.scale(2))
    cross=sqrt(P(radius2)-along.square())
    return cross if mode=="upper" else along*correction_s+cross*correction_c


def shoulder_bound(lengths,radius2):
    """Return the actual enclosure, independent of producer arithmetic."""
    lengths=tuple(map(Q,lengths))
    if lengths not in LENGTHS:
        raise ValueError("unproved shoulder scope")
    a,b,c=lengths
    radius2=Q(radius2)
    r=root(P(radius2))
    if lengths!=ARM:
        t120=trig(Q(120),True)[0]
        t175=trig(Q(175),True)[0]
        lo=max(root(P(a*a+b*b)+t175.scale(2*a*b)).lo,r.lo-c)
        hi=min(root(P(a*a+b*b)+t120.scale(2*a*b)).hi,r.hi+c)
        if lo<=0 or hi<lo:
            return "unresolved-shoulder-shell",None
        co=trig(Q(10),True)[0]
        # cos gamma is convex in s for these strictly ordered proximal links.
        if max((s*s+a*a-b*b)/(2*a*s) for s in (lo,hi))>=co.lo:
            return "unresolved-shoulder-separation",None
        return "disjoint-shoulders",P(0)

    _,_,turn=limits()
    if r.lo>=turn.hi+c:
        return "past-transition",P(0)
    if r.hi>=turn.lo+c:
        return "transition-contact",None

    # The derivative has the sign of s_opt²−s². Work directly in squared
    # distance to avoid using the producer's endpoint derivative evaluations.
    optimum=Q(b*(radius2-c*c)-c*(a*a-b*b),b-c)
    lower=(r-P(c)).square()
    upper=turn.square()
    if optimum<=lower.lo:
        mode,w2="lower",lower
    elif optimum>=upper.hi:
        mode,w2="upper",upper
    elif lower.hi<optimum<upper.lo:
        mode,w2="stationary",P(optimum)
    else:
        return "stationary-contact",None
    return mode,distance_height(radius2,w2,mode)


def audit_original_interval(radius2, levels=8):
    """Enclose the original objective over every subinterval of the legal s-domain."""
    if type(levels) is not int or not 1<=levels<=12:
        raise ValueError("unsupported independent shoulder cover depth")
    r=root(P(Q(radius2)))
    lower=r-P(ARM[2])
    _,_,upper=limits()
    if lower.hi>=upper.lo:
        raise ValueError("radius has no nondegenerate double-shoulder interval")
    width=upper-lower
    size=2**levels
    high=None
    low=None
    for i in range(size):
        span=lower+width*Interval(Q(i,size),Q(i+1,size))
        center=lower+width.scale(Q(2*i+1,2*size))
        value=distance_height(Q(radius2),span.square(),"stationary")
        attained=distance_height(Q(radius2),center.square(),"stationary")
        high=value.hi if high is None else max(high,value.hi)
        low=attained.lo if low is None else max(low,attained.lo)
    return Interval(low,high)
