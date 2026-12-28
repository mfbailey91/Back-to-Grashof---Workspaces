"""Signed wrist chart and exact marginal images for the ideal URU."""

from dataclasses import dataclass, replace
from fractions import Fraction
from functools import lru_cache
from itertools import combinations
from math import atan2, cos, fsum, hypot, isfinite, isqrt, pi, remainder, sin, sqrt, tan, tau
from sys import float_info
from typing import TypedDict

from .circular import AngleSet, AngularPrecisionError
from .model import Lift, Query, WristContact, validate_lift
from .rounded_coordinates import Bounds, all_nonnegative, sincos_bounds

_Q = Fraction
_ZERO = _Q(0)
_EPS = 128 * float_info.epsilon
_Polynomial = tuple[Fraction, Fraction, Fraction]
_Point = tuple[float, float]


def _sign(value: Fraction) -> int:
    return (value > 0) - (value < 0)


@dataclass(frozen=True, slots=True)
class _Root:
    """An exact rational or a constant plus a rational multiple of a square root."""

    constant: Fraction
    coefficient: Fraction = _ZERO
    radicand: Fraction = _ZERO

    @classmethod
    def make(cls, a: Fraction, b: Fraction, d: Fraction) -> "_Root":
        if not b or not d:
            return cls(a)
        n, k = isqrt(d.numerator), isqrt(d.denominator)
        if n * n == d.numerator and k * k == d.denominator:
            return cls(a + b * _Q(n, k))
        return cls(a, b, d)

    def sign(self) -> int:
        a, b, d = self.constant, self.coefficient, self.radicand
        if not a:
            return _sign(b)
        if not b or _sign(a) == _sign(b):
            return _sign(a)
        return _sign(a) * _sign(a * a - b * b * d)

    def shift(self, value: Fraction) -> "_Root":
        return _Root(self.constant + value, self.coefficient, self.radicand)

    def scale(self, value: Fraction) -> "_Root":
        return _Root(self.constant * value, self.coefficient * value, self.radicand)

    def square(self) -> "_Root":
        a, b, d = self.constant, self.coefficient, self.radicand
        return _Root(a * a + b * b * d, 2 * a * b, d)

    def add(self, other: "_Root") -> "_Root":
        if not self.coefficient:
            return other.shift(self.constant)
        if not other.coefficient:
            return self.shift(other.constant)
        assert self.radicand == other.radicand
        return _Root(self.constant + other.constant,
                     self.coefficient + other.coefficient, self.radicand)

    def multiply(self, other: "_Root") -> "_Root":
        a, b, d = self.constant, self.coefficient, self.radicand
        c, e = other.constant, other.coefficient
        assert d == other.radicand
        return _Root(a * c + b * e * d, a * e + b * c, d)

    def ratio(self, other: "_Root") -> "_Root":
        conjugate = _Root(other.constant, -other.coefficient, other.radicand)
        denominator = other.multiply(conjugate).constant
        return self.multiply(conjugate).scale(1 / denominator)

    def compare(self, other: "_Root") -> int:
        # Compare U = a + b sqrt(d) with V = e sqrt(f). If their signs
        # agree, comparison of squares uses only the radical of U.
        u = self.shift(-other.constant)
        e, f = other.coefficient, other.radicand
        left, right = u.sign(), _sign(e)
        if left != right:
            return (left > right) - (left < right)
        return left * u.square().shift(-e * e * f).sign()

    def __lt__(self, other: "_Root") -> bool:
        return self.compare(other) < 0

    def value(self) -> float:
        a, b, d = self.constant, self.coefficient, self.radicand
        floating_a, radical = float(a), float(b) * sqrt(float(d))
        if a and b and (a > 0) != (b > 0):
            return float(a * a - b * b * d) / (floating_a - radical)
        return floating_a + radical


def _evaluate(poly: _Polynomial, x: _Root) -> _Root:
    a, b, c = poly
    x2 = x.square()
    return _Root(a * x2.constant + b * x.constant + c,
                 a * x2.coefficient + b * x.coefficient, x.radicand)


