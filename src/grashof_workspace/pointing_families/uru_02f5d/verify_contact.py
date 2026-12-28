"""Independent unsquared monotone bracketing and scope checks for P155."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f.request import FULL_POINTING, digest
from ..uru_02f5c import boundary, independent_p155

P=I.point
A=Q(4,3)
B=Q(2,3)
C=Q(1,5)
K=Q(4,3)
C15=boundary.cos(15)
S15=boundary.sin(15)
SCHEMA="uru.02f5e.p155-contact-point.v2"
RECORD={"schema","physical_id","query_id","task","grade","rule","proof","sha256"}
CONTACT={"radius_squared","wrist_radius","limit_height","unsquared_residual",
         "unsquared_sign","wrist_dot_contact","closed_equality"}
DIAGNOSTIC_WIDTH=Q(1,2**42)


def div(a,b):
    if b.lo<=0:
        raise ValueError("positive divisor required")
    return a*I(1/b.hi,1/b.lo)


def brackets(s):
    q=div(P(K)-s.square(),s.scale(2*B))
    t=root(P(1)-q.square())
    return q,t


def radial_squared(s):
    q,t=brackets(s)
    return s.square()+P(C*C)+(q*C15+t*S15)*s.scale(2*C)


@lru_cache(maxsize=8192)
def monotone_contact(r2):
    """Bisect the unsquared geometry, independent of the producer's quadratic."""
    lower=(div(P(C),boundary.sin(13))-P(C)).lo
    upper=root(P(K)).hi
    for _ in range(67):
        midpoint=(lower+upper)/2
        radial=radial_squared(P(midpoint))
        if radial.hi<r2:
            lower=midpoint
        elif radial.lo>r2:
            upper=midpoint
        else:
            # An interval straddling zero is not a sign. Test either side.
            bound=Q(1,2**55)
            for step in (midpoint-bound,midpoint+bound):
                check=radial_squared(P(step))
                if check.hi<r2:
                    lower=max(lower,step)
                elif check.lo>r2:
                    upper=min(upper,step)
            break
    s=I(lower,upper)
    q,t=brackets(s)
    a=q*C15+t*S15
    b=t*C15-q*S15
    d=s+a.scale(C)
    cg=div(s.square()+P(K),s.scale(2*A))
    sg=root(P(1)-cg.square())
    # Rotate the shoulder-sheet Cartesian coordinates by ten degrees.
    zz=d*sg+b.scale(C)*cg
    xx=d*cg-b.scale(C)*sg
    height=zz*boundary.cos(10)-xx*boundary.sin(10)
    sign=(P(r2-C*C)-s.square())-(P(K)-s.square())*C15.scale(C/B)
    residual=P(r2)-radial_squared(s)
    return s,height,sign,residual


def monotone_height(r2):
    return monotone_contact(r2)[1]


@lru_cache(maxsize=1)
def admitted_profile():
    return bool(independent_p155.replay_scope(boundary.profile(),"negative-X-infimum"))


def contains_tight_bounds(wire, independent):
    if (not isinstance(wire,list) or len(wire)!=2 or
            not all(isinstance(endpoint,str) for endpoint in wire)):
        return False
    lower,upper=map(Q,wire)
    return (wire==[str(lower),str(upper)] and upper-lower<=DIAGNOSTIC_WIDTH
            and lower<=independent.lo<=independent.hi<=upper)


def verify(q,packet):
    try:
        if (not isinstance(packet,dict) or packet.keys()!=RECORD or packet["schema"]!=SCHEMA
                or packet["task"]!=FULL_POINTING or not boundary.recognized(q) or not admitted_profile()
                or packet["physical_id"]!=q.identity or packet["query_id"]!=q.task_id(FULL_POINTING)
                or packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})):
            return False
        x,y,z=q.query.exact_target
        if not x:
            return False
        r2=x*x+y*y+z*z
        lim=root(P(K))-P(C)
        yaw=boundary.sin(13).scale(abs(x))-boundary.cos(13).scale(abs(y))-P(C)
        shell=lim.square()-P(r2)
        grade,rule,proof=packet["grade"],packet["rule"],packet["proof"]
        if rule=="necessary-shell-and-yaw":
            return proof=={} and grade=="NO" and (shell.hi<0 or yaw.hi<0)
        if yaw.lo<0 or shell.lo<0:
            return False
        if rule=="independent-positive-sheet":
            return proof=={} and x>0 and grade=="YES"
        if rule!="negative-sheet-planar-wrist-contact" or x>=0 or not isinstance(proof,dict):
            return False
        if (proof.keys()!=CONTACT or proof["radius_squared"]!=str(r2)
                or proof["closed_equality"] is not True or proof["unsquared_sign"]!="positive-root"
                or proof["wrist_dot_contact"]!=["cos15","sin15","0"]):
            return False
        s,height,sign,residual=monotone_contact(r2)
        return (sign.lo>0 and 0 in residual
                and contains_tight_bounds(proof["wrist_radius"],s)
                and contains_tight_bounds(proof["limit_height"],height)
                and contains_tight_bounds(proof["unsquared_residual"],residual)
                and ((grade=="YES" and abs(z)<=height.lo) or (grade=="NO" and abs(z)>height.hi)))
    except (ArithmeticError,KeyError,TypeError,ValueError):
        return False
