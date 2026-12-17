"""Work 02.3 regular limited-A branch and independent FK controls."""

import math

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limits import (
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk


def _interval(low: float, high: float) -> LiftedIntervalSet:
    return LiftedIntervalSet.one(low, high)


def _profile(
    domains: tuple[object, object, object, object, object],
    *,
    signs: tuple[int, int, int, int, int] = (1, 1, 1, 1, 1),
    zeros: tuple[float, float, float, float, float] = (0, 0, 0, 0, 0),
    name: str = "test-a",
) -> LimitProfile:
    return LimitProfile(
        name,
        "A",
        tuple(
            PhysicalJointLimit(
                f"q{index}",
                index,
                domain,  # type: ignore[arg-type]
                calibration_sign=sign,
                calibration_zero=zero,
            )
            for index, (domain, sign, zero) in enumerate(
                zip(domains, signs, zeros, strict=True), start=1
            )
        ),
    )


def _poe_reference(
    lengths: tuple[float, float, float], q: tuple[float, float, float, float, float]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Literal z-y-y-z-y fixed-specification space-frame POE."""

    axes, origins = "zyyzy", (0, 0, 1, 2, 2)
    offsets = np.cumsum([0.0, *lengths])
    transform = np.eye(4)
    for name, slot, angle in zip(axes, origins, q, strict=True):
        axis = np.array([0.0, 1.0, 0.0]) if name == "y" else np.array([0.0, 0.0, 1.0])
        point = np.array([offsets[slot], 0.0, 0.0])
        rotation = Rotation.from_rotvec(angle * axis).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    home = np.array([sum(lengths), 0.0, 0.0, 1.0])
    return (transform @ home)[:3], transform[:3, 0], transform[:3, :3]


def _assert_witness(
    result: object,
    lengths: tuple[float, float, float],
    target: np.ndarray,
    pointing: np.ndarray,
) -> None:
    assert result.decision == "YES"  # type: ignore[attr-defined]
    witness = result.witness  # type: ignore[attr-defined]
    assert witness is not None and witness.accepted
    assert witness.source_angles is not None and witness.physical_angles is not None
    production = fk("A", lengths, witness.source_angles)
    independent_position, independent_direction, independent_rotation = _poe_reference(
        lengths, witness.source_angles
    )
    np.testing.assert_allclose(production.position, target, atol=2e-12, rtol=0)
    np.testing.assert_allclose(production.direction, pointing, atol=2e-12, rtol=0)
    np.testing.assert_allclose(independent_position, target, atol=2e-12, rtol=0)
    np.testing.assert_allclose(independent_direction, pointing, atol=2e-12, rtol=0)
    np.testing.assert_allclose(independent_rotation, production.rotation, atol=2e-12, rtol=0)
    assert all(lift.ranges for lift in witness.lifts)


def test_alternate_wrist_survives_when_presenter_branch_is_forbidden() -> None:
    lengths = (1.0, 1.0, 0.25)
    target = np.array([1.25, 0.0, 0.0])
    pointing = np.array([1.0, 0.0, 0.0])
    profile = _profile(
        (
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
            _interval(math.radians(170), math.radians(190)),
            _interval(math.radians(-130), math.radians(-110)),
        ),
        name="alternate-wrist",
    )
    presenter = tuple(math.radians(value) for value in (0, -60, 120, 0, -60))
    alternate = tuple(math.radians(value) for value in (0, -60, 120, 180, -120))
    assert not profile.admits_literal(presenter)
    assert profile.admits_literal(alternate)

    result = direction(lengths, target, pointing, profile)
    _assert_witness(result, lengths, target, pointing)
    assert result.exhaustive
    assert len(result.branches) == 8
    witness = result.witness
    assert witness is not None and witness.physical_angles is not None
    assert 170 <= math.degrees(witness.physical_angles[3]) <= 190
    assert -130 <= math.degrees(witness.physical_angles[4]) <= -110
    assert any(record.rejection_reasons for record in result.branches)


def test_generated_regular_states_have_zero_false_exclusions() -> None:
    lengths = (1.1, 0.8, 0.3)
    generated = (
        (0.2, -0.7, 1.1, 0.4, -0.8),
        (-0.9, 0.35, -1.25, 1.0, 0.55),
        (1.3, -0.2, 0.65, -1.1, 0.9),
        (-1.7, 0.8, 1.8, 2.0, -0.45),
    )
    for index, source in enumerate(generated):
        pose = fk("A", lengths, source)
        profile = _profile(
            tuple(_interval(value - 0.04, value + 0.04) for value in source),  # type: ignore[arg-type]
            name=f"generated-{index}",
        )
        result = direction(lengths, pose.position, pose.direction, profile)
        _assert_witness(result, lengths, pose.position, pose.direction)
        assert result.exhaustive
        assert result.decision != "NO"


def test_regular_all_branch_rejection_is_no_but_shell_exclusion_is_separate() -> None:
    lengths = (1.0, 1.0, 0.25)
    target = np.array([1.25, 0.0, 0.0])
    pointing = np.array([1.0, 0.0, 0.0])
    locked = _profile(tuple(LockedAngle(0.0) for _ in range(5)), name="all-zero")
    result = direction(lengths, target, pointing, locked)
    assert result.decision == "NO"
    assert result.ideal_decision == "YES"
    assert result.exhaustive
    assert result.method == "exhaustive-regular-limit-exclusion"
    assert len(result.branches) == 8

    outside = direction(lengths, (4.0, 0.0, 0.0), pointing, LimitProfile.unrestricted_family_a())
    assert outside.decision == outside.ideal_decision == "NO"
    assert outside.method == "ideal-shell-exclusion"
    assert outside.exclusion is not None


def test_lifted_seam_multiple_turns_and_complete_ranges() -> None:
    lengths = (1.0, 1.0, 0.25)
    source = (0.0, -math.pi / 3, 2 * math.pi / 3, math.pi, -2 * math.pi / 3)
    pose = fk("A", lengths, source)
    profile = _profile(
        (
            _interval(math.radians(350), math.radians(370)),
            Unrestricted(),
            Unrestricted(),
            _interval(3 * math.pi, 7 * math.pi),
            _interval(-20 * math.pi / 3, -14 * math.pi / 3),
        ),
        name="seam-and-turns",
    )
    result = direction(lengths, pose.position, pose.direction, profile)
    _assert_witness(result, lengths, pose.position, pose.direction)
    witness = result.witness
    assert witness is not None and witness.source_angles is not None
    assert math.radians(350) <= witness.source_angles[0] <= math.radians(370)
    assert 3 * math.pi <= witness.source_angles[3] <= 7 * math.pi
    q4_range = witness.lifts[3].ranges[0]
    assert q4_range.first_turn is not None and q4_range.last_turn is not None
    assert q4_range.first_turn < q4_range.last_turn


def test_calibration_sign_zero_and_unit_rescaling() -> None:
    lengths = (1.2, 0.75, 0.35)
    source = (0.3, -0.7, 1.1, 0.4, -0.9)
    signs = (-1, 1, -1, 1, -1)
    zeros = (0.2, -0.1, 0.5, -0.3, 0.7)
    physical = tuple(zero + sign * value for zero, sign, value in zip(zeros, signs, source))
    profile = _profile(
        tuple(_interval(value - 0.03, value + 0.03) for value in physical),  # type: ignore[arg-type]
        signs=signs,
        zeros=zeros,
        name="calibrated",
    )
    base = fk("A", lengths, source)
    for scale in (0.01, 1.0, 100.0):
        scaled_lengths = tuple(scale * value for value in lengths)
        result = direction(
            scaled_lengths, scale * base.position, base.direction, profile
        )
        _assert_witness(result, scaled_lengths, scale * base.position, base.direction)
        assert result.witness is not None and result.witness.physical_angles is not None
        for joint, value in zip(profile.joints, result.witness.source_angles, strict=True):  # type: ignore[arg-type,union-attr]
            assert joint.admits_literal(value)


@pytest.mark.parametrize(("q3", "contact"), [(0.0, "outer"), (math.pi, "inner")])
def test_exact_proximal_contacts_merge_elbow_sheets(q3: float, contact: str) -> None:
    lengths = (1.25, 0.75, 0.2)
    source = (0.4, -0.6, q3, 0.7, -0.2)
    pose = fk("A", lengths, source)
    profile = _profile(
        tuple(_interval(value - 0.05, value + 0.05) for value in source),  # type: ignore[arg-type]
        name=f"{contact}-contact",
    )
    result = direction(lengths, pose.position, pose.direction, profile)
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert len(result.branches) == 4
    assert {record.contact for record in result.branches} == {contact}


def test_local_wrist_pole_uses_free_yaw_domain() -> None:
    lengths = (1.0, 0.8, 0.3)
    source = (0.4, -0.55, 1.2, 1.3, -math.pi / 2)
    pose = fk("A", lengths, source)
    profile = _profile(
        (
            _interval(source[0] - 0.05, source[0] + 0.05),
            _interval(source[1] - 0.05, source[1] + 0.05),
            _interval(source[2] - 0.05, source[2] + 0.05),
            _interval(1.0, 2.0),
            _interval(-math.pi / 2 - 0.05, -math.pi / 2 + 0.05),
        ),
        name="wrist-pole",
    )
    result = direction(lengths, pose.position, pose.direction, profile)
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert any(item.stratum == "local-wrist-pole" for item in result.degeneracies)


def test_vertical_wrist_is_unknown_not_a_false_exclusion() -> None:
    lengths = (1.0, 1.0, 0.25)
    source = (0.2, -math.pi / 2, 0.0, 0.4, -0.3)
    pose = fk("A", lengths, source)
    result = direction(lengths, pose.position, pose.direction, LimitProfile.unrestricted_family_a())
    assert result.decision == "UNKNOWN"
    assert result.ideal_decision == "YES"
    assert not result.exhaustive
    assert result.degeneracies[0].stratum == "vertical-wrist-free-yaw"


def test_free_profile_recovers_regular_ideal_request_and_all_eight_branches() -> None:
    lengths = (1.0, 0.8, 0.3)
    source = (0.35, -0.6, 1.25, 0.45, -0.35)
    pose = fk("A", lengths, source)
    result = direction(lengths, pose.position, pose.direction, LimitProfile.unrestricted_family_a())
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert result.ideal_decision == "YES"
    assert result.exhaustive
    assert len(result.branches) == 8
    assert all(record.accepted for record in result.branches)


def test_search_tolerance_never_enlarges_a_literal_physical_stop() -> None:
    profile = _profile(
        (
            _interval(1e-12, 0.5),
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
        ),
        name="strict-yaw-stop",
    )
    result = direction(
        (1.0, 1.0, 0.25),
        (1.25, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        profile,
    )
    assert result.decision != "YES"
    assert result.witness is None
    assert all(
        branch.source_angles is None or profile.admits_literal(branch.source_angles)
        for branch in result.branches
    )


def test_unrestricted_inverse_recovers_sub_ulp_tool_exclusion() -> None:
    result = direction(
        (1.0, 1.0, 2.0**-54),
        (2.0, 0.0, 0.0),
        (-1.0, 0.0, 0.0),
        LimitProfile.unrestricted_family_a(),
    )
    assert result.decision == result.ideal_decision == "NO"
