"""Ordered inputs and exact reach predicates for the ideal URU."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from fractions import Fraction

from grashof_workspace.pointing_families.source import fk

Number = str | float | int | Fraction
Inputs = tuple[Number, Number, Number]
XYZ = tuple[float, float, float]
ExactXYZ = tuple[Fraction, Fraction, Fraction]
Angles = tuple[float, float, float, float, float]


def exact(values: Inputs) -> ExactXYZ:
    a,b,c = values
    return Fraction(str(a)),Fraction(str(b)),Fraction(str(c))


def floats(values: ExactXYZ) -> XYZ:
    return float(values[0]), float(values[1]), float(values[2])


@dataclass(frozen=True, slots=True, init=False)
class Query:
    lengths: XYZ
    target: XYZ
    exact_lengths: ExactXYZ
    exact_target: ExactXYZ
    length_strings: tuple[str, str, str]
    target_strings: tuple[str, str, str]
    scale: float
    a: float
    b: float
    c: float
    x: float
    y: float
    z: float
    r: float
    rho: float
    theta: float | None
    _radial_exact: tuple[Fraction, Fraction] | None
    target_semantics: tuple[str, float, float] | None

    def __init__(self, lengths: Inputs, target: Inputs) -> None:
        a, b, c = exact(lengths)
        x, y, z = exact(target)
        if a <= 0 or b <= 0 or c < 0:
            raise ValueError("require ordered a,b > 0 and c >= 0")
        scale = a+b+c
        nl = floats((a/scale,b/scale,c/scale))
        np = floats((x/scale,y/scale,z/scale))
        lengths_numeric = floats((a,b,c))
        target_numeric = floats((x,y,z))
        if not all(map(math.isfinite, (*lengths_numeric, *target_numeric, *nl, *np, float(scale)))):
            raise ValueError("physical inputs exceed the supported floating representation")
        rad = math.hypot(*np[:2])
        for key, value in (
            ("lengths", lengths_numeric), ("target", target_numeric),
            ("exact_lengths", (a,b,c)), ("exact_target", (x,y,z)),
            ("length_strings", tuple(map(str,lengths))), ("target_strings",tuple(map(str,target))),
            ("scale", float(scale)), ("a", nl[0]), ("b", nl[1]), ("c", nl[2]),
            ("x", np[0]), ("y", np[1]), ("z", np[2]), ("r", rad), ("rho",math.hypot(*np)),
            ("theta", math.atan2(np[1],np[0]) if x or y else None),
            ("_radial_exact", None), ("target_semantics", None),
        ):
            object.__setattr__(self, key, value)

    @classmethod
    def from_elevation(cls, lengths: Inputs, radius: Number, elevation: int,
                       azimuth: float = 0.) -> Query:
        """Use an exact squared-radius split for the five reviewed elevations."""
        rho = Fraction(str(radius))
        if rho < 0 or elevation not in {-90,-45,0,45,90} or not math.isfinite(azimuth):
            raise ValueError("expected nonnegative radius and a reviewed signed elevation")
        r2 = rho*rho*{0:Fraction(1),45:Fraction(1,2),90:Fraction(0)}[abs(elevation)]
        z2 = rho*rho-r2
        horizontal = math.sqrt(float(r2))
        height = math.copysign(math.sqrt(float(z2)),elevation)
        query = cls(lengths,(horizontal*math.cos(azimuth),horizontal*math.sin(azimuth),height))
        scale = sum(query.exact_lengths)
        object.__setattr__(query,"_radial_exact",(r2,z2))
        object.__setattr__(query,"target_semantics",(str(rho),float(elevation),azimuth))
        object.__setattr__(query,"r",math.sqrt(float(r2/scale**2)))
        object.__setattr__(query,"rho",float(rho/scale))
        object.__setattr__(query,"theta",math.remainder(azimuth,math.tau) if r2 else None)
        return query

    @property
    def r2_exact(self) -> Fraction:
        if self._radial_exact is not None:
            return self._radial_exact[0]
        x, y, _ = self.exact_target
        return x*x+y*y

    @property
    def z2_exact(self) -> Fraction:
        return self._radial_exact[1] if self._radial_exact is not None else self.exact_target[2]**2

    @property
    def rho2_exact(self) -> Fraction:
        return self.r2_exact + self.z2_exact

    @property
    def normalized_target(self) -> XYZ:
        return self.x, self.y, self.z

    @property
    def reachable(self) -> bool:
        a,b,c = self.exact_lengths
        low = max(Fraction(0), abs(a-b)-c, c-a-b)
        return low**2 <= self.rho2_exact <= (a+b+c)**2

    @property
    def tool_full(self) -> bool:
        a,b,c = self.exact_lengths
        m, M, radius2 = abs(a-b), a+b, self.rho2_exact
        outer = M >= c and radius2 <= (M-c)**2
        inner = m == 0 or radius2 >= (c+m)**2 or (c >= m and radius2 <= (c-m)**2)
        return outer and inner

    @property
    def elbow_full(self) -> bool:
        a,b,c = self.exact_lengths
        m, M, radius2 = abs(a-b), a+b, self.rho2_exact
        outer = c >= M or radius2 >= (M-c)**2
        inner = max(Fraction(0), c-m)**2 <= radius2 <= (c+m)**2
        return outer and inner

    @property
    def dimensions(self) -> tuple[float,float,float,float]:
        total = 1+self.rho
        return self.a/total,self.b/total,self.c/total,self.rho/total

    @property
    def coordinates(self) -> XYZ:
        a,b,c,rho = self.dimensions
        return a+b-c-rho, a-b+c-rho, a-b-c+rho

    @property
    def elevation(self) -> float | None:
        return math.atan2(self.z,self.r) if self.rho else None

    @property
    def identity(self) -> str:
        if self.target_semantics is not None:
            fields = ["radius_elevation", *map(str,self.exact_lengths), *map(str,self.target_semantics)]
            return hashlib.sha256(json.dumps(fields,separators=(",",":")).encode()).hexdigest()
        exact_values = [str(value) for value in (*self.exact_lengths,*self.exact_target)]
        return hashlib.sha256(json.dumps(exact_values, separators=(",",":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class WristContact:
    """Exact signed wrist source data, separate from its displayed physical angles."""

    query_id: str
    rule: str
    x: tuple[str,str,str]
    y2: tuple[str,str,str]
    z2: tuple[str,str,str]
    signs: tuple[int,int]


@dataclass(frozen=True, slots=True)
class Lift:
    angles: Angles
    chart: str
    branch: str
    free: tuple[int, ...] = ()
    wrist_contact: WristContact | None = None


def independent_position(lengths: XYZ, q: Angles) -> XYZ:
    """Closed-form position independent of the ordered product-of-exponentials source."""
    a,b,c = lengths
    t,s,e,w,p = q
    k = s+e
    ct,st = math.cos(t),math.sin(t)
    local_x = a*math.cos(s)+b*math.cos(k)+c*(
        math.cos(k)*math.cos(w)*math.cos(p)-math.sin(k)*math.sin(p))
    local_y = c*math.sin(w)*math.cos(p)
    z = -a*math.sin(s)-b*math.sin(k)-c*(
        math.sin(k)*math.cos(w)*math.cos(p)+math.cos(k)*math.sin(p))
    return ct*local_x-st*local_y, st*local_x+ct*local_y, z


def validate_lift(query: Query, lift: Lift, *, joint: int | None = None,
                  angle: float | None = None) -> tuple[float,float] | None:
    if not all(map(math.isfinite, lift.angles)):
        return None
    reference = fk("A", query.lengths, lift.angles)
    first = math.dist(reference.position, query.target)/query.scale
    second = math.dist(independent_position(query.lengths, lift.angles), query.target)/query.scale
    if not max(first,second) <= 1e-10:
        return None
    if joint is not None and angle is not None and (
        not 1 <= joint <= 5 or abs(math.remainder(lift.angles[joint-1]-angle,math.tau)) > 1e-10
    ):
        return None
    return first,second