def _roots(poly: _Polynomial) -> tuple[_Root, ...]:
    a, b, c = poly
    if not a:
        return (_Root(-c / b),) if b else ()
    discriminant = b * b - 4 * a * c
    if discriminant < 0:
        return ()
    center, coefficient = -b / (2 * a), 1 / (2 * a)
    return (_Root(center),) if discriminant == 0 else (
        _Root.make(center, coefficient, discriminant),
        _Root.make(center, -coefficient, discriminant),
    )


@dataclass(frozen=True, slots=True)
class _Extrema:
    nearest: _Root
    farthest: _Root
    farthest_x: _Root
    farthest_y2: _Root
    maximum_ratio: _Root | None
    steepest: tuple[_Root, _Root] | None = None


@lru_cache(maxsize=512)
def _extrema(a: Fraction, b: Fraction, c: Fraction, rho2: Fraction,
             r2: Fraction) -> _Extrema | None:
    offset = (rho2 + a * a - b * b - c * c) / 2
    d = abs(offset)
    lo = max(_Root(_ZERO), _Root.make(d / b, -a / b, rho2))
    hi = min(_Root(c), _Root.make(d / b, a / b, rho2))
    if hi < lo:
        return None
    ellipse = (-b * b / (a * a), 2 * b * d / (a * a), rho2 - (d / a) ** 2)
    pieces: tuple[_Polynomial, ...] = ellipse, (_ZERO, _ZERO, r2), (-_Q(1), _ZERO, c * c)
    events = [lo, hi]
    for left, right in combinations(pieces, 2):
        events.extend(_roots((left[0] - right[0], left[1] - right[1], left[2] - right[2])))
    norms = [*events]
    ratios = [*events]
    for u, v, w in pieces:
        if u != -1:
            norms.append(_Root(-v / (2 * (u + 1))))
        if v:
            ratios.append(_Root(-2 * w / v))

    def sample(x: _Root) -> tuple[_Root, _Root]:
        return x, min(_evaluate(piece, x) for piece in pieces)

    def norm2(pair: tuple[_Root, _Root]) -> _Root:
        x, y2 = pair
        squared = x.square()
        return _Root(squared.constant + y2.constant,
                     squared.coefficient + y2.coefficient, x.radicand)

    farx, y2 = max((sample(x) for x in norms if not (x < lo or hi < x)), key=norm2)
    maximum_ratio, steepest = None, None
    if lo.sign() > 0:
        def ratio(pair: tuple[_Root, _Root]) -> _Root:
            return pair[1].ratio(pair[0].square())
        steepest = max((sample(t) for t in ratios if not (t < lo or hi < t)), key=ratio)
        maximum_ratio = ratio(steepest)
    assert y2.sign() >= 0
    return _Extrema(lo, norm2((farx, y2)), farx, y2, maximum_ratio, steepest)


def _exact(query: Query) -> tuple[Fraction, Fraction, Fraction, Fraction, Fraction]:
    a, b, c = query.exact_lengths
    scale = a + b + c
    return a / scale, b / scale, c / scale, query.rho2_exact / scale**2, query.r2_exact / scale**2


def _offset(query: Query) -> float:
    return (query.rho * query.rho + query.a**2 - query.b**2 - query.c**2) / 2


def _sqrt(value: _Root) -> float:
    return sqrt(max(0.0, value.value()))


class WristRegion(TypedDict):
    disk_radius: float
    strip: float
    B0: float
    ellipse_center: float
    ellipse_radii: _Point
    radial_range: _Point | None
    diameter_half_width: float | None
    closest: _Point | None
    farthest: _Point | None
    all_yaw_nonpolar: bool


@dataclass(frozen=True, slots=True)
class WristRim:
    """One exact farthest rim point and the limiting triangle's constants."""

    x: float
    y: float
    horizontal: float
    forearm_x: float
    elbow_numerator: float
    shoulder_numerator: float
    zero_ground: bool
    zero_forearm: bool
    negative_forearm: bool
    strict_segment: bool
    center_margin: float
    rim_margin: float
    curved_term: float


