"""Work 03.2 exact Family-B point and ray-atlas controls.

Baseline discriminators at c48dfd9:

* the sampled arm line for ``(5,7,5)`` emitted zero FULL pieces and zero
  contacts although the direct query said FULL at radii one and seven;
* the tolerance-based comparator promoted ``p=(7,0,1e-12)`` to FULL.

These tests preserve those observations as prior behavior while asserting the
new signed-squared result.  The independent POE below uses fixed ``zzyzy``
pins and never imports the production architecture registry.
"""

from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.b_atlas import (
    QuadraticSurd,
    classify,
    direction,
    ray_atlas,
)
from grashof_workspace.pointing_families.source import fk


def _poe(lengths: tuple[float, float, float], q: tuple[float, ...]) -> tuple[np.ndarray, np.ndarray]:
    axes = "zzyzy"
    slots = (0, 1, 1, 2, 2)
    offsets = np.cumsum([0.0, *lengths])
    transform = np.eye(4)
    for name, slot, angle in zip(axes, slots, q, strict=True):
        axis = np.array([0.0, 1.0, 0.0] if name == "y" else [0.0, 0.0, 1.0])
        point = np.array([offsets[slot], 0.0, 0.0])
        rotation = Rotation.from_rotvec(angle * axis).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    home = np.array([sum(lengths), 0.0, 0.0, 1.0])
    return (transform @ home)[:3], transform[:3, 0]


def _assert_direction(
    lengths: tuple[float, float, float],
    target: tuple[float, float, float],
    heading: tuple[float, float, float],
) -> None:
    result = direction(lengths, target, heading)
    assert result.decision == "YES" and result.branches
    for branch in result.branches:
        production = fk("B", lengths, branch.q)
        independent_p, independent_d = _poe(lengths, branch.q)
        np.testing.assert_allclose(production.position, target, atol=2e-13, rtol=0)
        np.testing.assert_allclose(production.direction, heading, atol=2e-13, rtol=0)
        np.testing.assert_allclose(independent_p, target, atol=2e-13, rtol=0)
        np.testing.assert_allclose(independent_d, heading, atol=2e-13, rtol=0)


def test_two_omitted_full_rings_are_closed_zero_dimensional_events() -> None:
    lengths = (5.0, 7.0, 5.0)
    atlas = ray_atlas(lengths, 0.0)
    assert atlas.full_intervals == ()
    points = atlas.full_points
    assert [point.radius for point in points] == pytest.approx([1.0, 7.0], abs=2e-15)
    assert [point.normalized_radius for point in points] == pytest.approx(
        [1 / 18, 7 / 24], abs=2e-15
    )
    assert all(point.dimension == 0 and point.inclusion == "closed" for point in points)
    assert all(point.revolved_dimension == 1 for point in points)
    assert all(point.generators for point in points)

    for radius in (1.0, 7.0):
        assert classify(lengths, (radius, 0.0, 0.0)).kind == "FULL"
        for delta in (-1e-8, 1e-8):
            assert classify(lengths, (radius + delta, 0.0, 0.0)).kind != "FULL"


def test_irrational_exceptional_ring_retains_exact_squared_provenance() -> None:
    atlas = ray_atlas((3.0, 4.0, 3.0), 0.0)
    event = next(
        point for point in atlas.full_points if point.algebraic_radius_squared is not None
    )
    assert event.radius == pytest.approx(math.sqrt(2.0), rel=0, abs=2e-16)
    assert event.algebraic_radius_squared == Fraction(2)
    assert event.algebraic_conditions == (
        "inclination=0",
        "0<=r2<c2",
        "r2<=a2",
        "b2=a2+c2-r2",
    )
    # The exact Cartesian point and the ray event describe the same ring even
    # though its displayed radial coordinate is necessarily rounded.
    assert classify((3.0, 4.0, 3.0), (1.0, 1.0, 0.0)).kind == "FULL"


def test_all_strict_interior_integer_exceptional_rings_survive() -> None:
    expected = found = 0
    for a in range(1, 13):
        for b in range(1, 13):
            for c in range(1, 13):
                radius_squared = a * a + c * c - b * b
                if not 0 < radius_squared < min(a * a, c * c):
                    continue
                expected += 1
                points = ray_atlas((float(a), float(b), float(c)), 0.0).full_points
                if any(point.algebraic_radius_squared == radius_squared for point in points):
                    found += 1
    assert expected == found == 81


def test_near_outer_ring_is_not_promoted_by_display_tolerance() -> None:
    decision = classify((5.0, 7.0, 5.0), (7.0, 0.0, 1e-12))
    assert decision.kind == "PARTIAL"
    assert decision.branch == "ordinary-r>=c"
    # The decisive exact-decimal squared margin is -1e-24.
    assert decision.full_margins_squared[1] == Fraction(-1, 10**24)
    assert decision.full_margins_squared[2] == Fraction(1, 10**24)


