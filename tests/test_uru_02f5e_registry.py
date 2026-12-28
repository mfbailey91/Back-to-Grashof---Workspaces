from copy import deepcopy

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.model import pose_receipt
from grashof_workspace.pointing_families.uru_02f5e.registry import (
    CLASSES, REST, choose_pose, make_profile, physical_id, reduced_key,
)


def test_short_link_keeps_its_scale_and_signed_wrist_roll():
    lengths = ("31/20", "7/5", "1/20")
    physical = make_profile(lengths, CLASSES["narrow"])
    reading = pose_receipt(physical, (7, -56, 130, 29, -44, 37))
    assert np.linalg.norm(np.subtract(reading["pivots"][5], reading["pivots"][4])) == pytest.approx(.05)
    assert reading["pivot_error"] < 1e-12
    assert reading["tool_error"] < 1e-12


def test_narrow_rejects_straight_elbow_and_sweep_selects_legal_pose():
    physical = make_profile(("1","1","1/5"), CLASSES["narrow"])
    with pytest.raises(ValueError, match="closed physical stop component"):
        pose_receipt(physical, (0, -70, 0, 0, -55, 0))
    old = deepcopy(CLASSES["typical180"])
    old[2] = [-100,100]
    joints = choose_pose(old)
    assert joints != REST and abs(joints[2]) < 100
    pose_receipt(make_profile(("1","1","1/5"),old),joints)


def test_reversed_link_order_and_changed_flange_cannot_reuse_task():
    original = make_profile(("4/3","2/3","1/5"),CLASSES["narrow"])
    reversed_links = make_profile(("2/3","4/3","1/5"),CLASSES["narrow"])
    off_axis = {**original, "flange":"off-axis, local Y translation"}
    assert len({physical_id(profile) for profile in (original,reversed_links,off_axis)})==3
    assert reduced_key(original)!=reduced_key(reversed_links)
    with pytest.raises(ValueError, match="unsupported 6-axis"):
        reduced_key(off_axis)
