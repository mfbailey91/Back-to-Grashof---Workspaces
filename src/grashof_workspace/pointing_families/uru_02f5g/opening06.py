"""Uniform interval proof of the arm 06 opening box's continuous bands."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I,root,trig
from . import domain,reader
from .scope import ARMS,BASE,admits,profile
from .topology import split


N=I.point
A,B,C=ARMS["06"]
K=A*A-B*B
CASES=("barrier","both-shoulders","mixed")


def bounds(name):
    m,M,_,_,H=domain.dimensions(ARMS["06"])
    r0,r1=m+N(C),M-N(C)
    co,si=trig(Q(10),True)
    s10=reader.quotient(N(K),co.scale(A)+root(N(B*B)-si.square().scale(A*A)))
    if name=="both-shoulders":
        return (I(m.lo,s10.hi),)
    if name=="barrier":
        used=I(r0.lo,r1.hi)
        return (root((used.square().scale(B)-N(B*C*C+C*K)).scale(1/(B-C))),)
    if name=="mixed":
        t=trig(Q(15),True)[1]
        return (I(m.lo,M.hi),I(-t.hi,t.hi),I(trig(Q(15),True)[0].square().lo,Q(1)),I(Q(0),Q(10)))
    raise ValueError("unknown uniform arm 06 cover")


def vals(name,cell,reader_mode=True):
    s=cell[0]
    ss=s.square()
    if reader_mode:
        h=root((N((A+B)**2)-ss)*(ss-N((A-B)**2)))
        ga=reader.quotient(ss+N(K),s.scale(2*A))
        be=reader.quotient(ss-N(K),s.scale(2*B))
        sg=reader.quotient(h,s.scale(2*A))
        sb=reader.quotient(h,s.scale(2*B))
    else:
        ga=domain.ratio(ss+N(K),s.scale(2*A))
        be=domain.ratio(ss-N(K),s.scale(2*B))
        sg=root(N(1)-ga.square())
        sb=root(N(1)-be.square())
        h=(s*sg).scale(2*A)
    if min(sg.lo,sb.lo)<=0:
        raise ValueError("positive meridional area is unresolved")
    if name=="barrier":
        Z=reader.quotient((ss.scale(B)+N(C*K))*h,ss.scale(2*A*B))
        return {"barrier-above-.15":Z-N(Q(".15"))}
    if name=="both-shoulders":
        m=domain.dimensions(ARMS["06"])[0]
        r0=m+N(C)
        cos10,sin10=trig(Q(10),True)
        D=reader.quotient(r0.square()+ss-N(C*C),s.scale(2))
        T=root(r0.square()-D.square())
        S=sin10*ga-cos10*sg
        Co=cos10*ga+sin10*sg
        return {"both-shoulders-below-.15":N(Q(".15"))-D*S-T*Co}
    t,P,eta=cell[1:]
    ca=I(trig(eta.hi,True)[0].lo,trig(eta.lo,True)[0].hi)
    sa=I(trig(eta.lo,True)[1].lo,trig(eta.hi,True)[1].hi)
    cp=ga*ca-sg*sa
    sp=sg*ca+ga*sa
    cm=ga*ca+sg*sa
    sm=sg*ca-ga*sa
    D=s+(-P*be+t*sb).scale(C)
    V=(P*sb+t*be).scale(C)
    h0=domain.dimensions(ARMS["06"])[-1]
    sb_prime=-reader.quotient(N(1)+reader.quotient(N(K),ss),sb.scale(2*B))
    sg_prime=reader.quotient(reader.quotient(N(K),ss)-N(1),sg.scale(2*A))
    mer_cos=be*cm+sb*sm
    mer_sin=sb*cm-be*sm
    if reader_mode:
        X=s*cp+(-P*(be*cp+sb*sp)+t*(sb*cp-be*sp)).scale(C)
        Z=s*sm+(P*mer_sin+t*mer_cos).scale(C)
    else:
        X=D*cp-V*sp
        Z=D*sm+V*cm
    rise=sm+s*cm*sg_prime+(P*mer_cos-t*mer_sin).scale(C)*(sb_prime-sg_prime)
    return {"mixed-lower-above-minus-.15":Z+N(Q(".15")),
            "polar-yaw-survival":X-h0,"mixed-floor-increasing":rise}


def inspect(head,cell,reader_mode):
    try:
        values=vals(head,cell,reader_mode)
        return values if all(row.lo>0 for row in values.values()) else None
    except (ArithmeticError,ValueError):
        return None


def axis(box):
    penalty=(Q(8),Q(1),Q(2),Q(1,18))
    return max(range(len(box)),key=lambda i:(box[i].hi-box[i].lo)*penalty[i])


def produce(head):
    # A wider producer leaf is fine. Its checker can further subdivide
    # using reconstructed normalized triangle arithmetic.
    pending=[(bounds(head),0)]
    wire=[]
    while pending:
        box,depth=pending.pop()
        if len(wire)>=100_000 or depth>=29:
            return None
        if inspect(head,box,False):
            wire.append(".")
        else:
            cut=axis(box)
            wire.append(str(cut))
            pending.extend((small,depth+1) for small in reversed(split(box,cut)))
    return "".join(wire)


def read(head,wire):
    if not isinstance(wire,str) or not 1<=len(wire)<=100_000:
        raise ValueError("missing 06 continuous cover")
    nodes=[bounds(head)]
    minima={}
    boxes=0
    for mark in wire:
        if not nodes:
            raise ValueError("orphan 06 partition token")
        cell=nodes.pop()
        if mark!=".":
            if mark not in "0123"[:len(cell)]:
                raise ValueError("unsupported 06 partition axis")
            nodes.extend(reversed(split(cell,int(mark))))
            continue
        pending=[(cell,0)]
        while pending:
            small,depth=pending.pop()
            boxes+=1
            result=inspect(head,small,True)
            if result:
                for key,value in result.items():
                    minima[key]=min(minima.get(key,value.lo),value.lo)
            elif depth<10 and boxes<100_000:
                pending.extend((child,depth+1) for child in split(small,axis(small)))
            else:
                raise ValueError("unsupported 06 strict interval")
    if nodes:
        raise ValueError("gap in 06 continuous cover")
    return {"boxes":boxes,"strict_margins":{k:str(v) for k,v in minima.items()}}


def packet(covers=None):
    if covers is None:
        covers={name:produce(name) for name in CASES}
    if set(covers)!=set(CASES):
        raise ValueError("incomplete opening-box proof")
    m,M,*_=domain.dimensions(ARMS["06"])
    r0=m+N(C)
    co,si=trig(Q(10),True)
    s10=reader.quotient(N(K),co.scale(A)+root(N(B*B)-si.square().scale(A*A)))
    u0=reader.quotient(r0.square()-s10.square()-N(C*C),s10.scale(2*C))
    monotone_B=u0-si
    join_before_outer=(M-N(C))-(s10+N(C))
    m6=admits(profile(ARMS["06"],BASE))
    uniform_wrist=domain.wrist_cover(m6)[0]
    result={name:None if part is None else read(name,part) for name,part in covers.items()}
    return {"covers":covers,"reopened":result,"shoulder_radius_monotonic_margin":monotone_B.json(),
            "base_wrist_proof":uniform_wrist,"equatorial_join_margin":join_before_outer.json(),
            "passed":monotone_B.lo>0 and join_before_outer.lo>0 and uniform_wrist and all(result.values())}
