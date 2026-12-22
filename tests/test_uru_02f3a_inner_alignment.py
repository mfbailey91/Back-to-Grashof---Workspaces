"""Exact positive inner-shell position, selected ray and independent replay."""

import json
from copy import deepcopy
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f2.engine import Engine
from grashof_workspace.pointing_families.uru_02f3.directions import (
    heading,
    verify_heading,
)
from grashof_workspace.pointing_families.uru_02f3.inner_alignment import (
    BoundaryEngine,
    inner_alignment,
    reopen_position,
    verify_inner_alignment,
    verify_inner_pose,
)


def authored(stops=None, p=(1, 0, 0), abc=(3, 1, 1), angles=None):
    return {"abc": abc, "p": p, "stops": stops or [None] * 5, "angles": angles or {}}


def locked(*angles):
    return [[angle, angle] for angle in angles]


@pytest.mark.parametrize(
    "axis, interval",
    [
        (1, ["0.00000001", 10]),
        (3, ["0.00000001", 10]),
        (2, ["180.00000001", 190]),
    ],
)
def test_near_stops_fail_exact_alignment_at_the_same_tip(axis, interval):
    stops = [None] * 5
    stops[axis] = interval
    row = authored(stops)
    old = Engine(cache=False).point(row)
    assert (old["status"], old["strict_status"]) == ("YES", "OPEN")
    got = BoundaryEngine(cache=False).point(row)
    assert (got["status"], got["strict_status"], got["witness"]) == ("NO", "NO", None)
    assert got["receipt"]["parent_position"] == old
    assert got["receipt"]["alignment"]["status"] == "NO"
    assert encoded(reopen_position(row, json.loads(encoded(got)))) == encoded(got)
    q = physical_input(row)
    for ray in ([-1, 0, 0], [1, 0, 0]):
        result = heading(q, ray, probe_excluded=True)
        assert result["strict_status"] == "NO" and not result["quarantine"]
        assert verify_heading(q, ray, result)


@pytest.mark.parametrize(
    "abc,locks,expected",
    [
        ((3, 1, 1), (0, 0, 180, 0, 0), "YES"),
        ((3, 1, 1), (0, 0, 180, 180, 180), "YES"),
        ((3, 1, 1), (0, 0, 180, 0, 180), "NO"),
        ((1, 3, 1), (0, 180, 180, 0, 180), "YES"),
        ((1, 3, 1), (0, 180, 180, 180, 0), "YES"),
        ((1, 3, 1), (0, 180, 180, 0, 0), "NO"),
        ((1, 1, 3), (0, 180, 0, 0, 180), "YES"),
        ((1, 1, 3), (0, 180, 0, 180, 0), "YES"),
        ((1, 1, 3), (0, 180, 0, 180, 180), "NO"),
    ],
)
def test_every_longest_link_couples_wrist_parity_and_the_single_ray(
    abc, locks, expected
):
    row = authored(locked(*locks), abc=abc)
    q = physical_input(row)
    position = BoundaryEngine(cache=False).point(row)
    alignment = position["receipt"]["alignment"]
    assert position["strict_status"] == expected
    assert verify_inner_alignment(q, alignment)
    assert len(alignment["branches"]) == 4
    ray = [1 if abc[-1] == 3 else -1, 0, 0]
    assert [Fraction(value) for value in alignment["required_direction"]] == ray
    for direction, status in [(ray, expected), ([-v for v in ray], "NO")]:
        result = heading(q, direction)
        assert result["strict_status"] == status
        assert bool(result["witness"]) == (status == "YES")
        assert verify_heading(q, direction, result)
        if result["witness"]:
            assert verify_inner_pose(q, result["witness"], alignment)


@pytest.mark.parametrize(
    "row,free",
    [
        (authored(locked(180, 180, -180, -180, -180)), ()),
        (authored(locked(37, -90, 180, 0, 0), p=(0, 0, 1)), (1,)),
        (authored(locked(-121, 90, 180, 0, 0), p=(0, 0, -1)), (1,)),
        (
            authored(
                locked(37, 0, 360, 360, -540),
                angles={"signs": [-1, 1, -1, 1, -1], "offsets": [37, 0, 540, 0, -180]},
            ),
            (),
        ),
        (
            authored(
                [[53, 54], [0, 0], [[179, 180], [539, 540]], [180, 180], [180, 180]],
                p=("3/5", "4/5", 0),
            ),
            (),
        ),
        (
            authored(
                [[0, 0], [0, 0], ["3.14", "3.15"], [0, 0], [0, 0]],
                angles={"units": "radians"},
            ),
            (),
        ),
    ],
)
def test_exact_contacts_lift_without_loosening_literal_stops(row, free):
    q = physical_input(row)
    pos = BoundaryEngine(cache=False).point(row)
    proof = pos["receipt"]["alignment"]
    assert pos["strict_status"] == "YES" and pos["witness"]
    assert verify_inner_pose(q, pos["witness"], proof)
    assert pos["witness"]["free"] == free
    assert encoded(reopen_position(row, json.loads(encoded(pos)))) == encoded(pos)
    allowed = heading(q, proof["required_direction"])
    assert allowed["strict_status"] == "YES" and verify_heading(
        q, proof["required_direction"], allowed
    )


