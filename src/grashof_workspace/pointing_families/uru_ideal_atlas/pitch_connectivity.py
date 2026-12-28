"""Exact component coverage criteria for unrestricted shoulder pitch."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from .arm import pitch_full_criterion
from .model import Query
from .pitch_turn import Answer, classify_pitch_turn

Category = Literal["empty", "incomplete", "closed", "sweep-only", "separated", "open"]
Separator = Literal["yaw-sign", "pitch-sheet"]


@dataclass(frozen=True, slots=True)
class PitchConnectivity:
    category: Category
    component_full: Answer
    closed_turn: Answer
    full_image: bool
    yaw_full: bool
    vertical: bool
    separator: Separator | None
    reason: str
    proof: str
    k: Fraction
    contact_squared: Fraction | None
    contact_roots: tuple[Fraction, ...]
    q_endpoint_signs: tuple[int, int]
    q_max_sign: int
    q_max_squared: Fraction


def _sign(value: Fraction) -> int:
    return int(value > 0) - int(value < 0)


def _q_sign(a: Fraction, b: Fraction, A: Fraction, delta: Fraction, d: Fraction,
            g2: Fraction) -> int:
    """Sign of a rational plus a nonnegative radical."""
    right = A * g2 + d * d - b * b * delta
    left2 = 4 * a * a * d * d * g2
    return 1 if right < 0 else _sign(left2 - right * right)


def _roots(a: Fraction, b: Fraction, A: Fraction, delta: Fraction, d: Fraction) -> tuple[Fraction, ...]:
    if A:
        offset = b * abs(A + delta) / 2
        return tuple(sorted({(a * d - offset) / A, (a * d + offset) / A}))
    if d:
        return ((d * d - b * b * delta) / (2 * a * d),)
    return ()


def classify_pitch_connectivity(query: Query) -> PitchConnectivity:
    """Separate all-assembly pitch coverage, a covering component and closure."""
    a, b, c = query.exact_lengths
    r2, z2, rho2 = query.r2_exact, query.z2_exact, query.rho2_exact
    A = a * a - b * b
    delta = c * c - rho2
    k = (A - delta) / 2
    d = abs(k)
    lateral_ell2 = c * c - r2
    # Y is D <= a|z| + b sqrt(c²-r²). Squaring twice requires
    # the residual after subtracting the two squares to be positive.
    yaw_left = a * a * z2
    yaw_right = b * b * lateral_ell2
    excess = d * d - yaw_left - yaw_right
    full_yaw = lateral_ell2 >= 0 and (excess <= 0 or excess * excess <= 4 * yaw_left * yaw_right)
    vertical_gap = b * c - d
    vertical = vertical_gap >= 0 and vertical_gap * vertical_gap >= a * a * z2

    roots = tuple(root for root in _roots(a, b, A, delta, d)
                  if root >= 0 and z2 <= root * root <= rho2)
    q_low = _q_sign(a, b, A, delta, d, z2)
    q_high = _q_sign(a, b, A, delta, d, rho2)
    max_at = min(rho2, max(z2, (a * d / A) ** 2)) if A > 0 else rho2
    max_sign = _q_sign(a, b, A, delta, d, max_at)

    turns = classify_pitch_turn(query)
    full_pitch = pitch_full_criterion(query)
    contact_squared = None
    separator: Separator | None = None
    category: Category
    component: Answer
    if not query.reachable:
        category, component = "empty", "NOT_APPLICABLE"
        proof, reason = "reach-shell", "The pinned target is unreachable"
    elif not full_pitch:
        category, component = "incomplete", "NO"
        proof, reason = "pitch-image", "The union of all pitch images is incomplete"
    elif turns.status == "YES":
        category, component = "closed", "YES"
        proof, reason = "P", "A fixed-yaw slice supports a closed positive pitch turn"
    elif not full_yaw or not z2:
        category, component, separator = "separated", "NO", "yaw-sign"
        proof, reason = "C-yaw-sign", "The sign of the horizontal projection is fixed on each assembly"
    elif not vertical or not r2 or not c:
        # Exact full coverage plus the failed closed test should exclude
        # these cases from the reduced C/S problem.
        category, component = "open", "UNKNOWN"
        proof, reason = "C-domain", "The full-pitch query did not satisfy the reduced proof domain"
    elif max_sign < 0:
        category, component, separator = "separated", "NO", "pitch-sheet"
        proof, reason = "C-pitch-sheet", "The two projected pitch sheets never meet"
    elif not k:
        category, component = "open", "UNKNOWN"
        proof, reason = "C-domain", "Zero K contact implies a closed slice"
    else:
        if q_low >= 0:
            contact_squared = z2
        elif roots:
            contact_squared = roots[0] ** 2
        else:
            raise ArithmeticError("nonnegative Q maximum lacks a first contact")
        category, component = "sweep-only", "YES"
        proof, reason = "C-connected-lift", "A sheet contact joins a compact physical lift covering pitch"
    return PitchConnectivity(category, component, turns.status, full_pitch, full_yaw, vertical,
                             separator, reason, proof, k, contact_squared, roots,
                             (q_low, q_high), max_sign, max_at)
