"""Topology decisions justified over closed radial and wrist parameter domains."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f5f.verify_topology import verify_witness
from .domain import dimensions
from .reader import constants,quotient
from .scope import ARMS


N=I.point
SPLIT=Q(1,2)


def hull(a,b):
    return I(min(a.lo,b.lo),max(a.hi,b.hi))


def barrier(model):
    a,b,c=model.lengths
    m,M,_,_,h0,_=constants(model)
    low=max((m+N(c)).lo,h0.lo)
    high=(M-N(c)).hi
    K=a*a-b*b
    at=lambda r:(b*(r*r-c*c)-c*K)/(b-c)
    lower=N(at(low))-m.square()
    upper=M.square()-N(at(high))
    return lower,upper


def _arm10_terms(box,low_s):
    a,b,c=ARMS["10"]
    s,t,P,eta=box
    if s.lo<=0:
        raise ValueError("wrist radius interval can contain zero")
    s2=s.square()
    K=N(a*a-b*b)
    area=root((N((a+b)**2)-s2)*(s2-N((a-b)**2)))
    sigma=quotient(area,s.scale(2*b))
    if sigma.lo<=0:
        raise ValueError("ambiguous positive signed triangle area")
    beta=quotient(s2-K,s.scale(2*b))
    gamma=quotient(s2+K,s.scale(2*a))
    sg=quotient(area,s.scale(2*a))
    co=I(trig(eta.hi,True)[0].lo,trig(eta.lo,True)[0].hi)
    si=I(trig(eta.lo,True)[1].lo,trig(eta.hi,True)[1].hi)
    CD=gamma*co-sg*si
    SD=sg*co+gamma*si
    U=s+(-P*beta+t*sigma).scale(c)
    V=(P*sigma+t*beta).scale(c)
    X=U*CD-V*SD
    Z=U*SD+V*CD
    if low_s=="positive-lower":
        return U*(sg*co-gamma*si)+V*(gamma*co+sg*si)
    if low_s:
        lateral2=(N(1)-t.square()-P.square()).scale(c*c)
        h0=dimensions(ARMS["10"])[-1]
        return h0.square()-X.square()-lateral2
    gamma_prime=quotient(quotient(K,s2)-N(1),sg).scale(1/(2*a))
    beta_prime=quotient(quotient(K,s2)+N(1),sigma).scale(-1/(2*b))
    side=((P*sigma+t*beta)*CD+(t*sigma-P*beta)*SD).scale(c)
    X_prime=CD-s*SD*gamma_prime+side*(beta_prime-gamma_prime)
    return X_prime


def source_box(model, low_s):
    if model.lengths!=ARMS["10"]:
        raise ValueError("polar interval rule restricted to ordered arm 10")
    m,M,_,_,_,_=constants(model)
    t=trig(Q(15),True)[1]
    min_P=trig(Q(15),True)[0].square().lo
    radius=I(m.lo,M.hi) if low_s=="positive-lower" else (I(m.lo,SPLIT) if low_s else I(SPLIT,M.hi))
    return (radius,I(-t.hi,t.hi),I(min_P,Q(1)),I(Q(0),Q(10)))


def split(box,axis):
    span=box[axis]
    center=(span.lo+span.hi)/2
    return [box[:axis]+(part,)+box[axis+1:] for part in (I(span.lo,center),I(center,span.hi))]


def cover(model,low_s,*,budget=24000):
    # Compact preorder partition. A leaf is sufficient only if the interval
    # inequality is strict over the entire box.
    weights=(Q(8),Q(1),Q(2),Q(1,18))
    stack=[(source_box(model,low_s),0)]
    wire=[]
    while stack and len(wire)<budget:
        node,depth=stack.pop()
        try:
            margin=_arm10_terms(node,low_s)
        except (ArithmeticError,ValueError):
            margin=None
        if margin and margin.lo>0:
            wire.append(".")
        elif depth<28:
            cut=max(range(4),key=lambda j:(node[j].hi-node[j].lo)*weights[j])
            wire.append(str(cut))
            stack.extend((part,depth+1) for part in reversed(split(node,cut)))
        else:
            return None, len(wire)
    return (None if stack else "".join(wire)),len(wire)



def _check_bound(box,mode):
    a,b,c=ARMS["10"]
    s,t,P,angle=box
    xx=s.square()
    gap=N(a*a-b*b)
    projection=quotient(xx-gap,s.scale(2*b))
    transverse=root(N(1)-projection.square())
    shoulder=quotient(xx+gap,s.scale(2*a))
    up=root(N(1)-shoulder.square())
    c_eta=I(trig(angle.hi,True)[0].lo,trig(angle.lo,True)[0].hi)
    s_eta=I(trig(angle.lo,True)[1].lo,trig(angle.hi,True)[1].hi)
    orientation=-1 if mode=="positive-lower" else 1
    ctheta=shoulder*c_eta-up*s_eta.scale(orientation)
    stheta=up*c_eta+shoulder*s_eta.scale(orientation)
    cs=projection*ctheta+transverse*stheta
    sn=transverse*ctheta-projection*stheta
    if mode=="positive-lower":
        return s*stheta+(P*sn+t*cs).scale(c)
    x=s*ctheta+(-P*cs+t*sn).scale(c)
    if mode:
        yaw=constants(__arm10_model())[-2]
        return yaw.square()-x.square()-(N(1)-t.square()-P.square()).scale(c*c)
    beta_s=-quotient(N(1)+quotient(gap,xx),transverse.scale(2*b))
    gamma_s=quotient(quotient(gap,xx)-N(1),up.scale(2*a))
    return ctheta-s*stheta*gamma_s+(P*sn+t*cs).scale(c)*(beta_s-gamma_s)


def __arm10_model():
    from .scope import BASE,admits,profile
    return admits(profile(ARMS["10"],BASE))


def checked_leaf(node,mode):
    pending=[(node,0)]
    widths=(Q(8),Q(1),Q(2),Q(1,18))
    least=None
    while pending:
        cell,depth=pending.pop()
        try:
            interval=_check_bound(cell,mode)
        except (ArithmeticError,ValueError):
            interval=None
        if interval is not None and interval.lo>0:
            least=interval.lo if least is None else min(least,interval.lo)
        elif depth<10:
            axis=max(range(4),key=lambda j:(cell[j].hi-cell[j].lo)*widths[j])
            pending.extend((piece,depth+1) for piece in split(cell,axis))
        else:
            raise ValueError("polar inequality failed independent interval read")
    return least

def reopen(model,partition,low_s):
    if not isinstance(partition,str) or not 1<=len(partition)<=24000:
        raise ValueError("omitted or oversized polar partition")
    stack=[source_box(model,low_s)]
    least=None
    for token in partition:
        if not stack:
            raise ValueError("orphan polar partition leaf")
        node=stack.pop()
        if token==".":
            margin=checked_leaf(node,low_s)
            least=margin if least is None else min(least,margin)
        elif token in "0123":
            stack.extend(reversed(split(node,int(token))))
        else:
            raise ValueError("unrecognized polar partition token")
    if stack:
        raise ValueError("gap in polar interval cover")
    return str(least)
