"""Work 04.2 terminal-hinge controls for the physical Family C chain."""

from __future__ import annotations

from math import pi, radians

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.c import direction as ideal_direction
from grashof_workspace.pointing_families.limited_c import direction
from grashof_workspace.pointing_families.limits import (
    LiftedIntervalSet,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk


def _terminal(domain, *, sign=1, zero=0.0):
    return PhysicalJointLimit(
        "q5", 5, domain, calibration_sign=sign, calibration_zero=zero
    )


def _poe(lengths, q):
    """Literal fixed-pin ``zyzyy`` chain, independent of the registry."""

    offsets = np.cumsum([0.0, *lengths])
    transform = np.eye(4)
    for axis_name, slot, angle in zip("zyzyy", (0, 0, 1, 1, 2), q, strict=True):
        axis = np.array((0.0, 1.0, 0.0) if axis_name == "y" else (0.0, 0.0, 1.0))
        point = np.array((offsets[slot], 0.0, 0.0))
        rotation = Rotation.from_rotvec(angle * axis).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    home = np.array((sum(lengths), 0.0, 0.0, 1.0))
    return (transform @ home)[:3], transform[:3, 0]


def _assert_yes(lengths, target, pointing, result):
    assert result.decision == "YES" and result.candidates
    for candidate in result.candidates:
        source = fk("C", lengths, candidate.source_q)
        position, heading = _poe(lengths, candidate.source_q)
        tolerance = 8e-10 * max(*lengths, 1.0)
        np.testing.assert_allclose(source.position, target, atol=tolerance, rtol=0)
        np.testing.assert_allclose(source.direction, pointing, atol=8e-10, rtol=0)
        np.testing.assert_allclose(position, target, atol=tolerance, rtol=0)
        np.testing.assert_allclose(heading, pointing, atol=8e-10, rtol=0)


def test_positive_dimensional_circle_retains_both_hinge_signs():
    lengths = (1.0, 1.0, 0.5)
    target = (0.0, 0.0, -1.5)
    pointing = (0.0, 0.0, -1.0)
    negative = direction(
        lengths,
        target,
        pointing,
        _terminal(LiftedIntervalSet.one(radians(-65), radians(-55))),
    )
    positive = direction(
        lengths,
        target,
        pointing,
        _terminal(LiftedIntervalSet.one(radians(55), radians(65))),
    )
    for result, expected in ((negative, -60.0), (positive, 60.0)):
        assert result.compatibility_coefficients == (0.0, 0.0, 0.0, -0.0, -0.0)
        assert result.hinge_coefficients == (0.5, -0.0, -0.0)
        assert {round(np.degrees(item.source_q[4]), 10) for item in result.candidates} == {
            expected
        }
        _assert_yes(lengths, target, pointing, result)


def test_axis_outer_contact_excludes_the_opposite_direction():
    result = direction(
        (1.0, 1.0, 0.5),
        (0.0, 0.0, -1.5),
        (0.0, 0.0, 1.0),
        _terminal(LiftedIntervalSet.one(radians(-65), radians(-55))),
    )
    assert result.decision == "NO"
    assert result.roots[0].multiplicity == "singleton"
    assert result.roots[0].hinge_cosine == -1.0
    assert "hinge cosine excluded" in result.method


def test_same_root_filter_exposes_the_g_h_coupling_counterexample():
    lengths = (3.0, 4.0, 1.0)
    target = (5.0, 1.0, 0.0)
    pointing = (0.0, 1.0, 0.0)

    # Here g=(8/5)(1+cos(2t))=(16/5)cos(t)^2.  Although h spans
    # [-3/5,3/5], its value at both repeated g roots is exactly zero.
    excluded = direction(lengths, target, pointing, _terminal(LockedAngle(pi / 3)))
    assert excluded.decision == "NO"
    assert excluded.compatibility_coefficients == pytest.approx((1.6, 0, 0, 1.6, 0))
    assert excluded.hinge_coefficients == pytest.approx((0, 0.6, 0))
    assert excluded.roots and all(root.multiplicity == "repeated" for root in excluded.roots)
    assert max(abs(root.hinge_cosine) for root in excluded.roots) < 5e-8

    admitted = direction(lengths, target, pointing, _terminal(LockedAngle(pi / 2)))
    _assert_yes(lengths, target, pointing, admitted)
    assert all(abs(item.hinge_cosine) < 5e-8 for item in admitted.candidates)


def test_zero_wrist_uses_a_vertical_plane_instead_of_forcing_u_equal_d():
    lengths = (1.0, 1.0, 0.5)
    pointing = (0.0, 1.0, 0.0)
    target = (0.0, 0.5, 0.0)
    for angle in (-pi / 3, pi / 3):
        result = direction(lengths, target, pointing, _terminal(LockedAngle(angle)))
        _assert_yes(lengths, target, pointing, result)
        assert result.candidates[0].contact == "W=0"
        assert result.candidates[0].source_q[4] == pytest.approx(angle)


def test_lifted_seam_calibration_and_closed_endpoint_are_physical():
    lengths = (1.0, 1.0, 0.5)
    target = (0.0, 0.0, -1.5)
    pointing = (0.0, 0.0, -1.0)

    seam = direction(
        lengths,
        target,
        pointing,
        _terminal(LiftedIntervalSet.one(radians(295), radians(305))),
    )
    _assert_yes(lengths, target, pointing, seam)
    assert {round(np.degrees(item.physical_q5), 9) for item in seam.candidates} == {300.0}
    assert {item.q5_turns for item in seam.candidates} == {1}

    calibrated = direction(
        lengths,
        target,
        pointing,
        _terminal(
            LiftedIntervalSet.one(radians(55), radians(65)), sign=-1, zero=0.0
        ),
    )
    _assert_yes(lengths, target, pointing, calibrated)
    assert {round(np.degrees(item.physical_q5), 9) for item in calibrated.candidates} == {
        60.0
    }

    endpoint = direction(
        lengths, target, pointing, _terminal(LockedAngle(radians(-60)))
    )
    _assert_yes(lengths, target, pointing, endpoint)
    assert all(item.active_lower and item.active_upper for item in endpoint.candidates)


def test_near_zero_coefficients_are_not_promoted_to_an_identity():
    result = direction(
        (1.0, 1.0, 0.5),
        (1e-16, 0.0, -1.5),
        (0.0, 0.0, -1.0),
        _terminal(LockedAngle(0.0)),
    )
    assert result.decision == "UNKNOWN"
    assert result.compatibility_coefficients is not None
    assert any(value != 0.0 for value in result.compatibility_coefficients)
    assert result.method == "near-zero coefficients are not an identity proof"


@pytest.mark.parametrize("scale", [1e-4, 1.0, 1e4])
def test_unit_rescaling_preserves_the_positive_dimensional_control(scale):
    lengths = tuple(scale * value for value in (1.0, 1.0, 0.5))
    result = direction(
        lengths,
        (0.0, 0.0, -1.5 * scale),
        (0.0, 0.0, -1.0),
        _terminal(LockedAngle(-pi / 3)),
    )
    _assert_yes(lengths, (0.0, 0.0, -1.5 * scale), (0.0, 0.0, -1.0), result)


def test_free_and_negative_half_turn_limits_recover_ideal_yes_controls():
    controls = (
        ((1.0, 1.0, 0.5), (0.0, 0.0, -1.5), (0.0, 0.0, -1.0)),
        ((3.0, 4.0, 1.0), (5.0, 1.0, 0.0), (0.0, 1.0, 0.0)),
        ((1.0, 1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    )
    for lengths, target, pointing in controls:
        ideal = ideal_direction(lengths, target, pointing)
        assert ideal.feasible is True
        free = direction(lengths, target, pointing, _terminal(Unrestricted()))
        negative = direction(
            lengths,
            target,
            pointing,
            _terminal(LiftedIntervalSet.one(-pi, 0.0)),
        )
        _assert_yes(lengths, target, pointing, free)
        _assert_yes(lengths, target, pointing, negative)


def test_strict_triangle_exclusion_and_input_contract():
    excluded = direction(
        (1.0, 1.0, 0.5),
        (4.0, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        _terminal(Unrestricted()),
    )
    assert excluded.decision == "NO" and "triangle" in excluded.method

    with pytest.raises(ValueError, match="joint 5"):
        direction(
            (1.0, 1.0, 0.5),
            (0.0, 0.0, -1.5),
            (0.0, 0.0, -1.0),
            PhysicalJointLimit("q4", 4, Unrestricted()),
        )


def test_global_outer_gap_and_near_tangent_hinge_roots_are_preserved():
    outside = direction(
        (1.0, 1.0, 0.5),
        (2.5, 0.0, 1e-8),
        (1.0, 0.0, 0.0),
        _terminal(Unrestricted()),
    )
    assert outside.decision == "NO"

    radius = np.nextafter(1.5, 0.0)
    terminal = _terminal(
        LiftedIntervalSet.one(-pi / 2 + 1e-8, -pi / 2 + 5e-8)
    )
    result = direction(
        (1.0, 0.5, 0.25),
        (radius, 0.0, 0.25),
        (0.0, 0.0, 1.0),
        terminal,
    )
    assert result.decision == "YES"
    assert result.candidates
    assert all(terminal.admits_literal(item.source_q[4]) for item in result.candidates)
