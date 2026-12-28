from __future__ import annotations

import math
from collections import Counter
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.arm import pitch
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_turn import (
    classify_pitch_turn,
    forbidden_pitch,
    pitch_path,
)


@pytest.mark.parametrize(
    "lengths,target,meridian,transverse",
    [
        ((1, 1, "1.5"), ("1.2", 0, ".1"), False, True),
        ((1, 1, "1.5"), ("1.2", 0, ".89999999999999999"), False, True),
        ((1, 1, "1.5"), ("1.2", 0, ".9"), True, True),
        ((1, 1, "1.5"), ("1.2", 0, ".90000000000000001"), False, False),
        ((1, 1, "1.5"), ("1.2", 0, 1), False, False),
        ((".25", 2, 1), (2, 0, ".5"), True, False),
        ((1, 2, 0), (1, 0, 0), False, False),
        ((1, 1, 0), (0, 0, 0), True, True),
        ((1, 1, 1), (1, 0, 0), True, True),
    ],
)
def test_signed_and_exact_route_classification(lengths, target, meridian, transverse):
    query = Query(lengths, target)
    decision = classify_pitch_turn(query)
    assert (decision.meridian.passes, decision.transverse.passes) == (meridian, transverse)
    assert decision.status == ("YES" if meridian or transverse else "NO")
    reflected = Query(lengths, (target[0], target[1], -Fraction(target[2])))
    equivalent = classify_pitch_turn(reflected)
    assert (equivalent.meridian.passes, equivalent.transverse.passes) == (meridian, transverse)
    if target == ("1.2", 0, ".9"):
        assert decision.meridian.contact and decision.transverse.contact


def test_full_pitch_does_not_connect_a05_and_elevated_obstruction():
    for factor in (Fraction(1, 10**6), Fraction(1), Fraction(10**6)):
        lengths = tuple(v * factor for v in (Fraction(1), Fraction("1.5"), Fraction(".8")))
        query = Query(lengths, (0, 2 * factor, 0))
        assert pitch(query).kind == "FULL"
        decision = classify_pitch_turn(query)
        assert decision.status == decision.component_full == "NO"
        assert decision.obstruction == "minimum-distance"
        assert pitch_path(query) is None
        assert forbidden_pitch(query, math.pi / 2) == pytest.approx(math.pi)
        assert forbidden_pitch(query, -math.pi / 2) == pytest.approx(0.)

    high = Query((1, 1, "1.5"), ("1.2", 0, 1))
    assert pitch(high).kind == "FULL"
    decision = classify_pitch_turn(high)
    assert decision.status == "NO"
    assert decision.component_full == "UNKNOWN"
    assert decision.obstruction == "forbidden-pitch"


@pytest.mark.parametrize(
    "lengths,target,route,branch,dwell,winding",
    [
        ((1, 1, "1.5"), ("1.2", 0, ".1"), "T", 1, False, (0, 1, 0, 0, 0)),
        ((".25", 2, 1), (0, 2, ".5"), "M", -1, False, (0, 1, -1, 0, 0)),
        ((1, 1, "1.5"), ("1.2", 0, ".9"), "M", 1, False, (0, 1, -1, 0, 0)),
        ((1, 1, "1.5"), ("1.2", 0, "-.9"), "T", -1, False, (0, 1, 0, 0, 0)),
        ((1, 1, 1), (0, 0, 1), "M", 1, True, (0, 1, -1, 0, 0)),
        ((1, 1, 1), (0, 0, -1), "T", -1, True, (0, 1, -1, 0, 0)),
        ((4, 4, 5), (3, 0, 4), "T", -1, True, (0, 1, -1, 0, 0)),
        ((1, 1, 0), (0, 0, 0), "T", 1, False, (0, 1, 0, 0, 0)),
        ((1, 1, 1), (1, 0, 0), "T", 1, False, (0, 1, 0, 0, 0)),
    ],
)
def test_pitch_turn_physical_branches(lengths, target, route, branch, dwell, winding):
    query = Query(lengths, target)
    path = pitch_path(query, route=route, branch=branch)
    assert path is not None
    assert path.dwell == dwell and path.winding == winding
    for steps in (360, 720, 1440):
        sampled = replay(query, path, steps)
        assert sampled["max_scaled_position_error"] <= 1e-10
        assert sampled["closure_rad"] <= 1e-9
    if dwell:
        before, after = map(path.at, path.breakpoints[-2:])
        assert before[1] == after[1]
        assert after[2] - before[2] == pytest.approx(-math.pi)
        assert any(event.kind == "dwell" and event.free == (3,) for event in path.events)


def test_ordered_equator_reproduces_coverage_and_obstruction_counts():
    counts = Counter()
    for a in range(1, 9):
        for b in range(1, 9):
            for c in range(9):
                radius = 16 - a - b - c
                if not 0 <= radius <= 8:
                    continue
                query = Query((a, b, c), (radius, 0, 0))
                decision = classify_pitch_turn(query)
                below_axis = c * c < radius * radius + (a - b) ** 2
                above_axis = c * c > radius * radius + (a + b) ** 2
                assert decision.transverse.passes == (not below_axis and not above_axis)
                assert decision.meridian.passes == (
                    abs(radius - a) >= abs(b - c) and radius + a <= b + c
                )
                counts["designs"] += 1
                full = pitch(query).kind == "FULL"
                counts["full"] += int(full)
                if decision.transverse.passes:
                    counts["axial"] += 1
                elif decision.meridian.passes:
                    counts["planar"] += 1
                elif full:
                    # The old proof fixes the sign of H and compares the
                    # min/max at aligned yaw with the axial distances.
                    if below_axis:
                        assert radius + a > b + c or abs(radius - a) < b - c
                        assert decision.obstruction == "minimum-distance"
                    else:
                        assert above_axis and abs(radius - a) < c - b
                        assert decision.obstruction == "maximum-distance"
                    counts[decision.obstruction] += 1
    assert counts == {"designs": 400, "full": 195, "axial": 123, "planar": 33,
                      "minimum-distance": 32, "maximum-distance": 7}