def wrist_rim(query: Query) -> WristRim | None:
    """Select a rim point only when the exact region contains both center and rim."""
    if not query.reachable or not query.c:
        return None
    a, b, c, rho2, r2 = _exact(query)
    extrema = _extrema(a, b, c, rho2, r2)
    if (extrema is None or extrema.nearest.sign() != 0
            or extrema.farthest.compare(_Root(c*c)) != 0):
        return None
    offset = (rho2 + a*a - b*b - c*c) / 2
    x = extrema.farthest_x.scale(_Q(1 if offset >= 0 else -1))
    y2 = extrema.farthest_y2
    vx = x.shift(b)
    h2 = vx.square()
    difference = _Root(rho2 - y2.constant - h2.constant,
                       -y2.coefficient - h2.coefficient, vx.radicand)
    elbow = difference.shift(-a*a)
    center_margin = a*a*rho2 - offset*offset
    curved = x.square().scale(b*b).add(y2.scale(a*a))
    rim_margin = x.scale(2*b*offset).shift(center_margin).add(curved.scale(-_Q(1)))
    assert center_margin >= 0 and rim_margin.sign() >= 0
    strict = center_margin > 0 and y2 < _Root(r2) and rim_margin.sign() > 0
    return WristRim(x.value(), _sqrt(y2), _sqrt(y2.scale(-_Q(1)).shift(r2)), vx.value(),
                    elbow.value(), difference.shift(a*a).value(), y2.compare(_Root(rho2)) == 0,
                    vx.sign() == 0, vx.sign() < 0, strict,
                    float(center_margin), rim_margin.value(), curved.value())


def wrist_region(query: Query) -> WristRegion:
    """Return the normalized disk, strip, ellipse and exact-projection witnesses."""
    a, b, c, rho2, r2 = _exact(query)
    offset = (rho2 + a * a - b * b - c * c) / 2
    extrema = _extrema(a, b, c, rho2, r2) if query.reachable else None
    cross = 1 if offset >= 0 else -1
    data: WristRegion = {
        "disk_radius": query.c, "strip": query.r, "B0": float(offset),
        "ellipse_center": float(offset / b),
        "ellipse_radii": (query.a * query.rho / query.b, query.rho),
        "radial_range": None, "diameter_half_width": None,
        "closest": None, "farthest": None,
        "all_yaw_nonpolar": query.reachable and
        (not c or (r2 > 0 and offset * offset < a * a * rho2)),
    }
    if extrema is not None:
        argument = extrema.maximum_ratio
        data["radial_range"] = extrema.nearest.value(), _sqrt(extrema.farthest)
        data["diameter_half_width"] = None if argument is None else atan2(_sqrt(argument), 1)
        data["closest"] = cross * extrema.nearest.value(), 0.0
        data["farthest"] = cross * extrema.farthest_x.value(), _sqrt(extrema.farthest_y2)
    return data


def wrist_yaw(query: Query) -> AngleSet:
    """Project the signed wrist region through every diameter through the origin."""
    if not query.reachable:
        return AngleSet.empty()
    if not query.c:
        return AngleSet.full()
    extrema = _extrema(*_exact(query))
    assert extrema is not None
    if extrema.maximum_ratio is None:
        return AngleSet.full()
    half = atan2(_sqrt(extrema.maximum_ratio), 1)
    image = AngleSet.from_arcs(((-half, half), (pi - half, pi + half)))
    if image.pieces != 2 or (extrema.maximum_ratio.sign() > 0 and image.kind != "ARCS"):
        raise AngularPrecisionError("wrist yaw cone or its separating gap collapsed")
    return image