def test_sub_resolution_ray_is_excluded_and_radian_pi_lock_can_stay_open():
    ray = [-1, "1/10000000000000000000000", 0]
    q = physical_input(authored())
    outside = heading(q, ray, probe_excluded=True)
    assert outside["strict_status"] == "NO" and outside["witness"] is None
    assert verify_heading(q, ray, outside)
    row = authored(
        [None, None, "3.141592653589793238462643383279502885", None, None],
        angles={"units": "radians"},
    )
    open_pose = BoundaryEngine(cache=False).point(row)
    assert open_pose["strict_status"] == "OPEN" and open_pose["witness"] is None
    open_ray = heading(physical_input(row), [-1, 0, 0])
    assert open_ray["strict_status"] == "OPEN"
    assert verify_heading(physical_input(row), [-1, 0, 0], open_ray)
    assert heading(physical_input(row), [1, 0, 0])["strict_status"] == "NO"


@pytest.mark.parametrize(
    "row",
    [
        authored(p=("0.9999999999999999999999999", 0, 0)),
        authored(p=("1.0000000000000000000000001", 0, 0)),
        authored(p=(0, 0, 0), abc=(2, 1, 1)),
        authored(p=(2, 0, 0), abc=(3, 1, 0)),
        authored(p=(5, 0, 0)),
    ],
)
def test_exact_scope_leaves_degeneracies_perturbations_and_outer_behavior_on_parent(
    row,
):
    assert inner_alignment(physical_input(row)) is None
    prior = Engine(cache=False).point(row)
    assert BoundaryEngine(cache=False).point(row) == prior
    assert reopen_position(row, prior) == prior


def _reseal(receipt):
    receipt["sha256"] = digest(
        {key: value for key, value in receipt.items() if key != "sha256"}
    )


def test_nested_replay_rejects_forged_components_removed_proof_and_an_old_tolerant_hit():
    row = authored([None, ["0.00000001", 10], None, None, None])
    q = physical_input(row)
    result = BoundaryEngine(cache=False).point(row)
    prior = result["receipt"]["parent_position"]
    mutations = [prior]
    for key in ["source_sheet", "wrist_yaw_cosine", "wrist_pitch_cosine"]:
        changed = deepcopy(result)
        changed["receipt"]["alignment"]["branches"][0][key] *= -1
        _reseal(changed["receipt"])
        mutations.append(changed)
    removed = deepcopy(result)
    removed["receipt"]["alignment"]["branches"].pop()
    _reseal(removed["receipt"])
    mutations.append(removed)
    pose = deepcopy(result)
    pose["witness"] = deepcopy(prior["witness"])
    pose["witness"]["contact"] = "exact-inner-alignment"
    mutations.append(pose)
    for forged in mutations:
        with pytest.raises(ValueError):
            reopen_position(row, forged)
    proof = result["receipt"]["alignment"]
    shifted = {**row, "angles": {"offsets": [0, 1, 0, 0, 0]}}
    assert not verify_inner_alignment(physical_input(shifted), proof)
    selected = heading(q, [-1, 0, 0])
    selected["certificate"]["inner_alignment"]["branches"].pop()
    assert not verify_heading(q, [-1, 0, 0], selected)


@pytest.mark.parametrize("scale", [Fraction(1, 10**6), Fraction(10**6)])
def test_free_profile_at_equal_inner_radius_is_unit_invariant(scale):
    position = (Fraction(3, 5), Fraction(4, 5), 0)
    row = authored(
        p=[str(v * scale) for v in position], abc=[str(v * scale) for v in (3, 1, 1)]
    )
    q = physical_input(row)
    result = BoundaryEngine(cache=False).point(row)
    proof = result["receipt"]["alignment"]
    assert proof["required_direction"] == ["-3/5", "-4/5", "0"]
    assert result["strict_status"] == "YES"
    assert all(
        all(axis["admitted"] is True for axis in row["axes"])
        for row in proof["branches"]
    )
    admitted = heading(q, proof["required_direction"])
    excluded = heading(q, [str(v) for v in position])
    assert (admitted["strict_status"], excluded["strict_status"]) == ("YES", "NO")
    assert verify_heading(q, admitted["requested"], admitted)
    assert verify_heading(q, excluded["requested"], excluded)
