"""Direct Work 02B position controls independent of direction sampling."""

from __future__ import annotations

import math

import numpy as np
import pytest

from grashof_workspace.pointing_families import limited_a
from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limited_a_position import (
    FiveStopFullPointingExclusion,
    position,
    radial_shell,
)
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk


def _profile(name: str, intervals: list[list[float] | None]) -> LimitProfile:
    return LimitProfile.from_degrees(name=name, family="A", intervals=intervals)


def test_locked_zero_pitch_shell_keeps_contacts_and_excludes_both_neighbors() -> None:
    lengths = (1.0, 1.0, 0.25)
    profile = _profile("locked-q5", [None, None, None, None, [0.0, 0.0]])
    for radius in (0.25, 2.25):
        result = position(lengths, (radius, 0.0, 0.0), profile)
        assert result.decision == "YES"
        assert result.witness is not None
        np.testing.assert_allclose(
            fk("A", lengths, result.witness.source_angles).position,
            (radius, 0.0, 0.0),
            atol=2e-12,
            rtol=0.0,
        )
    assert position(lengths, (math.nextafter(0.25, 0.0), 0.0, 0.0), profile).decision == "NO"
    assert position(lengths, (math.nextafter(2.25, math.inf), 0.0, 0.0), profile).decision == "NO"


def test_free_ideal_shell_does_not_admit_an_outer_nextafter_counterexample() -> None:
    lengths = (1.0, 1.0, 0.25)
    profile = _profile("free", [None, None, None, None, None])
    assert position(lengths, (2.25, 0.0, 0.0), profile).decision == "YES"
    assert (
        position(
            lengths,
            (math.nextafter(2.25, math.inf), 0.0, 0.0),
            profile,
        ).decision
        == "NO"
    )


def test_fixed_wrist_A_zero_keeps_free_elbow_family() -> None:
    profile = _profile(
        "a-zero-reduction",
        [None, None, None, [180.0, 180.0], [0.0, 0.0]],
    )
    included = position((1.0, 1.0, 1.0), (1.0, 0.0, 0.0), profile)
    assert included.decision == "YES"
    assert included.witness is not None
    excluded = position((1.0, 1.0, 1.0), (1.1, 0.0, 0.0), profile)
    assert excluded.decision == "NO"
    assert excluded.exhaustive


def test_fixed_wrist_origin_preserves_free_shoulder_coordinates() -> None:
    profile = _profile(
        "origin",
        [None, None, None, [180.0, 180.0], [60.0, 60.0]],
    )
    result = position((1.0, 1.0, 1.0), (0.0, 0.0, 0.0), profile)
    assert result.decision == "YES"
    assert result.witness is not None
    assert result.production_position_error < 2e-12
    assert result.independent_position_error < 2e-12


def test_locked_shell_rescales_lengths_positions_and_volume() -> None:
    profile = _profile("locked-q5", [None, None, None, None, [0.0, 0.0]])
    base_volume = 47.647488579445195
    for scale in (0.01, 1.0, 100.0):
        lengths = (scale, scale, 0.25 * scale)
        shell = radial_shell(lengths, profile)
        assert shell.status == "EXACT"
        np.testing.assert_allclose(
            shell.intervals,
            ((0.25 * scale, 2.25 * scale),),
            atol=8.0 * math.ulp(max(scale, 1.0)),
            rtol=0.0,
        )
        assert shell.volume == pytest.approx(base_volume * scale**3, rel=3e-15)
        result = position(lengths, (1.25 * scale, 0.0, -scale), profile)
        assert result.decision == "YES"
        assert result.production_position_error <= 2e-12 * max(scale, 1.0)
        assert result.independent_position_error <= 2e-12 * max(scale, 1.0)


def test_reopened_q5_domains_retain_every_locked_shell_control() -> None:
    lengths = (1.0, 1.0, 0.25)
    controls = ((0.25, 0.0, 0.0), (2.25, 0.0, 0.0), (1.25, 0.0, -1.0))
    locked = _profile("locked", [None, None, None, None, [0.0, 0.0]])
    assert all(position(lengths, point, locked).decision == "YES" for point in controls)
    for width in (0.1, 1.0):
        reopened = _profile(
            f"reopened-{width}", [None, None, None, None, [-width, width]]
        )
        shell = radial_shell(lengths, reopened)
        assert shell.status == "CONSTRUCTIVE_LOWER_BOUND"
        assert all(position(lengths, point, reopened).decision == "YES" for point in controls)