def wrist_pitch(query: Query) -> AngleSet:
    """Map exact radial extrema through the four physical inverse-cosine branches."""
    if not query.reachable:
        return AngleSet.empty()
    if not query.c:
        return AngleSet.full()
    a, b, c, rho2, r2 = _exact(query)
    extrema = _extrema(a, b, c, rho2, r2)
    assert extrema is not None
    c2 = c * c
    pole, rim = extrema.nearest.sign() == 0, extrema.farthest.compare(_Root(c2)) == 0
    if pole and rim:
        return AngleSet.full()

    nearest2 = extrema.nearest.square()
    lo, hi = _pitch_end(extrema.farthest, c2), _pitch_end(nearest2, c2)
    image = AngleSet.from_arcs(((lo, hi), (pi - hi, pi - lo),
                                (pi + lo, pi + hi), (tau - hi, tau - lo)))
    if (image.pieces != (2 if pole or rim else 4)
            or image.contains(0.) != rim or image.contains(pi/2) != pole
            or (nearest2 < extrema.farthest and image.kind != "ARCS")):
        raise AngularPrecisionError("wrist pitch arc or its separating gap collapsed")
    return image


def _pitch_end(radius2: _Root, c2: Fraction) -> float:
    return atan2(_sqrt(radius2.scale(-_Q(1)).shift(c2)), _sqrt(radius2))


def _trig(angle: float) -> tuple[float, float, bool]:
    if not isfinite(angle):
        raise ValueError("Choose a finite angle in radians.")
    wrapped = angle % tau
    for endpoint, pair in ((0., (1., 0.)), (pi / 2, (0., 1.)),
                           (pi, (-1., 0.)), (3 * pi / 2, (0., -1.))):
        if wrapped == endpoint:
            return *pair, True
    signed = angle if -pi <= angle <= pi else wrapped if wrapped <= pi else wrapped - tau
    return cos(signed), sin(signed), False


@dataclass(frozen=True, slots=True)
class _ExactPair:
    x: _Root
    y2: _Root
    z2: _Root
    y_sign: int
    z_sign: int

    def xyz(self) -> tuple[float, float, float]:
        return self.x.value(), self.y_sign * _sqrt(self.y2), self.z_sign * _sqrt(self.z2)

    def allowed(self, query: Query) -> bool:
        a, b, c, rho2, r2 = _exact(query)
        offset = (rho2 + a*a - b*b - c*c) / 2
        ellipse = self.x.scale(b).shift(-offset).square().add(self.y2.scale(a*a))
        return self.y2.compare(_Root(r2)) <= 0 and ellipse.compare(_Root(a*a*rho2)) <= 0

    def contact(self, query: Query, rule: str) -> WristContact:
        def record(value: _Root) -> tuple[str,str,str]:
            return str(value.constant), str(value.coefficient), str(value.radicand)

        return WristContact(query.identity, rule, record(self.x), record(self.y2), record(self.z2),
                            (self.y_sign, self.z_sign))


def _turn_equivalent(angle: float, representative: float) -> bool:
    return angle == representative + tau * round((angle - representative) / tau)


def _degenerate_point(query: Query, q4: float, q5: float) -> _ExactPair | None:
    """Recognize canonical lifts of the algebraic zero-ground and zero-forearm events."""
    a, b, c, rho2, r2 = _exact(query)
    candidates: list[tuple[Fraction, Fraction, Fraction]] = []
    lateral2 = c*c - b*b
    if 0 <= lateral2 <= r2 and rho2 == a*a + lateral2:
        candidates.append((-b, lateral2, _ZERO))
    if rho2 == r2:
        x = (a*a - b*b - c*c + r2) / (2*b)
        z2 = c*c - r2 - x*x
        if z2 >= 0:
            candidates.append((x, r2, z2))
    physical_scale = sum(query.exact_lengths)
    for x, y2, z2 in candidates:
        physical_x = float(x * physical_scale)
        physical_y = sqrt(float(y2 * physical_scale**2))
        physical_z = sqrt(float(z2 * physical_scale**2))
        for sy in (-1, 1) if y2 else (1,):
            yaw = atan2(sy * physical_y, physical_x)
            for sz in (-1, 1) if z2 else (1,):
                pitch = atan2(-sz * physical_z, hypot(physical_x, physical_y))
                if ((_turn_equivalent(q4, yaw) and _turn_equivalent(q5, pitch))
                        or (_turn_equivalent(q4, yaw + pi) and _turn_equivalent(q5, pi-pitch))):
                    return _ExactPair(_Root(x), _Root(y2), _Root(z2), sy, sz)
    return None


