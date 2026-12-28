"""Typical90 full-pointing chart with an algebraic Cartesian reader."""
from dataclasses import dataclass
from fractions import Fraction as Q
from math import asin,pi,radians,sin,sqrt

import numpy as np
from scipy.integrate import quad

from ...uru_02f._predicate_math import Interval as I, trig
from ...uru_02f5e import typical_verify
from ...uru_02f5e.registry import physical_id
from ...uru_02g1.typical01 import events as poly, surface as old_surface
from .events import P, clipped_root, edge_cover
from .wire import vector

C10,S10=trig(Q(10),True)
ANGLE=radians(170)
LEVELS=((12,10,16),(24,20,32),(48,40,64))


@dataclass(frozen=True,slots=True)
class Chart:
    physical_id: str
    lengths: tuple
    lower: I
    outer: Q
    shell: str
    guards: dict


def bind(profile):
    scope=typical_verify.good_scope(profile)
    if scope is None:
        raise ValueError("only ordered calibrated Typical90 mechanisms enter this chart")
    lengths,stops=scope
    a,b,c=lengths
    fold=clipped_root(P(2))
    m=clipped_root(P(a*a+b*b)-fold.scale(a*b))
    lower=m+P(c)
    outer=a+b-c
    shell="EMPTY" if lower.lo>outer else "NONEMPTY" if lower.hi<outer else "POINT" if lower==P(outer) else "OPEN"
    guards={"original_order":list(map(str,lengths)),"literal_stops":[list(map(str,r)) for r in stops],
            "wrist_fold":m.json(),"inner":lower.json(),"outer":str(outer)}
    if shell=="NONEMPTY":
        # t0 is minimized at the inner sphere. On the middle strip g'
        # is largest at t1. t1-ac/b is positive by m>a-b and c<b.
        t0_min=(lower.square()+P(a*a-b*b-c*c)).scale(Q(1,2)/a)
        t1_minus_ac_over_b=t0_min+P(b*c/a-a*c/b)
        if min(b-c,m.lo-(a-b),t0_min.lo,t1_minus_ac_over_b.lo)<=0:
            raise ArithmeticError("radial shell did not discharge the azimuth radicand guard")
        guards.update({"minimum_t0":t0_min.json(),"minimum_t1_minus_ac_over_b":t1_minus_ac_over_b.json(),
                       "r_minus_t1_factors":["r-a+b-c","a+b-c-r"],
                       "outer_pole_limit_squared":str(a*c/(b*outer))})
    return Chart(physical_id(profile),lengths,lower,outer,shell,guards)


def classify(chart,p):
    a,b,c=chart.lengths
    x,y,z=vector(p)
    rr=x*x+y*y+z*z
    if rr>chart.outer*chart.outer or rr<chart.lower.square().lo or chart.shell=="EMPTY":
        return "NO"
    if rr<chart.lower.square().hi or chart.shell=="OPEN":
        return "OPEN"
    if x==y==0:
        return "YES"
    t0=(rr+a*a-b*b-c*c)/(2*a)
    u=(abs(z)-t0)*a/b
    if u>=c:
        return "YES"
    forward=-C10.scale(x)+S10.scale(abs(y))
    if forward.hi<=0:
        return "YES"
    d=S10.scale(x)+C10.scale(abs(y))
    if d.hi<=0:
        return "NO" if forward.lo>0 else "OPEN"
    value=d.square()+P(max(Q(0),u)**2-c*c)
    if d.lo>0 and value.lo>=0:
        return "YES"
    if forward.lo>0 and value.hi<0:
        return "NO"
    return "OPEN"


def split(chart,r):
    a,b,c=map(float,chart.lengths)
    ro=float(chart.outer)
    t0=(r*r+a*a-b*b-c*c)/(2*a)
    t1=r-(r-a+b-c)*(ro-r)/(2*a)
    return t0,t1


