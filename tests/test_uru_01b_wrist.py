"""Independent controls for the two ideal URU wrist projections."""

import json
from fractions import Fraction
from math import acos, cos, dist, hypot, pi, remainder, sin, tau
from pathlib import Path
from random import Random

import numpy as np
import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_ideal_atlas.circular import AngularPrecisionError
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query, validate_lift
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import (
    lift_wrist,
    wrist_lifts,
    wrist_pair,
    wrist_pitch,
    wrist_region,
    wrist_yaw,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist_motion import wrist_pitch_path


def test_elevation_changes_pitch_with_fixed_radius():
    axial = Query((1, 2, 2), (0, 0, "2.5"))
    horizontal = Query((1, 2, 2), ("2.5", 0, 0))
    assert axial.rho2_exact == horizontal.rho2_exact
    assert wrist_yaw(axial).kind == wrist_yaw(horizontal).kind == "FULL"
    assert wrist_pitch(axial).kind == "ARCS"
    assert wrist_pitch(horizontal).kind == "FULL"
    assert wrist_pitch(axial).arcs[0][0] == pytest.approx(acos(23/32))
    assert wrist_region(axial)["farthest"] == pytest.approx((-23/80, 0.))
    assert not wrist_region(axial)["all_yaw_nonpolar"]
    assert wrist_region(horizontal)["all_yaw_nonpolar"]
    assert wrist_pair(horizontal, pi/2, 0) is True
    assert wrist_pair(axial, pi/2, 0) is False
    assert wrist_pair(axial, pi/2, pi/2) is True
    for current in (axial, horizontal):
        for driver, image in ((4, wrist_yaw(current)), (5, wrist_pitch(current))):
            for lo, hi in image.arcs:
                for angle in (lo, (lo+hi)/2, hi):
                    assert lift_wrist(current, driver, angle)


def test_crossed_pairs_are_excluded_even_when_marginals_agree():
    query = Query((1, 1, 1), (3, 0, 0))
    for image in (wrist_yaw(query), wrist_pitch(query)):
        assert image.kind == "FINITE"
        assert image.contains(0) and image.contains(pi) and image.contains(tau)
        for origin in (0, pi):
            assert not image.contains(origin + 1e-8)
            assert not image.contains(origin - 1e-8)
    for yaw, pitch, feasible in ((0, 0, True), (pi, pi, True), (0, pi, False), (pi, 0, False)):
        assert wrist_pair(query, yaw, pitch) is feasible
        assert bool(wrist_lifts(query, yaw, pitch)) is feasible
    assert all(lift.angles[4] == 0. for lift in lift_wrist(query, 4, 0.))


def test_free_variables_at_poles_axial_base_and_degenerate_triangles():
    axial = Query((1, 2, 2), (0, 0, "2.5"))
    assert all(lift.free == (1, 4) for lift in lift_wrist(axial, 5, pi/2))
    family_queries = (
        (Query((1, 1, 1), (1, 0, 0)), pi/2, 0., 2),
        (Query((1, 1, 1), (1, 0, 0)), pi, 0., 3),
        (Query((1, 1, 0), (0, 0, 0)), .7, .2, 2),
    )
    for query, q4, q5, free in family_queries:
        lifts = wrist_lifts(query, q4, q5)
        assert lifts
        assert any(free in lift.free for lift in lifts)
        for lift in lifts:
            for axis in lift.free:
                changed = list(lift.angles)
                changed[axis - 1] += .83
                assert dist(fk("A", query.lengths, changed).position, query.target) < 1e-13
    origin = Query((1, 1, 1), (0, 0, 0))
    assert wrist_yaw(origin).kind == "FINITE"
    assert wrist_pitch(origin).kind == "FINITE"
    for lo, _ in wrist_pitch(origin).arcs:
        assert abs(cos(lo)) == pytest.approx(.5)
        assert lift_wrist(origin, 5, lo)
    for query in (Query((1, 1, 1), ("3.01", 0, 0)), Query((3, 1, ".5"), (0, 0, 0))):
        assert wrist_yaw(query).kind == wrist_pitch(query).kind == "EMPTY"


@pytest.mark.parametrize("scale", ["0.000001", "1", "1000000"])
def test_exact_pole_and_rim_tangencies_under_rescaling(scale):
    unit = Fraction(scale)
    tangent = Query((unit, 3*unit, 4*unit), (4*unit, 0, 0))
    inside = Query(tangent.exact_lengths, ((4 + Fraction("1e-12"))*unit, 0, 0))
    outside = Query(tangent.exact_lengths, ((4 - Fraction("1e-12"))*unit, 0, 0))
    assert wrist_yaw(tangent).kind == "FULL"
    assert not wrist_region(tangent)["all_yaw_nonpolar"]
    assert wrist_yaw(outside).kind == "ARCS"
    assert not wrist_region(outside)["all_yaw_nonpolar"]
    assert wrist_yaw(inside).kind == "FULL"
    assert wrist_region(inside)["all_yaw_nonpolar"]
    for query in (inside, outside, tangent):
        for joint, image in ((4, wrist_yaw(query)), (5, wrist_pitch(query))):
            for lo, hi in image.arcs:
                for angle in (lo, (hi+lo)/2, hi):
                    assert lift_wrist(query, joint, angle), (joint, angle, query)


def test_sub_ulp_wrist_yaw_exclusion_gap_stays_open_in_display():
    query = Query((1, 3, 4), (4-Fraction("1e-40"), 0, 0))
    assert wrist_pair(query, pi/2, pi/2) is False
    with pytest.raises(AngularPrecisionError, match="separating gap collapsed"):
        wrist_yaw(query)


def test_signed_pair_against_planar_distances_and_both_marginals():
    rng = Random(1201801)
    for lengths, target in [((1, 2, 2), (2.5, 0, 0)), ((1, 1, .25), (1.92, -.1, .2)),
                            ((1, 1.6, .3), (.53, .29, -.2)), ((2, 1, .7), (.36, 0, .62))]:
        query = Query(lengths, target)
        a, b, c = lengths
        yaw_image, pitch_image = wrist_yaw(query), wrist_pitch(query)
        for _ in range(300):
            q4, q5 = (rng.uniform(-pi, pi) for _ in range(2))
            Y = c * sin(q4) * cos(q5)
            lateral = abs(Y) <= hypot(*target[:2])
            g = hypot((max(0., hypot(*target[:2])**2 - Y*Y))**.5, target[2])
            h = hypot(b + c * cos(q4) * cos(q5), c * sin(q5))
            expected = lateral and abs(a-h) <= g <= a+h
            assert wrist_pair(query, q4, q5) is expected
            candidates = wrist_lifts(query, q4, q5)
            assert bool(candidates) is expected
            if expected:
                assert yaw_image.contains(q4) and pitch_image.contains(q5)


def test_wrist_source_replay_for_all_arms():
    cases_path = Path("docs/paper/interactive/pointing_lab/workspace_cases.json")
    records = json.loads(cases_path.read_text())["cases"]
    lengths_list = [tuple(float(x) for x in record["lengths_decimal"]) for record in records]
    lengths_list.append((1., 1., .25))
    rng = Random(1201801)
    for lengths in lengths_list:
        for _ in range(256):
            angles = tuple(rng.uniform(-pi, pi) for _ in range(5))
            source = fk("A", lengths, angles)
            target = tuple(float(x) for x in source.position)
            query = Query(lengths, target)
            assert wrist_yaw(query).contains(angles[3])
            assert wrist_pitch(query).contains(angles[4])
            assert wrist_pair(query, angles[3], angles[4]) is not False
            candidates = wrist_lifts(query, angles[3], angles[4])
            assert any(max(abs(remainder(a-b, tau)) for a, b in zip(candidate.angles, angles)) <
                       1e-10 for candidate in candidates)
            assert all(validate_lift(query, candidate) is not None for candidate in candidates)


def test_world_rotation_and_height_reflection_preserve_both_wrist_images():
    lengths = (1., 1.6, .3)
    source_angles = (.73, -.9, .57, .67, -.39)
    x, y, z = (float(value) for value in fk("A", lengths, source_angles).position)
    base = Query(lengths, (x, y, z))
    t, s, e, q4, q5 = source_angles
    for target, expected in (((-y, x, z), (t+pi/2, s, e, q4, q5)),
                             ((x, y, -z), (t, -s, -e, q4, -q5))):
        query = Query(lengths, target)
        assert wrist_yaw(query) == wrist_yaw(base)
        assert wrist_pitch(query) == wrist_pitch(base)
        candidates = wrist_lifts(query, expected[3], expected[4])
        assert any(max(abs(remainder(a-b, tau)) for a, b in zip(candidate.angles, expected))
                   < 1e-10 for candidate in candidates)


@pytest.mark.parametrize("steps", [360, 720, 1440])
@pytest.mark.parametrize("stratum", ["zero-ground", "zero-forearm", "regular-chart"])
def test_rim_turn_singular_gluing_and_opposite_dwells(steps, stratum):
    """Challenge the general lift where its two denominator factors vanish."""
    forearm = stratum == "zero-forearm"
    query = {
        "zero-forearm": Query((".8", 1, 1), (".8", 0, 0)),
        "zero-ground": Query((1, 1, 1), (1, 0, 0)),
        "regular-chart": Query((1, 2, 2), ("2.5", 0, 0)),
    }[stratum]
    assert wrist_pitch(query).kind == "FULL"
    path = wrist_pitch_path(query)
    assert path is not None
    result = replay(query, path, steps)
    assert result["winding"] == (0, 0, 0, 0, 1)
    assert result["max_scaled_position_error"] < 1e-12
    assert path.regular is (True if stratum == "regular-chart" else None)
    if forearm:
        # The signed ellipse is tangent to the disk at X=-c, so another
        # rim point cannot evade the zero effective forearm in this case.
        assert wrist_region(query)["farthest"] == pytest.approx((-query.c, 0.))
        before, after = (path.at(pi/2 + delay) for delay in (0., 1.))
        assert before[4] == after[4] == pi
        assert after[2] - before[2] == pi
        physical = [fk("A", query.lengths, row) for row in (before, after)]
        assert dist(physical[0].direction, physical[1].direction) > 1.9
    elif stratum == "zero-ground":
        center = path.at(pi/2)
        assert center[1] == -pi/2
        assert max(abs(remainder(x-y, tau)) for x, y in zip(center, path.at(pi/2+1e-6))) < 1e-5


def test_wrist_pole_spin_and_strict_nonpolar_turn():
    query = Query((1, 2, "0.25"), (2, 0, 0))
    assert wrist_region(query)["all_yaw_nonpolar"]
    pole = wrist_lifts(query, 0., pi/2)[0].angles
    initial, spun = (fk("A", query.lengths, (*pole[:3], q4, pole[4])) for q4 in (0., pi/2))
    assert dist(initial.direction, spun.direction) < 1e-13
    assert np.linalg.norm(initial.rotation - spun.rotation) > 1.
    assert dist(initial.position, spun.position) < 1e-13
    q5 = acos(.05 / .25)
    rows = [wrist_lifts(query, tau*index/360, q5)[0].angles for index in range(361)]
    unwrapped = np.unwrap(rows, axis=0)
    assert (unwrapped[-1] - unwrapped[0]) / tau == pytest.approx((0, 0, 0, 1, 0))
    assert max(dist(fk("A", query.lengths, row).position, query.target) for row in rows) < 1e-13