def _exact_pair(query: Query, q4: float, q5: float) -> _ExactPair | None:
    u, v, yaw_exact = _trig(q4)
    k, s, pitch_exact = _trig(q5)
    if not query.c:
        zero = _Root(_ZERO)
        return _ExactPair(zero, zero, zero, 1, 1)
    if pitch_exact and (yaw_exact or not k):
        a, b, c = query.exact_lengths
        c /= a + b + c
        return _ExactPair(_Root(c * int(u*k)), _Root((c * int(v*k))**2),
                          _Root((c * int(s))**2), int(v*k), -int(s))
    return _degenerate_point(query, q4, q5)


def wrist_pair(query: Query, q4: float, q5: float) -> bool | None:
    """Check the original signed pair. None denotes a guarded computed contact."""
    u, v, _ = _trig(q4)
    k, _, _ = _trig(q5)
    if not query.reachable:
        return False
    exact_pair = _exact_pair(query, q4, q5)
    if exact_pair is not None:
        return exact_pair.allowed(query)
    x, y = query.c * u * k, query.c * v * k
    if query.r == 0 and v != 0 and k != 0:
        return False
    a, b = query.a, query.b
    lhs = (b * x - _offset(query))**2 + (a*y)**2
    rhs = (a * query.rho)**2
    strip_slack = query.r - abs(y)
    ellipse_slack = rhs - lhs
    strip_guard, ellipse_guard = _EPS * max(query.r, abs(y)), _EPS * max(lhs, rhs, 1.)
    if strip_slack < -strip_guard or ellipse_slack < -ellipse_guard:
        return False
    if (v != 0 and k != 0 and strip_slack <= strip_guard) or ellipse_slack <= ellipse_guard:
        return None
    return True


@dataclass(frozen=True, slots=True)
class _Triangle:
    y: float
    horizontal: float
    phase: float
    elbow: float
    shoulder: float
    zero_ground: bool = False
    zero_forearm: bool = False


@dataclass(frozen=True, slots=True)
class _RoundedPair:
    x: Bounds
    y: Bounds
    z: Bounds
    horizontal2: Bounds
    ellipse: Bounds

    @property
    def status(self) -> bool | None:
        return all_nonnegative(self.horizontal2, self.ellipse)


def _rounded_pair(query: Query, q4: float, q5: float) -> _RoundedPair | None:
    yaw, pitch = sincos_bounds(q4), sincos_bounds(q5)
    if yaw is None or pitch is None:
        return None
    a, b, c, rho2, r2 = _exact(query)
    x = yaw[1].multiply(pitch[1]).scale(c)
    y = yaw[0].multiply(pitch[1]).scale(c)
    z = pitch[0].scale(-c)
    b0 = (rho2+a*a-b*b-c*c)/2
    horizontal2 = y.square().scale(-_Q(1)).shift(r2)
    ellipse = x.scale(b).shift(-b0).square().scale(-_Q(1)).add(
        y.square().scale(-a*a)).shift(a*a*rho2)
    return _RoundedPair(x, y, z, horizontal2, ellipse)


def wrist_rounded_status(query: Query, q4: float, q5: float) -> bool | None:
    """Distinguish a literal rounded pair with a proved exclusion from an open sign."""
    if not query.reachable:
        return False
    exact = _exact_pair(query, q4, q5)
    if exact is not None:
        return exact.allowed(query)
    enclosure = _rounded_pair(query, q4, q5)
    return enclosure.status if enclosure is not None else None


