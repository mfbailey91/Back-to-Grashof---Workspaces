"""Work 04.1 analytical and independently verified limited-B controls."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.limited_b import (
    base_arc_ranges,
    classify_pitch_sphere,
    direction,
    pitch_height_intervals,
    unrestricted_profile,
)
from grashof_workspace.pointing_families.limits import (
    LiftedInterval,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk


def _interval(lower: float, upper: float) -> LiftedIntervalSet:
    return LiftedIntervalSet.one(lower, upper)


def _profile(
    domains: tuple[object, object, object, object, object],
    *,
    signs: tuple[int, int, int, int, int] = (1, 1, 1, 1, 1),
    zeros: tuple[float, float, float, float, float] = (0, 0, 0, 0, 0),
    name: str = "test-b",
) -> LimitProfile:
    return LimitProfile(
        name,
        "B",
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


def _poe(
    lengths: tuple[float, float, float], q: tuple[float, float, float, float, float]
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Literal fixed-pin z-z-y-z-y space-frame product of exponentials."""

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
    return (transform @ home)[:3], transform[:3, 0], transform[:3, :3]


def _assert_witness(
    result: object,
    lengths: tuple[float, float, float],
    target: np.ndarray,
    requested: np.ndarray,
) -> None:
    assert result.decision == "YES"  # type: ignore[attr-defined]
    witness = result.witness  # type: ignore[attr-defined]
    assert witness is not None and witness.accepted
    assert witness.source_angles is not None and witness.physical_angles is not None
    production = fk("B", lengths, witness.source_angles)
    independent_position, independent_direction, independent_rotation = _poe(
        lengths, witness.source_angles
    )
    np.testing.assert_allclose(production.position, target, atol=3e-12, rtol=0)
    np.testing.assert_allclose(production.direction, requested, atol=3e-12, rtol=0)
    np.testing.assert_allclose(independent_position, target, atol=3e-12, rtol=0)
    np.testing.assert_allclose(independent_direction, requested, atol=3e-12, rtol=0)
    np.testing.assert_allclose(independent_rotation, production.rotation, atol=3e-12, rtol=0)
    assert all(item.ranges for item in witness.lifts)


def test_pitch_slab_recovers_ten_equality_and_twelve_degree_controls() -> None:
    lengths = (0.5, 1.0, 0.2)
    target = (0.8, 0.0, 0.0)
    ten = PhysicalJointLimit(
        "q3", 3, _interval(math.radians(-10), math.radians(10))
    )
    equality_angle = math.asin(0.2)
    equality = PhysicalJointLimit("q3", 3, _interval(-equality_angle, equality_angle))
    twelve = PhysicalJointLimit(
        "q3", 3, _interval(math.radians(-12), math.radians(12))
    )

    ten_result = classify_pitch_sphere(lengths, target, ten)
    assert ten_result.kind == "PARTIAL"
    assert ten_result.allowed_heights[0].upper == pytest.approx(math.sin(math.radians(10)))

    equality_result = classify_pitch_sphere(lengths, target, equality)
    assert equality_result.kind == "FULL"
    assert equality_result.required_height == equality_result.allowed_heights[0]
    assert set(equality_result.contacts) == {
        "sphere-lower:pitch-height-endpoint",
        "sphere-upper:pitch-height-endpoint",
    }

    twelve_result = classify_pitch_sphere(lengths, target, twelve)
    assert twelve_result.kind == "FULL"
    assert twelve_result.allowed_heights[0].upper - 0.2 == pytest.approx(
        0.00791169081775934
    )


def test_pitch_union_asymmetry_lock_and_disconnected_gap_are_literal() -> None:
    union = LiftedIntervalSet(
        (
            LiftedInterval(math.radians(-35), math.radians(-25)),
            LiftedInterval(math.radians(25), math.radians(35)),
        )
    )
    images = pitch_height_intervals(2.0, union)
    assert len(images) == 2
    assert images[0].upper < 0.0 < images[1].lower

    result = classify_pitch_sphere((0.5, 2.0, 0.1), (1.5, 0.0, 0.0), union)
    assert result.kind == "NONE"
    assert not result.intersects

    locked = pitch_height_intervals(2.0, LockedAngle(math.pi / 6))
    assert locked[0].lower == locked[0].upper == pytest.approx(-1.0)
    asymmetric = pitch_height_intervals(1.0, _interval(0.0, math.pi / 6))
    assert len(asymmetric) == 1
    assert (asymmetric[0].lower, asymmetric[0].upper) == pytest.approx((-0.5, 0.0))


