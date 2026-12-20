"""Independent all-five-position shortcuts, with explicit abstention."""
from __future__ import annotations

import cmath
import math
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import product
from typing import Any

from ..limits import LimitProfile
from ..uru_02e.chart import ChartQuery
from ..uru_02e.lifts import Angles, Branch, Witness, branch_lift
from ._predicate_boxes import finite_box_rule
from ._predicate_math import (
    PI_HI,
    PI_LO,
    Bound,
    SourceDegrees,
    component_list,
    hull,
    interval_projection,
    numeric_angle,
    overlaps,
    projection,
    root,
    source_components,
    sqrt_bounds,
    trig,
)
from ._predicate_math import (
    Interval as I,
)


@dataclass(frozen=True,slots=True)
class RuleResult:
    rule: str
    decision: str
    witness: Witness | None
    certificate: dict[str,Any]

    def as_dict(self) -> dict[str,Any]:
        return {"rule":self.rule,"decision":self.decision,
                "witness":self.witness.as_dict() if self.witness else None,
                "certificate":self.certificate}


@dataclass(frozen=True,slots=True)
class Context:
    query: ChartQuery
    profile: LimitProfile
    domains: SourceDegrees
    degrees: bool
    a: Q
    b: Q
    c: Q
    x: Q
    y: Q
    z: Q
    scale: Q

    @classmethod
    def make(cls,query: ChartQuery,profile: LimitProfile,degrees: SourceDegrees | None) -> Context:
        scale=sum(query.exact_lengths,Q())
        a,b,c=(v/scale for v in query.exact_lengths)
        x,y,z=(v/scale for v in query.exact_target)
        if profile.family!="A" or len(profile.joints)!=5 or (degrees is not None and len(degrees)!=5):
            raise ValueError("expected five Family A joint domains")
        return cls(query,profile,degrees if degrees is not None else source_components(profile),
                   degrees is not None,a,b,c,x,y,z,scale)

    @property
    def r2(self) -> Q:
        return self.x*self.x+self.y*self.y

    @property
    def rho2(self) -> Q:
        return self.r2+self.z*self.z


def _answer(rule: str,data: dict[str,Any] | None=None,witness: Witness | None=None,*,no: bool=False) -> RuleResult:
    return RuleResult(rule,"YES" if witness else "NO" if no else "ABSTAIN",witness,data or {})


def yaw_elbow(p: Context) -> RuleResult:
    """Convex necessary closure inequality on each yaw/elbow component."""
    rule="yaw-elbow"
    receipts=[]
    for u,e in product(component_list(p.domains[0]),component_list(p.domains[2])):
        g2=projection(p.x,p.y,u,p.degrees).square().hi+p.z*p.z
        t=projection(Q(1),Q(),e,p.degrees).scale(2*p.a*p.b)+I.point(p.a*p.a+p.b*p.b)
        k=p.rho2-p.c*p.c
        nearest=max(t.lo,min(t.hi,2*g2-k))
        gap=(nearest+k)**2-4*nearest*g2
        if gap<=0:
            return _answer(rule,{"cause":"closure-relaxation-overlaps"})
        receipts.append({"g2_upper":str(g2),"t":t.json(),"gap":str(gap)})
    return _answer(rule,{"components":receipts,"scale":str(p.scale)},no=True)


def _half_turns(row: Bound | None,degrees: bool) -> tuple[int,...]:
    if row is None:
        return (0,1)
    a,b=row
    period=Q(180) if degrees else (PI_LO+PI_HI)/2
    if b-a>=2*period:
        return (0,1)
    if max(abs(a),abs(b))>10**18:
        return (0,1)
    return tuple({k%2 for k in range(math.floor(a/period)-1,math.ceil(b/period)+2)
                     if overlaps(I(a,b),I.point(k*period) if degrees else
                                 I(*sorted((k*PI_LO,k*PI_HI))))})


def _endpoint_angles(row: Bound | None, degrees: bool) -> tuple[Q,...]:
    if row is None:
        return ()
    return tuple(dict.fromkeys(row))


