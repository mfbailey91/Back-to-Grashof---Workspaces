"""Directed trigonometric enclosures for round-tripping rendered chart coordinates."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, pi, remainder, tau

from .model import Query


@dataclass(frozen=True, slots=True)
class Bounds:
    low: Fraction
    high: Fraction

    def shift(self, constant: Fraction) -> "Bounds":
        return Bounds(self.low + constant, self.high + constant)

    def scale(self, value: Fraction) -> "Bounds":
        a, b = self.low * value, self.high * value
        return Bounds(min(a, b), max(a, b))

    def add(self, other: "Bounds") -> "Bounds":
        return Bounds(self.low + other.low, self.high + other.high)

    def multiply(self, other: "Bounds") -> "Bounds":
        products = (self.low*other.low, self.low*other.high, self.high*other.low, self.high*other.high)
        return Bounds(min(products), max(products))

    def square(self) -> "Bounds":
        a, b = self.low*self.low, self.high*self.high
        return Bounds(Fraction(0) if self.low <= 0 <= self.high else min(a, b), max(a, b))

    @property
    def middle(self) -> Fraction:
        return (self.low + self.high) / 2


def _scalar(value: int) -> Bounds:
    return Bounds(Fraction(value), Fraction(value))


def _trig_series(x: Fraction, *, odd: bool) -> Bounds:
    term = total = x if odd else Fraction(1)
    power = 1 if odd else 0
    threshold = Fraction(1, 10**50)
    square = x*x
    while True:
        denominator = (power + 1) * (power + 2)
        following = -term * square / denominator
        if denominator > square and abs(following) <= threshold:
            # The alternating remainder is bounded by the first omitted
            # term once the successive term magnitudes decrease.
            return Bounds(min(total, total+following), max(total, total+following))
        total += following
        term = following
        power += 2


def sincos_bounds(angle: float) -> tuple[Bounds, Bounds] | None:
    """Enclose a literal rendered angle, respecting documented symbolic quadrants."""
    if not isfinite(angle) or abs(angle) > 8*tau:
        return None
    principal = remainder(angle, tau)
    if principal == 0.:
        return _scalar(0), _scalar(1)
    if abs(principal) == pi:
        return _scalar(0), _scalar(-1)
    if abs(principal) == pi/2:
        return _scalar(1 if principal > 0 else -1), _scalar(0)
    exact = Fraction.from_float(angle)
    return _trig_series(exact, odd=True), _trig_series(exact, odd=False)


def all_nonnegative(*expressions: Bounds) -> bool | None:
    if any(x.high < 0 for x in expressions):
        return False
    return True if all(x.low >= 0 for x in expressions) else None


def primary_rounded_status(query: Query, q1: float, q3: float) -> bool | None:
    """Decide literal yaw/elbow chart feasibility when its rounded sign separates."""
    base, elbow = sincos_bounds(q1), sincos_bounds(q3)
    if base is None or elbow is None:
        return None
    a, b, c = query.exact_lengths
    if query.target_semantics:
        theta = query.target_semantics[2]
        target_direction = sincos_bounds(theta)
        if target_direction is None:
            return None
        st, ct = target_direction
        fraction = st.multiply(base[1]).add(ct.multiply(base[0]).scale(Fraction(-1)))
        lateral2 = fraction.square().scale(query.r2_exact)
    else:
        x, y, _ = query.exact_target
        lateral2 = base[1].scale(y).add(base[0].scale(-x)).square()
    ground2 = lateral2.scale(Fraction(-1)).shift(query.rho2_exact)
    terminal2 = lateral2.scale(Fraction(-1)).shift(c*c)
    elbow_diagonal2 = elbow[1].scale(2*a*b).shift(a*a + b*b)
    numerator = elbow_diagonal2.shift(query.rho2_exact - c*c)
    determinant = ground2.multiply(elbow_diagonal2).scale(Fraction(4)).add(
        numerator.square().scale(Fraction(-1)))
    return all_nonnegative(terminal2, determinant)
