from __future__ import annotations

import math

import numpy as np
import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_ideal_atlas.arm import (
    elbow,
    elbow_at_yaw,
    lift_arm,
    pitch,
    pitch_event_partition,
    pitch_full_criterion,
    primary_lifts,
    yaw,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query, validate_lift


def test_same_radius_different_yaw_and_dual_tools():
    w = Query((1, 1, ".25"), ("1.5", 0, 0))
    vertical = Query((1, 1, ".25"), (0, 0, "1.5"))
    image = elbow(w)
    assert w.tool_full and image.kind == "ARCS"
    assert image.pieces == 2
    assert image.contains(math.acos(.53125)) and image.contains(-math.acos(-.21875))
    assert not image.contains(0)
    assert elbow(vertical) == image
    assert yaw(w).kind == "ARCS" and yaw(vertical).kind == "FULL"
    for query in (Query((1, ".6", 1), (1, 0, 0)), Query((1, ".68", 1), ("1.32", 0, 0))):
        assert elbow(query).kind == "FULL"
        assert not query.tool_full
    equal = Query((1, 1, 1), (1, 0, 0))
    assert elbow(equal).kind == "FULL" and equal.tool_full


def test_pitch_exclusion_off_plane_lift_and_disconnected_full_image():
    a03 = Query((1, 1, ".25"), (".5", 0, 0))
    assert not pitch(a03).contains(0)
    assert pitch(a03).contains(math.pi / 2)
    a04 = Query((1, ".25", 1), (".5", 0, 0))
    assert pitch(a04).kind == "FULL" and pitch_full_criterion(a04)
    poses = lift_arm(a04, 2, 0.)
    assert poses
    for pose in poses:
        q1, q2, q3, _, _ = pose.angles
        assert math.cos(q1) == pytest.approx(-.25)
        assert math.remainder(q2, math.tau) == pytest.approx(0)
        assert abs(math.remainder(q3, math.tau)) == pytest.approx(math.pi)
        assert np.linalg.norm(fk("A", a04.lengths, pose.angles).position - a04.target) < 1e-12
    a05 = Query((1, "1.5", ".8"), (2, 0, 0))
    assert pitch(a05).kind == "FULL" and pitch_full_criterion(a05)
    assert yaw(a05).pieces == 2
    assert all(math.cos(lift.angles[0]) > 0 for lift in lift_arm(a05, 2, 0.))
    assert all(math.cos(lift.angles[0]) < 0 for lift in lift_arm(a05, 2, math.pi))


def test_zero_offset_zero_diagonal_and_coincident_circles():
    folded = Query((1, 1, 0), (0, 0, 0))
    assert elbow(folded).kind == "FINITE" and elbow(folded).contains(math.pi)
    assert pitch(folded).kind == yaw(folded).kind == "FULL"
    assert primary_lifts(folded, 1.2, math.pi, shoulder=.3)[0].free == (2, 4, 5)
    assert not primary_lifts(folded, 1.2, math.nextafter(math.pi, 0))
    zero_terminal = Query((1, 1, 0), (1, 0, 0))
    assert yaw(zero_terminal).kind == "FINITE" and yaw(zero_terminal).pieces == 2
    contact = elbow(zero_terminal).arcs[0][0]
    assert contact == pytest.approx(2 * math.pi / 3)
    assert len(primary_lifts(zero_terminal, 0, contact)) == 1
    for angle in (0., math.pi):
        assert any(validate_lift(zero_terminal, rep, joint=1, angle=angle)
                   for rep in lift_arm(zero_terminal, 1, angle))
    axis = Query((1, 1, 1), (0, 0, 0))
    reps = primary_lifts(axis, -.7, elbow(axis).arcs[0][0], shoulder=.3)
    assert reps and all(2 in row.free for row in reps)
    assert all(np.linalg.norm(fk("A", axis.lengths, row.angles).position) < 1e-12 for row in reps)


def test_outer_contact_and_unreachable_guard():
    contact = Query((1, 1, 1), (3, 0, 0))
    assert elbow(contact).kind == "FINITE" and elbow(contact).contains(0)
    assert yaw(contact).kind == pitch(contact).kind == "FINITE"
    assert elbow_at_yaw(contact, math.pi).contains(0)
    assert not primary_lifts(contact, math.pi / 2, 0)
    for observer in (elbow, yaw, pitch):
        assert observer(Query((1, 1, 1), ("3.00000000000001", 0, 0))).kind == "EMPTY"
        assert observer(Query((3, 1, ".5"), (0, 0, 0))).kind == "EMPTY"


def test_pitch_event_seam_and_opposite_band_conditions():
    wrapped = Query(("1.2", "1.2", ".6"), ("-.2130157339886345", "-.19804253375483916",
                                          ".5467559064328147"))
    assert pitch_full_criterion(wrapped)
    assert pitch_event_partition(wrapped).kind == "FULL"

    exact = Query((1, 1, ".5"), (".5", 0, 0))
    perturbed = Query((1, 1, ".5"), (".50000000000000001", 0, 0))
    assert pitch_event_partition(exact).kind == "FULL" and pitch_full_criterion(exact)
    assert not pitch_full_criterion(perturbed)
    assert pitch(perturbed).kind == "ARCS" and not pitch(perturbed).contains(0)
    assert pitch(perturbed).contains(math.pi / 2)


def test_active_projected_contact_replays_both_cones_without_angular_dilation():
    model = Query(("1.2", "1.2", ".6"), ("-1.9216439559646483", "-.9809324012158499",
                                          "-1.2108819448578432"))
    for lo, hi in yaw(model).arcs:
        for angle in (lo, hi):
            assert elbow_at_yaw(model, angle).kind == "FINITE"
            assert any(validate_lift(model, rep, joint=1, angle=angle)
                       for rep in lift_arm(model, 1, angle))
        assert not lift_arm(model, 1, math.nextafter(lo, -math.inf))
        assert not lift_arm(model, 1, math.nextafter(hi, math.inf))


def test_exact_wrist_pole_and_free_forearm_return_parameterized_families():
    pole = Query((1, 1, 1), (2, 0, -1))
    for yaw_hint in (-.8, 1.2):
        lifts = primary_lifts(pole, 0., 0., wrist_yaw=yaw_hint)
        assert any(pose.free == (4,) and validate_lift(pole, pose, joint=4, angle=yaw_hint)
                   for pose in lifts)
    free_forearm = Query((1, ".5", ".5"), (1, 0, 0))
    assert any(3 in pose.free and validate_lift(free_forearm, pose, joint=2, angle=0.)
               for pose in lift_arm(free_forearm, 2, 0.))


@pytest.mark.parametrize("scale", [1e-6, 1., 1e6])
def test_source_frame_and_units(scale):
    source = (.4, -.6, 1.25, .45, -.35)
    lengths = 1.55 * scale, 1.4 * scale, .05 * scale
    target = tuple(map(float, fk("A", lengths, source).position))
    query = Query(lengths, target)
    phi = 1.1
    x, y, z = target
    rotated = Query(lengths, (x * math.cos(phi) - y * math.sin(phi),
                              x * math.sin(phi) + y * math.cos(phi), z))
    reflected = Query(lengths, (x, y, -z))
    assert yaw(rotated).contains(source[0] + phi)
    assert yaw(rotated).measure == pytest.approx(yaw(query).measure, abs=2e-14)
    assert elbow(rotated).measure == pytest.approx(elbow(query).measure, abs=2e-14)
    assert pitch(reflected).contains(-source[1])
    assert pitch(reflected).measure == pytest.approx(pitch(query).measure, abs=2e-14)
    poses = primary_lifts(query, source[0], source[2])
    assert poses
    assert min(max(abs(math.remainder(got - expected, math.tau))
                   for got, expected in zip(pose.angles, source, strict=True))
               for pose in poses) < 1e-11
    assert all(np.linalg.norm(fk("A", lengths, pose.angles).position - target) / sum(lengths) < 1e-12
               for pose in poses)