def _bounded_triangle(query: Query, q4: float, q5: float) -> _Triangle | None:
    point = _rounded_pair(query, q4, q5)
    if point is None or point.status is not True:
        return None
    a, b, c, rho2, _ = _exact(query)
    x = point.x.middle
    numerator = rho2-b*b-c*c-2*b*x
    cross = 2*sqrt(float(point.ellipse.middle))
    return _Triangle(float(point.y.middle), sqrt(float(point.horizontal2.middle)),
                     atan2(float(-point.z.middle),float(b+x)),
                     atan2(cross,float(numerator-a*a)), atan2(cross,float(numerator+a*a)))


def _exact_triangle(query: Query, point: _ExactPair) -> _Triangle | None:
    a, b, c, rho2, r2 = _exact(query)
    axial = point.y2.scale(-_Q(1))
    horizontal2 = axial.shift(r2)
    if horizontal2.sign() < 0:
        return None
    g2 = axial.shift(rho2)
    h2 = axial.add(point.x.scale(2*b)).shift(b*b + c*c)
    difference = g2.add(h2.scale(-_Q(1)))
    upper = difference.shift(-a*a)
    lower = difference.shift(a*a)
    determinant = h2.scale(4*a*a).add(upper.square().scale(-_Q(1)))
    if determinant.sign() < 0:
        return None
    _, y, z = point.xyz()
    phase = atan2(-z, point.x.shift(b).value())
    cross = _sqrt(determinant)
    return _Triangle(y, _sqrt(horizontal2), phase, atan2(cross, upper.value()),
                     atan2(cross, lower.value()), g2.sign() == 0, h2.sign() == 0)


def _computed_triangle(query: Query, q4: float, q5: float) -> _Triangle | None:
    u, v, _ = _trig(q4)
    k, s, _ = _trig(q5)
    x, y, z = query.c * u*k, query.c * v*k, -query.c * s
    r, a = query.r, query.a
    lower = r - abs(y)
    if lower < 0.:
        return None
    horizontal = sqrt(lower * (r + abs(y)))
    g, h = hypot(horizontal, query.z), hypot(query.b+x, z)
    # Classify each triangle factor before taking a square root. fsum
    # retains a tiny g when equal a and h nearly fold together.
    outer, inner = fsum((a, h, -g)), fsum((g, -max(a, h), min(a, h)))
    if min(outer, inner) < 0. or not g or not h:
        return None
    high = sqrt(outer * fsum((a, h, g)))
    low = sqrt(inner * (g + abs(a-h)))
    elbow = 2 * atan2(high, low)
    cross = high * low
    shoulder = atan2(cross, fsum((g*g, (a-h)*(a+h))))
    return _Triangle(y, horizontal, atan2(-z, query.b+x), elbow, shoulder)


def _lift_triangle(query: Query, q4: float, q5: float, triangle: _Triangle,
                   contact: WristContact | None = None) -> tuple[Lift, ...]:
    r = query.r
    horizontal, y, phase = triangle.horizontal, triangle.y, triangle.phase
    yaw_sheets = (horizontal, -horizontal) if horizontal > 0 else (0.,)
    result: list[Lift] = []
    for sheet, H in enumerate(yaw_sheets):
        yaw = (query.theta or 0.) - atan2(y, H) if r else 0.
        wrist_free = (4,5) if not query.exact_lengths[2] else (
            (4,) if abs(remainder(q5,pi))==pi/2 else ())
        base_free = (1,) if query.theta is None else ()
        bearing = atan2(-query.z, H)
        trials: tuple[tuple[float, float, str, tuple[int, ...]], ...]
        if triangle.zero_forearm:
            trials = ((bearing, 0., "zero-forearm", (3,)),)
        elif triangle.zero_ground:
            trials = ((0., pi - phase, "zero-ground", (2,)),)
        else:
            elbow = triangle.elbow
            signs = (1,) if elbow in (0., pi) else (1, -1)
            trials = tuple((bearing - sign * triangle.shoulder,
                            sign * elbow - phase, "elbow+" if sign > 0 else "elbow-", ())
                           for sign in signs)
        for shoulder, elbow, tag, free in trials:
            lift = Lift((yaw, shoulder, elbow, q4, q5), "wrist-pair",
                        f"yaw{sheet}/{tag}", base_free + free + wrist_free, contact)
            if validate_lift(query, lift) is not None:
                result.append(lift)
    return tuple(result)