def test_base_arc_extrema_include_endpoints_stationary_points_and_axial_case() -> None:
    lengths = (0.5, 1.0, 0.2)
    wrist = np.array([0.8, 0.0, 0.3])
    arc = _interval(-0.4, math.pi + 0.2)
    ranges = base_arc_ranges(lengths, wrist, arc)
    assert len(ranges) == 1
    assert ranges[0].squared.lower == pytest.approx((0.8 - 0.5) ** 2 + 0.3**2)
    assert ranges[0].squared.upper == pytest.approx((0.8 + 0.5) ** 2 + 0.3**2)
    assert ranges[0].minimizing_angles == pytest.approx((0.0,))
    assert ranges[0].maximizing_angles == pytest.approx((math.pi,))

    axial = base_arc_ranges(lengths, (0.0, 0.0, -0.7), LockedAngle(12.0))
    assert axial[0].squared.lower == axial[0].squared.upper
    assert axial[0].squared.lower == pytest.approx(0.5**2 + 0.7**2)


def test_base_arc_lifted_periodic_seam_and_disjoint_components() -> None:
    lengths = (0.5, 1.0, 0.2)
    seam = _interval(math.radians(350), math.radians(370))
    seam_range = base_arc_ranges(lengths, (0.8, 0.0, 0.0), seam)[0]
    assert seam_range.squared.lower == pytest.approx(0.3**2)
    assert seam_range.minimizing_angles == pytest.approx((math.tau,))

    disconnected = LiftedIntervalSet(
        (LiftedInterval(-0.1, 0.1), LiftedInterval(1.6, 1.8))
    )
    ranges = base_arc_ranges(lengths, (0.8, 0.0, 0.0), disconnected)
    assert len(ranges) == 2
    assert ranges[0].squared.upper < 1.0 < ranges[1].squared.upper


def test_base_arc_rotates_with_target_and_lifted_physical_stop() -> None:
    lengths = (0.5, 1.0, 0.2)
    theta = 0.73
    reference = base_arc_ranges(lengths, (0.8, 0.0, 0.25), _interval(-0.3, 0.4))[0]
    rotated_wrist = (0.8 * math.cos(theta), 0.8 * math.sin(theta), 0.25)
    rotated = base_arc_ranges(
        lengths,
        rotated_wrist,
        _interval(theta - 0.3 + math.tau, theta + 0.4 + math.tau),
    )[0]
    assert (rotated.squared.lower, rotated.squared.upper) == pytest.approx(
        (reference.squared.lower, reference.squared.upper)
    )


@pytest.mark.parametrize(
    "source",
    [
        (0.3, -0.5, 0.7, 0.8, -0.4),
        (-1.1, 0.45, -0.8, -0.7, 0.9),
        (1.4, -1.0, 0.25, 1.1, -1.2),
    ],
)
def test_generated_regular_states_have_no_false_exclusion(
    source: tuple[float, float, float, float, float],
) -> None:
    lengths = (1.0, 0.8, 0.3)
    pose = fk("B", lengths, source)
    profile = _profile(
        tuple(_interval(value - 0.04, value + 0.04) for value in source),  # type: ignore[arg-type]
        name="generated",
    )
    result = direction(lengths, pose.position, pose.direction, profile)
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert result.exhaustive
    assert len(result.branches) == 8


def test_free_profile_recovers_regular_request_and_complete_eight_branches() -> None:
    lengths = (0.7, 1.1, 0.25)
    source = (-0.7, 0.4, 0.9, -1.0, 0.6)
    pose = fk("B", lengths, source)
    result = direction(lengths, pose.position, pose.direction, unrestricted_profile())
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert result.exhaustive
    assert len(result.branches) == 8


def test_regular_all_branch_rejection_is_no_with_base_arc_counterexample() -> None:
    lengths = (1.0, 0.8, 0.3)
    source = (math.pi / 2, 0.2, 0.35, -0.4, 0.5)
    pose = fk("B", lengths, source)
    profile = _profile(
        (LockedAngle(0.0), Unrestricted(), Unrestricted(), Unrestricted(), Unrestricted()),
        name="wrong-base-arc",
    )
    result = direction(lengths, pose.position, pose.direction, profile)
    assert result.decision == "NO"
    assert result.exhaustive
    assert result.method == "exact-base-arc-exclusion"
    assert result.exclusion is not None


