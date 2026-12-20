"""Rational and quadratic coordinates for the URU signed terminal chart."""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from functools import total_ordering
from typing import TypeAlias

from ..uru_02e.chart import ChartQuery

Q = Fraction
ZERO = Fraction(0)
Scalar: TypeAlias = int | Fraction


def sign(value: Fraction) -> int:
    return (value > 0) - (value < 0)


def radical_sign(a: Fraction, b: Fraction, d: Fraction) -> int:
    """Sign of a+b*sqrt(d), without approximating the root."""
    if not d or not b:
        return sign(a)
    if not a or sign(a) == sign(b):
        return sign(b)
    return sign(a) * sign(a*a-b*b*d)


@total_ordering
@dataclass(frozen=True, slots=True, eq=False)
class Quad:
    a: Fraction
    b: Fraction = ZERO
    d: Fraction = ZERO

    def __post_init__(self) -> None:
        if self.d < 0:
            raise ValueError("quadratic radicand is negative")
        if not self.d or not self.b:
            object.__setattr__(self,"b",Q(0))
            object.__setattr__(self,"d",Q(0))
        else:
            n,m=math.isqrt(self.d.numerator),math.isqrt(self.d.denominator)
            if n*n==self.d.numerator and m*m==self.d.denominator:
                object.__setattr__(self,"a",self.a+self.b*Q(n,m))
                object.__setattr__(self,"b",Q(0))
                object.__setattr__(self,"d",Q(0))

    def _field(self, other: Quad) -> Fraction:
        if self.d and other.d and self.d!=other.d:
            raise ArithmeticError("operation crosses quadratic fields")
        return self.d or other.d

    def __hash__(self) -> int:
        raise TypeError("quadratic expressions do not have a unique symbolic form")

    def __add__(self, other: Quad | Scalar) -> Quad:
        q=convert(other)
        return Quad(self.a+q.a,self.b+q.b,self._field(q))

    __radd__=__add__

    def __neg__(self) -> Quad:
        return Quad(-self.a,-self.b,self.d)

    def __sub__(self, other: Quad | Scalar) -> Quad:
        return self+-convert(other)

    def __rsub__(self, other: Scalar) -> Quad:
        return convert(other)+-self

    def __mul__(self, other: Quad | Scalar) -> Quad:
        q=convert(other)
        d=self._field(q)
        return Quad(self.a*q.a+self.b*q.b*d,self.a*q.b+self.b*q.a,d)

    __rmul__=__mul__

    def __truediv__(self, q: Scalar) -> Quad:
        return Quad(self.a/q,self.b/q,self.d)

    def sq(self) -> Quad:
        return self*self

    def __bool__(self) -> bool:
        return bool(self.sign())

    def sign(self) -> int:
        return radical_sign(self.a,self.b,self.d)

    def cmp(self, other: Quad) -> int:
        k=self.a-other.a
        if not self.d or not other.d or self.d==other.d:
            return (self-other).sign()
        left=radical_sign(k,self.b,self.d)
        right=-sign(other.b)
        if not left or not right or left==right:
            return left or right
        sq=radical_sign(k*k+self.b*self.b*self.d-other.b*other.b*other.d,
                        2*k*self.b,self.d)
        return left*sq

    def __eq__(self, other: object) -> bool:
        if isinstance(other,(int,Fraction,Quad)):
            return self.cmp(convert(other))==0
        return NotImplemented

    def __lt__(self, other: Quad | Scalar) -> bool:
        return self.cmp(convert(other))<0

    def __float__(self) -> float:
        if not self.b:
            return float(self.a)
        value=float(self.a)+float(self.b)*math.sqrt(float(self.d))
        if self.a*self.b < 0 and abs(value)<1e-7*max(abs(float(self.a)),1e-100):
            # Use the conjugate in precisely the cancellation-prone branch.
            opposite=float(self.a)-float(self.b)*math.sqrt(float(self.d))
            return float(self.a*self.a-self.b*self.b*self.d)/opposite
        return value

    def bounds(self, bits: int) -> tuple[Fraction,Fraction]:
        if not self.b:
            return self.a,self.a
        unit=1<<bits
        n=math.isqrt((self.d.numerator*unit*unit)//self.d.denominator)
        ends=(self.a+self.b*Q(n,unit),self.a+self.b*Q(n+1,unit))
        return min(ends),max(ends)

    def as_list(self) -> list[str]:
        return list(map(str,(self.a,self.b,self.d)))


def convert(value: Quad | Scalar) -> Quad:
    return value if isinstance(value,Quad) else Quad(Q(value))


def between(left: Quad,right: Quad) -> Quad:
    """A rational sample strictly inside a certified nonempty interval."""
    if not left<right:
        raise ValueError("empty algebraic interval")
    for bits in (32,64,128,256,512,1024):
        lo,hi=left.bounds(bits)[1],right.bounds(bits)[0]
        if lo<hi:
            return Quad((lo+hi)/2)
    raise ArithmeticError("rational sample isolation exceeds the declared precision budget")


def quadratic_roots(a: Fraction,b: Fraction,c: Fraction) -> tuple[Quad,...]:
    if not a:
        return (Quad(-c/b),) if b else ()
    d=b*b-4*a*c
    if d<0:
        return ()
    r=Quad(-b/(2*a),Q(1)/(2*a),d)
    other=Quad(-b/(2*a),-Q(1)/(2*a),d)
    if r==other:
        return (r,)
    return (r,other) if r<other else (other,r)


@dataclass(frozen=True, slots=True)
class Geometry:
    a: Fraction
    b: Fraction
    c: Fraction
    x: Fraction
    y: Fraction
    z: Fraction

    @classmethod
    def normalized(cls, query: ChartQuery) -> Geometry:
        a,b,c=query.exact_lengths
        x,y,z=query.exact_target
        L=a+b+c
        return cls(a/L,b/L,c/L,x/L,y/L,z/L)

    @property
    def r2(self) -> Fraction:
        return self.x*self.x+self.y*self.y

    @property
    def rho2(self) -> Fraction:
        return self.r2+self.z*self.z

    @property
    def C(self) -> Fraction:
        return (self.rho2+self.a*self.a-self.b*self.b-self.c*self.c)/2

    @property
    def projected(self) -> tuple[Fraction,Fraction]:
        """P(X) = gain * X + offset."""
        return -self.b/self.a,self.C/self.a

    def p(self,x: Quad) -> Quad:
        gain,offset=self.projected
        return gain*x+offset

    def roots(self,x: Quad,s: Quad) -> tuple[Quad,Quad,Quad,Quad,Quad]:
        return s,self.r2-s,self.rho2-s-self.p(x).sq(),self.c*self.c-x.sq()-s,x.sq()+s