def wrist_lifts(query: Query, q4: float, q5: float) -> tuple[Lift, ...]:
    """Solve both base yaw sheets and both effective elbow assemblies for a signed pair."""
    if not query.reachable:
        return ()
    point = _exact_pair(query, q4, q5)
    if point is not None:
        triangle = _exact_triangle(query, point)
        return () if triangle is None else _lift_triangle(query, q4, q5, triangle,
                                                          point.contact(query, "signed event"))
    decision = wrist_pair(query, q4, q5)
    if decision is False:
        return ()
    triangle = (_computed_triangle(query,q4,q5) if decision is True
                else _bounded_triangle(query,q4,q5))
    return () if triangle is None else _lift_triangle(query, q4, q5, triangle)


def wrist_lifts_from_contact(query: Query, q4: float, q5: float,
                            contact: WristContact) -> tuple[Lift, ...]:
    """Recover the exact signed source event of a rendered pair."""
    if contact.query_id != query.identity:
        raise ValueError("wrist source belongs to a different query")

    def root(value: tuple[str,str,str]) -> _Root:
        a, b, d = map(Fraction, value)
        if d < 0:
            raise ValueError("negative contact radicand")
        return _Root.make(a, b, d)

    x, y2, z2 = root(contact.x), root(contact.y2), root(contact.z2)
    _, _, c, _, _ = _exact(query)
    sy, sz = contact.signs
    radial2 = x.square().add(y2)
    if (y2.sign() < 0 or z2.sign() < 0 or radial2.add(z2).compare(_Root(c*c)) != 0
            or sy not in {-1,0,1} or sz not in {-1,0,1}
            or y2.sign() > 0 and not sy or z2.sign() > 0 and not sz):
        raise ValueError("invalid signed wrist source")
    point = _ExactPair(x,y2,z2,sy,sz)
    if not point.allowed(query):
        raise ValueError("wrist source event is excluded")
    if not c:
        triangle = _exact_triangle(query, point)
        return () if triangle is None else _lift_triangle(query,q4,q5,triangle,contact)
    px, py, pz = point.xyz()
    yaw = q4 if radial2.sign() == 0 else atan2(py,px)
    pitch = atan2(-pz,_sqrt(radial2))
    pairs = ((yaw,pitch),(yaw+pi,pi-pitch)) if radial2.sign() else ((yaw,pitch),)
    w, v = min(pairs,key=lambda pair: abs(remainder(pair[0]-q4,tau)) +
              abs(remainder(pair[1]-q5,tau)))
    if max(abs(remainder(w-q4,tau)),abs(remainder(v-q5,tau))) > 1e-9:
        raise ValueError("displayed pair does not identify its exact wrist source")
    w += tau*round((q4-w)/tau)
    v += tau*round((q5-v)/tau)
    triangle = _exact_triangle(query, point)
    return () if triangle is None else _lift_triangle(query,w,v,triangle,contact)


def _point_at_radius(x: _Root, y2: _Root, c2: Fraction, sy: int, sz: int) -> _ExactPair:
    z2 = x.square().add(y2).scale(-_Q(1)).shift(c2)
    return _ExactPair(x, y2, z2, sy, sz)


