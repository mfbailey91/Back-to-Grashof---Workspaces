from __future__ import annotations

import math

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.model import Lift, Query, validate_lift
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_sweep import pitch_sweep


@pytest.mark.parametrize(
    "abc,target,events",
    [
        ((1, 1, "3/2"), ("6/5", 0, 1), {"sheet-contact"}),
        ((5, 6, 4), (3, 0, 4), {"sheet-contact", "wrist-pole"}),
        ((4, 6, 3), (3, 0, 4), {"sheet-contact", "wrist-pole", "zero-projection"}),
        ((5, 4, 6), (6, 0, 3), {"sheet-contact", "dwell", "zero-projection"}),
        ((9, 8, 10), (9, 0, 6), {"sheet-contact", "dwell"}),
        ((9, 8, 17), (15, 0, 9), {"sheet-contact", "dwell"}),
        ((13, 12, 12), (12, 0, 5), {"sheet-contact", "dwell", "wrist-pole", "zero-projection"}),
        ((1, 2, 1), (1, 0, 1), {"sheet-contact", "zero-projection"}),
        ((7, 7, 7), (7, 0, 1), {"sheet-contact", "zero-projection"}),
    ],
)
def test_physical_open_sweeps_retain_all_exceptional_joins(abc, target, events):
    query = Query(abc, target)
    path = pitch_sweep(query)
    assert path is not None and path.winding is None
    assert {event.kind for event in path.events} == events
    assert path.displacement is not None
    assert path.displacement[:2] == pytest.approx((math.pi, math.tau))
    for steps in (360, 720, 1440):
        report = replay(query, path, steps, check_rank=False)
        assert report["status"] == "VERIFIED"
        assert report["closed"] is False and report["winding"] is None
        assert report["closure_rad"] is None
        assert report["displacement_rad"] == pytest.approx(path.displacement, abs=1e-9)
        assert abs(report["endpoint_mismatch_rad"][0]) == pytest.approx(math.pi, abs=1e-9)
        assert abs(report["endpoint_mismatch_rad"][1]) <= 1e-9
        assert report["max_increment_rad"] <= .35
    for event in path.events:
        if event.dwell:
            assert event.free == (3,) and event.end is not None
            before, after = path.at(event.parameter), path.at(event.end)
            assert before[1] == after[1]
            assert before[2] > after[2]
        for angle in (event.parameter - 1e-8, event.parameter, event.parameter + 1e-8):
            angles = path.at(max(0., min(path.parameter_end, angle)))
            assert validate_lift(query, Lift(angles, "test", "event"))


@pytest.mark.parametrize("elevation", [-45, 45])
@pytest.mark.parametrize("weights", [(3, 4, 6, 3), (3, 6, 4, 3), (4, 5, 3, 4)])
def test_exact_tilt_reflected_sweeps_restore_azimuth(weights, elevation):
    a, b, c, r = weights
    query = Query.from_elevation((a, b, c), r, elevation, azimuth=7 * math.pi / 6)
    path = pitch_sweep(query)
    assert path is not None and path.displacement is not None
    assert path.displacement[:2] == pytest.approx((math.copysign(math.pi, elevation), math.tau))
    assert replay(query, path, 360, check_rank=False)["status"] == "VERIFIED"


@pytest.mark.parametrize(
    "abc,target",
    [((5, 4, 6), (6, 0, "2.99999999")),
     ((9, 8, 10), (9, 0, "5.99999999")),
     ((9, 8, 10), (9, 0, "6.00000001"))],
)
def test_near_fold_sweeps_resolve_steep_join_without_inventing_a_dwell(abc, target):
    query = Query(abc, target)
    path = pitch_sweep(query)
    assert path is not None and not path.dwell
    for steps in (360, 720, 1440):
        result = replay(query, path, steps, check_rank=False)
        assert result["status"] == "VERIFIED"
        assert result["max_scaled_position_error"] <= 1e-10
        assert result["max_increment_rad"] <= .35