def test_origin_exceptional_branch_r_equals_c_and_nominal_interval() -> None:
    origin = classify((3.0, 5.0, 4.0), (0.0, 0.0, 0.0))
    assert origin.kind == "FULL" and origin.branch == "exceptional-r<c"

    nominal = (0.5, 1.0, 0.2)
    atlas = ray_atlas(nominal, 0.0)
    full = atlas.full_intervals
    assert len(full) == 1
    assert (full[0].lower_radius, full[0].upper_radius) == pytest.approx((0.7, 1.3))
    assert full[0].lower_inclusive and full[0].upper_inclusive
    switch = classify((0.5, 0.6, 0.2), (0.2, 0.0, 0.0))
    assert switch.branch == "ordinary-r>=c" and switch.kind == "PARTIAL"
    assert classify(nominal, (0.0, 0.0, 0.8)).kind == "PARTIAL"


def test_zero_tool_and_b_less_than_c_branches() -> None:
    atlas = ray_atlas((0.5, 1.0, 0.0), 0.0)
    assert len(atlas.full_intervals) == 1
    interval = atlas.full_intervals[0]
    assert (interval.lower_radius, interval.upper_radius) == pytest.approx((0.5, 1.5))

    # b<c disables the ordinary full inequalities.  This point is reachable
    # but cannot be ordinary FULL; exceptional equalities remain separate.
    result = classify((1.0, 0.5, 0.75), (1.0, 0.0, 0.0))
    assert result.branch == "ordinary-r>=c"
    assert result.kind != "FULL"


@pytest.mark.parametrize("scale", [0.01, 1.0, 100.0])
def test_scale_height_reflection_and_cardinal_azimuth_rotation(scale: float) -> None:
    lengths = tuple(scale * value for value in (0.5, 1.0, 0.2))
    points = [
        (0.8 * scale, 0.0, 0.0),
        (0.0, 0.8 * scale, 0.0),
        (-0.8 * scale, 0.0, -0.0),
    ]
    assert {classify(lengths, point).kind for point in points} == {"FULL"}
    upper = classify(lengths, (0.78 * scale, 0.0, 0.35 * scale))
    lower = classify(lengths, (0.0, 0.78 * scale, -0.35 * scale))
    assert upper.kind == lower.kind


def test_noncardinal_decimal_target_keeps_exact_quadratic_surd_signs() -> None:
    decision = classify((0.5, 1.0, 0.2), (0.5, 0.5, 0.0))
    assert decision.kind == "FULL"
    near, far = decision.full_margins_squared[1:]
    assert isinstance(near, QuadraticSurd)
    assert isinstance(far, QuadraticSurd)
    assert near.sign > 0 and far.sign > 0


@pytest.mark.parametrize("radius", [1.0, 7.0])
@pytest.mark.parametrize(
    "heading",
    [
        (1.0, 0.0, 0.0),
        (-1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0),
    ],
)
def test_ring_headings_have_production_and_independent_source_lifts(
    radius: float, heading: tuple[float, float, float]
) -> None:
    _assert_direction((5.0, 7.0, 5.0), (radius, 0.0, 0.0), heading)


def test_direction_counterexample_and_seam_equivalent_targets() -> None:
    lengths = (0.5, 1.0, 0.2)
    target = (1.4, 0.0, 0.0)
    _assert_direction(lengths, target, (1.0, 0.0, 0.0))
    excluded = direction(lengths, target, (-1.0, 0.0, 0.0))
    assert excluded.decision == "NO" and not excluded.branches

    left = classify(lengths, (-0.8, 0.0, 0.0))
    right = classify(lengths, (-0.8, -0.0, 0.0))
    assert left == right


def test_exceptional_full_point_includes_tangent_heading_without_roundoff_no() -> None:
    lengths = (0.1, 0.2, 0.1)
    target = (0.2, 0.0, 0.0)
    assert classify(lengths, target).kind == "FULL"
    _assert_direction(lengths, target, (-1.0, 0.0, 0.0))


def test_ray_topology_is_even_in_signed_inclination() -> None:
    lengths = (0.5, 1.0, 0.2)
    plus = ray_atlas(lengths, math.radians(25))
    minus = ray_atlas(lengths, math.radians(-25))
    assert plus.intervals == minus.intervals
    assert plus.events == minus.events


def test_revolved_event_dimension_distinguishes_axis_from_ring() -> None:
    equatorial = ray_atlas((5.0, 7.0, 5.0), 0.0)
    assert {event.revolved_dimension for event in equatorial.full_points} == {1}
    axial = ray_atlas((0.5, 1.0, 0.2), math.pi / 2)
    assert all(event.revolved_dimension == 0 for event in axial.events)