def test_fixed_pair_axis_and_free_pitch_singular_families_are_retained() -> None:
    axial = _profile(
        "axial-target", [None, None, None, [0.0, 0.0], [0.0, 0.0]]
    )
    axial_result = position((1.0, 1.0, 0.25), (0.0, 0.0, 2.25), axial)
    assert axial_result.decision == "YES"
    assert axial_result.witness is not None

    free_pitch = _profile(
        "free-pitch",
        [None, [30.0, 40.0], [180.0, 180.0], [90.0, 90.0], [0.0, 0.0]],
    )
    pitch_result = position((1.0, 1.0, 1.0), (0.0, 1.0, 0.0), free_pitch)
    assert pitch_result.decision == "YES"
    assert pitch_result.witness is not None
    assert math.radians(30.0) <= pitch_result.witness.source_angles[1] <= math.radians(40.0)


def test_authored_decimal_yaw_boundary_is_not_rounded_across_the_stop() -> None:
    profile = _profile("sector", [[-45.0, 45.0], None, [15.0, 145.0], None, None])
    included = direction(
        (1.0, 1.0, 0.1),
        (0.0801, 0.0601, 1.0),
        (0.8, 0.6, 0.0),
        profile,
    )
    assert included.decision == "YES"
    assert included.exhaustive and included.witness is not None
    selected_yaw = included.witness.lifts[0].selected
    assert selected_yaw is not None and selected_yaw.active_upper

    excluded = direction(
        (1.0, 1.0, 0.1),
        (0.0601, 0.08010000000000002, 1.0),
        (0.6, 0.8, 0.0),
        profile,
    )
    assert excluded.decision == "NO"
    assert excluded.exhaustive and excluded.witness is None


def test_narrow_full_partial_and_none_have_the_required_evidence() -> None:
    lengths = (1.0, 1.0, 0.25)
    yaw = (-math.radians(15.0), math.radians(15.0))
    elbow = (math.radians(80.0), math.radians(140.0))
    assert limited_a.classify(lengths, (1.0, 0.0, 0.0), yaw, elbow).kind == "FULL"
    assert limited_a.classify(lengths, (-1.0, 0.0, 0.0), yaw, elbow).kind == "FULL"

    partial = limited_a.classify(lengths, (0.45, 0.2, 0.0), yaw, elbow)
    assert partial.kind == "PARTIAL"
    assert partial.feasible_direction is not None
    assert partial.excluded_direction is not None

    for point in ((0.0, 1.0, 0.0), (0.35, 0.3, 0.0)):
        none = limited_a.classify(lengths, point, yaw, elbow)
        assert none.kind == "NONE"
        assert "excludes" in none.method or "miss" in none.method


def test_five_stop_exclusion_is_not_a_position_exclusion_or_general_profile_rule() -> None:
    lengths = (1.4, 1.1, 0.5)
    profile = _profile(
        "five",
        [[-60.0, 60.0], [-135.0, 120.0], [15.0, 145.0], [-165.0, 165.0], [-165.0, 165.0]],
    )
    target = (0.5971153846153845, 0.0, -1.194230769230769)
    proof = FiveStopFullPointingExclusion.from_profile(lengths, profile)
    assert proof.applicable
    assert proof.excluded_direction(target).decision == "NO"
    assert position(lengths, target, profile).decision == "YES"

    changed = _profile(
        "changed-wrist",
        [[-60.0, 60.0], [-135.0, 120.0], [15.0, 145.0], [-180.0, 180.0], [-165.0, 165.0]],
    )
    changed_proof = FiveStopFullPointingExclusion.from_profile(lengths, changed)
    assert not changed_proof.applicable
    assert changed_proof.excluded_direction(target).decision == "UNKNOWN"


def test_unfinished_continuous_wrist_exclusion_stays_unknown() -> None:
    profile = _profile(
        "small-wrist-box",
        [[-1.0, 1.0], [-1.0, 1.0], [20.0, 25.0], [30.0, 31.0], [40.0, 41.0]],
    )
    result = position((1.0, 1.0, 0.25), (0.1, 0.2, 0.3), profile)
    assert result.decision == "UNKNOWN"
    assert not result.exhaustive
    assert result.proof_status == "NOT_PROVED"
    assert result.sample_status == "NOT_USED"
    assert result.unresolved_reason is not None
