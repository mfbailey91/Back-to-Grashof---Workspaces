"""Exact outer-shell A3 acceptance, exclusions and proof readback."""
from copy import deepcopy
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.verify import verify_pose
from grashof_workspace.pointing_families.uru_02f2 import extension
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, reopen_position


def authored(stops, p=(3, 0, 0), abc=(1, 1, 1), angles=None):
    return {"abc": abc, "p": p, "stops": stops, "angles": angles or {}}


def one_stop(axis, lower="0.00000001", upper="10"):
    stops = [None] * 5
    stops[axis] = [lower, upper]
    return authored(stops)


@pytest.mark.parametrize("axis", range(5))
def test_each_near_straight_positive_stop_is_impossible(axis):
    row = {**one_stop(axis), "heading": [1, 0, 0]}
    engine = Engine()
    got = engine.point(row)
    assert got["status"] == got["strict_status"] == "NO"
    assert got["heading"]["strict_status"] == "NO" and got["witness"] is None
    assert reopen_position(row, got)["witness"] is None
    cached = engine.point(row)
    assert cached["evidence_hash"] == got["evidence_hash"] and engine.counters()["hits"] == 1


@pytest.mark.parametrize("axis", range(5))
def test_complete_alignment_certificate_for_each_single_stop(axis):
    q = physical_input(one_stop(axis))
    certificate = extension.alignment_proof(q)
    assert certificate["status"] == "NO" and extension.verify_alignment(q, certificate)
    assert all(branch["axes"][axis]["admitted"] is False for branch in certificate["branches"])


@pytest.mark.parametrize("row", [
    authored([[0, 0], [0, 10], [0, 0], [0, 0], [-10, 0]]),
    authored([[180, 180], [180, 180], [360, 370], [180, 180], [-180, -180]]),
    authored([[-160, -160], [-138, -138], [-355, -355], [-144, -144], [-190, -190]],
             angles={"signs": [-1, -1, -1, -1, 1], "offsets": [20, 42, 5, 36, -10]}),
    authored([[37, 53], [-90, -90], [0, 0], [180, 180], [-180, -180]], p=(0, 0, 3)),
    authored([[53, 54], [-37, -36], [0, 0], [180, 180], [-180, -180]], p=(12, 16, 15), abc=(8, 8, 9)),
    authored([[19, 21], [0, 0], [[-370, -359], [359, 370]], [180, 180], [-180, -180]],
             angles={"signs": [-1, 1, 1, 1, 1], "offsets": [20, 0, 0, 0, 0]}),
])
def test_closed_lifts_and_paired_reversals_are_admitted(row):
    q = physical_input(row)
    proof = extension.alignment_proof(q)
    assert proof["status"] == "YES" and extension.verify_alignment(q, proof)
    witnesses = extension.alignment_witnesses(q, proof)
    assert witnesses
    for witness in witnesses:
        verify_pose(q, witness)
    if row["p"][:2] == (0, 0):
        assert all(witness["free"] == (1,) for witness in witnesses)
    got = Engine(False).point({**row, "heading": list(q.query.normalized_target)})
    assert got["status"] == "YES" and got["witness"]


def test_wrist_half_turn_requires_both_and_shoulder_pairs_with_yaw():
    for row in [
        authored([None, None, None, [179, 181], [-10, 10]]),
        authored([[179, 181], [-10, 10], None, None, None]),
    ]:
        q = physical_input(row)
        proof = extension.alignment_proof(q)
        assert proof["status"] == "NO" and extension.verify_alignment(q, proof)
        altered = deepcopy(proof)
        altered["branches"][0]["axes"][0]["admitted"] = "YES"
        assert not extension.verify_alignment(q, altered)
        altered = deepcopy(proof)
        altered["branches"][1] = deepcopy(proof["branches"][0])
        assert not extension.verify_alignment(q, altered)
        altered = deepcopy(proof)
        altered["branches"].pop()
        assert not extension.verify_alignment(q, altered)
        assert not extension.verify_alignment(physical_input(one_stop(0)), proof)


def test_scope_degeneracy_and_exact_radii():
    for row in [
        authored([None] * 5, p=("2.99999999999999999999999", 0, 0)),
        authored([None] * 5, p=("3.00000000000000000000001", 0, 0)),
        authored([None, None, None, [1, 10], [1, 10]], p=(2, 0, 0), abc=(1, 1, 0)),
    ]:
        q = physical_input(row)
        assert extension.alignment_proof(q) is None
        assert extension.alignment_direction(q, [1, 0, 0]) is None
    assert Engine(False).point(row)["status"] == "YES"


def test_unresolved_literal_radian_seam_does_not_admit_false_positive():
    # The lock lies in the directed π enclosure, so membership is indeterminate.
    row = authored([None, None, "6.28318530717958647692528676655900577", None, None],
                   angles={"units": "radians"})
    q = physical_input(row)
    proof = extension.alignment_proof(q)
    assert proof["status"] == "OPEN" and extension.verify_alignment(q, proof)
    assert extension.alignment_witnesses(q, proof) == ()


def test_only_outward_ray_can_be_selected_at_outer_contact():
    row = authored([None] * 5)
    q = physical_input(row)
    proof = extension.alignment_proof(q)
    witnesses = extension.alignment_witnesses(q, proof)
    assert witnesses
    assert extension.alignment_direction(q, [2, 0, 0]) is True
    assert extension.alignment_direction(q, [1, "1/100000000000000", 0]) is False
    picked, full = extension.alignment_pointing(q, [2, 0, 0], proof, witnesses)
    blocked, _ = extension.alignment_pointing(q, [1, "1/100000000000000", 0], proof, witnesses)
    clear, full_after_clear = extension.alignment_pointing(q, None, proof, witnesses)
    assert picked["strict_status"] == "YES" and picked["witness"]
    assert blocked["strict_status"] == "NO" and "witness" not in blocked
    assert "witness" not in clear and clear["requested"] is None and full == full_after_clear
    assert full["strict_status"] == "NO" and list(map(Fraction, full["certificate"]["excluded_ray"])) == [-3, 0, 0]


def test_exact_calibrated_endpoint_gets_literal_rendering():
    row = authored([[957, 958], None, None, None, None],
                   angles={"signs": [-1, 1, 1, 1, 1], "offsets": [57, 0, 0, 0, 0]})
    q = physical_input(row)
    proof = extension.alignment_proof(q)
    witness, *_ = extension.alignment_witnesses(q, proof)
    verify_pose(q, witness)
    assert tuple(witness["active_stops"][0]) == (True, False)


def test_unrepresentable_calibrated_lock_is_kept_as_an_exact_undisplayed_position():
    row = authored([None, None, [-210, -210], None, None],
                   angles={"offsets": [0, 0, 150, 0, 0]})
    selected = Engine(False).point({**row, "heading": [1, 0, 0]})
    assert (selected["strict_status"], selected["witness"]) == ("YES", None)
    assert selected["heading"]["strict_status"] == "OPEN"
    assert selected["full_pointing"]["strict_status"] == "NO"
