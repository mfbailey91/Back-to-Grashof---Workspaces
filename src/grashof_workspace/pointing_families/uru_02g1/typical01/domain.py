"""Angular chart and independent algebraic predicate for 01 Typical90 FL."""
from fractions import Fraction as Q
from math import asin,cos,pi,radians,sin,sqrt

import numpy as np

from ...uru_02f._predicate_math import Interval,root,trig
from ...uru_02f5e.registry import CLASSES,make_profile,physical_id


A=B=Q(6,5)
C=Q(3,5)
RO=A+B-C
P=Interval.point
Q2=root(P(2))
RI=root(P(A*A+B*B)-Q2.scale(A*B))+P(C)
C10,S10=trig(Q(10),True)
ANGLE=radians(170)
ID=physical_id(make_profile((A,B,C),CLASSES["typical90"]))


def admit(profile):
    if physical_id(profile)!=ID:
        raise ValueError("angular chart requires exactly calibrated arm 01 Typical90")


def closed_sign(interval):
    if interval.lo>=0:
        return "YES"
    if interval.hi<0:
        return "NO"
    return "OPEN"


def classify(profile,tip):
    """Check the Cartesian signed predicate using outward rational arithmetic."""
    admit(profile)
    x,y,z=map(Q,tip)
    r2=P(x*x+y*y+z*z)
    outer=closed_sign(P(RO*RO)-r2)
    inner=closed_sign(r2-RI.square())
    if "NO" in (outer,inner):
        return "NO"
    if "OPEN" in (outer,inner):
        return "OPEN"
    if x==y==0:
        return "YES"
    u=abs(z)-(r2.lo-C*C)/(2*A)
    forward=-C10.scale(x)+S10.scale(abs(y))
    side=S10.scale(x)+C10.scale(abs(y))
    if forward.hi<=0 or u>=C:
        return "YES"
    if forward.lo<=0:
        return "OPEN"
    if side.hi<=0:
        return "NO"
    if side.lo<=0:
        return "OPEN"
    return closed_sign(side.square()+P(max(Q(0),u)**2-C*C))


def split(r):
    if not float(RI.lo)<=r<=float(RO):
        raise ValueError("radius outside admitted chart")
    c=float(C)
    t0=(r*r-c*c)/(2*float(A))
    # Rear seam height is computed from its nonnegative deficit at the pole.
    t1=r-(r-c)*(float(RO)-r)/(2*float(A))
    return t0,t1


def half_angle(r,t,*,rear_one_sided=False):
    if not 0<=t<=r:
        raise ValueError("height outside angular chart")
    if t==r:
        return ANGLE if rear_one_sided else pi
    t0,t1=split(r)
    if t>t1 or (t==t1 and not rear_one_sided):
        return pi
    if t==t1:
        return ANGLE
    h=sqrt((r-t)*(r+t))
    c=float(C)
    if t<=t0:
        ratio=c/h
    else:
        # Factor c²−u² = (t1−t)(c+u).  On this strip h² minus this
        # numerator decreases affinely from its t0 value to r²−t1²≥0.
        # At r_o the ratio squared tends to 1/3 at the outer pole.
        u=t-t0
        ratio=sqrt((t1-t)/(r-t)*(c+u)/(r+t))
    if not 0<=ratio<=1:
        raise ArithmeticError("unproved square-root or azimuth ratio")
    return ANGLE-asin(ratio)


def predict(ticks,denominator):
    integer=np.asarray(ticks)
    if not np.issubdtype(integer.dtype,np.signedinteger) or integer.shape[1:]!=(3,):
        raise ValueError("the chart needs exact signed integer Cartesian ticks")
    if not 0<denominator<=500_000_000 or np.any(np.abs(integer)>1_000_000_000):
        raise ValueError("registered ticks exceed the exact squared-radius range")
    squares=np.einsum("ij,ij->i",integer.astype(np.int64),integer.astype(np.int64))
    rr=squares.astype(float)/(denominator**2)
    p=integer.astype(float)/denominator
    x,y,z=p.T
    r=np.sqrt(rr)
    outer=(RO*denominator)**2
    inner_lo=(RI.lo*denominator)**2
    inner_hi=(RI.hi*denominator)**2
    floor_outer=outer.numerator//outer.denominator
    floor_inner=-(-inner_lo.numerator//inner_lo.denominator)
    ceil_inner=-(-inner_hi.numerator//inner_hi.denominator)
    if floor_inner!=ceil_inner and np.any((squares>=floor_inner)&(squares<ceil_inner)):
        raise ArithmeticError("exact inner radius enclosure straddles a registered lattice point")
    # Equality is acquired from the integer comparison, not a float epsilon.
    if outer.denominator==1:
        r[squares==floor_outer]=float(RO)
    t=np.abs(z)
    radial=(squares>=ceil_inner)&(squares<=floor_outer)
    selected=np.flatnonzero(radial)
    result=np.full(len(p),ord("N"),dtype=np.uint8)
    if not len(selected):
        return result
    r,t,h,phi=r[selected],t[selected],np.hypot(x[selected],y[selected]),np.arctan2(abs(y[selected]),x[selected])
    c=float(C)
    t0=(r*r-c*c)/(2*float(A))
    t1=r-(r-c)*(float(RO)-r)/(2*float(A))
    polar=(h==0)|(t>=t1)
    legal=polar.copy()
    nonpolar=np.flatnonzero(~polar)
    u=np.maximum(0.,t[nonpolar]-t0[nonpolar])
    product=(c-u)*(c+u)
    if np.any(product<0):
        raise ArithmeticError("chart guard failed on registered lattice")
    ratio=np.sqrt(product)/h[nonpolar]
    if np.any(ratio>1):
        raise ArithmeticError("azimuth ratio exceeds one")
    legal[nonpolar]=phi[nonpolar]<=ANGLE-np.arcsin(ratio)
    result[selected[legal]]=ord("Y")
    return result
