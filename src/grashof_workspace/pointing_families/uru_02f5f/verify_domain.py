"""Independent half-angle and squared-sign reading of the signed Narrow domain."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f3.rays import parse_ray
from . import receipts
from .domain_contract import CORRECTION, GUARDS, INNER, LEMMA, METHOD, OUTER, POLICY, WEDGE
from .scope import CORRECTED, LENGTHS

P=I.point
FIELDS={"inside","sector","radius_squared","lemma","margins","outward_blocked_ray"}
MAX_WIDTH=Q(1,2**48)


def reciprocal(value):
    if value.lo<=0:
        raise ArithmeticError("nonpositive geometric denominator")
    return I(1/value.hi,1/value.lo)


@lru_cache(maxsize=3)
def independently_enclose(lengths):
    """Check global lemmas without the producer's stop-shell or root formula."""
    if lengths not in LENGTHS:
        raise ValueError("no independent proof for this calibrated profile")
    a,b,c=lengths
    K=a*a-b*b
    a2b=2*b
    fold_half=trig(Q(175,2),True)[0]
    low=root(P((a-b)**2)+fold_half.square().scale(4*a*b))
    high=root(P((a-b)**2+a*b))
    cosine77,sine77=trig(Q(77),True)
    h0=reciprocal(cosine77).scale(c)
    v=trig(Q(75),True)[1]
    v2=v.square()
    verified=(trig(Q(24),True)[0]-P(b/a),
              high-P(c)-h0,high-low-P(2*c))

    def projection(s):
        return (s-P(K)*reciprocal(s)).scale(1/a2b)

    correction=None
    if lengths==CORRECTED:
        # Rationalize the lower wrist root s^2 + 2 b cos(15) s - K = 0.
        bv=v.scale(b)
        s0=reciprocal(root(P(K)+bv.square())+bv).scale(K)
        correction=s0+P(c)
        cutoff=P(Q(21,20))
        # This verifier uses a larger cutoff and different derivative bounds.
        cmin=(correction.square()-cutoff.square()-P(c*c))*reciprocal(cutoff.scale(2*c))
        verified+=(
            s0-low,low-P(c),high-P(c)-correction,cutoff-s0,-projection(high),
            v2+projection(cutoff),
            v2-P(Q(93,100)),
            v2.square()-P(Q(86,100)),
            cmin-P(Q(4,5)),
            P(6-1/c)-reciprocal(s0),
            (P(1)+P(K)*reciprocal(cutoff.square())).scale(1/a2b)-P(Q(19,10)),
            P(-6*Q(14,100)+Q(4,5)*Q(93,100)*Q(19,10)),
        )
    else:
        verified+=(v2+projection(h0-P(c)),v2-projection(high))
    if K<=0 or min(a,b,c)<=0 or any(margin.lo<=0 for margin in verified):
        raise ArithmeticError("independent simultaneous-wrist or shoulder prerequisite failed")
    return low+P(c),high-P(c),correction,cosine77,sine77


def interval(raw,reference,scale):
    if not isinstance(raw,list) or len(raw)!=2 or any(not isinstance(v,str) for v in raw):
        raise ValueError("noncanonical interval")
    lo,hi=map(Q,raw)
    if (raw!=[str(lo),str(hi)] or hi-lo>MAX_WIDTH*scale or
            not lo<=reference.lo<=reference.hi<=hi):
        raise ValueError("unverified or imprecise domain margin")
    return I(lo,hi)


def verify(query,packet):
    if not receipts.verify_binding(query,packet,method=METHOD,policy=POLICY):
        return False
    if query.reason is not None:
        return packet["grade"]=="OPEN" and packet["reason"]==query.reason and packet["proof"] is None
    try:
        x,y,z=query.tip
        r2=x*x+y*y+z*z
        proof=packet["proof"]
        low,high,corrected,sine,cosine=independently_enclose(query.lengths)
        g=sine.scale(abs(x))-cosine.scale(abs(y))-P(query.lengths[2])
        if (not isinstance(proof,dict) or proof.keys()!=FIELDS or proof["lemma"]!=LEMMA
                or proof["radius_squared"]!=str(r2) or type(proof["inside"]) is not bool
                or type(proof["sector"]) is not int or proof["sector"]!=query.sector):
            return False
        squared={WEDGE:g,INNER:P(r2)-low.square(),OUTER:high.square()-P(r2)}
        radius=root(P(r2))
        linear={WEDGE:g,INNER:radius-low,OUTER:high-radius}
        ordered=GUARDS
        if corrected is not None:
            squared[CORRECTION]=P(r2)-corrected.square()
            linear[CORRECTION]=radius-corrected
            ordered+= (CORRECTION,)
        if proof["margins"].keys()!=linear.keys():
            return False
        scale=1+max(abs(x),abs(y),abs(z))
        margins={key:interval(proof["margins"][key],linear[key],scale) for key in ordered}
        strict=next((key for key in ordered if margins[key].hi<0),None)
        undecided=next((key for key in ordered if margins[key].lo<0<=margins[key].hi),None)
        if proof["inside"]!=(strict is None and undecided is None):
            return False
        ray=proof["outward_blocked_ray"]
        blocked=CORRECTION in squared and squared[CORRECTION].hi<0 and margins[CORRECTION].hi<0
        if blocked:
            outward,_,_=parse_ray([str(x),str(y),str(z)] if r2 else [1,0,0])
            if ray!=outward:
                return False
        elif ray is not None:
            return False
        claimed=(packet["grade"],packet["reason"])
        if strict is not None:
            return squared[strict].hi<0 and claimed==("NO","strict-"+strict)
        if undecided is not None:
            return claimed==("OPEN","unresolved-"+undecided)
        if any(value.lo<0 for value in squared.values()):
            return False
        positive=("YES","positive-sheet-closed-domain")
        negative=("OPEN","negative-sheet-needs-mixed-bands")
        return query.sector!=0 and claimed==(positive if x>0 else negative)
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