def _lift_wrist_yaw(query: Query, angle: float) -> tuple[Lift, ...]:
    a, b, c, rho2, r2 = _exact(query)
    extrema = _extrema(a, b, c, rho2, r2)
    assert extrema is not None
    maximum_ratio, steepest = extrema.maximum_ratio, extrema.steepest
    if maximum_ratio is None or steepest is None:
        return wrist_lifts(query, angle, pi / 2)
    half = atan2(_sqrt(maximum_ratio), 1)
    turn = round(angle / pi)
    center = turn * pi
    low, high = center - half, center + half
    if half and (center == low or center == high):
        raise AngularPrecisionError("wrist yaw cone collapsed in the requested lift")
    if angle < low or angle > high:
        return ()
    xabs, cap = steepest
    offset = (rho2 + a*a - b*b - c*c) / 2
    sx = 1 if offset >= 0 else -1
    sy = sx if angle > center else -sx
    x = xabs.scale(_Q(sx))
    # Keep the certified endpoint abscissa. Moving toward either cone
    # center only decreases |Y|, relaxing the disk, strip and ellipse.
    y2 = cap if angle in (low, high) else min(
        cap, xabs.square().scale(_Q.from_float(tan(angle - center))**2))
    point = _point_at_radius(x, y2, c*c, sy, -1)
    radius = _sqrt(x.square().add(y2))
    signed_radius = radius * sx * (-1 if turn % 2 else 1)
    q5 = atan2(_sqrt(point.z2), signed_radius)
    triangle = _exact_triangle(query, point)
    return () if triangle is None else _lift_triangle(query, angle, q5, triangle,
                                                      point.contact(query, "signed diameter"))


def _pitch_event(query: Query, angle: float) -> _ExactPair | None:
    a, b, c, rho2, r2 = _exact(query)
    extrema = _extrema(a, b, c, rho2, r2)
    assert extrema is not None
    side = _Q(1 if rho2 + a*a >= b*b + c*c else -1)
    _, sine, _ = _trig(angle)
    events = ((extrema.farthest, extrema.farthest_x, extrema.farthest_y2),
              (extrema.nearest.square(), extrema.nearest, _Root(_ZERO)))
    for radius2, x, y2 in events:
        bound = _pitch_end(radius2, c*c)
        if any(_turn_equivalent(angle, end)
               for end in (bound, pi-bound, pi+bound, tau-bound)):
            return _point_at_radius(x.scale(side), y2, c*c, 1, -1 if sine >= 0 else 1)
    return None


def lift_wrist(query: Query, joint: int, angle: float) -> tuple[Lift, ...]:
    """Choose one compatible pair and retain its signed-chart assembly branches."""
    if joint not in (4, 5):
        raise ValueError("The wrist chart drives q4 or q5.")
    if not query.reachable:
        return ()
    if not query.c:
        pairs = (angle, 0.) if joint == 4 else (0., angle)
        return tuple(replace(lift, free=(*lift.free, 9 - joint))
                     for lift in wrist_lifts(query, *pairs))
    if joint == 4:
        return _lift_wrist_yaw(query, angle)
    cosine, _, _ = _trig(angle)
    if not wrist_pitch(query).contains(angle):
        return ()
    if not cosine:
        return wrist_lifts(query, 0., angle)
    event = _pitch_event(query, angle)
    if event is not None:
        x, y, _ = event.xyz()
        q4 = atan2(y, x) + (pi if cosine < 0 else 0.)
        triangle = _exact_triangle(query, event)
        return () if triangle is None else _lift_triangle(query, q4, angle, triangle,
                                                          event.contact(query, "radial endpoint"))
    region = wrist_region(query)
    close, far = region["closest"], region["farthest"]
    assert close is not None and far is not None
    target = abs(query.c * cosine)
    dx, dy = far[0] - close[0], far[1]
    norm2 = dx*dx + dy*dy
    distance2 = max(0., (target - abs(close[0])) * (target + abs(close[0])))
    projection = close[0] * dx
    denominator = projection + sqrt(projection**2 + norm2 * distance2)
    t = min(1., distance2 / denominator) if denominator else 0.
    yaw = atan2(t * dy, close[0] + t * dx) + (pi if cosine < 0 else 0.)
    return wrist_lifts(query, yaw, angle)
