"""Closed shoulder-pitch turns for the ideal URU, allowing pauses and folds."""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Literal

from .arm import pitch_full_criterion
from .model import Angles, Query
from .motion import MotionEvent, Path

RouteName = Literal["M", "T"]
Answer = Literal["YES", "NO", "UNKNOWN", "NOT_APPLICABLE"]


@dataclass(frozen=True, slots=True)
class PitchRoute:
    """A fixed yaw slice, with exact squared lengths and a display clearance."""

    name: RouteName
    yaw: float
    g2: Fraction
    ell2: Fraction
    passes: bool
    contact: bool
    clearance: float | None


@dataclass(frozen=True, slots=True)
class PitchTurn:
    meridian: PitchRoute
    transverse: PitchRoute
    status: Answer
    component_full: Answer
    obstruction: str | None


def _invariant(query: Query) -> Fraction:
    a, b, c = query.exact_lengths
    return (query.rho2_exact + a * a - b * b - c * c) / 2


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _route(
    query: Query, name: RouteName, yaw: float, ground_squared: Fraction, terminal_squared: Fraction,
) -> PitchRoute:
    if terminal_squared < 0:
        return PitchRoute(name, yaw, ground_squared, terminal_squared, False, False, None)
    a, b, c = query.exact_lengths
    scale = a + b + c
    d = abs(_invariant(query))
    left = b * b * terminal_squared
    right = a * a * ground_squared
    w = left - right - d * d
    cross = 4 * right * d * d
    passes = w >= 0 and w * w >= cross
    contact = passes and w * w == cross
    with localcontext() as context:
        context.prec = 65
        scale2 = scale * scale
        left_root = _decimal(left / (scale2 * scale2)).sqrt()
        right_root = _decimal(right / (scale2 * scale2)).sqrt()
        clearance = 0. if contact else float(left_root - right_root - _decimal(d / scale2))
    return PitchRoute(name, yaw, ground_squared, terminal_squared, passes, contact, clearance)


def classify_pitch_turn(query: Query) -> PitchTurn:
    """Resolve existence of a closed monotone pitch turn, including contacts.

    A pitch loop of nonzero degree must match the zero-degree pitch angle
    maximizing the projected distance obstruction at some yaw. Therefore one
    yaw slice must admit the whole circle. An endpoint test on projected
    ground length reduces that condition to the meridian or transverse slice.
    """
    theta = 0. if query.theta is None else query.theta
    c2 = query.exact_lengths[2] ** 2
    height2 = query.rho2_exact - query.r2_exact
    meridian = _route(query, "M", theta, query.rho2_exact, c2)
    transverse = _route(query, "T", theta - math.pi / 2, height2, c2 - query.r2_exact)
    if not query.reachable:
        return PitchTurn(meridian, transverse, "NOT_APPLICABLE", "NOT_APPLICABLE", "unreachable")
    if meridian.passes or transverse.passes:
        return PitchTurn(meridian, transverse, "YES", "YES", None)
    if height2 == 0:
        # A feasible H=0 would itself satisfy the transverse test. Thus
        # each connected assembly has a fixed sign of H and misses one pole
        # of the pitch circle, independent of how yaw varies within it.
        a, b, _ = query.exact_lengths
        lower = query.r2_exact + (a - b) ** 2
        obstruction = "minimum-distance" if c2 < lower else "maximum-distance"
        return PitchTurn(meridian, transverse, "NO", "NO", obstruction)
    component_full: Answer = "UNKNOWN" if pitch_full_criterion(query) else "NO"
    return PitchTurn(meridian, transverse, "NO", component_full, "forbidden-pitch")


def forbidden_pitch(query: Query, yaw: float) -> float | None:
    """Maximizing projected pitch angle on a yaw slice with nonzero ground."""
    theta = 0. if query.theta is None else query.theta
    offset = math.remainder(yaw - theta, math.tau)
    h = 0. if abs(offset) == math.pi / 2 else query.r * math.cos(offset)
    if h == 0. and query.z == 0.:
        return None
    sign = -1. if _invariant(query) < 0 else 1.
    return math.atan2(sign * query.z, -sign * h) % math.tau


def _slice_margin(query: Query, route: PitchRoute) -> float:
    """Evaluate the passed exact margin without subtracting close square roots."""
    if route.contact:
        return 0.
    a, b, c = query.exact_lengths
    scale2 = (a + b + c) ** 2
    d = abs(_invariant(query)) / scale2
    left = b * b * route.ell2 / (scale2 * scale2)
    right = a * a * route.g2 / (scale2 * scale2)
    w = left - right - d * d
    # First rationalize W-2D sqrt(A), then divide by
    # sqrt(B)+sqrt(A)+D. A strict passing slice has positive denominator.
    numerator = w * w - 4 * right * d * d
    root_right = math.sqrt(float(right))
    barrier = float(w) + 2 * float(d) * root_right
    return float(numerator) / (barrier * (math.sqrt(float(left)) + root_right + float(d)))


def _half_phase(parameter: float) -> tuple[float, float]:
    if parameter == 0.:
        return 0., 1.
    if parameter == math.pi:
        return 1., 0.
    if parameter == math.tau:
        return 0., -1.
    return math.sin(parameter / 2), math.cos(parameter / 2)


