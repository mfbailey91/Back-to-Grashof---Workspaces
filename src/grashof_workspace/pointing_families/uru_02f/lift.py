"""Recover all signed physical lifts from a terminal chart coordinate."""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import product

from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle, PhysicalJointLimit
from ..uru_02e.chart import ChartQuery, Scalar
from ..uru_02e.lifts import Branch, Witness, branch_lift, validate_profile
from .coordinates import Geometry, Q, Quad
from .cuts import Endpoints, Unit

Expr = dict[int,Quad]


@dataclass(frozen=True, slots=True)
class SignedBranch(Branch):
    signs: tuple[int,int,int,int,int]

    @property
    def label(self) -> str:
        return "/".join(f"{key}{s:+d}" for key,s in zip("JHTVw",self.signs,strict=True))


@dataclass(frozen=True, slots=True)
class Sheet:
    signs: tuple[int,int,int,int,int]
    components: tuple[tuple[Expr,Expr],...]
    free: tuple[int,...]

    @property
    def id(self) -> str:
        return "".join({-1:"-",0:"0",1:"+"}[s] for s in self.signs)


def term(*pairs: tuple[int,Quad]) -> Expr:
    return {k:v for k,v in pairs if v}


def scale(a: Expr,c: Q) -> Expr:
    return {k:v*c for k,v in a.items() if c and v}


def summed(a: Expr,b: Expr) -> Expr:
    return term(*[(k,a.get(k,Quad(Q(0)))+b.get(k,Quad(Q(0)))) for k in a.keys()|b.keys()])


def times(a: Expr,b: Expr,roots: tuple[Quad,...]) -> Expr:
    res: Expr={}
    for i,v in a.items():
        for j,w in b.items():
            k=i^j
            product_=v*w
            for n,g in enumerate(roots):
                if (i&j)&(1<<n):
                    product_*=g
            res[k]=res.get(k,Quad(Q(0)))+product_
    return {k:v for k,v in res.items() if v}


def exact_sign(expr: Expr,roots: tuple[Quad,...]) -> int:
    """Recursive ordered-radical sign. No linear independence needed."""
    terms={k:v for k,v in expr.items() if v}
    if not terms:
        return 0
    if len(terms)==1:
        k,v=next(iter(terms.items()))
        return 0 if any(k&(1<<i) and not r for i,r in enumerate(roots)) else v.sign()
    mask=max(terms).bit_length()
    if not mask:
        return terms[0].sign()
    bit=1<<(mask-1)
    a={k:v for k,v in terms.items() if not k&bit}
    b={k^bit:v for k,v in terms.items() if k&bit}
    la,lb=exact_sign(a,roots),exact_sign(b,roots)
    if not roots[mask-1]:
        return la
    if not la or not lb or la==lb:
        return la or lb
    square=times(b,b,roots)
    f={k:-v*roots[mask-1] for k,v in square.items()}
    return la*exact_sign(summed(times(a,a,roots),f),roots)


def allowed_circle(
    real: Expr,imag: Expr,roots: tuple[Quad,...],joint: PhysicalJointLimit,mapped: Endpoints,
) -> bool:
    def covers(direction: Unit) -> tuple[int,int]:
        c,s=direction
        return (exact_sign(summed(scale(imag,c),scale(real,-s)),roots),
                exact_sign(summed(scale(real,c),scale(imag,s)),roots))

    idx=joint.order
    domain=joint.source_domain()
    if isinstance(domain,LockedAngle):
        lock_cross,lock_dot=covers(mapped[idx,domain.value])
        return not lock_cross and lock_dot>0
    if not isinstance(domain,LiftedIntervalSet):
        return True
    for component in domain.components:
        lower=mapped[idx,component.lower]
        upper=mapped[idx,component.upper]
        c0,s0=lower
        c1,s1=upper
        cross=c0*s1-s0*c1
        dot=c0*c1+s0*s1
        principal=math.atan2(float(cross),float(dot))
        if cross<0:
            principal+=math.tau
        # Exact unit vectors fix the fractional arc. The literal lifted
        # endpoints identify the integer number of turns. Terms entering
        # this routine have already matched their principal phases.
        width=component.upper-component.lower
        turns=round((width-principal)/math.tau)
        if turns>0:
            return True
        a,_=covers(lower)
        b,_=covers(upper)
        if cross>0 or (cross==0 and dot<0):
            if a>=0 and b<=0:
                return True
        elif cross<0:
            if a>=0 or b<=0:
                return True
        elif not a and covers(lower)[1]>0:
            return True
    return False


