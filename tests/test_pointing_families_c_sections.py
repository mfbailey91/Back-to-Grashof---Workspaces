"""Work 03.3 exact-section controls for Family C (UUR)."""

from math import pi, sqrt

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.c import classify as old_classify
from grashof_workspace.pointing_families.c import direction as old_direction
from grashof_workspace.pointing_families.c_sections import (
    axial_classify,
    classify_exact_section,
    equatorial_heading,
    quadratic_range,
    zero_tool_classify,
    zero_tool_quadratic,
)
from grashof_workspace.pointing_families.source import fk


def _poe_reference(lengths, q):
    """Literal C pins, independent of the production architecture registry."""
    offsets = np.cumsum([0.0, *lengths])
    transform = np.eye(4)
    for name, slot, angle in zip("zyzyy", (0, 0, 1, 1, 2), q, strict=True):
        axis = np.array([0.0, 1.0, 0.0] if name == "y" else [0.0, 0.0, 1.0])
        point = np.array([offsets[slot], 0.0, 0.0])
        rotation = Rotation.from_rotvec(angle * axis).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    home = np.array([sum(lengths), 0.0, 0.0, 1.0])
    return (transform @ home)[:3], transform[:3, 0]


def _assert_q(lengths, target, pointing, q):
    assert q is not None
    source = fk("C", lengths, q)
    position, direction = _poe_reference(lengths, q)
    np.testing.assert_allclose(source.position, target, atol=4e-12 * max(*lengths, 1), rtol=0)
    np.testing.assert_allclose(source.direction, pointing, atol=4e-12, rtol=0)
    np.testing.assert_allclose(position, target, atol=4e-12 * max(*lengths, 1), rtol=0)
    np.testing.assert_allclose(direction, pointing, atol=4e-12, rtol=0)


def test_baseline_unknowns_are_resolved_without_rewriting_the_old_comparator():
    radii = (1.0, sqrt(2.0), 1.6)
    assert [old_classify((1.0, 1.0, 0.0), (r, 0.0, 0.0)).kind for r in radii] == [
        "UNKNOWN",
        "UNKNOWN",
        "UNKNOWN",
    ]
    decisions = [zero_tool_classify((1.0, 1.0, 0.0), (r, 0.0, 0.0)) for r in radii]
    assert [item.kind for item in decisions] == ["FULL", "FULL", "PARTIAL"]
    for radius, decision in zip(radii[:2], decisions[:2], strict=True):
        _assert_q((1.0, 1.0, 0.0), (radius, 0.0, 0.0), (0.0, 1.0, 0.0),
                  decision.witness_q)
    assert decisions[2].strict_sign_bound is not None
    assert decisions[2].exclusion_direction == (0.0, 1.0, 0.0)


