"""Independent controls supplied by the post-release Work 02B review."""

from __future__ import annotations

import itertools
import math

import numpy as np

from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limited_a_position import (
    FiveStopFullPointingExclusion,
    position,
    radial_shell,
)
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk


def _profile(intervals: list[list[float] | None], name: str = "review") -> LimitProfile:
    return LimitProfile.from_degrees(name=name, family="A", intervals=intervals)


FIVE_DEGREES: list[list[float] | None] = [
    [-60.0, 60.0],
    [-135.0, 120.0],
    [15.0, 145.0],
    [-165.0, 165.0],
    [-165.0, 165.0],
]


def test_negative_x_missing_heading_uses_the_legal_signed_yaw_sheet() -> None:
    lengths = (1.0, 1.0, 0.25)
    limits = _profile(FIVE_DEGREES, "five")
    target = (-1.0, 0.0, 0.0)
    proof = FiveStopFullPointingExclusion.from_profile(lengths, limits)
    exclusion = proof.excluded_direction(target)
    expected = (3.0 / 8.0, 0.0, -math.sqrt(55.0) / 8.0)
    assert exclusion.decision == "NO"
    assert exclusion.direction == expected
    assert direction(lengths, target, expected, limits).decision == "NO"


def test_literal_home_lock_is_never_overruled_by_a_failed_tangent_lift() -> None:
    lengths = (1.4, 1.1, 0.5)
    limits = _profile([[0.0, 0.0]] * 5, "home-lock")
    target = fk("A", lengths, np.zeros(5)).position
    result = position(lengths, target, limits)
    assert result.decision == "YES"
    assert result.witness is not None
    assert result.witness.production_position_error == 0.0
    assert result.witness.independent_position_error < 1e-14


def test_all_cardinal_lock_targets_admit_their_literal_source_pose() -> None:
    lengths = (1.4, 1.1, 0.5)
    for angles in itertools.product((0.0, 90.0, -90.0, 180.0), repeat=5):
        limits = _profile([[value, value] for value in angles], "cardinal-lock")
        target = np.round(fk("A", lengths, np.deg2rad(angles)).position, 10)
        assert position(lengths, target, limits).decision == "YES", angles


def test_long_terminal_link_locked_pitch_shell_and_contact_witness() -> None:
    lengths = (1.0, 1.0, 1.5)
    limits = _profile([None, None, None, None, [0.0, 0.0]], "long-tool")
    shell = radial_shell(lengths, limits)
    assert shell.status == "EXACT"
    assert shell.intervals == ((0.5, 3.5),)
    result = position(lengths, (0.5, 0.0, 0.0), limits)
    assert result.decision == "YES"
    assert result.witness is not None


def test_reviewed_five_stop_position_replay_recovers_an_off_grid_direction_witness() -> None:
    lengths = (1.0, 1.0, 0.25)
    limits = _profile(FIVE_DEGREES, "five")
    target = (0.1, 0.0, 0.5)
    result = position(lengths, target, limits)
    assert result.decision == "YES"
    assert result.witness is not None
    assert result.witness.production_position_error < 1e-12
    assert result.witness.independent_position_error < 1e-12


def test_tightened_profile_inherits_the_reviewed_parent_full_exclusion() -> None:
    child = [row[:] if row is not None else None for row in FIVE_DEGREES]
    assert child[0] is not None
    child[0][1] = 59.0
    proof = FiveStopFullPointingExclusion.from_profile(
        (1.0, 1.0, 0.25), _profile(child, "tightened")
    )
    assert proof.applicable
    assert proof.excluded_direction((1.0, 0.0, 0.0)).decision == "NO"

    shifted = [row[:] if row is not None else None for row in child]
    assert shifted[0] is not None
    shifted[0] = [300.0, 419.0]
    assert FiveStopFullPointingExclusion.from_profile(
        (1.0, 1.0, 0.25), _profile(shifted, "shifted-tightened")
    ).applicable