def _range_at_h(p: Context,h: Q,s: Bound | None,e: Bound | None) -> I:
    """Closed outer range from all rectangle boundaries and interior extrema."""
    a,b,z=p.a,p.b,p.z
    value=p.rho2+a*a+b*b-p.c*p.c
    values=[]
    for v in _endpoint_angles(s,p.degrees):
        co,si=trig(v,p.degrees)
        lead=co.scale(h)-si.scale(z)
        orth=si.scale(h)+co.scale(z)
        g=I.point(value)-lead.scale(2*a)
        values.append(g+interval_projection((I.point(a)-lead).scale(2*b),orth.scale(2*b),e,p.degrees))

    def fixed_elbow(ci: I,si: I) -> None:
        le=I.point(a)+ci.scale(b)
        tr=si.scale(b)
        g=I.point(value)+ci.scale(2*a*b)
        values.append(g+interval_projection((le.scale(h)-tr.scale(z)).scale(-2),
                                           (tr.scale(h)+le.scale(z)).scale(2),s,p.degrees))

    for v in _endpoint_angles(e,p.degrees):
        fixed_elbow(*trig(v,p.degrees))
    for parity in _half_turns(e,p.degrees):
        fixed_elbow(I.point((-1)**parity),I.point(0))
    g2=h*h+z*z
    t=I.point(a*a+b*b)+projection(Q(1),Q(),e,p.degrees).scale(2*a*b)
    if g2 in t:
        values.append(I.point(p.r2-h*h-p.c*p.c))
    return hull(values) if values else I(Q(-2),Q(2))


def _record(p: Context,q: Angles, *, free: tuple[int,...]=(),contact: str | None=None) -> Witness | None:
    c=float(p.c)
    v=c*math.sin(q[4])
    va=(v>0)-(v<0) if abs(v)>1e-15 else 0
    w=math.cos(q[4])
    ws=(w>0)-(w<0) if c and abs(w)>1e-15 else 0
    branch=Branch(q,va,ws,free,contact)
    choices=branch_lift(p.query,p.profile,branch)
    return min(choices,key=lambda x:x.witness_id,default=None)


def _wrist_from_proximal(p: Context,u: float,s: float,e: float) -> Witness | None:
    a,b,c=map(float,(p.a,p.b,p.c))
    x,y,z=map(float,(p.x,p.y,p.z))
    H=x*math.cos(u)+y*math.sin(u)
    J=-x*math.sin(u)+y*math.cos(u)
    D=complex(H,-z)-a*cmath.exp(1j*s)
    k=D*cmath.exp(-1j*(s+e))-b
    if c==0:
        return _record(p,(u,s,e,0.,0.),free=(4,5),contact="zero-terminal")
    if abs(math.hypot(k.real,J,k.imag)-c)>1e-10:
        return None
    axial=math.hypot(k.real,J)
    if not axial:
        return _record(p,(u,s,e,0.,math.copysign(math.pi/2,k.imag)),free=(4,),contact="wrist-pole")
    for sign in (1,-1):
        h=math.atan2(sign*J,sign*k.real)
        v=math.atan2(k.imag,sign*axial)
        result=_record(p,(u,s,e,h,v))
        if result:
            return result
    return None


def _turns(angle: float, lo: float, hi: float, period: float=math.tau) -> tuple[float,...]:
    k=math.ceil((lo-angle)/period)
    shifted=angle+k*period
    return (shifted,) if lo<=shifted<=hi else ()


def _numeric_bounds(row: Bound | None,degrees: bool) -> tuple[float,float]:
    if row is None:
        return -math.pi,math.pi
    low,high=(numeric_angle(x,degrees) for x in row)
    return low,min(low+math.tau,high)