def sheets(g: Geometry,x: Quad,s: Quad) -> tuple[tuple[Quad,...],tuple[Sheet,...]]:
    roots=g.roots(x,s)
    signs=tuple(r.sign() for r in roots)
    if min(signs)<0:
        return roots,()
    p=g.p(x)
    b=p-g.a
    a=g.b+x
    one=Quad(Q(1))
    result=[]
    free=[]
    if not g.r2:
        free.append(1)
    if not g.z and not roots[1]:
        free.append(2)
    if not a and not roots[3]:
        free.append(3)
    if not roots[4] or not g.c:
        free.append(4)
    if not g.c:
        free.append(5)
    for j,h,t,v,w in product(*[(0,) if not i else (1,-1) for i in signs]):
        components=(
            (term((2,one*(g.x*h)),(1,one*(g.y*j))),
             term((2,one*(g.y*h)),(1,one*(-g.x*j)))),
            (term((2,p*h),(4,one*(-g.z*t))),
             term((6,one*(-h*t)),(0,-p*g.z))),
            (term((0,b*a),(12,one*(t*v))),
             term((4,a*t),(8,-b*v))),
            (term((0,x*w)),term((1,one*(j*w)))),
            (term((16,one*w)),term((8,one*v))),
        )
        result.append(Sheet((j,h,t,v,w),components,tuple(free)))
    return roots,tuple(result)


def exclusion_mask(sheet: Sheet,roots: tuple[Quad,...],profile: LimitProfile,mapped: Endpoints) -> int:
    mask=0
    for i,(joint,(re,im)) in enumerate(zip(profile.joints,sheet.components,strict=True),1):
        if i not in sheet.free and not allowed_circle(re,im,roots,joint,mapped):
            mask|=1<<(i-1)
    return mask


def _float_value(expr: Expr,roots: tuple[float,...]) -> float:
    return math.fsum(float(v)*math.prod(r for i,r in enumerate(roots) if k&(1<<i))
                     for k,v in expr.items())


def angles(sheet: Sheet,roots: tuple[Quad,...], *, certified: bool=False) -> SignedBranch | None:
    r=tuple(math.sqrt(max(0.,float(v))) for v in roots)
    q=[]
    for i,(re,im) in enumerate(sheet.components,1):
        if i in sheet.free:
            q.append(0.)
            continue
        a,b=_float_value(re,r),_float_value(im,r)
        if certified:
            if (not b or abs(b)<1e-15*max(abs(a),1e-300)) and not exact_sign(im,roots):
                b=0.
            if (not a or abs(a)<1e-15*max(abs(b),1e-300)) and not exact_sign(re,roots):
                a=0.
        if not a and not b:
            return None
        q.append(math.atan2(b,a))
    u,s,e,h,v=q
    sign_v,sign_w=sheet.signs[3:]
    contact=("zero-terminal" if 5 in sheet.free else "distal-collapse" if 3 in sheet.free else
             "wrist-pole" if 4 in sheet.free else "projection-fold" if not sign_v else None)
    return SignedBranch((u,s,e,h,v),sign_v,sign_w,sheet.free,contact,sheet.signs)


def lift_pair(query: ChartQuery,profile: LimitProfile,X: Scalar,S: Scalar) -> tuple[Witness,...]:
    """Lift one dimensional (X,S) pair with S in squared model lengths."""
    validate_profile(profile)
    if not query.ideal_reachable:
        return ()
    L=sum(query.exact_lengths)
    r,branches=sheets(Geometry.normalized(query),Quad(Q(X)/L),Quad(Q(S)/(L*L)))
    found: list[Witness]=[]
    for sheet in branches:
        b=angles(sheet,r,certified=True)
        if b is not None:
            found.extend(branch_lift(query,profile,b))
    return tuple(found)
