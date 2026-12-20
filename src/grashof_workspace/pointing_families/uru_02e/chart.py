"""Implicit signed shoulder chart for a fixed Family A tool tip."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import TypeAlias

Scalar: TypeAlias = str | float | int | Fraction
Triplet: TypeAlias = tuple[float, float, float]
ExactTriplet: TypeAlias = tuple[Fraction, Fraction, Fraction]
# Binary64 encodings of the four cardinal chart angles are used as the
# periodic representatives of their authored symbolic angles.
_CARDINAL = ((1, 0), (0, 1), (-1, 0), (0, -1))
_PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")


def exact_triple(values: tuple[Scalar, Scalar, Scalar]) -> ExactTriplet:
    a, b, c = values
    return Fraction(a), Fraction(b), Fraction(c)


def float_triple(values: ExactTriplet) -> Triplet:
    a, b, c = values
    return float(a), float(b), float(c)


def cardinal(angle: float) -> tuple[int, int] | None:
    n = round(angle / (math.pi / 2))
    if abs(n) < 100_000 and angle == n * (math.pi / 2):
        return _CARDINAL[n % 4]
    return None


def trig(angle: float) -> tuple[float, float]:
    special = cardinal(angle)
    if special is not None:
        return float(special[0]), float(special[1])
    return math.cos(angle), math.sin(angle)


@dataclass(frozen=True, slots=True, init=False)
class ChartQuery:
    """Exact authored triples and a scale-normalized chart; FK uses their physical floats."""

    lengths: Triplet
    target: Triplet
    exact_lengths: ExactTriplet
    exact_target: ExactTriplet
    normalized_lengths: Triplet
    normalized_target: Triplet
    scale: float
    authored_lengths: tuple[str, str, str]
    authored_target: tuple[str, str, str]

    def __init__(self, lengths: tuple[Scalar, Scalar, Scalar], target: tuple[Scalar, Scalar, Scalar]):
        a, b, c = exact_triple(lengths)
        x, y, z = exact_triple(target)
        if a <= 0 or b <= 0 or c < 0:
            raise ValueError("require a,b > 0 and c >= 0")
        scale = a+b+c
        nl = float_triple((a/scale,b/scale,c/scale))
        nt = float_triple((x/scale,y/scale,z/scale))
        pl, pt, length = float_triple((a,b,c)), float_triple((x,y,z)), float(scale)
        if not all(map(math.isfinite, (*pl,*pt,length,*nt))) or min(nl[:2]) == 0:
            raise ValueError("input exceeds floating rendering range")
        for name,value in (
            ("lengths",pl),("target",pt),("exact_lengths",(a,b,c)),("exact_target",(x,y,z)),
            ("normalized_lengths",nl),("normalized_target",nt),("scale",length),
            ("authored_lengths",tuple(map(str,lengths))),("authored_target",tuple(map(str,target))),
        ):
            object.__setattr__(self,name,value)

    @property
    def identity(self) -> str:
        coordinates="|".join(map(str,(*self.exact_lengths,*self.exact_target)))
        return hashlib.sha256(f"Family-A|base-XYZ|{coordinates}".encode()).hexdigest()

    @property
    def ideal_reachable(self) -> bool:
        a,b,c=self.exact_lengths
        x,y,z=self.exact_target
        lower=max(Fraction(0),a-b-c,b-a-c,c-a-b)
        return lower**2 <= x*x+y*y+z*z <= (a+b+c)**2


@dataclass(frozen=True, slots=True)
class Pair:
    """Chart in units of total link length. F is a squared normalized length."""

    H: float
    J: float
    P: float
    T: float
    K: float
    X: float
    A: float
    B: float
    F: float
    # None marks a sign too close to zero for the available calculation.
    sign: int | None
    precision: str
    free_elbow: bool
    pole: bool


def components(query: ChartQuery,u: float,s: float) -> tuple[float,float,float,float,float,float,float,float,float]:
    a,b,c = query.normalized_lengths
    x,y,z = query.normalized_target
    cu,su = trig(u)
    cs,ss = trig(s)
    H,J = x*cu+y*su,-x*su+y*cu
    P,T = H*cs-z*ss,-H*ss-z*cs
    K = (x*x+y*y+z*z+a*a-b*b-c*c)/2
    X = (K-a*P)/b
    F = c*c-J*J-X*X
    return H,J,P,T,K,X,b+X,P-a,F


def exact_cardinal_components(
    query: ChartQuery,u: float,s: float,
) -> tuple[Fraction,Fraction,Fraction,Fraction,Fraction,Fraction,Fraction,Fraction,Fraction] | None:
    # For an exact axis pin yaw disappears from projection. If H=z=0, pitch
    # likewise disappears. These are identities of the fixed pair problem.
    a,b,c=query.exact_lengths
    x,y,z=query.exact_target
    yaw=cardinal(u)
    if yaw is None and (x or y):
        return None
    cu,su=yaw or (1,0)
    H,J=x*cu+y*su,-x*su+y*cu
    pitch=cardinal(s)
    if pitch is None and (H or z):
        return None
    cs,ss=pitch or (1,0)
    P,T=H*cs-z*ss,-H*ss-z*cs
    K=(x*x+y*y+z*z+a*a-b*b-c*c)/2
    X=(K-a*P)/b
    return H,J,P,T,K,X,b+X,P-a,c*c-J*J-X*X


def decimal_trig(angle: float) -> tuple[Decimal,Decimal]:
    special=cardinal(angle)
    if special is not None:
        return Decimal(special[0]),Decimal(special[1])
    rad=Decimal.from_float(angle)
    if abs(rad)>Decimal(10**7):
        raise ArithmeticError("chart angle exceeds precision budget")
    tau=2*_PI
    rad=(rad+_PI)%tau
    if rad<0:
        rad+=tau
    rad-=_PI
    sin=term_s=rad
    cos=term_c=Decimal(1)
    square=-rad*rad
    for n in range(1,85):
        term_s*=square/((2*n)*(2*n+1))
        term_c*=square/((2*n-1)*(2*n))
        sin+=term_s
        cos+=term_c
    return cos,sin


def precise_sign(query: ChartQuery,u: float,s: float) -> tuple[int | None,float | None]:
    # The input rationals are rounded at 76 decimal digits. With normalized
    # lengths away from underflow, the separation guard below dominates both
    # Taylor tails and arithmetic error by more than twelve decimal orders.
    # Ambiguous boundaries stay open.
    if query.normalized_lengths[1] < 1e-10:
        return None,None
    with localcontext() as ctxt:
        ctxt.prec=76
        lengths=(*query.exact_lengths,*query.exact_target)
        raw=[Decimal(v.numerator)/Decimal(v.denominator) for v in lengths]
        a,b,c,x,y,z=(v/sum(raw[:3]) for v in raw)
        if max(abs(x),abs(y),abs(z))>2:
            return None,None
        try:
            cu,su=decimal_trig(u)
            cs,ss=decimal_trig(s)
        except ArithmeticError:
            return None,None
        H,J=x*cu+y*su,-x*su+y*cu
        P=H*cs-z*ss
        X=((x*x+y*y+z*z+a*a-b*b-c*c)/2-a*P)/b
        f=c*c-J*J-X*X
        if abs(f)<Decimal("1e-48"):
            return None,None
        return (1 if f>0 else -1), float(f)


def evaluate_pair(query: ChartQuery,u: float,s: float) -> Pair:
    if not (math.isfinite(u) and math.isfinite(s)):
        raise ValueError("source angles must be finite radians")
    H,J,P,T,K,X,A,B,F=components(query,u,s)
    _,b,c=query.normalized_lengths
    error=128*math.ulp(1.)*(1+abs(X))/b
    if abs(F)>error and (abs(J)>error or abs(X)>error):
        return Pair(H,J,P,T,K,X,A,B,F,1 if F>0 else -1,"binary64-filter",False,False)
    exact=exact_cardinal_components(query,u,s)
    if exact is not None:
        h,j,p,t,k,x,a0,b0,f=exact
        scale=sum(query.exact_lengths)
        return Pair(float(h/scale),float(j/scale),float(p/scale),float(t/scale),
                    float(k/scale**2),float(x/scale),float(a0/scale),float(b0/scale),
                    float(f/scale**2),int(f>0)-int(f<0),"exact-cardinal",
                    a0==b0==t==f==0,x==j==0 and c>0)
    sign,value=precise_sign(query,u,s)
    return Pair(H,J,P,T,K,X,A,B,F if value is None else value,sign,
                "decimal-filter" if sign else "OPEN",False,False)
