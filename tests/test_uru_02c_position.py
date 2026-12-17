"""Family A wrist exclusions. No replay file or prior numerical decisions used."""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pytest

from grashof_workspace.pointing_families import limited_a_bounds as bounds
from grashof_workspace.pointing_families.limited_a_position import position, radial_shell
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk


def _five(*, q1_max: float = 60, wrist: float = 165) -> LimitProfile:
    return LimitProfile.from_degrees(
        name="five",
        family="A",
        intervals=[[-60, q1_max], [-135, 120], [15, 145], [-wrist, wrist], [-wrist, wrist]],
    )


def _locked_pitch(width: float = 0.0) -> LimitProfile:
    return LimitProfile.from_degrees(
        name="pitch",
        family="A",
        intervals=[None, None, None, None, [-width, width]],
    )


def _tan_enclosure(angle: Fraction) -> tuple[Fraction, Fraction]:
    """Rational Taylor enclosures at 0 <= angle < 1.4 radians.

    At these angles the terms past degree two decrease in magnitude.
    The alternating remainder after degree 24 is smaller than the next term.
    """

    sine = sum(
        (Fraction((-1) ** i) * angle ** (2 * i + 1) / math.factorial(2 * i + 1) for i in range(12)),
        Fraction(0),
    )
    cosine = sum(
        (Fraction((-1) ** i) * angle ** (2 * i) / math.factorial(2 * i) for i in range(13)),
        Fraction(0),
    )
    low = sine / cosine
    high = (sine + angle**25 / math.factorial(25)) / (cosine - angle**26 / math.factorial(26))
    return low, high


def test_constants_enclose_authored_and_rounded_limits() -> None:
    unit = bounds._UNIT
    for degrees, num in (
        (-135, bounds._PITCH_MIN),
        (120, bounds._PITCH_MAX),
        (15, bounds._ELBOW_MIN),
        (145, bounds._ELBOW_MAX),
    ):
        # A known two-sided decimal bracket of pi. Also cover binary64
        # conversion of each physical endpoint.
        exact = Fraction(abs(degrees), 360)
        binary = Fraction.from_float(abs(math.radians(degrees))) / 2
        lower = min(binary, exact * Fraction("3.14159265358979323846"))
        upper = max(binary, exact * Fraction("3.14159265358979323847"))
        if degrees == 15:
            assert Fraction(num, unit) < _tan_enclosure(lower)[0]
        else:
            assert Fraction(abs(num), unit) > _tan_enclosure(upper)[1]
    angle = min(
        Fraction("3.14159265358979323846") / 12,
        Fraction("3.14159265358979323846") - Fraction.from_float(math.radians(165)),
    )
    tan_min = _tan_enclosure(angle)[0]
    assert Fraction(bounds._TAN2_LO, unit) < tan_min**2
    assert Fraction(bounds._COS2_HI, unit) > 1 / (1 + tan_min**2)


def test_quadratic_tangent_and_interior_crossings_require_more_work() -> None:
    for sign in (-1, 1):
        # e=1 lies in the interior of the elbow half-angle interval.
        assert bounds._quadratic_sign(sign, -sign, sign) == 0
        assert bounds._quadratic_sign(sign, -sign, 0) == 0
        assert bounds._quadratic_sign(sign, -sign, 2 * sign) == sign


@pytest.mark.parametrize(
    ("lengths", "indices"),
    [
        ((1.2, 1.2, 0.6), (-10, -4, 11)),
        ((1.6, 1.2, 0.2), (-3, -1, 15)),
        ((1.4, 1.1, 0.5), (-5, -9, 13)),
        ((1.9, 0.9, 0.2), (-5, -2, 11)),
        ((1.5, 0.75, 0.75), (-4, -8, 8)),
        ((1.0, 1.0, 0.25), (0, 0, 11)),
    ],
)
def test_five_stop_residue_requires_a_complete_partition(lengths, indices) -> None:
    step = sum(lengths) * 1.035 / 26
    point = tuple(n * step for n in indices)
    for scale in (0.01, 1.0, 100.0):
        l = tuple(v * scale for v in lengths)
        p = tuple(v * scale for v in point)
        result = position(l, p, _five())
        assert result.decision == "NO" and result.exhaustive
        cert = result.refinement
        assert cert is not None and cert.excluded and cert.wrist_leaves > 0
        assert cert.boxes == 2 * (cert.distance_leaves + cert.wrist_leaves) - 1
        assert not bounds.exclude_five_stop_boxes(l, p, max_boxes=1).excluded


def test_exclusion_is_inherited_by_a_tighter_stop_but_not_a_larger_wrist() -> None:
    lengths = (1.0, 1.0, 0.25)
    target = (0.0, 0.0, 0.9852403846153845)
    assert position(lengths, target, _five(q1_max=59)).decision == "NO"
    result = position(lengths, target, _five(wrist=180))
    assert result.decision == "YES" and result.witness is not None


def test_box_proof_cannot_eliminate_source_poses_or_contacts() -> None:
    rng = np.random.default_rng(20261217)
    lo = np.deg2rad([-60.0, -135.0, 15.0, -165.0, -165.0])
    hi = np.deg2rad([60.0, 120.0, 145.0, 165.0, 165.0])
    for lengths in [(1.0, 1.0, 0.25), (1.6, 1.2, 0.2), (0.9, 0.7, 1.4)]:
        for q in [lo, hi, *rng.uniform(lo, hi, (16, 5))]:
            p = tuple(fk("A", lengths, q).position)
            assert not bounds.exclude_five_stop_boxes(lengths, p, max_boxes=256).excluded


def test_separated_solid_bands_do_not_fill_unreachable_poles() -> None:
    lengths = (0.5, 2.0, 1.0)
    profile = _locked_pitch()
    shell = radial_shell(lengths, profile)
    assert shell.intervals == ((0.5, 1.5), (2.5, 3.5))
    assert shell.status == "CONSTRUCTIVE_LOWER_BOUND"
    assert position(lengths, (0, 0, 2), profile).decision == "NO"
    horizontal = position(lengths, (2, 0, 0), profile)
    assert horizontal.decision == "YES" and horizontal.witness is not None
    assert horizontal.production_position_error < 1e-12
    assert position(lengths, (0, 0, 2), _locked_pitch(180)).decision == "YES"
    for radius in (0.5, 1.5, 2.5, 3.5):
        assert position(lengths, (0, 0, radius), profile).decision == "YES"


def test_rounded_inner_shell_contact_uses_decimal_endpoints() -> None:
    profile = _locked_pitch()
    assert position((1.6, 1.2, 0.2), (0.2, 0, 0), profile).decision == "YES"
    below = math.nextafter(0.25, 0.0)
    assert position((1.0, 1.0, 0.25), (below, 0, 0), profile).decision == "NO"