def half_angle(chart,r,t,*,lateral=False):
    if not 0<=t<=r:
        raise ValueError("height is outside the spherical patch")
    if t==r:
        return ANGLE if lateral else pi
    t0,t1=split(chart,r)
    if t>t1 or (t==t1 and not lateral):
        return pi
    if t==t1:
        return ANGLE
    a,b,c=map(float,chart.lengths)
    if t<=t0:
        ratio=c/sqrt((r-t)*(r+t))
    else:
        # c²-u² = (t1-t)*(a/b)*(c+u); all numerator factors
        # are nonnegative on their proven branches.
        u=(t-t0)*a/b
        ratio=sqrt((t1-t)/(r-t)*(a/b)*(c+u)/(r+t))
    if not 0<=ratio<=1:
        raise ArithmeticError("computed azimuth ratio outside its certified domain")
    return ANGLE-asin(ratio)


def float_prediction(chart,ticks,denominator):
    """Fast all-points screen. Contact ambiguities go to the rational reader."""
    abc=np.asarray(chart.lengths,float)
    a,b,c=abc
    q=np.asarray(ticks,dtype=np.int64)
    if denominator <= 0:
        raise ValueError("positive grid denominator required")
    # Keep the integer sum of squares exact even on finer grids.
    if np.any(q > 1753413056) or np.any(q < -1753413056):
        return np.asarray([ord(classify(chart,tuple(Q(int(k),denominator) for k in row))[0])
                           for row in q], dtype=np.uint8)
    q2=np.einsum("ij,ij->i",q,q)
    near_lo=chart.lower.square()
    threshold0=-((-near_lo.lo*denominator**2)//1)
    threshold1=-((-near_lo.hi*denominator**2)//1)
    maximum=(chart.outer**2*denominator**2)//1
    if chart.shell=="EMPTY":
        return np.full(len(q),ord("N"),np.uint8)
    r2=q2.astype(float)/denominator**2
    x,y,z=q.T.astype(float)/denominator
    u=(np.abs(z)-(r2+a*a-b*b-c*c)/(2*a))*a/b
    s,C=sin(radians(10)),sin(radians(80))
    p=-C*x+s*np.abs(y)
    d=s*x+C*np.abs(y)
    candidate=(p<=0)|(u>=c)|((d>0)&(d*d+np.maximum(0,u)**2>=c*c))|((x==0)&(y==0))
    output=np.where((q2>=threshold1)&(q2<=maximum)&candidate,ord("Y"),ord("N")).astype(np.uint8)
    # Only use this roundoff band to select exact replay. It never expands a
    # physical interval. Include lateral, front, cap and joint equality seams.
    scale = np.maximum(np.sqrt(r2), a+b+c)
    eps = 128*np.finfo(float).eps
    angular_err = eps*scale
    height_err = eps*scale**2/b
    residual = d*d + np.maximum(0,u)**2 - c*c
    mixed_err = ((2*np.abs(d)+angular_err)*angular_err
                 + (2*np.abs(u)+height_err)*height_err + eps*c*c)
    switches = ((np.abs(p)<=angular_err) | (np.abs(d)<=angular_err)
                | (np.abs(u-c)<=height_err) | (np.abs(residual)<=mixed_err))
    amb = ((q2>=threshold0)&(q2<threshold1)) | ((q2>=threshold1)&(q2<=maximum)&switches)
    for idx in np.flatnonzero(amb):
        value=classify(chart,tuple(Q(int(k),denominator) for k in q[idx]))
        output[idx]=ord({"YES":"Y","NO":"N","OPEN":"O"}[value])
    return output


def edge(chart,origin,finish,physical):
    a,b,c=chart.lengths
    p,q=vector(origin),vector(finish)
    roots={Q(0),Q(1)}
    named=[]
    for axis,label in ((1,"y-sign"),(2,"z-reflection")):
        x,y=p[axis],q[axis]
        if x!=y:
            v=-x/(y-x)
            if 0<=v<=1:
                roots.add(v)
                named.append({"event":label,"kind":"exact","range":[str(v),str(v)],"multiplicity":1})
        elif x==0:
            named.append({"event":label,"kind":"coincident","range":["0","1"]})
    base=[(P(n),P(v-n)) for n,v in zip(p,q,strict=True)]
    x,y,z=base
    r2=poly.add(poly.product(x,x),poly.add(poly.product(y,y),poly.product(z,z)))
    features=[]
    for lo,hi in zip(sorted(roots)[:-1],sorted(roots)[1:],strict=True):
        mid=(lo+hi)/2
        signed_y=poly.scale(y,-1 if poly.evaluate(y,P(mid)).hi<0 else 1)
        signed_z=poly.scale(z,-1 if poly.evaluate(z,P(mid)).hi<0 else 1)
        u=poly.scale(poly.add(signed_z,poly.scale(poly.add(r2,(P(a*a-b*b-c*c),)),-1/(2*a))),a/b)
        forward=poly.add(tuple(v*(-C10) for v in x),tuple(v*S10 for v in signed_y))
        d=poly.add(tuple(v*S10 for v in x),tuple(v*C10 for v in signed_y))
        lateral=poly.add(poly.product(d,d),(P(-c*c),))
        for name,coeffs in (("rear-projection",forward),("signed-yaw",d),("inner",poly.add(r2,(-chart.lower.square(),))),
                            ("outer",poly.add(r2,(P(-chart.outer**2),))),("low-middle",u),
                            ("middle-rear",poly.add(u,(P(-c),))),("low-lateral",lateral),
                            ("middle-lateral",poly.add(lateral,poly.product(u,u)))):
            features.append((name,coeffs,lo,hi))
    result=edge_cover(p,q,features,lambda point:typical_verify.read_point(physical,point)[1])
    result["events"].extend(named)
    result["events"].sort(key=lambda e:(*map(Q,e["range"]),e["event"]))
    return result


def boundary(chart,resolution):
    if chart.shell!="NONEMPTY":
        raise ValueError("surface generation needs an open radial span")
    if chart.lengths==(Q(6,5),Q(6,5),Q(3,5)):
        return old_surface.boundary(resolution)
    nr,nt,np_=resolution
    ns=np_//2
    ri=(float(chart.lower.lo)+float(chart.lower.hi))/2
    ro=float(chart.outer)
    patches=old_surface.Patches()
    def radius(i):
        return ri if i==0 else ro if i==nr else ri+(ro-ri)*sin(pi*i/(2*nr))**2

    def height(lo,hi,i,n):
        return lo if i==0 else hi if i==n else lo+(hi-lo)*sin(pi*i/(2*n))**2

    for sign in (-1,1):
        for side in (-1,1):
            for mode in ("low","middle"):
                def lateral(i,j):
                    r=radius(i)
                    t0,t1=split(chart,r)
                    t=height(0,t0,j,nt) if mode=="low" else height(t0,t1,j,nt)
                    return r,t,side*half_angle(chart,r,t,lateral=True),sign
                patches.grid(nr,nt,lateral,f"lateral-{sign}-{side}-{mode}")

        def rear(i,j):
            r=radius(i)
            return r,split(chart,r)[1],old_surface.rearrange(j,ns),sign
        patches.grid(nr,ns,rear,f"rear-{sign}")

        for rd,label in ((ri,"inner"),(ro,"outer")):
            t0,t1=split(chart,rd)
            for mode,limits in (("low",(0,t0)),("middle",(t0,t1)),("pole",(t1,rd))):
                if limits[0]==limits[1]:
                    continue
                def cap(i,j):
                    t=height(*limits,i,nt)
                    half=ANGLE if mode=="pole" else half_angle(chart,rd,t,lateral=True)
                    return rd,t,old_surface.value(-half,half,j,np_),sign
                patches.grid(nt,np_,cap,f"{label}-{sign}-{mode}")
            if t1!=rd:
                def polar(i,j):
                    return rd,height(t1,rd,i,nt),old_surface.rearrange(j,ns),sign
                patches.grid(nt,ns,polar,f"{label}-{sign}-polar-rear")
    return patches.finish(),patches.region


def volume(chart):
    if chart.shell=="EMPTY":
        return {"estimate":0.,"quadrature_error_estimate_model3":0.}
    ri=(float(chart.lower.lo)+float(chart.lower.hi))/2
    ro=float(chart.outer)
    def radius(r):
        t0,t1=split(chart,r)
        low=quad(lambda t:half_angle(chart,r,t,lateral=True),0,t0,epsabs=1e-9)
        middle=quad(lambda t:half_angle(chart,r,t,lateral=True),t0,t1,epsabs=1e-9)
        return 4*r*(low[0]+middle[0]+pi*(r-t1))
    estimate,error=quad(radius,ri,ro,epsabs=1e-8)
    return {"estimate":estimate,"quadrature_error_estimate_model3":error,
            "scope":"numeric integration split at each lateral and rear event"}
