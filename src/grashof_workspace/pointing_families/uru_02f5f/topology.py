"""Produce a continuous dyadic cover for the Narrow topology reductions."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import FULL_POINTING, digest
from ..uru_02f5e.registry import CLASSES, calibration, make_profile, physical_id


SCHEMA = "uru.02f5f.topology-cover.v1"
PROFILES = {
    ("8/5", "6/5", "1/5"): "02",
    ("19/10", "9/10", "1/5"): "06",
    ("31/20", "7/5", "1/20"): "10",
}
ONE = I.point(1)


def number(v):
    return I.point(Q(v))


def div(a, b):
    if b.lo <= 0:
        raise ValueError("positive denominator required")
    return a * I(1/b.hi, 1/b.lo)


def constants(physical):
    lengths = tuple(str(Q(v)) for v in physical["abc"])
    if lengths not in PROFILES or calibration(physical) != calibration(make_profile(lengths, CLASSES["narrow"])):
        raise ValueError("foreign topology profile or calibrated stops")
    name = PROFILES[lengths]
    a, b, c = map(Q, lengths)
    _, sin_yaw = trig(Q(13), True)
    C, S = trig(Q(10), True)
    V, T = trig(Q(15), True)
    minimum = root(number(a*a+b*b)+trig(Q(175), True)[0].scale(2*a*b))
    maximum = root(number(a*a+b*b-a*b))
    yaw = div(number(c), sin_yaw)
    fold = root(number(a*a)-T.square().scale(b*b))-V.scale(b)
    lower = fold+number(c) if name=="06" else minimum+number(c)
    radius = I(max(lower.lo,yaw.lo), (maximum-number(c)).hi)
    pad = Q(1,2**52)
    band = I(radius.lo-c-pad, maximum.hi+pad)
    return (name,(a,b,c),C,S,V,T,yaw,radius,(band,I(-T.hi-pad,T.hi+pad),I(V.square().lo-pad,Q(1))))


def margins(data, box):
    name,(a,b,c),S10c,S10s,_,T,yaw,radius,_ = data
    s,t,P=box
    H,K = number(a*a+b*b),number(a*a-b*b)
    s2=s.square()
    cb=div(s2-K,s.scale(2*b))
    radical=ONE-cb.square()
    if radical.lo<=0:
        return None
    sb=root(radical)
    rg=div(s2+K,s.scale(2*a))
    sg=sb.scale(b/a)
    u=-P*cb+t*sb
    v=P*sb+t*cb
    D=s+u.scale(c)
    jac = ONE-P.scale(c/b)+div(t*(H-s2),s.scale(2*b)*sb).scale(c/b)
    out={"strict_wrist_radius_derivative":jac}
    if name!="06":
        out["separated_shoulders"]=sg-S10s
    r2=s2+number(c*c)+(s*u).scale(2*c)
    if r2.lo>radius.hi**2 or r2.hi<radius.lo**2:
        return out
    cd, sd = rg*S10c-sg*S10s,sg*S10c+rg*S10s
    cm, sm = rg*S10c+sg*S10s,sg*S10c-rg*S10s
    xp,zp=D*cd-v.scale(c)*sd,D*sd+v.scale(c)*cd
    xm,zm=D*cm-v.scale(c)*sm,D*sm+v.scale(c)*cm
    out.update(forward_upper=xp, forward_lower=xm)
    outside_lower=yaw.square()-xm.square()-T.square().scale(c*c)
    if name=="02":
        out.update(strictly_above_equator=zm, mixed_miss_yaw_envelope=outside_lower)
        return out
    dcb=(ONE+div(K,s2)).scale(1/(2*b))
    dsb=div(-cb*dcb,sb)
    dgamma=div(dsb.scale(b/a),rg)
    dD=ONE+(-P*dcb+t*dsb).scale(c)
    dV=(P*dsb+t*dcb).scale(c)
    if name=="06":
        out.update(above_reflected_band=zm+number("0.3"), polar_yaw_margin=xp-yaw,
                   above_shoulder_band=zp-number("0.3"), opening_central_band=dD*sm+dV*cm+xm*dgamma)
    else:
        out.update(strictly_above_equator=zm)
        if s.lo<=Q("0.65"):
            out["no_polar_below_threshold"]=yaw.square()-xp.square()-T.square().scale(c*c)
        if s.hi>=Q("0.65"):
            out["monotonic_polar_margin"]=dD*cd-dV*sd-zp*dgamma
    return out


def produce(physical):
    """Seal finite box coverage. Point or mesh samples have no role."""
    data=constants(physical)
    top=data[-1]
    out=[]
    stack=[(top,0)]
    while stack:
        box,depth=stack.pop()
        spans=[(v.hi-v.lo)*p for v,p in zip(box,(6,1,1),strict=True)]
        verified=margins(data,box)
        if max(spans)<=Q(1,12) and verified and all(v.lo>0 for v in verified.values()):
            out.append(".")
            continue
        if depth==64 or len(out)>100_000:
            raise ValueError("continuous topology bounds exhausted")
        axis=spans.index(max(spans))
        out.append(str(axis))
        bound=box[axis]
        mid=(bound.lo+bound.hi)/2
        for half in (I(mid,bound.hi),I(bound.lo,mid)):
            stack.append((box[:axis]+(half,)+box[axis+1:],depth+1))
    payload={"schema":SCHEMA,"physical_id":physical_id(physical),"cover":"".join(out),
             "box":[v.json() for v in top],"predicate":"complete signed failure bands"}
    return {**payload,"sha256":digest(payload)}


def witness_candidates(physical):
    from math import ceil, isqrt

    arm,(_,_,_),_,_,_,_,yaw,radius,_=constants(physical)
    ticks=100_000
    equator=[Q((radius.lo+f*(radius.hi-radius.lo))*ticks//1,ticks) for f in
             (Q(1,2),Q(3,4),Q(7,8),Q(5,8))]
    yield "positive",[(r,Q(0),Q(0)) for r in equator]
    yield "negative-central",[(-r,Q(0),Q(0)) for r in equator]
    if arm not in ("06","10"):
        return

    def polar(sign):
        for spread in (Q(1,25),Q(1,12),Q(1,100)):
            x=Q(ceil(yaw.hi*(1+spread)*ticks),ticks)
            for f in (Q(3,4),Q(9,10),Q(5,8),Q(19,20)):
                r=radius.lo+f*(radius.hi-radius.lo)
                height_square=(r*r-x*x)*ticks*ticks
                if height_square>0:
                    yield (-x,Q(0),Q(sign*isqrt(height_square//1),ticks))

    yield "negative-upper",list(polar(1))
    yield "negative-lower",list(polar(-1))


def witnesses(physical):
    """Propose physical nonemptiness witnesses and attach independent disk packets."""
    from ..uru_02f1.request import physical_input
    from ..uru_02f5c.disk import produce as disk
    from ..uru_02f5d.balanced import five_axis

    reduced=five_axis(physical)
    output=[]
    attempts=[]
    for band,options in witness_candidates(physical):
        for tip in options:
            wire=list(map(str,tip))
            q=physical_input({**reduced,"p":wire})
            cover=disk(q,budget=12_000,depth=24)
            attempts.append({"band":band,"tip":wire,"disk":cover["sha256"],"grade":cover["strict_status"]})
            if cover["strict_status"]=="YES":
                output.append({"band":band,"tip":wire,"request":q.identity,"task_id":q.task_id(FULL_POINTING),"disk":cover})
                break
    return {"witnesses":output,"attempts":attempts}