def _try_proximal(p: Context, u: Bound|None,s: Bound|None,e: Bound|None) -> Witness | None:
    """Construct a literal witness via a bracketing continuous coordinate path."""
    args=[_numeric_bounds(row,p.degrees) for row in (u,s,e)]
    (u0,u1),(s0,s1),(e0,e1)=args
    x,y,z=map(float,(p.x,p.y,p.z))
    a,b,c=map(float,(p.a,p.b,p.c))
    yaw0=math.atan2(y,x)
    ys={u0,u1,*_turns(yaw0,u0,u1),*_turns(yaw0+math.pi,u0,u1)}
    candidates:set[tuple[float,float,float]]=set()
    for q in ys:
        h=x*math.cos(q)+y*math.sin(q)
        D=complex(h,-z)
        elbows={e0,e1,*_turns(0.,e0,e1,math.pi),*_turns(math.pi,e0,e1)}
        for v in elbows:
            B=a+b*cmath.exp(1j*v)
            shift=cmath.phase(D)-cmath.phase(B)
            vals={s0,s1,*_turns(shift,s0,s1),*_turns(shift+math.pi,s0,s1)}
            candidates.update((q,t,v) for t in vals)
        for t in (s0,s1):
            B=D*cmath.exp(-1j*t)-a
            shift=cmath.phase(B)
            candidates.update((q,t,v) for v in (*_turns(shift,e0,e1),*_turns(shift+math.pi,e0,e1)))
        co=(abs(D)**2-a*a-b*b)/(2*a*b)
        if -1<=co<=1:
            for v in (math.acos(co),-math.acos(co)):
                shift=cmath.phase(D)-cmath.phase(a+b*cmath.exp(1j*v))
                candidates.update((q,t,el) for t in _turns(shift,s0,s1) for el in _turns(v,e0,e1))

    def gap(q: tuple[float,float,float]) -> float:
        u,s,e=q
        h=x*math.cos(u)+y*math.sin(u)
        j=-x*math.sin(u)+y*math.cos(u)
        d=complex(h,-z)-a*cmath.exp(1j*s)-b*cmath.exp(1j*(s+e))
        return abs(d)**2+j*j-c*c

    scored=sorted((gap(q),q) for q in candidates)
    for f,proximal in scored:
        if abs(f)<=1e-16:
            pose=_wrist_from_proximal(p,*proximal)
            if pose:
                return pose
    if not scored or scored[0][0]*scored[-1][0]>=0:
        return None
    # Connect actual extrema by coordinate segments within one product. Solve
    # the first bracketing scalar sinusoid by bisection.
    prior,far=scored[0][1],scored[-1][1]
    for k in range(3):
        ends=tuple(far[i] if i<=k else prior[i] for i in range(3))
        last=(ends[0],ends[1],ends[2])
        if gap(last)>=0:
            low,high=0.,1.
            for _ in range(58):
                middle=(low+high)/2
                point=tuple(x+middle*(y-x) for x,y in zip(prior,last,strict=True))
                if gap((point[0],point[1],point[2]))<0:
                    low=middle
                else:
                    high=middle
            mid=(low+high)/2
            point=tuple(x+mid*(y-x) for x,y in zip(prior,last,strict=True))
            return _wrist_from_proximal(p,point[0],point[1],point[2])
        prior=last
    return None


def first_three_distance(p: Context, *, find_witness: bool=True) -> RuleResult:
    rule="first-three-distance"
    receipts=[]
    unresolved=[]
    for u,s,e in product(*(component_list(q) for q in p.domains[:3])):
        h=projection(p.x,p.y,u,p.degrees)
        f=hull([_range_at_h(p,H,s,e) for H in {h.lo,h.hi}])
        receipts.append({"yaw_projection":h.json(),"squared_residual":f.json(),
                         "component":[None if q is None else [str(a) for a in q] for q in (u,s,e)]})
        if 0 in f:
            unresolved.append((u,s,e))
    if not unresolved:
        return _answer(rule,{"components":receipts,"scale":str(p.scale)},no=True)
    if find_witness:
        for u,s,e in unresolved:
            w=_try_proximal(p,u,s,e)
            if w:
                return _answer(rule,{"components":receipts,"scope":"numerical common FK witness"},w)
    return _answer(rule,{"components":receipts,"cause":"range contains zero"})


