from fractions import Fraction as Q

import pytest
from uru_06k0_grouping import evidence

from grashof_workspace.pointing_families.lwr06k import grouping as g


def test_exact_regroupings_retain_all_indexed_screw_lines():
    trig = tuple(map(g.tan_half, map(Q, ("1/3", "1/5", "-3/7", "3/5", "1/2", "-1/4", "3/5"))))
    chain = g.exact_chain(trig)
    for name in g.GROUPS:
        by_group = g.regroup(chain, name)
        assert tuple(tuple(j.index for j in group) for group in by_group) == g.GROUPS[name]
        assert tuple(group[0].origin for group in by_group) == (chain.shoulder, chain.elbow, chain.wrist)
        for group in by_group:
            for recentered in group:
                original = chain.joints[recentered.index-1]
                assert recentered.moment == original.moment
                assert recentered.positive_axis == original.positive_axis
                assert recentered.stops_deg == original.stops_deg
                assert recentered.rotate_point(chain.tip, trig[0]) == original.rotate_point(chain.tip, trig[0])
    with pytest.raises(ValueError, match="does not lie"):
        chain.joints[2].recenter(g.add(chain.elbow, g.X))
    assert g.grounding_witness(trig)


def test_grounded_lift_keeps_both_signed_closed_endpoints_and_rejects_wrap():
    suffix = (0, 43, -120, 0, 130, 170)
    assert g.grounded_lift(-170, suffix) == (-170, *suffix)
    assert g.grounded_lift(170, suffix) == (170, *suffix)
    with pytest.raises(ValueError, match="physical joint stop"):
        g.grounded_lift(Q(170) + Q(1, 10**12), suffix)
    with pytest.raises(ValueError, match="physical joint stop"):
        g.grounded_lift(190, suffix)


def test_concurrent_middle_axes_keep_collinear_singular_case():
    unit = g.tan_half(Q(0))
    chain = g.exact_chain((unit,)*7)
    joints = g.regroup(chain, "RSR")[1]
    assert joints[0].positive_axis == joints[2].positive_axis
    assert g.dot(joints[0].positive_axis, joints[1].positive_axis) == 0
    assert all(j.origin == chain.elbow for j in joints)


def test_actual_family_a_solver_cannot_reuse_kuka_grounded_motor_columns():
    result = evidence()["family_a_negative_control"]
    assert result["decision"] == "REJECT_REUSE"
    assert result["same_home_tip_and_direction_after_rotation"]
    exact = result["aligned_analytic_columns"]
    assert exact["family_a_effective_second"] == [["908","0","0"],["1","0","0"]]
    assert exact["kuka_effective_second"] == [["0","0","0"],["0","0","0"]]
    assert exact["family_a_effective_second_third_axis_dot"] == "1"
    assert exact["kuka_effective_second_third_axis_dot"] == "0"
    assert result["actual_kuka_j3_at_positive_right_elbow_bend"][1] == pytest.approx(508.)