def pitch_path(
    query: Query, route: RouteName | None = None, *, branch: Literal[-1, 1] = 1,
) -> Path | None:
    """Construct a physical positive pitch turn on either admitted fixed-yaw slice."""
    decision = classify_pitch_turn(query)
    if decision.status != "YES":
        return None
    if branch not in (-1, 1):
        raise ValueError("distal triangle branch must be +1 or -1")
    if route is None:
        # On the equator prefer the explicit axial construction where legal.
        chosen = (decision.transverse if decision.transverse.passes and decision.transverse.g2 == 0
                  else decision.meridian if decision.meridian.passes else decision.transverse)
    elif route == "M" or route == "T":
        chosen = decision.meridian if route == "M" else decision.transverse
    else:
        raise ValueError("pitch turn route must be M or T")
    if not chosen.passes:
        return None
    a, b, c = query.exact_lengths
    scale = a + b + c
    scale2 = scale * scale
    g = math.sqrt(float(chosen.g2 / scale2))
    ell = math.sqrt(float(chosen.ell2 / scale2))
    h, lateral = (query.r, 0.) if chosen.name == "M" else (0., query.r)
    beta = math.atan2(-query.z, h) if chosen.g2 else 0.
    yaw = chosen.yaw
    proof = f"P-{chosen.name}"

    if not chosen.ell2:
        if chosen.g2 or a != b:
            raise ArithmeticError("zero projected terminal requires the axial folded pair")
        wrist_yaw = math.pi / 2 if lateral else 0.

        def folded_axis(t: float) -> Angles:
            return yaw, t, math.pi, wrist_yaw, 0.

        free = (2,) if lateral else (2, 4, 5)
        return Path(2, folded_axis, (0, 1, 0, 0, 0), proof + "-zero-projection",
                    stationary_tool=True if lateral else None,
                    events=(MotionEvent(0., "free-family", "Folded proximal links at zero projected ground",
                                        free=free, end=math.tau),))

    folded = chosen.g2 == a * a
    if folded and (chosen.ell2 != b * b or b < a):
        raise ArithmeticError("vanishing distal ground requires matching distal lengths")
    lower_ground = chosen.g2 < a * a
    # g-a and b-ell can lose their sign in rounded length arithmetic.
    ground_difference = float((chosen.g2 - a * a) / scale2) / (g + query.a)
    distal_difference = float((b * b - chosen.ell2) / scale2) / (query.b + ell)
    k = float(_invariant(query) / scale2)
    margin = _slice_margin(query, chosen)
    low_clearance = margin + max(0., 2 * k)
    high_clearance = margin + max(0., -2 * k)
    twice_ag = 2 * query.a * g

    def wrist(phi: float, sine: float, cosine: float) -> tuple[float, float]:
        if not lateral:
            return 0., phi
        forward = ell * cosine
        return math.atan2(lateral, forward), math.atan2(ell * sine, math.hypot(lateral, forward))

    def angles(t: float) -> Angles:
        if folded and t > math.tau:
            phi = branch * math.pi
            elbow_at_end = -3 * math.pi / 2 - phi / 2
            return (yaw, beta + math.tau, elbow_at_end - math.pi * (t - math.tau),
                    *wrist(phi, 0., -1.))
        hs, hc = _half_phase(t)
        # The exact route bounds made both radicands nonnegative globally.
        # This form exposes the t=0 and t=pi contacts directly.
        low = low_clearance + twice_ag * hs * hs
        high = high_clearance + twice_ag * hc * hc
        sin_half, cos_half = math.sqrt(high), math.sqrt(low)
        phi = branch * 2 * math.atan2(sin_half, cos_half)
        cosine = (low - high) / (low + high)
        sine = branch * 2 * sin_half * cos_half / (low + high)
        if folded:
            # Along the nonzero diagonal, arg(d)=beta+t/2-pi/2.
            # The algebraic expression includes both one-sided limits.
            elbow = -t / 2 - math.pi / 2 - phi / 2
        else:
            # Pick explicit real argument charts according to the winding
            # of G-a exp(is). The two residual factors have Re>0.
            phase = (t + math.pi + math.atan2(2 * g * hs * hc, -ground_difference + 2 * g * hs * hs)
                     if lower_ground else
                     math.atan2(-2 * query.a * hs * hc, ground_difference + 2 * query.a * hs * hs))
            distal_phase = math.atan2(ell * sine, distal_difference + ell * (1 + cosine))
            elbow = phase - t - distal_phase
        return yaw, beta + t, elbow, *wrist(phi, sine, cosine)

    winding = (0, 1, 0 if lower_ground else -1, 0, 0)
    contacts = (math.pi,) if high_clearance == 0. else ()
    breaks = (*contacts, math.tau, math.tau + 1) if folded else contacts
    events: list[MotionEvent] = []
    if not chosen.g2:
        events.append(MotionEvent(0., "free-family", "Pinned target lies on the shoulder-pitch axis",
                                  free=(2,), end=math.tau))
    elif low_clearance == 0.:
        events.append(MotionEvent(0., "chart-fold" if folded else "contact",
                                  "Distal triangle reaches its inner radius", free=(3,) if folded else ()))
    if contacts:
        events.append(MotionEvent(math.pi, "contact", "Distal triangle reaches its outer radius"))
    if folded:
        proof += "-distal-fold"
        events.append(MotionEvent(math.tau, "dwell", "Zero distal diagonal permits an elbow half-turn",
                                  free=(3,), end=math.tau + 1.))
    elif not chosen.g2:
        proof += "-axial"
    return Path(2, angles, winding, proof, dwell=folded,
                parameter_end=math.tau + 1 if folded else math.tau,
                breakpoints=breaks, events=tuple(events))
