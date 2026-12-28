"""Shared outward fixed-point operations for the two independent edge routes."""
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f5c.disk import Dyadic as D, UNIT, constants


PROFILES = (
    (Q(8,5),Q(6,5),Q(1,5)),
    (Q(19,10),Q(9,10),Q(1,5)),
    (Q(31,20),Q(7,5),Q(1,20)),
)
NAMES = ("planar", "swivel", "lower-bend", "upper-bend")
C15,S15 = constants(15)
C10,S10 = constants(10)
C120,S120 = constants(120)
C175,S175 = constants(175)
C24,_ = constants(24)
ONE,ZERO = D.exact(1),D.exact(0)


def reciprocal(value):
    if value.lo <= 0:
        raise ArithmeticError("unproved positive denominator")
    square = UNIT*UNIT
    return D(square//value.hi,-(-square//value.lo))


def divide(top,bottom):
    return top*reciprocal(bottom)


def positive_root(value):
    if value.lo <= 0:
        raise ArithmeticError("unproved positive radicand")
    return value.root()


def codomain(lower,upper):
    return D(D.exact(lower).lo,D.exact(upper).hi)


def endpoints(value):
    return Q(value.lo,UNIT),Q(value.hi,UNIT)


@dataclass(frozen=True,slots=True)
class Jet:
    v: D
    d: D

    @classmethod
    def constant(cls,value):
        return cls(value,ZERO)

    def __add__(self,other):
        return Jet(self.v+other.v,self.d+other.d)

    def __neg__(self):
        return Jet(-self.v,-self.d)

    def __sub__(self,other):
        return self+-other

    def __mul__(self,other):
        return Jet(self.v*other.v,self.v*other.d + self.d*other.v)

    def square(self):
        return Jet(self.v.square(),D.exact(2)*self.v*self.d)

    def root(self):
        q=positive_root(self.v)
        return Jet(q,divide(self.d,D.exact(2)*q))

    def __truediv__(self,other):
        n=reciprocal(other.v)
        return Jet(self.v*n,(self.d-(self.v*n)*other.d)*n)


def fixed(value):
    return Jet.constant(D.exact(value))


def radius_terms(r2):
    if isinstance(r2,(list,tuple)):
        if len(r2) != 2:
            raise ValueError("provide one radius squared or two ordered slab endpoints")
        low,high=map(Q,r2)
    else:
        low=high=Q(r2)
    if not 0<low<=high:
        raise ValueError("nonpositive or reversed squared radius slab")
    return low,high


@lru_cache(maxsize=32)
def guard(lengths):
    if lengths not in PROFILES:
        raise ValueError("edge rule requires registered ordered link lengths")
    a,b,c=map(D.exact,lengths)
    K=a.square()-b.square()
    H=a.square()+b.square()
    span=D.exact(2)*a*b
    m2,M2=H+span*C175,H+span*C120
    derivative=ONE-divide(c,b)*(ONE+S15*divide(-C175,S175))
    branch=(b-c)*S175-c*S15
    # gamma < 66 degrees, and the tip-to-wrist tilt is at most 13
    # degrees after the signed yaw guard. Thus X stays strictly positive.
    forward=a*C24-b
    if min(derivative.lo,branch.lo,forward.lo)<=0:
        raise ValueError("edge scope fails its root or meridian sign guard")
    return a,b,c,K,H,span,m2,M2,derivative,branch,forward


@lru_cache(maxsize=8192)
def model(lengths,radii):
    a,b,c,K,H,span,m2,M2,derivative,branch,forward=guard(lengths)
    radius_squared=codomain(*radii)
    radius=positive_root(radius_squared)
    if ((radius-c).square()-m2).lo<0 or (M2-(radius+c).square()).lo<0 or (radius-c).lo<=0:
        raise ValueError("the original physical elbow bracket is not entirely certified")
    return radius_squared,(radius-c).square().lo,(radius+c).square().hi,derivative


def coordinate(address):
    if not isinstance(address,str) or len(address)>32 or any(c not in "01" for c in address):
        raise ValueError("malformed dyadic subdivision address")
    n=1<<len(address)
    i=int(address,2) if address else 0
    return Q(i,n),Q(i+1,n)
