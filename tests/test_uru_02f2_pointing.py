"""Analytical pointing and physical pose checks remain separate."""
import math
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f2 import pointing
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, reopen_position
from grashof_workspace.pointing_families.uru_02f2.pointing import (
    evaluate_pointing,
    pointing_summary,
    verify_pointing,
)


def wrist_request(max_yaw, *, abc=(1,1,.25), p=(1,0,0), angles=None):
    return physical_input({
        "abc": abc, "p": p,
        "stops": [[-max_yaw,max_yaw], None, [80,140], None, None],
        "angles": angles or {},
    })


@pytest.mark.parametrize("max_yaw,expected", [(15, "YES"), (14, "NO")])
def test_w_tangent_changes_universal_coverage(max_yaw, expected):
    problem = wrist_request(max_yaw)
    direction, full = evaluate_pointing(problem, None)
    assert direction["status"] == "OPEN"
    assert full["status"] == full["strict_status"] == expected
    assert verify_pointing(problem, None, direction, full)
    if expected == "NO":
        assert full["method"] == "certified-missing-tangent-direction"
        dx, dy, dz = full["missing_direction"]
        assert math.isclose(dx, 1/4) and math.isclose(-dy, math.sqrt(15)/4) and dz == 0


def test_direct_both_wrist_forms_and_independent_replay():
    problem = wrist_request(14)
    d = [1, 0, 0]
    heading, full = evaluate_pointing(problem, d)
    assert heading["strict_status"] == "YES" and full["strict_status"] == "NO"
    assert len(heading["alternatives"]) >= 1
    assert {x["wrist"] for x in [heading["witness"], *heading["alternatives"]]} == {-1, 1}
    assert verify_pointing(problem, d, heading, full)
    altered = deepcopy(heading)
    altered["witness"]["direction_residuals"] = [0, 2e-7]
    assert not verify_pointing(problem, d, altered, full)
    assert not verify_pointing(problem, [0, 1, 0], heading, full)


def test_rational_near_tangent_direction_is_actually_blocked():
    blocked = ["9/41", "-40/41", 0]
    problem = wrist_request(14)
    heading, full = evaluate_pointing(problem, blocked)
    assert heading["status"] == heading["strict_status"] == "NO"
    assert heading["certificate"]["source_yaw_bearings"] == [False, False]
    assert full["method"] == "certified-missing-requested-direction"
    assert "witness" not in heading and verify_pointing(problem, blocked, heading, full)


def test_both_elbow_assemblies_on_a_disjoint_profile():
    problem = physical_input({"abc": [1, 1, .25], "p": [1, 0, 0],
                              "stops": [[-14,14], None, [[-140,-80], [80,140]], None, None]})
    heading, full = evaluate_pointing(problem, [1,0,0])
    examples = [heading["witness"], *heading["alternatives"]]
    assert {x["principal"][2] > 0 for x in examples} == {False, True}
    assert {x["wrist"] for x in examples} == {-1, 1}
    assert verify_pointing(problem, [1,0,0], heading, full)


def test_reverse_calibration_and_ideal_scale_preserve_construction():
    problem = physical_input({
        "abc": [4,4,1], "p": [4,0,0],
        "stops": [[30,60], None, [-140,-80], None, None],
        "angles":{"signs":[-1,1,-1,1,1], "offsets":[45,0,0,0,0]},
    })
    heading, full = evaluate_pointing(problem, [1,0,0])
    assert heading["strict_status"] == full["strict_status"] == "YES"
    assert verify_pointing(problem, [1,0,0], heading, full)


def test_general_profile_has_no_universal_conclusion_without_a_proof():
    problem = physical_input({"abc":[1,1,.25], "p":[1,0,0]})
    heading, full = evaluate_pointing(problem, None)
    assert heading["status"] == full["status"] == "OPEN"
    assert verify_pointing(problem, None, heading, full)


def test_position_exclusion_propagates_to_both_questions():
    problem = wrist_request(14)
    heading, full = pointing_summary(problem, {"heading":[1,0,0]}, {"strict_status":"NO"})
    assert heading["strict_status"] == full["strict_status"] == "NO"
    assert heading["method"] == full["method"] == "position-exclusion"



def test_locked_yaw_is_free_of_a_bearing_requirement_on_the_axis():
    problem = physical_input({"abc": [1, 1, .25], "p": [0, 0, 1.25],
                              "stops": [[37, 37], None, [80, 140], None, None]})
    requested = [0, 0, 1]
    heading, full = evaluate_pointing(problem, requested)
    assert heading["strict_status"] == "YES"
    assert heading["certificate"]["source_yaw_bearings"] == [None, None]
    assert heading["certificate"]["wrist_on_yaw_axis"]
    assert heading["witness"]
    assert verify_pointing(problem, requested, heading, full)


def test_free_limit_reaches_inner_headings_and_excludes_an_outer_heading():
    free = {"abc": [1, 1, .25], "p": [1, 0, 0], "stops": [None]*5}
    inner = physical_input(free)
    d = [1, 0, 0]
    heading, full = evaluate_pointing(inner, d)
    assert heading["strict_status"] == full["strict_status"] == "YES"
    assert verify_pointing(inner, d, heading, full)
    outer = physical_input({**free, "p": [2.25, 0, 0]})
    heading, _ = evaluate_pointing(outer, d)
    assert heading["strict_status"] == "YES"
    d = [-1, 0, 0]
    heading, full = evaluate_pointing(outer, d)
    assert heading["strict_status"] == full["strict_status"] == "NO"
    assert heading["method"] == "wrist-radius-excluded"
    assert verify_pointing(outer, d, heading, full)


def test_engine_reopens_heading_without_an_ik_search(monkeypatch):
    row = {"abc": [1, 1, .25], "p": [1, 0, 0], "heading": [1, 0, 0],
           "stops": [[-14, 14], None, [80, 140], None, None]}
    record = Engine().point(row)
    assert record["heading"]["witness"]

    def forbid_search(*args):
        raise AssertionError("direction receipt replay ran the numerical search")

    monkeypatch.setattr(pointing, "_examples", forbid_search)
    assert reopen_position(row, record)["evidence_hash"] == record["evidence_hash"]
    changed = deepcopy(record)
    changed["heading"]["witness"]["direction_residuals"] = [0, 1e-9]
    changed["direction_evidence_hash"] = digest(
        (changed["evidence_hash"], changed["heading"], changed["full_pointing"]))
    with pytest.raises(ValueError, match="pointing proof"):
        reopen_position(row, changed)