def _at_wrist(p: Context,X: float,J: float,V: float,wrist: int, *, zero: bool=False) -> Witness | None:
    a,b,c,x,y,z=map(float,(p.a,p.b,p.c,p.x,p.y,p.z))
    r2=x*x+y*y
    if J*J>r2+1e-16:
        return None
    free_wrist: tuple[int,...]=(4,5) if zero else (4,) if X==J==0 else ()
    h=math.atan2(wrist*J,wrist*X) if not free_wrist else 0.
    v=0. if zero else math.atan2(V,wrist*math.hypot(X,J))
    C=(r2+z*z+a*a-b*b-c*c)/2
    P=(C-b*X)/a
    for H in {math.sqrt(max(0.,r2-J*J)),-math.sqrt(max(0.,r2-J*J))}:
        tsq=H*H+z*z-P*P
        if tsq<-1e-16:
            continue
        for T in {math.sqrt(max(0.,tsq)),-math.sqrt(max(0.,tsq))}:
            free=free_wrist
            if r2:
                u=math.atan2(y,x)-math.atan2(J,H)
            else:
                u=0.
                free=(*free,1)
            if H or z:
                s=math.atan2(-z,H)-math.atan2(T,P)
            else:
                s=0.
                free=(*free,2)
            if b+X or V:
                e=math.atan2(T,P-a)-math.atan2(V,b+X)
            else:
                e=0.
                free=(*free,3)
            pose=_record(p,(u,s,e,h,v),free=tuple(sorted(free)),
                         contact="wrist-reduced-signed" if not zero else "zero-terminal")
            if pose:
                return pose
    return None


def _sector_candidates(
    radius: tuple[float,float],arc: tuple[float,float],jrange: tuple[float,float],
    a: float,b: float,C: float,
) -> list[tuple[float,float]]:
    """Finite stationary/corner targets of the clipped elliptical objective."""
    r0,r1=radius
    t0,t1=arc
    j0,j1=jrange
    raw: list[tuple[float,float]]=[]
    for t in (t0,t1):
        co,si=math.cos(t),math.sin(t)
        rr=[r0,r1,b*C*co/(b*b*co*co+a*a*si*si)]
        if si:
            rr.extend((j0/si,j1/si))
        raw.extend((r*co,r*si) for r in rr if r0<=r<=r1)
    for r in (r0,r1):
        if not r:
            raw.append((0.,0.))
            continue
        ts=[t0,t1]
        for angle in (0.,math.pi):
            ts.extend(_turns(angle,t0,t1))
        denom=(b*b-a*a)*r
        if denom and abs(b*C/denom)<=1:
            phi=math.acos(b*C/denom)
            ts.extend((*_turns(phi,t0,t1),*_turns(-phi,t0,t1)))
        for J in (j0,j1):
            if abs(J)<=r:
                phi=math.asin(J/r)
                ts.extend((*_turns(phi,t0,t1),*_turns(math.pi-phi,t0,t1)))
        raw.extend((r*math.cos(t),r*math.sin(t)) for t in ts)
    raw.extend(((C/b,0.),(C/b,j0),(C/b,j1)))
    slack=1e-14
    return [(x,j) for x,j in raw if r0-slack<=math.hypot(x,j)<=r1+slack and
            j0-slack<=j<=j1+slack and (x==j==0 or
                bool(_turns(math.atan2(j,x),t0-slack,t1+slack)))]


