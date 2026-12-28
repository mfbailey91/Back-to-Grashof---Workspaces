"""Necessary signed Narrow gates and positive-sheet full pointing."""
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from math import isqrt

from ..uru_02f._predicate_math import Interval as I, root, trig
from . import receipts
from .domain_contract import CORRECTION, INNER, LEMMA, METHOD, OUTER, POLICY, WEDGE
from .scope import CORRECTED, LENGTHS, RAY

P=I.point
PAD=Q(POLICY["diagnostic_pad"])


def divide(a,b):
    if b.lo<=0:
        raise ArithmeticError("positive denominator was not proved")
    return a*I(1/b.hi,1/b.lo)


def exact_root(value):
    numerator,denominator=isqrt(value.numerator),isqrt(value.denominator)
    bound=Q(numerator,denominator)
    return P(bound) if bound*bound==value else root(P(value))


@dataclass(frozen=True,slots=True)
class Geometry:
    inner: I
    outer: I
    yaw_lower: I
    radial_lower: I
    radial_upper: I
    corrected_lower: I|None
    proof: tuple[tuple[str,I],...]


@lru_cache(maxsize=3)
def geometry(lengths):
    """Directed clearance checks underlying the closed two-sided wrist lemma."""
    if lengths not in LENGTHS:
        raise ValueError("mechanical domain is proved only for the three calibrated profiles")
    a,b,c=lengths
    K=a*a-b*b
    if K<=0:
        raise ValueError("strictly longer proximal link required")
    _,sy=trig(Q(13),True)
    cv,sv=trig(Q(15),True)
    m=root(P(a*a+b*b)+trig(Q(175),True)[0].scale(2*a*b))
    M=exact_root(a*a+b*b-a*b)
    h0=divide(P(c),sy)
    inner,outer=m+P(c),M-P(c)
    checks={"mixed-meridian-angle":trig(Q(66),True)[1]-P(b/a),
            "signed-yaw-domain-nonempty":outer-h0,
            "elbow-domain-nonempty":outer-inner}

    def t(s):
        return divide(P(K)-s.square(),s.scale(2*b))

    corrected=None
    if lengths!=CORRECTED:
        checks.update({"folded-wrist-cap":cv.square()-t(h0-P(c)),
                       "extended-wrist-cap":cv.square()+t(M)})
    else:
        s0=root(P(a*a)-sv.square().scale(b*b))-cv.scale(b)
        corrected=s0+P(c)
        hi=P(Q(1033,1000))
        cutoff=cv.square()
        c0=divide(corrected.square()-hi.square()-P(c*c),hi.scale(2*c))
        checks.update({"wrist-correction-strictly-beyond-fold":s0-m,
                       "fold-larger-than-tool":m-P(c),
                       "wrist-correction-domain-nonempty":outer-corrected,
                       "nonempty-derivative-interval":hi-s0,
                       "positive-t-throughout-wrist-shell":t(M),
                       "wrist-cutoff":cutoff-t(hi),
                       "wrist-t-lower":cutoff-P(Q(93,100)),
                       "wrist-normal-upper":P(Q(14,100))-(P(1)-cutoff.square()),
                       "wrist-c0-lower":c0-P(Q(89,100)),
                       "wrist-c0-derivative":P(6-Q(1)/c)-divide(P(1),s0),
                       "wrist-t-derivative":(P(1)+divide(P(K),hi.square())).scale(1/(2*b))-P(2),
                       "wrist-monotone-product":P(-6*Q(14,100)+Q(89,100)*Q(93,100)*2)})
    if any(interval.lo<=0 for interval in checks.values()):
        raise ArithmeticError("geometric prerequisite not proved on the entire signed domain")
    return Geometry(m,M,h0,inner,outer,corrected,tuple(checks.items()))


def displayed(interval,scale):
    # Preserve exact identities; a tiny common enclosure accommodates separate
    # directed arithmetic evaluation paths in the evidence reader.
    if interval.lo==interval.hi:
        return interval
    return I(interval.lo-PAD*scale,interval.hi+PAD*scale)


def outward_tip_ray(tip):
    norm2=sum(v*v for v in tip)
    values=[v*abs(v)/norm2 for v in tip] if norm2 else [1,0,0]
    return {"schema":RAY,"squares":list(map(str,values))}


def produce(query):
    if query.reason is not None:
        return receipts.seal(query,METHOD,POLICY,"OPEN",query.reason,None)
    x,y,z=query.tip
    r2=x*x+y*y+z*z
    r=exact_root(r2)
    g=geometry(query.lengths)
    cos_yaw,sin_yaw=trig(Q(13),True)
    margins={WEDGE:sin_yaw.scale(abs(x))-cos_yaw.scale(abs(y))-P(query.lengths[2]),
             INNER:r-g.radial_lower,OUTER:g.radial_upper-r}
    if g.corrected_lower is not None:
        margins[CORRECTION]=r-g.corrected_lower
    scale=1+max(abs(x),abs(y),abs(z))
    margins={name:displayed(value,scale) for name,value in margins.items()}
    bad=next((name for name,v in margins.items() if v.hi<0),None)
    uncertain=next((name for name,v in margins.items() if v.lo<0<=v.hi),None)
    inside=bad is None and uncertain is None
    ray=outward_tip_ray(query.tip) if CORRECTION in margins and margins[CORRECTION].hi<0 else None
    proof={"inside":inside,"sector":query.sector,"radius_squared":str(r2),"lemma":LEMMA,
           "margins":{name:interval.json() for name,interval in margins.items()},"outward_blocked_ray":ray}
    if bad is not None:
        grade,reason="NO","strict-"+bad
    elif uncertain is not None:
        grade,reason="OPEN","unresolved-"+uncertain
    elif query.sector>0:
        grade,reason="YES","positive-sheet-closed-domain"
    else:
        grade,reason="OPEN","negative-sheet-needs-mixed-bands"
    return receipts.seal(query,METHOD,POLICY,grade,reason,proof)
