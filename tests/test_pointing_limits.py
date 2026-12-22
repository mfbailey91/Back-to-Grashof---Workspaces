"""Work 02.1 physical joint-domain and lift-selection controls."""

import math

import pytest

from grashof_workspace.pointing_families.limits import (
    LiftedInterval,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)


def interval(lower: float, upper: float) -> LiftedIntervalSet:
    return LiftedIntervalSet.one(lower, upper)


@pytest.mark.parametrize(
    ("lower", "upper"),
    [
        (1.0, -1.0),
        (1.0, 1.0),
        (math.nan, 1.0),
        (-1.0, math.inf),
    ],
)
def test_rejects_reversed_locked_and_nonfinite_intervals(lower, upper):
    with pytest.raises(ValueError):
        LiftedInterval(lower, upper)


def test_rejects_ambiguous_wrapped_seam_but_accepts_lifted_seam():
    with pytest.raises(ValueError, match="seam crossing"):
        LiftedInterval(math.radians(350), math.radians(10))
    seam = LiftedInterval(math.radians(350), math.radians(370))
    assert seam.lower < math.tau < seam.upper


def test_interval_union_is_canonical_and_preserves_real_gaps():
    domain = LiftedIntervalSet(
        (
            LiftedInterval(3, 4),
            LiftedInterval(-2, -1),
            LiftedInterval(-1, 0),
            LiftedInterval(3.5, 5),
            LiftedInterval(1, 2),
        )
    )
    assert domain.components == (
        LiftedInterval(-2, 0),
        LiftedInterval(1, 2),
        LiftedInterval(3, 5),
    )
    assert domain.contains(0) and domain.contains(1)
    assert not domain.contains(0.5)


def test_closed_endpoints_lifted_seam_and_literal_state_rule():
    joint = PhysicalJointLimit(
        "q1",
        1,
        interval(math.radians(350), math.radians(370)),
    )
    assert not joint.admits_literal(0.0)
    assert joint.admits_literal(math.tau)
    assert joint.admits_literal(math.radians(350))
    assert joint.admits_literal(math.radians(370))
    assert not joint.admits_literal(math.radians(350) - 1e-12)
    assert not joint.admits_literal(math.radians(370) + 1e-12)

    assert joint.lift_ranges(0.0)[0].first_turn == 1
    assert joint.lift_ranges(0.0)[0].last_turn == 1
    selected = joint.select_lift(0.0)
    assert selected is not None
    assert selected.turns == 1
    assert selected.source_angle == math.tau
    assert selected.physical_angle == math.tau

    lower = joint.select_lift(math.radians(-10))
    upper = joint.select_lift(math.radians(10))
    assert lower is not None and lower.active_lower
    assert upper is not None and upper.active_upper


def test_complete_integer_lift_range_spans_several_turns():
    joint = PhysicalJointLimit("q2", 2, interval(-4 * math.pi, 4 * math.pi))
    ranges = joint.lift_ranges(0.0)
    assert len(ranges) == 1
    assert (ranges[0].first_turn, ranges[0].last_turn) == (-2, 2)
    assert joint.select_lift(0.0).turns == 0  # type: ignore[union-attr]

    shifted = joint.select_lift(5 * math.tau)
    assert shifted is not None
    assert shifted.turns == -3
    assert shifted.source_angle == 4 * math.pi


def test_disconnected_components_return_every_lift_range():
    joint = PhysicalJointLimit(
        "q3",
        3,
        LiftedIntervalSet((LiftedInterval(-7, -6), LiftedInterval(6, 7))),
    )
    ranges = joint.lift_ranges(0.0)
    assert [(item.component_index, item.first_turn, item.last_turn) for item in ranges] == [
        (0, -1, -1),
        (1, 1, 1),
    ]
    selected = joint.select_lift(0.0)
    assert selected is not None and selected.turns == -1


