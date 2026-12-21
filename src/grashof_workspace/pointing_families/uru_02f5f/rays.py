"""Numerical missing-ray proposals admitted only by the original directed reader."""
from fractions import Fraction as Q
from functools import reduce
from math import asin,atan2,cos,gcd,hypot,radians,sin,sqrt

from ..uru_02f.request import digest
from ..uru_02f3.directions import heading,verify_heading
from .edge_math import NAMES,coordinate
from .scope import CORRECTED


ETA=radians(10)
S15,C15=sin(radians(15)),cos(radians(15))
SCHEMA="uru.02f5f.signed-missing-ray.v1"
FIELDS={"schema","physical_id","full_task","family","ray","proof","sha256"}


def _embed(p,z,u,v,lateral,s,c):
    D=s+c*u
    length=hypot(D,c*v)
    if abs(z)>=length:
        return None
    theta=asin(z/length)-atan2(c*v,D)
    projection=D*cos(theta)-c*v*sin(theta)
    yaw=atan2(p[1],p[0])-atan2(c*lateral,projection)
    axis=u*cos(theta)-v*sin(theta)
    up=u*sin(theta)+v*cos(theta)
    return theta,(axis*cos(yaw)-lateral*sin(yaw),axis*sin(yaw)+lateral*cos(yaw),up)


def _mixed_columns(lengths,r2,P,t):
    a,b,c=lengths
    k,h=b-c*P,c*t
    A=(r2-a*a-b*b-c*c+2*b*c*P)/(2*a)
    R=k*k+h*h
    if R<=A*A:
        return None
    J=sqrt(R-A*A)
    ce,se=(k*A-h*J)/R,(h*A+k*J)/R
    s=sqrt(a*a+b*b+2*a*b*ce)
    gamma=atan2(b*se,a+b*ce)
    cb,sb=(b+a*ce)/s,a*se/s
    return s,gamma,-P*cb+t*sb,P*sb+t*cb


def _path_points(partition):
    for edge in NAMES:
        descriptors=(partition or {}).get("edges",{}).get(edge) or [""]
        parameters={float(t) for at in descriptors for lo,hi in (coordinate(at),)
                    for t in (lo,(lo+hi)/2,hi)}
        for p in sorted(parameters):
            if edge=="planar":
                yield 2*p-1,1.
            elif edge=="swivel":
                yield 2*p-1,0.
            else:
                yield (-1. if edge=="lower-bend" else 1.),p


def _mixed_rays(lengths,tip,partition):
    a,b,c=lengths
    r2=sum(u*u for u in tip)
    from_edges=tuple(_path_points(partition))
    inward=tuple(1-2.**(-power) for power in (1,3,5,8,12,16,20,24,28,32))
    seeds={(x*w,.5+(y-.5)*w) for x,y in from_edges for w in inward}
    # The planar graph has zero lateral component, which is itself strict
    # wrist failure away from a bend endpoint. Preserve it when narrowing.
    seeds.update((x*w,1.) for x,y in from_edges if y==1. for w in inward)
    seeds.update((x,y) for x,y in from_edges if abs(x)<1 and 0<y<=1)
    seeds.update((t,w) for t in (-.75,-.5,-.25,0.,.25,.5,.75) for w in (.2,.5,.8))
    for xi,amount in sorted(seeds):
        t=xi*S15
        P=(C15+(1-C15)*amount)*sqrt(1-t*t)
        columns=_mixed_columns((a,b,c),r2,P,t)
        if columns is None:
            continue
        s,gamma,u,v=columns
        side2=0. if amount==1. else 1-P*P-t*t
        if side2<0:
            continue
        wrist_margin=min(S15-abs(t),S15*sqrt(1-t*t)-sqrt(side2))
        if wrist_margin<=0:
            continue
        for reflect in (1,-1):
            z=reflect*tip[2]
            for sign in (1,-1):
                known=_embed(tip,z,u,v,sign*sqrt(side2),s,c)
                if known is None:
                    continue
                theta,ray=known
                shoulder_margin=ETA-abs(theta-gamma)
                if shoulder_margin>0:
                    yield min(shoulder_margin,wrist_margin),(ray[0],ray[1],reflect*ray[2])


