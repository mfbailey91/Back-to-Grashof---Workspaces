"""A constructive, reversal-free open shoulder-pitch sweep."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Literal

from .model import Angles, Query
from .motion import MotionEvent, Path
from .pitch_connectivity import PitchConnectivity, classify_pitch_connectivity

Mode = Literal["linear", "negative-side", "first-contact", "positive-side", "dwell"]


@dataclass(frozen=True, slots=True)
class _Plane:
    g: float
    ell: float
    lateral: float
    yaw: float


@dataclass(frozen=True, slots=True)
class _Leg:
    t0: float
    t1: float
    w0: float
    w1: float
    mode: Mode
    after_contact: bool = False
    aligned_chart: bool = False


def _at_fraction(g2: Fraction, query: Query) -> float:
    scale = sum(query.exact_lengths, Fraction(0))
    return math.sqrt(float(g2 / (scale * scale)))


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


class _Sweep:
    def __init__(self, query: Query, result: PitchConnectivity):
        contact = result.contact_squared
        assert contact is not None and result.k
        self.query = query
        self.r, self.z = query.r, abs(query.z)
        self.a, self.b = query.a, query.b
        scale = sum(query.exact_lengths, Fraction(0))
        self.sign = 1 if result.k > 0 else -1
        self.d = float(abs(result.k) / (scale * scale))
        self.A = float((query.exact_lengths[0] ** 2 - query.exact_lengths[1] ** 2) / scale ** 2)
        self.ell0 = _at_fraction(query.exact_lengths[2] ** 2 - query.r2_exact, query)
        self.theta = query.theta or 0.
        self.beta = math.atan2(self.r, self.z)
        self.contact_ground = _at_fraction(contact, query)
        a_exact = query.exact_lengths[0]
        # Rationalize a|z|-D before conversion so the narrowest plane
        # stays resolved when both factors render to the same number.
        self.center_ag_minus_d = float(
            (a_exact*a_exact*query.z2_exact-result.k*result.k)/scale**4
        ) / (self.a*self.z+self.d)
        self.contact_h = _at_fraction(contact - query.z2_exact, query)
        ell2 = contact + query.exact_lengths[2] ** 2 - query.rho2_exact
        self.contact_ell = _at_fraction(ell2, query)
        self.contact_lateral = _at_fraction(query.rho2_exact - contact, query)
        self.contact_gdelta = float((contact - query.exact_lengths[0] ** 2) / scale ** 2) / (
            self.contact_ground + self.a
        )
        self.contact_bell_gap2 = float((query.exact_lengths[1] ** 2 - ell2) / scale ** 2)
        self.tau = math.atan2(self.contact_h, self.z)
        self.aligned_contact = contact == query.rho2_exact
        at_center = contact == query.z2_exact
        if self.beta in (0., math.pi / 2) or (self.tau == 0.) != at_center:
            raise ArithmeticError("pitch sweep domain endpoints exhausted angular precision")
        if self.aligned_contact:
            self.tau = self.beta
        elif not self.tau < self.beta:
            raise ArithmeticError("interior contact rounded onto an aligned yaw")
        self.fold = self.sign > 0 and contact == query.exact_lengths[0] ** 2
        with localcontext() as context:
            context.prec = 70
            a, b, _ = (_decimal(v / scale) for v in query.exact_lengths)
            ell = _decimal(ell2 / scale ** 2).sqrt()
            if self.tau or result.q_endpoint_signs[0] == 0:
                # The selected contact is an exact endpoint of the wrist
                # projection. Retain its vanishing signed factor.
                s0 = -ell if query.exact_lengths[0] ** 2 * contact >= result.k ** 2 else ell
            else:
                s0 = (_decimal(abs(result.k) / scale ** 2) - a * _decimal(contact / scale ** 2).sqrt()) / b
            self.contact_slacks = (float(ell + s0), float(ell - s0), float(b + self.sign * s0))
        self.fold_departure = (-math.acos(-self.b / self.a) if self.tau else -math.pi) if self.fold else 0.
        self.argument_shift = math.tau if self.sign > 0 and contact < query.exact_lengths[0] ** 2 else 0.
        self.other_gap = 0.
        if self.tau and self.A:
            root = result.contact_roots[0]
            ae, be, _ = query.exact_lengths
            other = 2 * ae * abs(result.k) / (ae * ae - be * be) - root
            self.other_gap = float((root - other) / scale)
        self.legs: list[_Leg] = []
        self.events: list[MotionEvent] = []
        self._construct()

    def plane(self, t: float) -> _Plane:
        if abs(t) == self.beta:
            return _Plane(self.query.rho, self.query.c, 0.,
                          self.theta + (-math.pi if t < 0 else 0.))
        if not t:
            return _Plane(self.z, self.ell0, self.r, self.theta - math.pi / 2)
        if abs(t) == self.tau:
            h = math.copysign(self.contact_h, t)
            return _Plane(self.contact_ground, self.contact_ell, self.contact_lateral,
                          self.theta + math.atan2(-self.contact_lateral, h))
        h = self.z * math.tan(t)
        g = math.hypot(h, self.z)
        lateral = math.sqrt(max(0., (self.r - abs(h)) * (self.r + abs(h))))
        return _Plane(g, math.hypot(self.ell0, h), lateral, self.theta + math.atan2(-lateral, h))

    def difference_from_contact(self, t: float) -> float:
        # g(t)-g(tau), with the cancellation in cos(tau)-cos(t) factored.
        v = abs(t)
        return (-2 * self.z * math.sin((self.tau + v) / 2) * math.sin((self.tau - v) / 2)
                / (math.cos(self.tau) * math.cos(v)))

    def ag_minus_d(self, t: float, plane: _Plane) -> float:
        h = self.z*math.tan(t)
        return self.center_ag_minus_d + self.a*h*h/(plane.g+self.z)

    def inner(self, t: float) -> float:
        if not t and self.ell0==0.:
            return self.outer(0.)
        if abs(t) >= self.tau:
            return 0.
        plane = self.plane(t)
        ag = self.a * plane.g
        bell = self.b * plane.ell
        diff = self.difference_from_contact(t)
        minus_q = (self.A * diff * (diff + self.other_gap) if self.A
                   else -2 * self.a * self.d * diff)
        # The pre-contact domain has ag-D>bell. Rationalize ag-D-bell
        # using the exact Q contact root to retain a tiny positive gap.
        denom = self.ag_minus_d(t,plane) + bell
        if denom <= 0.:
            raise ArithmeticError("pitch sweep exhausted precision at a terminal projection")
        gap = max(0., minus_q) / denom
        return math.atan2(math.sqrt(gap * (ag + self.d + bell)), self.d + bell)

    def outer(self, t: float) -> float:
        plane = self.plane(t)
        numerator = self.d - self.b * plane.ell
        if numerator <= 0.:
            return math.pi / 2
        ag = self.a * plane.g
        slack = self.ag_minus_d(t,plane) + self.b*plane.ell
        return math.atan2(math.sqrt(max(0., slack*(ag+numerator))), numerator)

    def _construct(self) -> None:
        side = self.outer(self.beta)
        contact_side = self.outer(self.tau)
        center_inner, center_outer = self.inner(0.), self.outer(0.)
        # Compose the seven proved legs with one unit of replay parameter
        # per nonzero leg. The stored contact survives omitted legs.
        self.legs.append(_Leg(-self.beta, -self.beta, self.beta - math.pi, -side, "linear",
                              aligned_chart=self.aligned_contact))
        if not self.aligned_contact:
            self.legs.append(_Leg(-self.beta, -self.tau, -side, -contact_side, "negative-side"))
        if contact_side:
            if self.aligned_contact:
                pole = -math.acos(self.d / (self.a * self.query.rho))
                self.events.append(MotionEvent(
                    len(self.legs) + 1 - (-pole / contact_side) ** .25, "wrist-pole",
                    "Aligned signed wrist representation passes through the pole", free=(4,),
                ))
            self.legs.append(_Leg(-self.tau, -self.tau, -contact_side, 0., "linear",
                                  aligned_chart=self.aligned_contact))
        contact_parameter = float(len(self.legs))
        self.events.append(MotionEvent(contact_parameter, "sheet-contact", "First connection of the pitch sheets"))
        if self.fold:
            self.events.append(MotionEvent(contact_parameter, "dwell", "Collapsed distal triangle frees the elbow",
                                           free=(3,), end=contact_parameter + 1., dwell=True))
            self.legs.append(_Leg(-self.tau, -self.tau, 0., 0., "dwell", True))
        if self.tau:
            self.legs.append(_Leg(-self.tau, 0., 0., center_inner, "first-contact", True))
        if self.ell0 == 0.:
            self.events.append(MotionEvent(float(len(self.legs)), "zero-projection",
                                           "Terminal displacement lies on the yaw-plane normal"))
        if center_inner < center_outer:
            self.legs.append(_Leg(0., 0., center_inner, center_outer, "linear", True))
        self.legs.append(_Leg(0., self.beta, center_outer, side, "positive-side", True))
        self.legs.append(_Leg(self.beta, self.beta, side, math.pi - self.beta, "linear", True))

    def _pose(self, t: float, w: float, leg: _Leg, progress: float) -> Angles:
        plane = self.plane(t)
        delta = 0. if self.sign > 0 else math.pi
        pitch = t - math.pi / 2 + delta + w
        at_fold = self.fold and t == -self.tau
        forced = leg.mode == "first-contact"
        if leg.mode == "dwell" or (at_fold and w == 0.):
            elbow = self.fold_departure * (progress if leg.mode == "dwell" else float(leg.after_contact))
            return plane.yaw, pitch, elbow, math.atan2(plane.lateral, -self.b), 0.
        if t == -self.tau:
            lower, upper, real0 = self.contact_slacks
            shift = 2 * self.a * plane.g * math.sin(w / 2) ** 2 / self.b
            X = self.sign * ((lower - upper) / 2 + shift)
            V = math.sqrt(max(0., (lower + shift) * (upper - shift)))
            effective_real = real0 + self.sign * shift
        elif t == 0. and self.tau and leg.mode == "linear":
            # At the transverse boundary w0 is the exact coalescence
            # angle. Factor cos(w0)-cos(w) to keep its vanishing slack.
            shift = 2*self.a*plane.g*math.sin((w+leg.w0)/2)*math.sin((w-leg.w0)/2)/self.b
            X = self.sign * (shift-plane.ell)
            V = math.sqrt(max(0., shift*(2*plane.ell-shift)))
            effective_real = self.b + X
        elif forced:
            X, V = -self.sign * plane.ell, 0.
            if t == 0.:
                effective_real = self.b + X
            elif self.sign > 0:
                g2_diff = self.difference_from_contact(t) * (plane.g + self.contact_ground)
                effective_real = (self.contact_bell_gap2 - g2_diff) / (self.b + plane.ell)
            else:
                effective_real = self.b + plane.ell
        elif plane.ell == 0.:
            X = V = 0.
            effective_real = self.b
        else:
            X = self.sign * (self.d - self.a * plane.g * math.cos(w)) / self.b
            V = math.sqrt(max(0., (plane.ell - X) * (plane.ell + X)))
            effective_real = self.b + X

        if at_fold:
            first_phase = w / 2 + (-math.pi / 2 if w > 0 else math.pi / 2)
        else:
            imag = -self.sign * self.a * math.sin(w)
            if self.sign > 0:
                diff = (self.contact_gdelta + self.difference_from_contact(t)
                        if forced or t == -self.tau else plane.g - self.a)
                real = diff + 2 * self.a * math.sin(w / 2) ** 2
            else:
                real = plane.g + self.a * math.cos(w)
            if not w:
                first_phase = math.pi if self.argument_shift else 0.
            else:
                first_phase = math.atan2(imag, real) + (self.argument_shift if leg.after_contact else 0.)
        # On the departing fold branch b-ell is positive. The phase is zero
        # even when floating evaluation rounds its magnitude to zero.
        second_phase = 0. if self.fold and forced else math.atan2(V, effective_real)
        elbow = first_phase - second_phase - delta - w

        if leg.aligned_chart:
            q4 = math.pi if self.sign > 0 else 0.
            q5 = math.atan2(V, -self.sign * X)
        else:
            q4 = math.atan2(plane.lateral, X)
            q5 = math.atan2(V, math.hypot(plane.lateral, X))
        return plane.yaw, pitch, elbow, q4, q5

    def at(self, value: float, side: int = 1) -> Angles:
        index = min(int(value), len(self.legs) - 1)
        if side == -1 and 0 < value == index:
            index -= 1
        fraction = value - index
        leg = self.legs[index]
        # Distal phase can turn through nearly pi beside a nearly collapsed
        # contact. Slow the parameter at the join while retaining the exact
        # same geometric path and its monotone shoulder-pitch lift.
        next_to_contact = leg.t0 == -self.tau and (leg.mode == "linear" or leg.mode == "first-contact")
        if next_to_contact and leg.after_contact and not leg.w0:
            fraction = fraction ** 4
        elif next_to_contact and not leg.after_contact and not leg.w1:
            fraction = 1 - (1 - fraction) ** 4
        t = leg.t0 if fraction == 0. else leg.t1 if fraction == 1. else leg.t0 + fraction * (leg.t1 - leg.t0)
        if fraction in (0., 1.):
            w = leg.w0 if fraction == 0. else leg.w1
        elif leg.mode == "negative-side":
            w = -self.outer(t)
        elif leg.mode == "first-contact":
            w = min(leg.w1,self.inner(t))
        elif leg.mode == "positive-side":
            w = self.outer(t)
        else:
            w = leg.w0 + fraction * (leg.w1 - leg.w0)
        return self._pose(t, w, leg, fraction)


def pitch_sweep(query: Query, result: PitchConnectivity | None = None) -> Path | None:
    """Return the open sweep in the C-positive, closed-turn-blocked domain."""
    if result is None:
        result = classify_pitch_connectivity(query)
    if result.category != "sweep-only" or result.contact_squared is None:
        return None
    sweep = _Sweep(query, result)
    end = float(len(sweep.legs))
    reflected = query.z < 0.

    def formula(parameter: float, side: int) -> Angles:
        if not reflected:
            return sweep.at(parameter,side)
        q1, q2, q3, q4, q5 = sweep.at(end-parameter,-side)
        return q1, -q2, -q3, q4, -q5

    def angles(parameter: float) -> Angles:
        return formula(parameter,1)

    if reflected:
        events = tuple(sorted((replace(event, parameter=end - (event.end if event.end is not None else event.parameter),
                                       end=None if event.end is None else end - event.parameter)
                               for event in sweep.events), key=lambda event: event.parameter))
    else:
        events = tuple(sweep.events)
    start_pose, final_pose = angles(0.), angles(end)
    displacement: Angles = (-math.pi if reflected else math.pi, math.tau,
                            final_pose[2] - start_pose[2], final_pose[3] - start_pose[3],
                            final_pose[4] - start_pose[4])
    return Path(2, angles, None, "S-open-pitch", dwell=sweep.fold, parameter_end=end,
                breakpoints=tuple(float(i) for i in range(1, len(sweep.legs))),
                events=events, displacement=displacement, side_formula=formula)
