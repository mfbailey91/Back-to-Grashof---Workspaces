import copy
from fractions import Fraction as Q
from math import cos, radians, sin

import pytest

from grashof_workspace.pointing_families.lwr06k import axial
from grashof_workspace.pointing_families.uru_02g2 import records


def test_closed_length_law_and_nominal_opposed_direction_exclusion():
    packet = axial.theorem_packet()
    assert axial.reopen_theorem(packet)["status"] == "ACCEPT"
    assert [axial.length_law(c)["status"] for c in (0, 40, 60, 61, 118)] == [
        "NONEMPTY", "NONEMPTY", "NONEMPTY", "EMPTY", "EMPTY",
    ]
    nominal = axial.length_law(118)
    interval = nominal["necessary_radius_mm"]
    assert Q(interval["lower"]["enclosure_mm"][0]) > 513
    assert Q(interval["upper"]["enclosure_mm"][1]) < 399
    assert nominal["positive_axis_bounds_mm"] is None
    assert axial.length_law(-1)["status"] == axial.length_law(400)["status"] == "UNSUPPORTED"


def test_exact_critical_event_of_both_closed_radial_contacts():
    critical = axial.length_law(axial.CRITICAL)
    assert critical["positive_axis_shape"] == "singleton"
    assert critical["necessary_radius_mm"]["lower"] == critical["necessary_radius_mm"]["upper"]
    assert axial.length_law("C*-1/1000")["positive_axis_shape"] == "closed-interval"
    assert axial.length_law("C*+1/1000")["status"] == "EMPTY"
    assert axial.length_law("C*+0") == critical
    for ray, index, stop in (((0, 0, 1), 3, 120), ((0, 0, -1), 5, 130)):
        record = axial.axial_witness(axial.CRITICAL, axial.AXIAL_CONTACT, ray, q7_deg=-170)
        assert record["status"] == "WITNESSED" and abs(record["q_deg"][index]) == stop
        assert axial.reopen_witness(record, expected_ray=ray) == record
        assert axial.axial_witness("C*-1/1000", axial.AXIAL_CONTACT, ray)["status"] == "WITNESSED"
        assert axial.axial_witness("C*+1/1000", axial.AXIAL_CONTACT, ray)["status"] == "NO"


def test_legal_signed_prefix_handedness_and_free_roll():
    ray = (cos(radians(10)), sin(radians(10)), Q(1, 3))
    plus = axial.axial_witness(40, 450, ray, q1_deg=10, q7_deg=170)
    minus = axial.axial_witness(40, 450, ray, q1_deg=-170, q7_deg=-170)
    for record in (plus, minus):
        assert record["status"] == "WITNESSED"
        assert axial.reopen_witness(record) == record
    assert plus["q_deg"][3] == -minus["q_deg"][3]
    at_right_stop = (cos(radians(170)), sin(radians(170)), 0)
    assert axial.axial_witness(40, 450, at_right_stop, q1_deg=170)["status"] == "WITNESSED"
    wrong = axial.axial_witness(40, 450, ray, q1_deg=90)
    assert wrong["analytic"]["status"] == "YES" and wrong["status"] == "OPEN"
    assert "prefix plane" in wrong["numeric_issue"]
    assert axial.axial_witness(40, 450, ray, q7_deg=171)["status"] == "OPEN"


def test_zero_tool_and_away_from_poles_at_the_lower_contact():
    for ray in ((0, 0, 1), (0, 0, -1), (1, 2, 3), (-3, -4, 0)):
        record = axial.axial_witness(0, axial.LOWER, ray)
        assert record["status"] == "WITNESSED"
        assert record["contacts"] == ["elbow-floor"]
        assert abs(record["q_deg"][3]) == 120
    assert axial.axis_grade(40, 200)["status"] == axial.axis_grade(40, 600)["status"] == "NO"
    assert axial.axis_grade(40, -450)["status"] == "OPEN"


def test_off_axis_radius_inside_window_still_fails_one_required_heading():
    witness = axial.off_axis_counterexample()
    e = (Q(40, 401), Q(0), Q(-399, 401))
    assert sum(value*value for value in e) == 1
    assert list(map(Q, witness["tip_mm"])) == [450*value for value in e]
    assert list(map(Q, witness["required_inward_ray"])) == [-value for value in e]
    assert Q(witness["elbow_z_upper_mm"]) < Q(witness["shoulder_cap_floor_mm"]) == -200
    assert witness["full_pointing"] == "NO"


def test_long_tool_proof_reopens_as_a_separate_closed_scope():
    saved = axial.long_tool_packet()
    result = axial.reopen_long_tool(saved)
    assert saved["status"] == "EMPTY" and result["status"] == "ACCEPT"
    assert "including equality" in result["scope"]
    changed = records.unseal(saved)
    changed["strict_guards"]["disjoint_upper_radial_branch"] = False
    with pytest.raises(ValueError, match="changed long-tool"):
        axial.reopen_long_tool(records.sealed(changed))


def test_resealed_threshold_and_changed_pose_or_request_rejected():
    packet = records.unseal(axial.theorem_packet())
    packet["C_star_mm"] = ["60", "61"]
    with pytest.raises(ValueError, match="changed axial length-law"):
        axial.reopen_theorem(records.sealed(packet))
    ray = (0, 0, 1)
    valid = axial.axial_witness(axial.CRITICAL, axial.AXIAL_CONTACT, ray)
    wrong_axis = copy.deepcopy(valid)
    wrong_axis["q_deg"][1] *= -1
    with pytest.raises(ValueError, match="independent FK"):
        axial.reopen_witness(wrong_axis)
    wrong_stop = copy.deepcopy(valid)
    wrong_stop["q_deg"][3] = 119.99999
    with pytest.raises(ValueError, match="exact closed joint contact"):
        axial.reopen_witness(wrong_stop)
    with pytest.raises(ValueError, match="exact requested ray"):
        axial.reopen_witness(valid, expected_ray=(0, 0, -1))