def base_wrist(p: Context, *, find_witness: bool=True) -> RuleResult:
    """Signed annular-sector candidate extrema and exact strip/ellipse rejections."""
    rule="base-wrist-ellipse"
    C=(p.rho2+p.a*p.a-p.b*p.b-p.c*p.c)/2
    all_cells: list[dict[str,Any]]=[]
    numeric=[]
    for u,h,v in product(*(component_list(p.domains[i]) for i in (0,3,4))):
        J=projection(p.y,-p.x,u,p.degrees)
        w=projection(Q(1),Q(),v,p.degrees).scale(p.c)
        X=w*projection(Q(1),Q(),h,p.degrees)
        Jw=w*projection(Q(),Q(1),h,p.degrees)
        low,high=max(J.lo,Jw.lo),min(J.hi,Jw.hi)
        if low>high:
            all_cells.append({"cause":"signed-lateral-strip","gap":str(low-high)})
            continue
        bound=(X.scale(p.b)-I.point(C)).square()+I(low,high).square().scale(p.a*p.a)
        gap=bound.lo-p.a*p.a*p.rho2
        if gap>0:
            all_cells.append({"cause":"ellipse-rectangle-relaxation","gap":str(gap),"X":X.json()})
            continue
        # Verify witnesses against the literal stop profile after the signed
        # inverse. Candidate enumeration supplies no rejection certificate.
        numeric.append((w,I(low,high),h))
    if not numeric:
        return _answer(rule,{"component_proofs":all_cells,"scale":str(p.scale)},no=True)
    if find_witness and p.domains[1] is None and p.domains[2] is None:
        a,b,c,Cf=map(float,(p.a,p.b,p.c,C))
        for w,j,h in numeric:
            t0,t1=_numeric_bounds(h,p.degrees)
            for sign,lo,hi in ((1,max(w.lo,Q()),w.hi),(-1,max(-w.hi,Q()),-w.lo)):
                if lo>hi:
                    continue
                shift=math.pi if sign<0 else 0.
                pairs=_sector_candidates((float(lo),float(hi)),(t0+shift,t1+shift),
                                         (float(j.lo),float(j.hi)),a,b,Cf)
                pairs.sort(key=lambda pair: ((b*pair[0]-Cf)**2+a*a*pair[1]**2,pair))
                for axial,lateral in pairs:
                    mag=math.hypot(axial,lateral)
                    if mag>c+1e-16:
                        continue
                    Z=math.sqrt(max(0.,c*c-mag*mag))
                    for V in {Z,-Z}:
                        pose=_at_wrist(p,axial,lateral,V,sign,zero=not c)
                        if pose:
                            return _answer(rule,{"scope":"sector extremum checked by literal FK"},pose)
    return _answer(rule,{"component_proofs":all_cells,"cause":"sector/ellipse remainder"})


def _locked_angle(components: tuple[Bound,...] | None) -> Q | None:
    if components is not None and len(components)==1 and components[0][0]==components[0][1]:
        return components[0][0]
    return None