def test_calibration_sign_zero_and_source_domain_are_explicit():
    joint = PhysicalJointLimit(
        "motor-4",
        4,
        interval(1.0, 2.0),
        calibration_sign=-1,
        calibration_zero=0.25,
    )
    assert joint.physical_value(-0.75) == 1.0
    assert joint.source_value(2.0) == -1.75
    source = joint.source_domain()
    assert isinstance(source, LiftedIntervalSet)
    assert source.components == (LiftedInterval(-1.75, -0.75),)
    assert joint.admits_literal(-0.75) and joint.admits_literal(-1.75)
    assert not joint.admits_literal(-0.5)
    selected = joint.select_lift(-0.75 + math.tau)
    assert selected is not None and selected.turns == -1
    assert selected.physical_angle == 1.0


def test_negative_calibration_preserves_physical_component_identity_and_contact():
    joint = PhysicalJointLimit(
        "q1",
        1,
        LiftedIntervalSet((LiftedInterval(0.0, 1.0), LiftedInterval(3.0, 4.0))),
        calibration_sign=-1,
    )
    selected = joint.select_lift(math.tau - 1.0)
    assert selected is not None
    assert selected.physical_angle == 1.0
    assert selected.component_index == 0
    assert not selected.active_lower
    assert selected.active_upper


def test_locked_joint_is_not_encoded_as_a_reversed_or_zero_width_interval():
    joint = PhysicalJointLimit("q5", 5, LockedAngle(-math.pi / 3))
    assert joint.admits_literal(-math.pi / 3)
    assert not joint.admits_literal(-math.pi / 3 + math.tau)
    selected = joint.select_lift(-math.pi / 3 + math.tau)
    assert selected is not None
    assert selected.turns == -1
    assert selected.source_angle == -math.pi / 3
    assert selected.active_lower and selected.active_upper


def test_unrestricted_domain_has_unbounded_range_and_preserves_source_value():
    joint = PhysicalJointLimit("q1", 1, Unrestricted())
    ranges = joint.lift_ranges(123.0)
    assert len(ranges) == 1 and ranges[0].unrestricted
    selected = joint.select_lift(123.0)
    assert selected is not None
    assert selected.source_angle == 123.0 and selected.turns == 0


def test_profile_digest_is_canonical_and_changes_with_physical_identity():
    joints = tuple(
        PhysicalJointLimit(f"q{order}", order, Unrestricted()) for order in range(1, 6)
    )
    left = LimitProfile("free", "A", joints)
    right = LimitProfile("free", "A", tuple(joints))
    assert left.digest == right.digest
    assert len(left.digest) == 64
    changed = LimitProfile(
        "free",
        "A",
        (*joints[:4], PhysicalJointLimit("q5", 5, LockedAngle(0.0))),
    )
    assert changed.digest != left.digest


def test_profile_rejects_wrong_physical_order_and_duplicate_names():
    with pytest.raises(ValueError, match="contiguous"):
        LimitProfile(
            "bad",
            "A",
            (
                PhysicalJointLimit("q1", 1, Unrestricted()),
                PhysicalJointLimit("q3", 3, Unrestricted()),
            ),
        )
    with pytest.raises(ValueError, match="unique"):
        LimitProfile(
            "bad",
            "A",
            (
                PhysicalJointLimit("same", 1, Unrestricted()),
                PhysicalJointLimit("same", 2, Unrestricted()),
            ),
        )


def test_free_family_a_recovers_the_old_principal_route_without_rewrapping():
    profile = LimitProfile.unrestricted_family_a()
    principal = (0.0, -math.pi / 3, 2 * math.pi / 3, 0.0, -math.pi / 3)
    alternate = (0.0, -math.pi / 3, 2 * math.pi / 3, math.pi, -2 * math.pi / 3)
    assert profile.admits_literal(principal)
    assert profile.admits_literal(alternate)
    selected = profile.select_lifts(principal)
    assert selected is not None
    assert tuple(item.source_angle for item in selected) == principal
    assert all(item.turns == 0 for item in selected)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"calibration_sign": 0},
        {"calibration_sign": True},
        {"calibration_zero": math.nan},
        {"unit": "deg"},
    ],
)
def test_joint_metadata_rejects_ambiguous_or_nonfinite_values(kwargs):
    with pytest.raises((TypeError, ValueError)):
        PhysicalJointLimit("q1", 1, Unrestricted(), **kwargs)
