"""Independent unsquared monotone bracketing and scope checks for P155."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f.request import digest
from ..uru_02f5c import boundary, independent_p155

P=I.point
A=Q(4,3)
B=Q(2,3)
C=Q(1,5)
K=Q(4,3)
C15=boundary.cos(15)
S15=boundary.sin(15)


def div(a,b):
    if b.lo<=0:
        raise ValueError("positive divisor required")
    return a*I(1/b.hi,1/b.lo)


def brackets(s):
    q=div(P(K)-s.square(),s.scale(2*B))
    t=root(P(1)-q.square())
    return q,t


@lru_cache(maxsize=8192)
def monotone_height(r2):
    """Bisect the original law of cosines without the squared quadratic."""
    lower=(div(P(C),boundary.sin(13))-P(C)).lo
    upper=root(P(K)).hi
    for _ in range(67):
        midpoint=(lower+upper)/2
        s=P(midpoint)
        q,t=brackets(s)
        radial=s.square()+P(C*C)+(q*C15+t*S15)*s.scale(2*C)
        if radial.hi<r2:
            lower=midpoint
        elif radial.lo>r2:
            upper=midpoint
        else:
            # An interval straddling zero is not a sign. Test either side.
            bound=Q(1,2**55)
            for step in (midpoint-bound,midpoint+bound):
                si=P(step)
                q,t=brackets(si)
                check=si.square()+P(C*C)+(q*C15+t*S15)*si.scale(2*C)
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
    # Evaluate z at gamma-10 by a rotated two-dimensional wrist vector.
    zz=d*sg+b.scale(C)*cg
    xx=d*cg-b.scale(C)*sg
    return zz*boundary.cos(10)-xx*boundary.sin(10)


@lru_cache(maxsize=1)
def admitted_profile():
    return bool(independent_p155.replay_scope(boundary.profile(),"negative-X-infimum"))


def verify(q,packet):
    if (not boundary.recognized(q) or not admitted_profile() or packet.get("physical_id")!=q.identity
            or packet.get("sha256")!=digest({k:v for k,v in packet.items() if k!="sha256"})):
        return False
    x,y,z=q.query.exact_target
    r2=x*x+y*y+z*z
    lim=root(P(K))-P(C)
    yaw=boundary.sin(13).scale(abs(x))-boundary.cos(13).scale(abs(y))-P(C)
    shell=lim.square()-P(r2)
    grade=packet["grade"]
    if packet["rule"]=="necessary-shell-and-yaw":
        return grade=="NO" and (shell.hi<0 or yaw.hi<0)
    if yaw.lo<0 or shell.lo<0:
        return False
    if packet["rule"]=="independent-positive-sheet":
        return x>0 and grade=="YES"
    if packet["rule"]!="negative-sheet-planar-wrist-contact" or x>=0:
        return False
    band=monotone_height(r2)
    proof=packet["proof"]
    primary=I(*map(Q,proof["limit_height"]))
    return (proof["radius_squared"]==str(r2) and proof["closed_equality"] is True
            and max(band.lo,primary.lo)<=min(band.hi,primary.hi)
            and ((grade=="YES" and abs(z)<=band.lo) or (grade=="NO" and abs(z)>band.hi)))
