"""Independent signed support restrictions for Arm 02 exact sections."""

from dataclasses import dataclass, replace
from fractions import Fraction as Q
from itertools import pairwise

from ...uru_02f._predicate_math import Interval as I
from ...uru_02g5 import patches
from ...uru_02g5.isolation import Root, plus, product, scale
from .section_algebra import P, roots, sqrt_interval, yaw


def nonnegative(v):
    return "YES" if v.lo >= 0 else "NO" if v.hi < 0 else "OPEN"


def require(*values):
    return "NO" if "NO" in values else "OPEN" if "OPEN" in values else "YES"


def allow(*values):
    return "YES" if "YES" in values else "OPEN" if "OPEN" in values else "NO"


def vector_band(p, d, lo, hi):
    return tuple(I(*sorted((x+v*lo, x+v*hi))) for x, v in zip(p, d, strict=True))


def squared_sum(*coords):
    return sum((v.square() for v in coords), P(0))


def absolute(v):
    return I(max(Q(0), v.lo, -v.hi), max(v.hi, -v.lo))


def vec_polynomial(x, v):
    return (P(x), P(v))


def trim(poly):
    while len(poly) > 1 and poly[-1] == P(0):
        poly = poly[:-1]
    return poly


def square(v):
    return product(v,v)


def symbolic_length(val):
    return [str(val.lo), str(val.hi)]