def fixed_wrist_pitch(p: Context) -> RuleResult:
    """Exact zero or named pole pitch, with four free joints."""
    rule="fixed-wrist-pitch"
    if any(v is not None for v in p.domains[:4]):
        return _answer(rule)
    original=_locked_angle(p.domains[4])
    if original is None:
        return _answer(rule)
    v=original%360 if p.degrees else original
    a,b,c=p.a,p.b,p.c
    if p.degrees and v in (90,270):
        sign=1 if v==90 else -1
        R=b*b+c*c
        num=p.rho2-a*a-R
        disc=4*a*a*R-num*num
        payload={"radial_discriminant":str(disc),"pitch_semantics":"named pole"}
        if disc<0:
            return _answer(rule,payload,no=True)
        ns=math.sqrt(float(disc))
        e=math.atan2(ns,float(num))-math.atan2(sign*float(c),float(b))
        u=math.atan2(float(p.y),float(p.x))
        s=math.atan2(-float(p.z),math.sqrt(float(p.r2)))-math.atan2(ns,float(2*a*a+num))
        pose=_record(p,(u,s,e,0.,math.copysign(math.pi/2,sign)),free=(4,),contact="wrist-pole")
        return _answer(rule,payload,pose)
    if v!=0:
        return _answer(rule)
    stops={Q(-1),Q(1)}
    for k in (a+b,b-a):
        if c*k:
            t=(p.rho2-k*k-c*c)/(2*c*k)
            if abs(t)<=1:
                stops.add(t)
    candidates={}
    covered=False
    for t in sorted(stops,key=lambda v:(-abs(v),v)):
        j2=c*c*(1-t*t)
        g2=p.rho2-j2
        L=b+c*t
        num=g2-a*a-L*L
        delta=4*a*a*L*L-num*num
        candidates[str(t)]=[str(j2),str(delta)]
        if j2>p.r2 or delta<0:
            continue
        covered=True
        # Use the exact discriminant before converting to atan2. Computing
        # H²+z²-P² in floats here loses row 1587 just inside extension.
        for J in {math.sqrt(float(j2)),-math.sqrt(float(j2))}:
            H=math.sqrt(float(p.r2-j2))
            u=math.atan2(float(p.y),float(p.x))-math.atan2(J,H) if p.r2 else 0.
            h=math.atan2(J,float(c*t)) if c else 0.
            for sign in (1,-1):
                root_d=sign*math.sqrt(float(delta))
                e=math.atan2(root_d,float(num if L>0 else -num)) if L else 0.
                distal=math.atan2(root_d if L>0 else -root_d,float(2*a*a+num))
                s=math.atan2(-float(p.z),H)-distal if g2 else 0.
                free=tuple(i for i,condition in ((1,not p.r2),(2,not g2),(3,not L),(4,not c)) if condition)
                pose=_record(p,(u,s,e,h,0.),free=free,contact="zero-pitch-factored-triangle")
                if pose:
                    return _answer(rule,{"zero_pitch_factors":candidates},pose)
    return _answer(rule,{"zero_pitch_factors":candidates},no=not covered)


def _minpoly(a: Q,b: Q,c: Q,l: Q,h: Q) -> Q:
    values=[(a*t+b)*t+c for t in (l,h)]
    if a>0 and l<=-b/(2*a)<=h:
        values.append(c-b*b/(4*a))
    return min(values)


def symmetric_pitch(p: Context) -> RuleResult:
    rule="symmetric-pitch"
    if any(d is not None for d in p.domains[:4]) or p.domains[4] is None:
        return _answer(rule)
    half=PI_LO/2 if not p.degrees else Q(90)
    largest=max(abs(t) for interval in p.domains[4] for t in interval)
    if largest>=half:
        return _answer(rule)
    a,b,c=p.a,p.b,p.c
    vmax2=c*c*projection(Q(),Q(1),(-largest,largest),p.degrees).square().hi
    lateral=sqrt_bounds(max(Q(),c*c-vmax2-p.r2)).lo
    split=sqrt_bounds(max(Q(),c*c-vmax2))
    C=(p.rho2-a*a-b*b-c*c)/2
    tests=[]
    for sign in (-1,1):
        linear=-2*sign*b*(C+a*a)
        for coeff,free,l,h in (
            (b*b-a*a,C*C-a*a*(b*b+vmax2),lateral,min(c,split.hi)),
            (b*b,C*C-a*a*(b*b+c*c),max(lateral,split.lo),c),
        ):
            if l<=h:
                tests.append(_minpoly(coeff,linear,free,l,h))
    no=bool(tests) and min(tests)>0
    return _answer(rule,{"gaps":[str(v) for v in tests],"V2_upper":str(vmax2)},no=no)


