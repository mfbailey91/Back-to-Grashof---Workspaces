"""Independently read the continuous four-edge range from the original radius equation."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f.request import digest
from .edge_math import (
    C10,C15,D,Jet,NAMES,ONE,S10,S15,UNIT,ZERO,codomain,coordinate,divide,endpoints,
    fixed,guard,model,positive_root,radius_terms,
)


RECORD_FIELDS={"schema","ordered_lengths","radius_squared","height_priority","leaf_budget","edges","sha256"}
SCHEMA="uru.02f5f.mixed-edge-partition.v1"
MAX_LEAVES=4096


def wrist_components(name,left,right):
    # This checker uses the actual derivative of the boundary graph.
    # It never evaluates the producer's angle inverse.
    p=codomain(left,right)
    two=D.exact(2)
    if name in ("lower-bend","upper-bend"):
        offset=C15.square()
        width=C15-offset
        return Jet(offset+width*p,width),Jet.constant(-S15 if name=="lower-bend" else S15)
    t=S15*(two*p-ONE)
    cap=positive_root(ONE-t.square())
    if name=="swivel":
        multiplier=C15
    elif name=="planar":
        multiplier=ONE
    else:
        raise ValueError("foreign edge")
    return Jet(multiplier*cap,-divide(multiplier*t*two*S15,cap)),Jet(t,two*S15)


def original(a,b,c,K,H,span,x,P,t,r):
    # x=s², H=a²+b² and S=2ab sin(e). D is the original radius residual.
    S=positive_root(span.square()-(x-H).square())
    return x+c.square()+divide(c,b)*(-P*(x-K)+t*S)-r


def implicit_terms(a,b,c,H,span,x,P,t,guarded):
    q=positive_root(span.square()-(x-H).square())
    derivative=ONE+divide(c,b)*(-P+divide(t*(H-x),q))
    if derivative.hi<guarded.lo:
        raise ArithmeticError("original derivative contradicts the independent global bound")
    return q,D(max(guarded.lo,derivative.lo),derivative.hi)


def root_bracket(lengths,radii,P,t):
    a,b,c,K,H,span,__,___,minimum,_,_=guard(lengths)
    radius,lo,hi,_=model(lengths,radii)
    # The physical unit-direction identity brackets a root at r±c.
    # Strict monotonicity makes it unique. Use interval Newton on that
    # original equation. Every physical root stays in each narrowed box.
    x=D(lo,hi)
    for _ in range(14):
        midpoint=(x.lo+x.hi)//2
        mid=D(midpoint,midpoint)
        _,derivative=implicit_terms(a,b,c,H,span,x,P,t,minimum)
        residual=original(a,b,c,K,H,span,mid,P,t,radius)
        candidate=mid-divide(residual,derivative)
        result=D(max(x.lo,candidate.lo),min(x.hi,candidate.hi))
        if result.lo>result.hi:
            raise ArithmeticError("original unsquared radius bracket lost all admissible roots")
        if x.hi-x.lo-(result.hi-result.lo)<=2:
            return result
        x=result
    return x


def direct_heights(lengths,radii,name,left,right):
    P,t=wrist_components(name,left,right)
    a,b,c,K,H,span,__,___,minimum,_,_=guard(lengths)
    x=root_bracket(lengths,radii,P.v,t.v)
    radicand_root,slope=implicit_terms(a,b,c,H,span,x,P.v,t.v,minimum)
    xdot=divide(divide(c,b)*(P.d*(x-K)-t.d*radicand_root),slope)
    s=Jet(x,xdot).root()
    a,b,c,H,span=map(Jet.constant,(a,b,c,H,span))
    shell=Jet(x,xdot)
    ce=(shell-H)/span
    se=(fixed(1)-ce.square()).root()
    cg=(a+b*ce)/s
    sg=b*se/s
    cb=(b+a*ce)/s
    sb=a*se/s
    # Resolve the shoulder contact before adding the original wrist direction.
    C,S=map(Jet.constant,(C10,S10))
    heights=[]
    for sign in (-1,1):
        w=S if sign>0 else -S
        sy,cy=sg*C+cg*w,cg*C-sg*w
        wrist_height=s*sy
        tool_height=c*(P*(sb*cy-cb*sy)+t*(sb*sy+cb*cy))
        heights.append(wrist_height+tool_height)
    return tuple(heights)


@lru_cache(maxsize=32768)
def _sample(lengths,radii,name,value):
    return tuple(q.v for q in direct_heights(lengths,radii,name,value,value))


def value_at(lengths,r2,name,parameter):
    t=Q(parameter)
    if not 0<=t<=1:
        raise ValueError("parameter outside the actual closed edge")
    return _sample(tuple(map(Q,lengths)),radius_terms(r2),name,t)


def _leaf(lengths,radii,name,left,right):
    endpoints_at=(_sample(lengths,radii,name,left),_sample(lengths,radii,name,right))
    centers=_sample(lengths,radii,name,(left+right)/2)
    values=direct_heights(lengths,radii,name,left,right)
    accepted=[]
    feasible=[]
    for j,height in enumerate(values):
        l,h=(v[j] for v in endpoints_at)
        if height.d.lo>=0:
            accepted.append(D(l.lo,h.hi))
        elif height.d.hi<=0:
            accepted.append(D(h.lo,l.hi))
        else:
            x=codomain((left-right)/2,(right-left)/2)
            alternative=centers[j]+x*height.d
            whole=D(max(height.v.lo,alternative.lo),min(height.v.hi,alternative.hi))
            if whole.lo>whole.hi:
                raise ArithmeticError("independent interval evaluations disagree")
            accepted.append(whole)
        feasible.append((l,centers[j],h))
    return accepted,feasible


def _partition(listing):
    if not isinstance(listing,list) or not listing:
        raise ValueError("missing edge partition")
    cursor=Q(0)
    output=[]
    for address in listing:
        lo,hi=coordinate(address)
        if lo!=cursor:
            raise ValueError("overlap or gap in the closed edge cover")
        output.append((lo,hi))
        cursor=hi
    if cursor!=1:
        raise ValueError("edge cover omits its final endpoint")
    return tuple(output)


def _pair(a,b):
    return [str(Q(a,UNIT)),str(Q(b,UNIT))]


def check(lengths,r2,packet):
    """Read authoritative L/U bounds. A damaged or foreign packet returns None."""
    try:
        lengths=tuple(map(Q,lengths))
        radii=radius_terms(r2)
        model(lengths,radii)
        if not isinstance(packet,dict) or set(packet)!=RECORD_FIELDS or packet["schema"]!=SCHEMA:
            return None
        if (packet["ordered_lengths"]!=list(map(str,lengths))
                or packet["radius_squared"]!=list(map(str,radii))
                or type(packet["leaf_budget"]) is not int or not 4<=packet["leaf_budget"]<=MAX_LEAVES
                or packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})
                or set(packet["edges"])!=set(NAMES)
                or packet["height_priority"] is not None and str(Q(packet["height_priority"]))!=packet["height_priority"]):
            return None
        boxes={name:_partition(packet["edges"][name]) for name in NAMES}
        leaves=sum(map(len,boxes.values()))
        if leaves>packet["leaf_budget"]:
            return None
        numbers={}
        for name,intervals in boxes.items():
            Llo,Lhi,Ulo,Uhi=None,None,None,None
            for left,right in intervals:
                (zmin,zmax),(wmin,wmax)=_leaf(lengths,radii,name,left,right)
                min_bound=min(v.hi for v in wmin)
                max_bound=max(v.lo for v in wmax)
                Llo=zmin.lo if Llo is None else min(Llo,zmin.lo)
                Lhi=min_bound if Lhi is None else min(Lhi,min_bound)
                Ulo=max_bound if Ulo is None else max(Ulo,max_bound)
                Uhi=zmax.hi if Uhi is None else max(Uhi,zmax.hi)
            numbers[name]=(Llo,Lhi,Ulo,Uhi)
        Llo,Lhi=(min(v[j] for v in numbers.values()) for j in (0,1))
        Ulo,Uhi=(max(v[j] for v in numbers.values()) for j in (2,3))
        if not Llo<=Lhi or not Ulo<=Uhi:
            return None
        body={"schema":"uru.02f5f.mixed-edge-envelope.v1","source":packet["sha256"],
              "ordered_lengths":list(map(str,lengths)),"radius_squared":list(map(str,radii)),
              "L":_pair(Llo,Lhi),"U":_pair(Ulo,Uhi),"checked_leaves":leaves,
              "original_radius_derivative":guard(lengths)[8].wire(),
              "edges":{name:{"L":_pair(v[0],v[1]),"U":_pair(v[2],v[3]),"leaves":len(boxes[name])}
                       for name,v in numbers.items()},
              "active_lower_candidates":[name for name,v in numbers.items() if v[0]<=Lhi],
              "active_upper_candidates":[name for name,v in numbers.items() if v[3]>=Ulo]}
        return {**body,"sha256":digest(body)}
    except (TypeError,ValueError,ArithmeticError,ZeroDivisionError):
        return None
