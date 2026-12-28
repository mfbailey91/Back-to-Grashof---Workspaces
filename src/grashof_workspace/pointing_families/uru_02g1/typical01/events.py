"""Cover each affine edge with signed polynomial branches and root enclosures."""
from fractions import Fraction as Q
from math import isqrt

from ...uru_02f._predicate_math import Interval
from .domain import A,C,C10,S10,RI,RO,P


EPSILON=Q(1,10**8)
BUDGET=46


def add(a,b):
    return tuple((a[i] if i<len(a) else P(0))+(b[i] if i<len(b) else P(0))
                 for i in range(max(len(a),len(b))))


def scale(a,n):
    return tuple(v.scale(n) for v in a)


def product(a,b):
    result=[P(0)]*(len(a)+len(b)-1)
    for i,a0 in enumerate(a):
        for j,b0 in enumerate(b):
            result[i+j]=result[i+j]+a0*b0
    return tuple(result)


def derivative(a):
    return tuple(v.scale(i) for i,v in enumerate(a) if i)


def evaluate(a,x):
    ans=P(0)
    for v in reversed(a):
        ans=ans*x+v
    return ans


def sign(v):
    return -1 if v.hi<0 else 1 if v.lo>0 else 0


def exact_roots(poly):
    if any(v.lo!=v.hi for v in poly):
        return None
    coeff=[v.lo for v in poly]
    while coeff and not coeff[-1]:
        coeff.pop()
    if not coeff:
        return "coincident"
    if len(coeff)==1:
        return []
    if len(coeff)==2:
        return [(-coeff[0]/coeff[1],1)]
    if len(coeff)==3:
        a,b,c=reversed(coeff)
        d=b*b-4*a*c
        if d<0:
            return []
        if d==0:
            return [(-b/(2*a),2)]
        p,q=isqrt(d.numerator),isqrt(d.denominator)
        if p*p==d.numerator and q*q==d.denominator:
            return sorted([((-b+Q(p,q))/(2*a),1),((-b-Q(p,q))/(2*a),1)])
    return None


def enclose(poly,left,right):
    exact=exact_roots(poly)
    if exact=="coincident":
        return [{"kind":"coincident","range":[str(left),str(right)]}]
    if exact is not None:
        return [{"kind":"exact","range":[str(r),str(r)],"multiplicity":m}
                for r,m in exact if left<=r<=right]
    output=[]
    slope=derivative(poly)
    todo=[(left,right,0)]
    while todo:
        lo,hi,depth=todo.pop()
        if sign(evaluate(poly,Interval(lo,hi))):
            continue
        a=sign(evaluate(poly,P(lo)))
        b=sign(evaluate(poly,P(hi)))
        monotonic=sign(evaluate(slope,Interval(lo,hi)))
        if monotonic and a and b and a==b:
            continue
        if hi-lo<=EPSILON or depth>=BUDGET:
            kind="isolated" if monotonic and a*b==-1 else "touch-unresolved"
            output.append({"kind":kind,"range":[str(lo),str(hi)],
                           "signs":[a,b],"slope":monotonic})
        elif monotonic and a*b==-1:
            first,second=lo,hi
            for _ in range(BUDGET):
                if second-first<=EPSILON:
                    break
                one=(2*first+second)/3
                two=(first+2*second)/3
                p,q=(sign(evaluate(poly,P(x))) for x in (one,two))
                if p==a:
                    first=one
                if q==b:
                    second=two
                if p!=a and q!=b:
                    break
            kind="isolated" if second-first<=EPSILON else "isolated-wide"
            output.append({"kind":kind,"range":[str(first),str(second)],"signs":[a,b],"slope":monotonic})
        else:
            mid=(lo+hi)/2
            todo.extend(((mid,hi,depth+1),(lo,mid,depth+1)))
    return output


def coordinate(origin,finish,s):
    return tuple(x+s*(y-x) for x,y in zip(origin,finish,strict=True))


def branch_polynomials(origin,finish,t):
    base=[(P(a),P(b-a)) for a,b in zip(origin,finish,strict=True)]
    x,y,z=base
    choose=lambda row: -1 if evaluate(row,P(t)).hi<0 else 1
    yp,zp=scale(y,choose(y)),scale(z,choose(z))
    rr=add(product(x,x),add(product(y,y),product(z,z)))
    u=add(zp,scale(add(rr,(P(-C*C),)),-1/(2*A)))
    fwd=add(tuple(v*(-C10) for v in x),tuple(v*S10 for v in yp))
    side=add(tuple(v*S10 for v in x),tuple(v*C10 for v in yp))
    lateral=add(product(side,side),(P(-C*C),))
    return {"P":fwd,"D":side,"inner":add(rr,(-RI.square(),)),"outer":add(rr,(P(-RO*RO),)),
            "u0":u,"u1":add(u,(P(-C),)),"lateral":lateral,"lateral-rise":add(lateral,product(u,u))}


def chart_events(origin,finish):
    roots={Q(0),Q(1)}
    polar_seams=[]
    for axis,name in ((1,"y"),(2,"z")):
        a,b=origin[axis],finish[axis]
        if a==b==0:
            polar_seams.append({"event":name,"kind":"coincident","range":["0","1"]})
        elif a!=b:
            t=-a/(b-a)
            if 0<=t<=1:
                roots.add(t)
                polar_seams.append({"event":name,"kind":"exact","range":[str(t),str(t)],"multiplicity":1})
    intervals=[]
    for lo,hi in zip(sorted(roots)[:-1],sorted(roots)[1:],strict=True):
        polys=branch_polynomials(origin,finish,(lo+hi)/2)
        for name,poly in polys.items():
            intervals.extend({"event":name,**row} for row in enclose(poly,lo,hi))
    return sorted(intervals+polar_seams,key=lambda a:(Q(a["range"][0]),Q(a["range"][1]),a["event"]))