def coupled_elbow_pitch(p: Context, max_boxes: int=256) -> RuleResult:
    rule="coupled-elbow-pitch"
    elbow,pitch=p.domains[2],p.domains[4]
    quarter=Q(90) if p.degrees else PI_LO/2
    half=Q(180) if p.degrees else PI_LO
    if elbow is None or pitch is None or any(lo<=0 or hi>=half for lo,hi in elbow):
        return _answer(rule)
    if any(lo<-half or hi>=quarter for lo,hi in pitch):
        return _answer(rule)
    pmax=max(hi for _,hi in pitch)
    a,b,c=p.a,p.b,p.c
    V=max(Q(),trig(pmax,p.degrees)[1].hi)*c
    if V>=c:
        return _answer(rule)
    X=sqrt_bounds(c*c-V*V).hi
    stack=[(lo,hi,str(i)) for i,(lo,hi) in enumerate(elbow)]
    leaves: list[list[str]]=[]
    for _ in range(max_boxes):
        if not stack:
            return _answer(rule,{"leaves":leaves,"positive_terminal_vertical_upper":str(V)},no=True)
        low,high,path=stack.pop()
        co=projection(Q(1),Q(),(low,high),p.degrees)
        R2=I.point(a*a+b*b)+co.scale(2*a*b)
        gap=R2.lo-(sqrt_bounds(p.rho2).hi+c)**2
        if gap>0:
            leaves.append([path,"radius",str(gap)])
            continue
        vertical=root(I.point(1)-co.square()).scale(a)
        fore=I.point(b)+co.scale(a)
        B=max(abs(fore.lo),abs(fore.hi))
        # For fixed elbow the best negative distal dot product is bounded
        # by |B| sqrt(c²−V²)+L V once unconstrained apex L c/R ≥ V.
        if vertical.lo*c>=V*sqrt_bounds(max(Q(),R2.hi)).hi:
            gap=R2.lo+c*c-2*(B*X+vertical.hi*V)-p.rho2
            if gap>0:
                leaves.append([path,"angular-radius",str(gap)])
                continue
        if high-low<=Q(1,10**8) or len(path)>=25:
            break
        mid=(low+high)/2
        stack.extend(((low,mid,path+"0"),(mid,high,path+"1")))
    return _answer(rule,{"leaves":leaves,"cause":"proof-budget-or-contact"})


def _arc_membership(x: I,y: I,row: Bound,degrees: bool) -> bool | None:
    """Membership of a nonzero direction in a closed source-angle arc."""
    lo,hi=row
    if hi-lo >= (360 if degrees else 2*PI_HI):
        return True
    if hi-lo > (180 if degrees else PI_LO):
        mid=(lo+hi)/2
        return _union_membership((_arc_membership(x,y,(lo,mid),degrees),
                                  _arc_membership(x,y,(mid,hi),degrees)))
    c0,s0=trig(lo,degrees)
    lf=c0*y-s0*x
    if lo==hi:
        dot=c0*x+s0*y
        if 0 not in lf or dot.hi<0:
            return False
        if lf.lo==lf.hi==0 and dot.lo>0:
            return True
        return None
    c1,s1=trig(hi,degrees)
    rt=x*s1-y*c1
    if min(lf.hi,rt.hi)<0:
        return False
    if min(lf.lo,rt.lo)>=0:
        return True
    return None


def _union_membership(answers: tuple[bool | None,...]) -> bool | None:
    return True if True in answers else None if None in answers else False


def _direction_membership(x: I,y: I,domains: tuple[Bound,...] | None,
                          degrees: bool) -> bool | None:
    if domains is None:
        return True
    return _union_membership(tuple(_arc_membership(x,y,row,degrees) for row in domains))


