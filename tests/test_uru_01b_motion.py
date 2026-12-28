import json
import math
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import (
    angle_image,
    lift,
    motion_labels,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import (
    axis_path,
    elbow_path,
    fixture_path,
    replay,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.verification import (
    check_expected,
    transform_replay,
    xyz,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import wrist_lifts

FIXTURES = json.loads((Path(__file__).resolve().parents[1]/"configs/uru_01b/controls.json").read_text())
CASES = {row["id"]:row for row in FIXTURES["cases"]}


@pytest.mark.parametrize("case",FIXTURES["cases"],ids=lambda row:row["id"])
def test_independent_expectation_records(case):
    assert check_expected(case)["checks"]


@pytest.mark.parametrize("case",FIXTURES["turns"],ids=lambda row:row["id"])
def test_full_turns_and_components(case):
    q=Query(xyz(case["abc"]),xyz(case["p"]))
    witness=fixture_path(case["id"],q)
    result=replay(q,witness,360)
    assert result["max_scaled_position_error"]<=1e-10
    assert result["winding"][case["joint"]-1]==1
    assert result["regular"] is True


def test_equal_link_fold_and_wrist_pole_are_a_dwell_and_a_spin():
    q=Query((1,1,1),(1,0,0))
    trace=elbow_path(q)
    assert trace and trace.dwell
    result=replay(q,trace,360)
    assert result["observed_singular_samples"]
    assert result["winding"]==(0,0,1,0,-1)
    q=Query((1,2,2),(0,0,2.5))
    seed=wrist_lifts(q,0,math.pi/2)[0]
    spin=replay(q,axis_path(q,seed,4,pole=True),360)
    assert spin["sampled_direction_motion"]<1e-10
    assert spin["sampled_frame_motion"]>6


def test_full_image_cannot_promote_disconnected_pitch():
    case=CASES["A05"]
    q=Query(xyz(case["abc"]),xyz(case["p"]))
    assert angle_image(q,2).kind=="FULL"
    assert {math.copysign(1,math.cos(lift(q,2,g)[0].angles[0]))
            for g in (0,math.pi)}=={-1,1}
    assert motion_labels(q,2,"FULL")["one_turn"]=="NO"


def test_named_scaling_rotation_and_height_reflection():
    assert transform_replay(FIXTURES["cases"])["joint_image_transform_checks"]==320
