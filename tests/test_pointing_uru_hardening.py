"""Independent exact controls for the hardened unrestricted URU predicate."""

from __future__ import annotations

import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE_CHECK = ROOT / "docs/paper/interactive/pointing_lab/check_uru_hardening.cjs"


def decimal(value: str) -> Fraction:
    """Interpret an authored decimal token without a binary64 conversion."""

    return Fraction(value)


def binary64(value: float) -> Fraction:
    """Retain the exact bit-pattern value of an explicit binary64 fixture."""

    return Fraction.from_float(value)


def compare_to_positive_root(value: Fraction, square: Fraction) -> int:
    """Compare a rational value with the nonnegative square root of ``square``."""

    if value < 0:
        return -1
    squared = value * value
    return (squared > square) - (squared < square)


def compare_to_negative_root(value: Fraction, square: Fraction) -> int:
    """Compare a rational value with the nonpositive square root of ``square``."""

    if value > 0:
        return 1
    squared = value * value
    return (square > squared) - (square < squared)


def classify_closed_band(lower: Fraction, upper: Fraction, square: Fraction) -> str:
    """Classify ``[-sqrt(square), sqrt(square)]`` against ``[lower, upper]``."""

    assert square >= 0
    if lower > upper:
        return "none"
    if square == 0:
        return "full" if lower <= 0 <= upper else "none"
    if compare_to_positive_root(lower, square) > 0:
        return "none"
    if compare_to_negative_root(upper, square) < 0:
        return "none"
    if (compare_to_negative_root(lower, square) <= 0
            and compare_to_positive_root(upper, square) >= 0):
        return "full"
    return "partial"


def shell_forms(
    a: Fraction,
    b: Fraction,
    c: Fraction,
    target: tuple[Fraction, Fraction, Fraction],
) -> tuple[Fraction, Fraction]:
    radius_squared = sum(value * value for value in target)
    constant = radius_squared + c * c
    return constant - (a + b) ** 2, constant - abs(a - b) ** 2


def set_decision(
    a: Fraction,
    b: Fraction,
    c: Fraction,
    target: tuple[Fraction, Fraction, Fraction],
    projection_squared: Fraction,
) -> str:
    lower, upper = shell_forms(a, b, c, target)
    return classify_closed_band(lower, upper, 4 * c * c * projection_squared)


@pytest.mark.parametrize(
    ("target_tokens", "circle"),
    [
        (("0", "0.75", "0"), "full"),
        (("1e-14", "0.75", "0"), "partial"),
        (("0", "0.75000000000001", "0"), "none"),
    ],
)
def test_authored_decimal_c_cases_have_distinct_exact_sections(
    target_tokens: tuple[str, str, str], circle: str
) -> None:
    a, b, c = map(decimal, ("1", "0.25", "1"))
    target = tuple(decimal(value) for value in target_tokens)
    target3 = (target[0], target[1], target[2])

    sphere_projection = sum(value * value for value in target3)
    plane_projection = target3[0] ** 2 + target3[2] ** 2
    assert set_decision(a, b, c, target3, sphere_projection) == "partial"
    assert set_decision(a, b, c, target3, plane_projection) == circle


def test_c2_exact_direction_witness_and_exclusion() -> None:
    a, b, c = map(decimal, ("1", "0.25", "1"))
    target = (decimal("1e-14"), decimal("0.75"), decimal("0"))
    lower, upper = shell_forms(a, b, c, target)
    plus = 2 * c * target[0]
    minus = -plus
    assert lower <= plus <= upper
    assert not lower <= minus <= upper


@pytest.mark.parametrize(
    ("name", "rho", "expected_set", "expected_direction"),
    [
        ("outer-below", math.nextafter(2.0, -math.inf), "partial", True),
        ("outer-at", 2.0, "partial", True),
        ("outer-above", math.nextafter(2.0, math.inf), "none", False),
    ],
)
def test_binary64_outer_contact_triplet(
    name: str, rho: float, expected_set: str, expected_direction: bool
) -> None:
    del name
    a, b, c = map(binary64, (1.0, 0.5, 0.5))
    r = binary64(rho)
    target = (r, Fraction(0), Fraction(0))
    assert set_decision(a, b, c, target, r * r) == expected_set
    lower, upper = shell_forms(a, b, c, target)
    projection = 2 * c * r
    assert (lower <= projection <= upper) is expected_direction


@pytest.mark.parametrize(
    ("name", "rho", "expected_set", "expected_direction"),
    [
        ("inner-below", math.nextafter(0.25, -math.inf), "none", False),
        ("inner-at", 0.25, "partial", True),
        ("inner-above", math.nextafter(0.25, math.inf), "partial", True),
    ],
)
def test_binary64_inner_contact_triplet(
    name: str, rho: float, expected_set: str, expected_direction: bool
) -> None:
    del name
    a, b, c = map(binary64, (1.0, 0.5, 0.25))
    r = binary64(rho)
    target = (r, Fraction(0), Fraction(0))
    assert set_decision(a, b, c, target, r * r) == expected_set
    lower, upper = shell_forms(a, b, c, target)
    projection = -2 * c * r
    assert (lower <= projection <= upper) is expected_direction


def test_false_full_circle_is_exactly_disjoint() -> None:
    a = b = binary64(0.5)
    c = binary64(2.0**-23)
    target = (Fraction(0), binary64(1.0), Fraction(0))
    assert set_decision(a, b, c, target, binary64(1.0)) == "partial"
    assert set_decision(a, b, c, target, Fraction(0)) == "none"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for source math")
def test_production_hardening_controls() -> None:
    subprocess.run(
        ["node", str(NODE_CHECK)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