def zero_terminal(p: Context) -> RuleResult:
    """All signed bearing and elbow branches when the terminal is absent."""
    rule="zero-terminal-proximal"
    if p.c:
        return _answer(rule)
    co=(p.rho2-p.a*p.a-p.b*p.b)/(2*p.a*p.b)
    if abs(co)>1:
        return _answer(rule,{"cos_elbow":str(co),"reason":"exact proximal radius"},no=True)
    sine=sqrt_bounds(1-co*co)
    c3=I.point(co)
    z=I.point(p.z)
    rr=sqrt_bounds(p.r2)
    branches=[]
    checks=[]
    bearings=(1,-1) if p.r2 else (0,)
    elbows=(1,-1) if sine.hi else (0,)
    for bearing,elbow in product(bearings,elbows):
        X,Y=I.point(bearing*p.x),I.point(bearing*p.y)
        H=rr.scale(bearing)
        S3=sine.scale(elbow)
        A=I.point(p.a+p.b*co)
        B=S3.scale(p.b)
        # Conjugate product (H - iz) * (a + b cos(e) - i b sin(e)).
        SX,SY=H*A-z*B,-H*B-z*A
        m=(
            _direction_membership(X,Y,p.domains[0],p.degrees) if p.r2 else True,
            _direction_membership(SX,SY,p.domains[1],p.degrees) if p.rho2 else True,
            _direction_membership(c3,S3,p.domains[2],p.degrees),
        )
        checks.append(m)
        branches.append({"bearing_sign":bearing,"elbow_sign":elbow,
                         "source_membership":m,"shoulder_direction":[SX.json(),SY.json()]})
        if m==(True,True,True):
            yf=0. if not p.r2 else math.atan2(float(bearing*p.y),float(bearing*p.x))
            ef=math.atan2(float(elbow)*math.sqrt(float(1-co*co)),float(co))
            sf=0. if not p.rho2 else (
                math.atan2(-float(p.z),bearing*math.sqrt(float(p.r2)))-
                math.atan2(float(p.b)*math.sin(ef),float(p.a+p.b*co))
            )
            free=tuple(i for i,flag in ((1,not p.r2),(2,not p.rho2),(4,True),(5,True)) if flag)
            pose=_record(p,(yf,sf,ef,0.,0.),free=free,contact="zero-terminal-proximal")
            if pose:
                return _answer(rule,{"cos_elbow":str(co),"branches":branches,
                                     "scope":"numerical common pose from exact branch tests"},pose)
    return _answer(rule,{"cos_elbow":str(co),"branches":branches},
                   no=all(False in m for m in checks))


def _box_result(p: Context,budget: int,use_wrist: bool) -> RuleResult:
    rule="five-stop-boxes" if use_wrist else "first-three-boxes"
    receipt=finite_box_rule(p.query.exact_lengths,p.query.exact_target,p.domains,p.degrees,
                            max_boxes=budget,use_wrist=use_wrist)
    return _answer(rule,receipt.as_dict() if receipt else {"cause":"profile unsupported"},
                   no=receipt is not None and receipt.status=="NO")


DEFAULT_RULES=("yaw-elbow","fixed-wrist-pitch","base-wrist-ellipse","symmetric-pitch",
               "coupled-elbow-pitch","first-three-distance","five-stop-boxes")


def analytical_rules(
    query: ChartQuery,profile: LimitProfile,*,degrees: SourceDegrees|None=None,
    names: tuple[str,...]|None=None,box_budget: int=8192,
) -> tuple[RuleResult,...]:
    """Attempt independent rules in order, preserving each result until decision.

    An explicit degrees argument declares exact source-angle components in
    named degrees. Otherwise stop arithmetic uses literal lifted radians.
    Numerical candidate witnesses always pass the physical profile and FK.
    """
    p=Context.make(query,profile,degrees)
    dispatch: dict[str,Callable[[Context],RuleResult]]={
        "yaw-elbow":yaw_elbow,"first-three-distance":first_three_distance,
        "zero-terminal-proximal":zero_terminal,
        "base-wrist-ellipse":base_wrist,"fixed-wrist-pitch":fixed_wrist_pitch,
        "symmetric-pitch":symmetric_pitch,"coupled-elbow-pitch":coupled_elbow_pitch,
        "first-three-boxes":lambda p:_box_result(p,box_budget,False),
        "five-stop-boxes":lambda p:_box_result(p,box_budget,True),
    }
    answers=[]
    path=names if names is not None else (
        DEFAULT_RULES if p.c else ("zero-terminal-proximal",*DEFAULT_RULES)
    )
    for key in path:
        result=dispatch[key](p)
        answers.append(result)
        if result.decision!="ABSTAIN":
            break
    return tuple(answers)


def replay_rule(
    query: ChartQuery,profile: LimitProfile,record: RuleResult,*,degrees: SourceDegrees|None=None,
    box_budget: int=8192,
) -> bool:
    """Replay the required proof inventory from the bare geometry and profile."""
    return analytical_rules(query,profile,degrees=degrees,names=(record.rule,),
                            box_budget=box_budget)==(record,)
