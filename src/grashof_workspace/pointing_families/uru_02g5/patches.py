"""Clipped physical primitives for calibrated Typical90 full pointing."""

from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from math import cos, isqrt, radians, sin, sqrt

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f5e import typical_verify
from ..uru_02f5e.registry import physical_id

P = I.point
PRECISION = 10**76
FRAME = "shoulder-xyz"
UNITS = "model"
TASK = "full-pointing"


def clipped_sqrt(interval, grid=PRECISION):
    """Outward high precision square root, retaining rational equalities."""
    if interval.hi < 0:
        raise ValueError("root of a negative enclosure")
    if interval.lo == interval.hi:
        value = interval.lo
        a, b = isqrt(value.numerator), isqrt(value.denominator)
        if Q(a, b)**2 == value:
            return P(Q(a, b))

    def floor(value):
        return Q(isqrt(value.numerator * grid**2 // value.denominator), grid)

    top = floor(interval.hi)
    return I(floor(max(Q(0), interval.lo)), top if top**2 == interval.hi else top + Q(1, grid))


@lru_cache(maxsize=1)
def rear_angles():
    """Isolate cosine through cos 30°, expressed as the triple angle of 10°."""
    # cos(30°) = sqrt(3)/2. The polynomial for cos(10°) is increasing
    # throughout [sqrt(3)/2, 1]. This isolation stays independent of
    # both the earlier Taylor constants and the review's sine polynomial.
    target = clipped_sqrt(P(3)).scale(Q(1, 2))
    lo, hi = Q(7, 8), Q(1)
    for _ in range(240):
        mid = (lo + hi) / 2
        value = 4 * mid**3 - 3 * mid
        if value < target.lo:
            lo = mid
        elif value > target.hi:
            hi = mid
        else:
            lo, hi = max(lo, mid - Q(1, 10**74)), min(hi, mid + Q(1, 10**74))
            break
    C = I(lo, hi)
    return C, clipped_sqrt(P(1) - C.square())


@dataclass(frozen=True)
class Profile:
    identity: str
    a: Q
    b: Q
    c: Q
    inner: I
    outer: Q
    stops: tuple
    shell: str

    @property
    def lengths(self):
        return self.a, self.b, self.c


def bind(physical):
    scope = typical_verify.good_scope(physical)
    if scope is None:
        raise ValueError("outside calibrated Typical90 mechanism")
    (a, b, c), limits = scope
    fold = clipped_sqrt(P(a*a + b*b) - clipped_sqrt(P(2)).scale(a*b))
    inner = fold + P(c)
    outer = a + b - c
    shell = "EMPTY" if inner.lo > outer else "NONEMPTY" if inner.hi < outer else "OPEN"
    if shell == "NONEMPTY":
        t0 = (inner.square() + P(a*a-b*b-c*c)).scale(Q(1, 2)/a)
        if min(b-c, fold.lo-(a-b), t0.lo, t0.lo + b*c/a - a*c/b) <= 0:
            raise ValueError("Typical90 radial and azimuth guards did not close")
    return Profile(physical_id(physical), a, b, c, inner, outer, limits, shell)


def describe(physical):
    profile = bind(physical)
    a, b, c = profile.lengths
    identity = {"physical_id": profile.identity, "frame": FRAME, "units": UNITS, "task": TASK, "closed": True}
    patches = []

    def add(kind, name, domain, residual, orientation, parameter, neighbors, **values):
        patches.append({**identity, "kind": kind, "name": name, "domain": domain, "residual": residual,
                        "orientation": orientation, "parameter": parameter, "neighbors": neighbors, **values})

    if profile.shell == "NONEMPTY":
        add("radial-sphere", "inner", "admitted azimuth and height", "r²-inner²", "inside when >=0",
            "spherical(radius=inner)", ["rear-cap", "middle-lateral", "low-lateral"],
            radius_enclosure=profile.inner.json())
        add("radial-sphere", "outer", "admitted azimuth and height", "outer²-r²", "inside when >=0",
            "spherical(radius=outer)", ["rear-cap", "middle-lateral", "low-lateral"],
            radius_enclosure=[str(profile.outer)] * 2)
        for z_sign in (-1, 1):
            add("rear-cap", f"rear-{z_sign}", "shell, signed height, d<=0, h>=0",
                "(b-c)²-x²-y²-(abs(z)-a)²", "inside when >=0",
                "sphere(center=(0,0,z_sign*a),radius=b-c)",
                ["inner", "outer", "rear-join"], z_sign=z_sign)
            for y_sign in (-1, 1):
                signs = {"y_sign": y_sign, "z_sign": z_sign}
                add("middle-lateral", f"middle-{z_sign}-{y_sign}", "shell, signed coordinates, h>=0, d>=0, 0<=u<=c",
                    "(rho-b)²+d²-c²", "inside when >=0",
                    "rho=b-c*cos(psi), d=c*sin(psi), phi and psi restricted by domain",
                    ["inner", "outer", "rear-join", "low-join"], **signs)
                add("low-lateral", f"low-{z_sign}-{y_sign}", "shell, signed coordinates, h>=0, u<=0",
                    "d-c", "inside when >=0", "d=c with free h and abs(z) restricted by domain",
                    ["inner", "outer", "low-join"], **signs)
                for seam, residual, parameter, adjacent in (
                    ("rear-join", "d=0, u=c", "middle psi=0", ["rear-cap", "middle-lateral"]),
                    ("low-join", "d=c, u=0", "middle psi=pi/2", ["low-lateral", "middle-lateral"]),
                ):
                    add("shared-seam", f"{seam}-{z_sign}-{y_sign}", "shared closed incident domains", residual,
                        "preserve shared limit", parameter, adjacent, **signs)
    return {**identity, "ordered_lengths": list(map(str, (a, b, c))),
            "literal_stops_deg": [list(map(str, row)) for row in profile.stops],
            "radial_shell": profile.shell,
            "definitions": {"h": "-cos(10 deg)*x+sin(10 deg)*abs(y)",
                            "d": "sin(10 deg)*x+cos(10 deg)*abs(y)",
                            "rho": "sqrt(h²+(abs(z)-a)²)",
                            "u": "(b²+c²-rho²-d²)/(2*b)"},
            "patches": patches}


def middle_point(physical, psi, phi, y_sign, z_sign):
    """Evaluate the finite display parameterization and require its physical clip.

    Retains the analytic inventory as authority. Floating point coordinates
    are for plotting and have no automatic membership or contact verdict.
    """
    from math import pi

    profile = bind(physical)
    a, b, c = map(float, profile.lengths)
    if (profile.shell != "NONEMPTY" or not 0 <= psi <= pi/2 or not -pi/2 <= phi <= pi/2
            or y_sign not in (-1, 1) or z_sign not in (-1, 1)):
        raise ValueError("parameter outside calibrated clipped torus")
    C, S = cos(radians(10)), sin(radians(10))
    rho, d = b-c*cos(psi), c*sin(psi)
    h, z = rho*cos(phi), a+rho*sin(phi)
    x, y = -C*h+S*d, S*h+C*d
    radius = sqrt(x*x+y*y+z*z)
    if (min(y, z, h) < 0 or not float(profile.inner.hi) <= radius <= float(profile.outer)):
        raise ValueError("parameter lies outside signed shell clipping")
    return (x, y_sign*y, z_sign*z)


def signed_values(profile, p):
    x, y, z = map(Q, p)
    a, b, c = profile.lengths
    Y, Z = abs(y), abs(z)
    r2 = x*x+y*y+z*z
    C, S = rear_angles()
    h, d = -C.scale(x)+S.scale(Y), S.scale(x)+C.scale(Y)
    v = P(Z-a)
    u = (b*b+c*c-(x*x+y*y+v.lo**2))/(2*b)
    return r2, h, d, v, u


def classify(profile, p, *, reader=False):
    r2, h, d, v, u = signed_values(profile, p)
    a, b, c = profile.lengths
    if profile.shell == "EMPTY" or r2 > profile.outer**2 or r2 < profile.inner.square().lo:
        return "NO"
    if r2 < profile.inner.square().hi or profile.shell == "OPEN":
        return "OPEN"
    if u >= c or h.hi <= 0:
        return "YES"

    def signs(lo, hi):
        return "YES" if lo >= 0 else "NO" if hi < 0 else "OPEN"

    def final(d_bound):
        if d_bound.lo >= c:
            return "YES"
        if reader:
            # Check the unsquared meridian clearance separately from the
            # producer's expanded polynomial. d is clipped to its branch.
            rho = clipped_sqrt(h.square() + v.square())
            residual = P(b)-rho-clipped_sqrt(P(c*c)-I(max(Q(0),d_bound.lo),min(c,d_bound.hi)).square())
        else:
            residual = d_bound.square()+P(max(0, u)**2-c*c)
        grade = signs(residual.lo, residual.hi)
        return "OPEN" if grade == "NO" and d_bound.hi >= c else grade

    rear = "NO"  # u<c within the signed rear sphere's omitted sector
    if d.hi <= 0:
        result = rear
    elif d.lo >= 0:
        result = final(d)
    else:
        lateral = final(I(Q(0), d.hi))
        result = lateral if lateral == rear else "OPEN"
    return result if h.lo > 0 or result == "YES" else "OPEN"
