"""Regression controls for exact wrist events and ill-conditioned inverse charts."""

from dataclasses import replace
from math import acos, atan2, nextafter, pi, remainder, tau

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.arm import primary_lifts
from grashof_workspace.pointing_families.uru_ideal_atlas.model import (
    Angles,
    Lift,
    Query,
    validate_lift,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import (
    lift_wrist,
    wrist_lifts,
    wrist_pair,
    wrist_yaw,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist_motion import wrist_pitch_path


def difference(left: Angles, right: Angles) -> float:
    return max(abs(remainder(a-b, tau)) for a, b in zip(left, right, strict=True))


def near_fold() -> tuple[Query, Angles]:
    query = Query((1, 1, ".25"), (".25", 0, "1e-8"))
    angle = acos(5e-9)
    return query, (-pi/2, -pi/2-angle, 2*angle, pi/2, 0.)


def test_wrist_near_fold_recovers_the_signed_assembly_in_both_charts():
    query, known = near_fold()
    assert validate_lift(query, Lift(known, "independent", "signed circle intersection"))
    assert wrist_pair(query, *known[3:]) is True
    signed = wrist_lifts(query, *known[3:])
    primary = primary_lifts(query, known[0], known[2])
    for candidates in (signed, primary):
        assert candidates
        assert min(difference(lift.angles, known) for lift in candidates) <= 1e-10
        assert all(validate_lift(query, lift) for lift in candidates)
    assert lift_wrist(query, 5, 0.)


@pytest.mark.parametrize("steps", [360, 720, 1440])
def test_wrist_near_fold_adaptive_turn(steps):
    query, _ = near_fold()
    path = wrist_pitch_path(query)
    assert path is not None
    record = replay(query, path, steps)
    assert record["winding"] == (0, 0, 0, 0, 1)
    assert record["max_scaled_position_error"] <= 1e-10


@pytest.mark.parametrize(("query", "angle", "axis"), [
    (Query((3, 4, 5), (3, 0, 3)), atan2(3, -4), 3),
    (Query((8, 4, 5), (3, 0, 0)), atan2(3, 4), 2),
])
def test_noncardinal_free_family_and_primary_chart(query, angle, axis):
    choices = wrist_lifts(query, angle, 0.)
    assert len(choices) == 1
    seed = choices[0]
    assert seed.free == (axis,)
    assert wrist_pair(query, angle, 0.) is True
    for i in range(361):
        a, b, c, d, e = seed.angles
        value = tau*i/360
        member = (a, value, c, d, e) if axis == 2 else (a, b, value, d, e)
        assert validate_lift(query, replace(seed, angles=member))
        primary = primary_lifts(query, member[0], member[2], shoulder=member[1])
        assert primary
        assert min(difference(lift.angles, member) for lift in primary) <= 1e-9


def test_exact_wrist_cone_contact_has_one_signed_event_across_the_seam():
    query = Query(("1.6", "1.2", ".2"), (".001", 0, ".25"))
    alpha = wrist_yaw(query).arcs[0][1]
    assert alpha == pytest.approx(.007007164123877518, abs=1e-17)
    left, lifted = -alpha, tau-alpha
    first, second = lift_wrist(query, 4, left), lift_wrist(query, 4, lifted)
    assert first and len(first) == len(second)
    for a, b in zip(first, second, strict=True):
        assert a.branch == b.branch
        assert difference(a.angles, b.angles) <= 1e-12
        assert validate_lift(query, a) and validate_lift(query, b)
    for value in (left, lifted):
        assert lift_wrist(query, 4, value + 1e-8)
        assert not lift_wrist(query, 4, value - 1e-8)
        assert not lift_wrist(query, 4, nextafter(value, -float("inf")))


def test_prior_exact_pole_replays_its_explicit_free_yaw_family():
    # Archived biased example OA01. The authored source supplies the
    # exact pole even though its Cartesian return has binary64 roundoff.
    query = Query(("1.2", "1.2", ".6"),
                  (-.7482916821533835, -2.3535870683317595, -.5193674152109913))
    known = (1.2629661544711295, 2.808570761945373, .7018022421134255,
             -2.7227575433946676, -pi/2)
    primary = primary_lifts(query, known[0], known[2], shoulder=known[1],
                            wrist_yaw=known[3], wrist_pitch=known[4])
    wrist = lift_wrist(query, 5, known[4])
    for poses in (primary, wrist):
        for q4 in (known[3], pi/3, -pi):
            members = [replace(lift, angles=(*lift.angles[:3], q4, lift.angles[4]))
                       for lift in poses if 4 in lift.free]
            assert members and all(validate_lift(query, lift) for lift in members)
            expected = (*known[:3], q4, known[4])
            assert min(difference(lift.angles, expected) for lift in members) < 1e-9
