"""Grounded wrist intersection, arc admission and physical source round trips."""

from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.lwr06k import grounded, screws


@pytest.mark.parametrize("prefix", [0, 37, -170, 170])
def test_both_elbows_and_every_returned_pose(prefix):
    result = grounded.solve((0, 0, 500), (0, 0, 4), q1_deg=prefix, tool_mm=0)
    assert result["grade"] == "YES"
    assert [row["sign"] for row in result["branches"]] == [-1, 1]
    assert [row["grade"] for row in result["branches"]] == ["YES", "YES"]
    for row in result["branches"]:
        assert row["lift"]["lifts"]
        for lift in row["lift"]["lifts"]:
            assert lift["q_deg"][0] == prefix
            pose = screws.forward(lift["q_deg"], tool_mm=0)
            np.testing.assert_allclose(pose.tip, (0, 0, 500), atol=1e-8)
            np.testing.assert_allclose(pose.direction, (0, 0, 1), atol=1e-10)


def test_exact_outer_tangent_retains_the_lift_families():
    result = grounded.solve((0, 0, 908), (0, 0, 1))
    assert result["grade"] == "YES"
    assert [row["sign"] for row in result["branches"]] == [0]
    assert result["branches"][0]["lift"]["families"]
    assert grounded.solve((0, 0, Q(908)+Q(1, 10**12)), (0, 0, 1))["grade"] == "NO"


def test_projected_axis_and_elbow_floor_are_distinct():
    assert grounded.solve((0, 450, 0), (0, 0, 1), tool_mm=0)["reason"] == "empty-projected-axis"
    assert grounded.solve((0, 0, 390), (0, 0, 1), tool_mm=0)["reason"] == "elbow-floor"
    blocked_on_floor = grounded.solve((390, 60, 20), (0, 0, 1), tool_mm=0)
    assert sorted(b["reason"] for b in blocked_on_floor["branches"]) == ["shoulder-stop", "wrist-cone"]
    on_floor = grounded.solve((390, 60, 20), (1, 0, 0), tool_mm=0)
    assert on_floor["grade"] == "YES"
    assert any(abs(lift["q_deg"][3]) == 120 for b in on_floor["branches"] if b["grade"] == "YES"
               for lift in b["lift"]["lifts"])


def test_wrist_cone_blocks_both_elbows_for_the_same_request():
    result = grounded.solve((0, 0, 520), (0, 0, -1), tool_mm=0)
    assert result["grade"] == "NO"
    assert len(result["branches"]) == 2
    assert all(row["reason"] == "wrist-cone" for row in result["branches"])


def test_direction_rescaling_and_prefix_stop():
    tip = (23, 4, 460)
    r = grounded.solve(tip, (3, 4, -12))
    assert grounded.solve(tip, (Q(3, 13), Q(4, 13), Q(-12, 13))) == r
    with pytest.raises(ValueError, match="J1"):
        grounded.solve(tip, (0, 0, 1), q1_deg=Q(170)+Q(1, 10**14))
    with pytest.raises(ValueError, match="nonzero"):
        grounded.solve(tip, (0, 0, 0))