def test_equal_link_union_of_balls_and_both_half_angle_seams():
    inside = zero_tool_quadratic((1.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    np.testing.assert_allclose(inside.coefficients, (0.5, 0.0, -0.75), atol=3e-16)
    equality = zero_tool_quadratic((1.0, 1.0, 0.0), (sqrt(2.0), 0.0, 0.0))
    assert equality.minimizers == (-1.0, 1.0)
    assert abs(equality.lower) <= equality.error_bound
    assert zero_tool_classify((1.0, 1.0, 0.0), (0.0, 0.0, 2.0)).kind == "FULL"
    assert zero_tool_classify((1.0, 1.0, 0.0), (1.0, 0.0, sqrt(3.0))).kind == (
        "PARTIAL"
    )


def test_five_old_tangent_unknowns_remain_comparator_evidence():
    targets = (
        (1.2, 0.0, 1.6),
        (1.2, 0.0, -1.6),
        (1.6, 0.0, 1.2),
        (1.6, 0.0, -1.2),
        (2.0, 0.0, 0.0),
    )
    for target in targets:
        old = old_direction((1.0, 1.0, 0.0), target, (0.0, 1.0, 0.0))
        assert old.feasible is None and old.singular
        exact = zero_tool_classify((1.0, 1.0, 0.0), target)
        assert exact.kind == "PARTIAL"
        assert exact.strict_sign_bound is not None
        assert exact.exclusion_direction == (0.0, 1.0, 0.0)


def test_unequal_repeated_root_origin_and_inner_outer_contacts():
    repeated = zero_tool_quadratic((1.0, 0.8, 0.0), (0.6, 0.0, 0.0))
    np.testing.assert_allclose(repeated.coefficients, (0.0, 0.0, -48 / 125), atol=3e-16)
    decision = zero_tool_classify((1.0, 0.8, 0.0), (0.6, 0.0, 0.0))
    assert decision.kind == "FULL"
    _assert_q((1.0, 0.8, 0.0), (0.6, 0.0, 0.0), (0.0, 1.0, 0.0), decision.witness_q)

    assert zero_tool_classify((1.0, 0.8, 0.0), (0.0, 0.0, 0.0)).kind == "NONE"
    assert zero_tool_classify((1.0, 1.0, 0.0), (0.0, 0.0, 0.0)).kind == "FULL"
    assert zero_tool_classify((1.0, 0.8, 0.0), (0.2, 0.0, 0.0)).kind == "PARTIAL"
    assert zero_tool_classify((1.0, 0.8, 0.0), (1.8, 0.0, 0.0)).kind == "PARTIAL"


def test_vertical_upper_link_rotation_reflection_and_scale():
    vertical = zero_tool_classify((1.0, 1.0, 0.0), (1.0, 0.0, 1.0))
    assert vertical.kind == "FULL"
    _assert_q((1.0, 1.0, 0.0), (1.0, 0.0, 1.0), (0.0, 1.0, 0.0), vertical.witness_q)
    reflected = zero_tool_classify((1.0, 1.0, 0.0), (1.0, 0.0, -1.0))
    assert reflected.kind == vertical.kind

    angle = 0.73
    rotated = np.array((np.cos(angle), np.sin(angle), 0.0))
    tangent = np.array((-np.sin(angle), np.cos(angle), 0.0))
    rotated_result = zero_tool_classify((1.0, 1.0, 0.0), rotated)
    assert rotated_result.kind == "FULL"
    _assert_q((1.0, 1.0, 0.0), rotated, tangent, rotated_result.witness_q)
    for scale in (1e-6, 1.0, 1e6):
        result = zero_tool_classify((scale, scale, 0.0), scale * rotated)
        assert result.kind == "FULL"


@pytest.mark.parametrize(
    ("radius", "mu", "expected"),
    [(0.5, 0.0, "YES"), (1.5, 0.0, "NO"), (1.5, 1 / 3, "YES"),
     (0.5, 1.0, "YES"), (1.5, -1.0, "YES")],
)
def test_positive_offset_equatorial_scalar_controls(radius, mu, expected):
    result = equatorial_heading((1.0, 1.0, 0.5), radius, mu)
    assert result.decision == expected
    pointing = np.array((mu, sqrt(max(0.0, 1.0 - mu * mu)), 0.0))
    if expected == "YES":
        _assert_q((1.0, 1.0, 0.5), (radius, 0.0, 0.0), pointing, result.witness_q)
    else:
        assert result.strict_sign_bound == pytest.approx(41 / 240, abs=5e-14)
        assert result.polynomial is not None
        assert result.polynomial.outward_lower > 0.0
    if radius == 0.5 and mu == 1.0:
        assert result.contact == "W=0"
    if radius == 1.5 and mu == -1.0:
        assert result.contact == "collapsed proximal triangle"


def test_equatorial_equality_is_a_repeated_root_not_a_sampled_full_claim():
    equality = equatorial_heading((1.0, 1.0, 0.5), 1.5, 1 / 3)
    assert equality.decision == "YES"
    assert equality.polynomial is not None
    c0, c1, c2 = equality.polynomial.coefficients
    assert abs(c0) <= equality.polynomial.error_bound
    assert abs(c1) <= equality.polynomial.error_bound
    assert c2 == pytest.approx(1 / sqrt(2), abs=4e-16)
    generic = classify_exact_section((1.0, 1.0, 0.5), (1.5, 0.0, 0.0))
    assert generic.kind == "UNKNOWN"
    assert "mu-interval" in (generic.unresolved_inequality or "")


def test_axial_positive_offset_origin_full_partial_and_none():
    for target in ((0.0, 0.0, 0.0), (0.0, 0.0, 1.5)):
        result = axial_classify((1.0, 1.0, 0.5), target)
        assert result.kind == "FULL"
        _assert_q((1.0, 1.0, 0.5), target, (1.0, 0.0, 0.0), result.witness_q)
    partial = axial_classify((1.0, 1.0, 0.5), (0.0, 0.0, 2.0))
    assert partial.kind == "PARTIAL"
    assert partial.inclusion_direction is not None and partial.exclusion_direction is not None
    assert axial_classify((1.0, 1.0, 0.5), (0.0, 0.0, 2.6)).kind == "NONE"
    assert axial_classify((1.0, 0.8, 0.1), (0.0, 0.0, 0.0)).kind == "NONE"


def test_axial_authored_decimal_beyond_outer_wrist_is_not_full():
    result = axial_classify((1.0, 1.0, 0.5), (0.0, 0.0, 1.50000000000001))
    assert result.kind != "FULL"


def test_zero_tool_vertical_outer_contact_is_full():
    result = classify_exact_section((0.2, 0.3, 0.0), (0.0, 0.0, 0.5))
    assert result.kind == "FULL"
    _assert_q((0.2, 0.3, 0.0), (0.0, 0.0, 0.5), (1.0, 0.0, 0.0), result.witness_q)


def test_strict_zero_perturbation_limit_and_azimuth_rotation():
    zero = equatorial_heading((1.0, 1.0, 0.0), 1.0, 0.0)
    assert zero.decision == "YES" and zero.polynomial is not None
    for terminal in (1e-12, 1e-9, 1e-6):
        result = equatorial_heading((1.0, 1.0, terminal), 1.0, 0.0, azimuth=pi / 3)
        assert result.decision == "YES"
        assert result.polynomial is not None
        assert result.polynomial.coefficients == pytest.approx(
            zero.polynomial.coefficients, abs=3 * terminal
        )


def test_quadratic_range_keeps_endpoints_vertex_and_strict_bounds():
    concave = quadratic_range(1.0, 0.0, -1.0)
    assert concave.lower == 0.0 and concave.upper == 1.0
    assert concave.minimizers == (-1.0, 1.0)
    positive = quadratic_range(2.0, -1.0, 1.0)
    assert positive.minimizers == (0.5,)
    assert positive.strict_sign_bound is not None and positive.strict_sign_bound > 1.7
    with pytest.raises(ValueError):
        quadratic_range(float("nan"), 0.0, 0.0)


def test_input_and_dispatch_guards():
    with pytest.raises(ValueError):
        zero_tool_classify((1.0, 1.0, 0.5), (1.0, 0.0, 0.0))
    with pytest.raises(ValueError):
        axial_classify((1.0, 1.0, 0.5), (1.0, 0.0, 0.0))
    with pytest.raises(ValueError):
        equatorial_heading((1.0, 1.0, 0.5), 1.0, 2.0)
    assert classify_exact_section((1.0, 1.0, 0.0), (1.0, 0.0, 0.0)).kind == "FULL"
    assert classify_exact_section((1.0, 1.0, 0.5), (0.0, 0.0, 1.5)).kind == "FULL"