def test_calibration_sign_lifted_turns_and_unit_rescaling() -> None:
    lengths = (1.2, 0.75, 0.35)
    source = (math.radians(2), -0.7, 0.6, 0.4, -0.9)
    signs = (-1, 1, -1, 1, -1)
    zeros = (math.radians(360), -0.1, 0.5, -0.3, 0.7)
    physical = tuple(
        zero + sign * value for zero, sign, value in zip(zeros, signs, source, strict=True)
    )
    domains = tuple(_interval(value - 0.03, value + 0.03) for value in physical)
    profile = _profile(domains, signs=signs, zeros=zeros, name="calibrated-seam")  # type: ignore[arg-type]
    base = fk("B", lengths, source)
    for scale in (0.01, 1.0, 100.0):
        scaled = tuple(scale * value for value in lengths)
        result = direction(scaled, scale * base.position, base.direction, profile)
        _assert_witness(result, scaled, scale * base.position, base.direction)
        assert result.witness is not None and result.witness.source_angles is not None
        assert profile.admits_literal(result.witness.source_angles, tolerance=2e-12)


def test_base_tangency_merges_root_and_preserves_closed_contact() -> None:
    lengths = (0.5, 1.0, 0.2)
    source = (0.0, 0.0, 0.0, 0.6, -0.4)
    pose = fk("B", lengths, source)
    result = direction(lengths, pose.position, pose.direction, unrestricted_profile())
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert result.exhaustive
    assert len(result.branches) == 4
    assert {branch.base_sheet for branch in result.branches} == {0}


def test_axial_wrist_and_distal_pole_supply_witnesses_but_not_false_no() -> None:
    axial_lengths = (0.5, 1.0, 0.2)
    axial_source = (0.0, math.pi, math.pi / 3, 0.4, -0.2)
    axial_pose = fk("B", axial_lengths, axial_source)
    axial = direction(
        axial_lengths, axial_pose.position, axial_pose.direction, unrestricted_profile()
    )
    _assert_witness(axial, axial_lengths, axial_pose.position, axial_pose.direction)
    assert not axial.exhaustive
    assert any(item.stratum == "axial-wrist-free-base" for item in axial.degeneracies)

    pole_lengths = (1.0, 0.8, 0.3)
    pole_source = (0.4, -0.3, 0.6, 1.2, -math.pi / 2)
    pole_pose = fk("B", pole_lengths, pole_source)
    pole = direction(pole_lengths, pole_pose.position, pole_pose.direction, unrestricted_profile())
    _assert_witness(pole, pole_lengths, pole_pose.position, pole_pose.direction)
    assert any(item.stratum == "distal-direction-pole" for item in pole.degeneracies)


def test_zero_tool_limit_and_exact_pitch_endpoint_direction() -> None:
    lengths = (0.5, 1.0, 0.0)
    pitch = math.asin(0.2)
    source = (0.6, -0.4, pitch, 0.7, -0.3)
    pose = fk("B", lengths, source)
    profile = _profile(
        (
            Unrestricted(),
            Unrestricted(),
            _interval(-pitch, pitch),
            Unrestricted(),
            Unrestricted(),
        ),
        name="zero-tool-endpoint",
    )
    result = direction(lengths, pose.position, pose.direction, profile)
    _assert_witness(result, lengths, pose.position, pose.direction)
    assert result.witness is not None and result.witness.physical_angles is not None
    assert abs(result.witness.physical_angles[2]) == pytest.approx(pitch)


def test_global_outer_gap_and_near_tangent_distinct_base_roots_are_preserved() -> None:
    outside = direction(
        (1.0, 1.0, 0.5),
        (2.5, 0.0, 1e-8),
        (1.0, 0.0, 0.0),
        unrestricted_profile(),
    )
    assert outside.decision == outside.ideal_decision == "NO"

    radius = math.nextafter(1.5, 0.0)
    profile = _profile(
        (
            _interval(1e-9, 1e-7),
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
            Unrestricted(),
        ),
        name="near-tangent-base",
    )
    result = direction(
        (1.0, 0.5, 0.25),
        (radius + 0.25, 0.0, 0.0),
        (1.0, 0.0, 0.0),
        profile,
    )
    assert result.decision == "YES"
    assert result.witness is not None and result.witness.source_angles is not None
    assert profile.admits_literal(result.witness.source_angles)
    assert len({branch.base_sheet for branch in result.branches}) == 2