def _shoulder_rays(lengths,tip):
    a,b,c=lengths
    r=hypot(*tip)
    turn=a*cos(ETA)-sqrt(b*b-a*a*sin(ETA)**2)
    low=r-c
    if not 0<low<turn:
        return
    radicand=(b*(r*r-c*c)-c*(a*a-b*b))/(b-c)
    maximizer=sqrt(radicand) if radicand>0 else low
    strongest=max(0.,min(1.,(maximizer-low)/(turn-low)))
    steps={.25,.5,.75}
    for delta in (1/16,1/256,1/4096,1/65536,1/1048576):
        steps.update((delta,1-delta,strongest-delta,strongest+delta))
    for fraction in sorted(t for t in steps if 0<t<1):
        s=low+fraction*(turn-low)
        gamma=atan2(sqrt(max(0.,4*a*a*s*s-(s*s+a*a-b*b)**2)),s*s+a*a-b*b)
        u=(r*r-s*s-c*c)/(2*c*s)
        if not abs(u)<1 or gamma>=ETA:
            continue
        limit=sqrt(1-u*u)
        z=tip[2]
        clamp=max(-limit,min(limit,z/c))
        for v in (clamp, .999999*clamp, .95*clamp, 0.):
            lateral=sqrt(max(0.,1-u*u-v*v))
            for sign in (1,-1):
                got=_embed(tip,z,u,v,sign*lateral,s,c)
                if got is None:
                    continue
                theta,raw=got
                margin=ETA-gamma-abs(theta)
                if margin>0:
                    yield margin,raw


def _primitive(vector,scale):
    integers=tuple(round(i*scale) for i in vector)
    factor=reduce(gcd,integers,0)
    return tuple(i//factor for i in integers) if factor else None


def propose(query,family,*,partition=None,max_attempts=18):
    """Try a geometry-derived signed ray. An undecided attempt returns None."""
    if (query.reason is not None or query.sector != -1 or query.q is None
            or family not in ("mixed","double-shoulder")):
        return None
    if type(max_attempts) is not int or not 1<=max_attempts<=96:
        raise ValueError("unsupported missing-ray proposal budget")
    if sum(v*v for v in query.tip)>sum(query.lengths)**2:
        return None
    lengths=tuple(map(float,query.lengths))
    tip=tuple(map(float,query.tip))
    if family=="mixed":
        values=_mixed_rays(lengths,tip,partition)
    elif query.lengths==CORRECTED:
        values=_shoulder_rays(lengths,tip)
    else:
        return None
    best=sorted(values,reverse=True)[:max_attempts]
    attempts=set()
    for scale in (10**11,10**14,10**8):
        for _,direction in best:
            ray=_primitive(direction,scale)
            if not ray or ray in attempts:
                continue
            if len(attempts)>=max_attempts:
                return None
            attempts.add(ray)
            certificate=heading(query.q,list(ray))
            if certificate["strict_status"]=="NO":
                body={"schema":SCHEMA,"physical_id":query.physical_id,"full_task":query.query_id,
                      "family":family,"ray":list(ray),"proof":certificate}
                receipt={**body,"sha256":digest(body)}
                if not verify(query,receipt):
                    raise ValueError("proposed signed direction failed independent readback")
                return receipt
    return None


def verify(query,receipt):
    if (not isinstance(receipt,dict) or set(receipt)!=FIELDS or receipt["schema"]!=SCHEMA
            or query.reason is not None or query.sector!=-1 or query.q is None
            or receipt["physical_id"]!=query.physical_id or receipt["full_task"]!=query.query_id
            or receipt["family"] not in ("mixed","double-shoulder")
            or receipt["family"]=="double-shoulder" and query.lengths!=CORRECTED
            or receipt["sha256"]!=digest({k:v for k,v in receipt.items() if k!="sha256"})):
        return False
    ray,proof=receipt["ray"],receipt["proof"]
    return (isinstance(ray,list) and len(ray)==3 and any(ray) and all(type(v) is int for v in ray)
            and isinstance(proof,dict) and proof.get("strict_status")=="NO"
            and verify_heading(query.q,ray,proof))
