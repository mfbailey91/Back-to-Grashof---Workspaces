"""P155's strict opposing-wrist infimum evaluated at the planar contact."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import FULL_POINTING, digest
from ..uru_02f5c import boundary

P=I.point
SCHEMA="uru.02f5e.p155-contact-point.v2"
DIAGNOSTIC_PAD=Q(1,2**44)
A,B,C=boundary.LENGTHS
K=A*A-B*B
H=A*A+B*B
L=2*A*B
U=trig(Q(15),True)[1]
PITCH=trig(Q(15),True)[0]
S10=trig(Q(10),True)[1]
C10=trig(Q(10),True)[0]


def div(a,b):
    if b.lo<=0:
        raise ValueError("nonpositive denominator in contact evaluation")
    return a*I(1/b.hi,1/b.lo)


def wrist(s):
    q=div(P(K)-s.square(),s.scale(2*B))
    return q,root(P(1)-q.square())


@lru_cache(maxsize=1)
def constants():
    h0=div(P(C),boundary.sin(13))
    outer=root(P(K))-P(C)
    s0=h0-P(C)
    q0,t0=wrist(s0)
    shat=root(outer.square()-PITCH.square().scale(C*C))+U.scale(C)
    qhat,that=wrist(shat)
    root_A=qhat*PITCH.square()-that*U
    shat2=root(outer.square()-P(C*C))
    q_min,_=wrist(shat2)
    recip_d0=root(h0.square()-P(C*C))
    q_s_abs=(P(1)+div(P(K),s0.square())).scale(1/(2*B))
    ratio=P(1)+div(q0*U,t0)
    D_s=P(1)-(q_s_abs*ratio).scale(C)
    eight=P(Q(4,5))
    q8,t8=wrist(eight)
    F8=eight.square()+P(C*C)+eight.scale(2*C)*(q8*PITCH.square()+t8*U)-outer.square()
    m=P(1)-PITCH.scale(C/B)
    n=U.scale(C/B)
    j=lambda r2:r2-P(C*C)-PITCH.scale(C*K/B)-m.scale(H)
    J=I(j(h0.square()).lo,j(outer.square()).hi)
    cos20,sin20=boundary.cos(20),boundary.sin(20)
    margins={"root_A_positive":root_A,"q_minus_sin20":q_min-sin20,
             "Ds_positive":D_s,"Zs_parenthesis":recip_d0*cos20-sin20.scale(C),
             "straight_root_below_0_8":F8,"s_over_b_above_one":s0-P(B),
             "q0_below_cos20":cos20-q0,"P_above_0_93":PITCH.square()-P(Q(93,100)),
             "straight_derivative_scaled":-outer.scale(Q(155,1000))+P(C*Q(165,100)*Q(93,100))-div(sin20,cos20).scale(C),
             "m_positive":m,"n_positive":n,"J_negative":-J,"quadratic_sign":m.square().scale(L*L)-J.square()}
    if any(v.lo<=0 for v in margins.values()) or q8!=P(Q(13,20)):
        raise ValueError("continuous contact lemma needs a stricter scalar bound")
    return h0,outer,m,n,margins


def height(s):
    q,t=wrist(s)
    u=q*PITCH+t*U
    v=t*PITCH-q*U
    cg=div(s.square()+P(K),s.scale(2*A))
    sg=t.scale(B/A)
    sin_delta=sg*C10-cg*S10
    cos_delta=cg*C10+sg*S10
    return (s+u.scale(C))*sin_delta+v.scale(C)*cos_delta


@lru_cache(maxsize=8192)
def evaluate_squared(r2):
    h0,outer,m,n,_=constants()
    if r2<h0.square().lo or r2>outer.square().hi:
        raise ValueError("radius outside the proved negative-X contact family")
    J=P(r2-C*C)-PITCH.scale(C*K/B)-m.scale(H)
    G=m.square()+n.square()
    discriminant=G.scale(L*L)-J.square()
    radical=root(discriminant)
    v=div(m*J-n*radical,G)
    other=div(m*J+n*radical,G)
    sign=J-m*v
    rejected=J-m*other
    residue=J-m*v-n*root(P(L*L)-v.square())
    if sign.lo<=0 or rejected.hi>=0 or 0 not in residue:
        raise ValueError("unsquared contact equation or its physical root was not verified")
    r=root(v+P(H))
    return r,height(r),residue


def reference(q):
    if q.requested_heading is not None or not boundary.recognized(q):
        return None
    x,y,z=q.query.exact_target
    if x==0:
        return None
    _,outer,_,_,_=constants()
    wedge=boundary.sin(13).scale(abs(x))-boundary.cos(13).scale(abs(y))-P(C)
    r2=x*x+y*y+z*z
    shell=outer.square()-P(r2)
    if wedge.hi<0 or shell.hi<0:
        return "NO",None
    if wedge.lo<0 or shell.lo<0:
        return None
    return "MATCHED",r2


def classify(q):
    data=reference(q)
    if data is None:
        return None
    state,r2=data
    x,y,z=q.query.exact_target
    proof={}
    if state=="NO":
        grade="NO"
        rule="necessary-shell-and-yaw"
    elif x>0:
        grade="YES"
        rule="independent-positive-sheet"
    else:
        radius,band,residual=evaluate_squared(r2)
        height_now=abs(z)
        if height_now<=band.lo:
            grade="YES"
        elif height_now>band.hi:
            grade="NO"
        else:
            return None
        rule="negative-sheet-planar-wrist-contact"
        # Published diagnostic bounds include an explicit precision margin for
        # the independent unsquared monotone reader. The grade used the tight bounds.
        def expanded(interval):
            return I(interval.lo-DIAGNOSTIC_PAD,interval.hi+DIAGNOSTIC_PAD).json()

        proof={"radius_squared":str(r2),"wrist_radius":expanded(radius),"limit_height":expanded(band),
               "unsquared_residual":expanded(residual),"unsquared_sign":"positive-root",
               "wrist_dot_contact":["cos15","sin15","0"],"closed_equality":True}
    body={"schema":SCHEMA,"physical_id":q.identity,"query_id":q.task_id(FULL_POINTING),
          "task":FULL_POINTING,"grade":grade,"rule":rule,"proof":proof}
    return {**body,"sha256":digest(body)}
