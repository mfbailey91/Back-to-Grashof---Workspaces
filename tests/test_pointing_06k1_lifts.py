"""Signed lift, exact-stop, narrow-spin and singular-family controls."""

from fractions import Fraction as Q
from math import dist

import pytest

from grashof_workspace.pointing_families.lwr06k import screws
from grashof_workspace.pointing_families.lwr06k.lifts import lifts
from grashof_workspace.pointing_families.lwr06k.model import STOPS_DEG


def test_all_four_signed_bend_combinations_replay_through_screws():
    q = [45,-34,60,-75,20,85,67]
    source = screws.forward(q, tool_mm=61)
    solved = lifts(q[0], source.elbow, source.wrist, source.direction, tool_mm=61)
    assert solved["status"] == "YES"
    assert {(p["signed_elbow"],p["signed_wrist"]) for p in solved["lifts"]} == {
        (-1,-1), (-1,1), (1,-1), (1,1)
    }
    assert solved["J7_free_deg"] == [-170,170]
    assert solved["families"] == []
    for pose in solved["lifts"]:
        assert pose["position_error_mm"] < 1e-9
        assert pose["direction_error"] < 1e-12
        assert all(low <= angle <= high for angle,(low,high) in zip(pose["q_deg"], STOPS_DEG, strict=True))


@pytest.mark.parametrize("q1", [-170, 170])
def test_certified_contacts_keep_the_closed_endpoints_without_slack(q1):
    source = screws.forward([q1,120,20,-120,-25,130,0])
    solved = lifts(q1, source.elbow, source.wrist, source.direction,
                   certified=("shoulder-contact","elbow-contact","wrist-contact"))
    assert solved["status"] == "YES"
    assert all(p["q_deg"][0] == q1 and p["q_deg"][1] == 120 for p in solved["lifts"])
    assert {p["q_deg"][3] for p in solved["lifts"]} == {-120,120}
    assert {p["q_deg"][5] for p in solved["lifts"]} == {-130,130}
    rejected = lifts(q1*1.00001, source.elbow, source.wrist, source.direction)
    assert rejected["status"] == "NO"
    assert rejected["lifts"] == []


def test_both_straight_spins_are_free_in_their_literal_intervals():
    result = lifts(0, (0,0,400), (0,0,790), (0,0,1))
    family, = result["families"]
    assert family["kind"] == "both-straight"
    assert family["free_deg"] == {"J3":[-170,170],"J5":[-170,170]}
    q = family["representative_q_deg"]
    for third, fifth, seventh in ((-170,170,-170),(170,-170,170),(51,87,-31)):
        changed = q.copy()
        changed[2],changed[4],changed[6] = third,fifth,seventh
        pose = screws.forward(changed)
        assert dist(pose.tip, [0,0,908]) < 1e-12
        assert dist(pose.direction, [0,0,1]) < 1e-12


def test_straight_elbow_retains_all_coupled_families_and_endpoints():
    direction = (Q(3,5), 0, Q(4,5))
    result = lifts(0, (0,0,400), (0,0,790), direction)
    assert result["status"] == "YES"
    families = result["families"]
    assert {f["coupled_deg"]["J5"]["constant_deg"] for f in families} == {-180,0,180}
    assert len(families) == 3
    for family in families:
        law = family["coupled_deg"]["J5"]
        assert law["minus_joint"] == "J3"
        for q3 in family["free_deg"]["J3"]:
            q = family["representative_q_deg"].copy()
            q[2], q[4] = q3, law["constant_deg"]-q3
            assert -170 <= q[4] <= 170
            measured = screws.forward(q)
            assert dist(measured.direction, direction) < 1e-12


def test_nonzero_subpicodegree_bends_are_kept_and_not_typed_as_free():
    t = Q(1,10**15)
    e = (0,0,400)
    w = (390*2*t/(1+t*t), 0, 400+390*(1-t*t)/(1+t*t))
    result = lifts(0, e, w, (0,0,1))
    assert result["status"] == "YES"
    assert result["families"] == []
    assert all(0 < abs(pose["q_deg"][3]) < 1e-12 for pose in result["lifts"])
    assert all(0 < abs(pose["q_deg"][5]) < 1e-12 for pose in result["lifts"])


def test_narrow_axial_spin_cannot_use_the_cone_sufficiency_shortcut():
    stops = list(STOPS_DEG)
    stops[2] = (-25,25)
    elbow = (0,0,400)
    wrist = (0,234,712)
    heading = (0,Q(3,5),Q(4,5))
    unrestricted = lifts(0,elbow,wrist,heading)
    assert unrestricted["status"] == "YES"
    assert all(p["kind"] == "wrist-straight" for p in unrestricted["families"])
    narrow = lifts(0,elbow,wrist,heading,stops_deg=stops)
    assert narrow["status"] == "NO"
    assert narrow["lifts"] == []