@dataclass(frozen=True)
class SectionModel:
    a: Q
    b: Q
    c: Q
    lower: I
    upper: Q

    @classmethod
    def arm(cls, physical):
        profile = patches.bind(physical)
        a, b, c = profile.lengths
        if (a, b, c) != (Q(8,5), Q(6,5), Q(1,5)) or profile.shell != "NONEMPTY":
            raise ValueError("section is outside the admitted Arm 02 Typical90 shell")
        lower = sqrt_interval(P(a*a+b*b)-sqrt_interval(P(2)).scale(a*b))+P(c)
        return cls(a,b,c,lower,profile.outer)

    def signed(self, xyz):
        x, y, z = xyz
        y, z = absolute(y), absolute(z)
        C, S = yaw()
        h, d = -C*x+S*y, S*x+C*y
        v = z-P(self.a)
        # Unlike the chart partition, the unsquared meridian is used to
        # classify the full side of its physical torus carrier.
        u = (P(self.b*self.b+self.c*self.c)-squared_sum(x,y,v)).scale(1/(2*self.b))
        return squared_sum(x,y,z), h, d, v, u

    def radial(self, r2, equality=None):
        return require("YES" if equality == "radial-inner" else nonnegative(r2-self.lower.square()),
                       "YES" if equality == "radial-outer" else nonnegative(P(self.upper**2)-r2))

    def angular(self, h, d, v, u):
        rear_grade = nonnegative(u-P(self.c))
        guaranteed = allow(nonnegative(-h), rear_grade, nonnegative(d-P(self.c)))
        if guaranteed == "YES":
            return "YES"
        # Restrict before taking the square root of the meridian residual.
        middle = "NO"
        if (d.hi >= 0 and d.lo <= self.c and u.hi >= 0 and u.lo <= self.c):
            lateral = I(max(Q(0), d.lo), min(self.c, d.hi))
            rho = sqrt_interval(squared_sum(h,v))
            physical = P(self.b)-rho-sqrt_interval(P(self.c**2)-lateral.square())
            middle = require(nonnegative(d), nonnegative(u), nonnegative(P(self.c)-u),
                             nonnegative(physical))
        return allow(guaranteed, middle)

    def grade(self, coords):
        r2, h, d, v, u = self.signed(coords)
        radial = self.radial(r2)
        return "NO" if radial == "NO" else require(radial, self.angular(h,d,v,u))

    def features(self, name, xyz, sy, sz):
        r2,h,d,v,u = self.signed(xyz)
        radial = self.radial(r2, name)
        ysign = "p" if sy > 0 else "n"
        zsign = "p" if sz > 0 else "n"
        if name.startswith("radial-"):
            return require(radial,self.angular(h,d,v,u)), [name.removeprefix("radial-")]
        if name == "rear-cap":
            return require(radial,nonnegative(h),nonnegative(-d)), [f"rear-{zsign}"]
        if name == "middle-lateral":
            # At a genuine root the inner branch has rho²=(b-u)².
            # These guards enforce b-u>0 and reject the outer torus sheet.
            return require(radial,nonnegative(h),nonnegative(d),nonnegative(u),
                           nonnegative(P(self.c)-u)), [f"middle-{zsign}-{ysign}"]
        if name == "low-lateral":
            return require(radial,nonnegative(h),nonnegative(-u)), [f"low-{zsign}-{ysign}"]
        raise ValueError(f"unknown arm section carrier {name}")

    def polynomials(self, p, d, sy, sz):
        x, y, z = [vec_polynomial(x,v) for x,v in zip(p,d,strict=True)]
        Y, Z = scale(y,sy), scale(z,sz)
        C, S = yaw()
        h, L = plus(scale(x,-C),scale(Y,S)), plus(scale(x,S),scale(Y,C))
        v = trim(plus(Z,(P(-self.a),)))
        radius = plus(plus(square(x),square(y)),square(z))
        cap = plus(plus(square(x),square(y)),square(v))
        if v == (P(0),):
            # The inner meridian at the shoulder height has rho=h.
            # Thus rotation back to XY gives a circle, even at tangency.
            torus = plus(
                plus(plus(square(x),square(y)),scale(h,-2*self.b)),
                (P(self.b*self.b-self.c*self.c),),
            )
        else:
            # Eliminate rho from (rho-b)^2+d²=c² after using
            # rho²+d²=x²+y²+(Z-a)². The u guard selects the sheet.
            torus = plus(square(plus(cap,(P(self.b*self.b-self.c*self.c),))),
                         scale(plus(square(h),square(v)),-4*self.b*self.b))
        return {
            "radial-inner": plus(radius,(-self.lower.square(),)),
            "radial-outer": plus(radius,(P(-self.upper*self.upper),)),
            "rear-cap": plus(cap,(P(-(self.b-self.c)**2),)),
            "middle-lateral": torus,
            "low-lateral": plus(L,(P(-self.c),)),
        }

    def locations(self, p, d, breaks, budget):
        axis = next(i for i, v in enumerate(d) if v)
        if not d[2] and abs(p[2]) == self.upper:
            # Radial necessity settles the whole horizontal tangent plane:
            # at |z|=r_outer its only possible member has x=y=0.
            t = -p[axis]/d[axis]
            if 0 <= t <= 1 and p[0]+t*d[0] == p[1]+t*d[1] == 0:
                prefix = "p" if p[2] > 0 else "n"
                yield Root("radial-outer",t,t,True), "YES", [
                    "outer", f"rear-{prefix}", f"middle-{prefix}-p", f"middle-{prefix}-n",
                ]
            return
        for lo,hi in pairwise(breaks):
            middle = (lo+hi)/2
            sy = 1 if p[1]+d[1]*middle >= 0 else -1
            sz = 1 if p[2]+d[2]*middle >= 0 else -1
            pole = (Q(0), Q(0), sz*self.upper)
            t = (pole[axis]-p[axis])/d[axis]
            on_pole = lo <= t <= hi and all(x+t*v == at for x,v,at in zip(p,d,pole,strict=True))
            shift = t if on_pole else Q(0)
            for label, poly in self.polynomials(pole if on_pole else p,d,sy,sz).items():
                # Center the carrier at a known rational pole before
                # coefficient arithmetic. Divide out all exact powers of
                # t-t_pole there, so an uncertain enclosure for the same
                # root cannot swallow the shared physical event.
                first = next((i for i,v in enumerate(poly) if v != P(0)),len(poly)) if on_pole else 0
                found = [Root(label,t,t,True)] if 0 < first < len(poly) else []
                found.extend(replace(root, lo=root.lo+shift, hi=root.hi+shift)
                             for root in roots(label,poly[first:],lo-shift,hi-shift,budget))
                for root in found:
                    xyz = vector_band(p,d,root.lo,root.hi)
                    guard, supports = self.features(label,xyz,sy,sz)
                    if guard != "NO":
                        # An axial outer pole is a single collapsed event.
                        # It inherits both signed torus ends, even though
                        # the azimuth of the point is undefined.
                        if (label == "radial-outer" and root.lo == root.hi
                                and xyz[0] == xyz[1] == P(0)
                                and absolute(xyz[2]) == P(self.upper)):
                            prefix = "p" if xyz[2].lo > 0 else "n"
                            supports = ["outer", f"rear-{prefix}", f"middle-{prefix}-p",
                                        f"middle-{prefix}-n"]
                        if label == "middle-lateral" and xyz[1] == P(0):
                            prefix = "p" if sz > 0 else "n"
                            supports = [f"middle-{prefix}-p", f"middle-{prefix}-n"]
                        if label == "low-lateral" and xyz[2] == P(0):
                            suffix = "p" if sy > 0 else "n"
                            supports = [f"low-p-{suffix}", f"low-n-{suffix}"]
                        yield root, guard, supports
