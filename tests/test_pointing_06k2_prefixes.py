"""Challenge known strict gains, exact frames, and a genuinely incomplete prefix union."""

from fractions import Fraction as Q
from itertools import pairwise
from math import cos, radians, sin

import pytest

from grashof_workspace.pointing_families.lwr06k import grounded, prefixes
from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval

TIP = (0, 0, 460)


def test_partition_records_the_signed_endpoints_and_refines_without_moving_stations():
    stations = prefixes.partitions(4)
    assert tuple(map(len, stations)) == (3, 5, 9, 17)
    assert stations[0] == (-170, 0, 170)
    assert stations[1] == (-170, -85, 0, 85, 170)
    assert stations[3][1] == Q(-595, 4)
    assert all(older == newer[::2] for older, newer in pairwise(stations))
    with pytest.raises(ValueError, match="prefix levels"):
        prefixes.partitions(0)


def test_world_transform_does_not_change_exact_cardinal_requests():
    local = (0, 10, 460)
    ray = (Q(3, 5), 0, Q(-4, 5))
    assert grounded.solve_world((-10, 0, 460), (0, ray[0], ray[2]), q1_deg=90) ==         grounded.solve(local, ray, q1_deg=90)
    assert grounded.solve_world(local, ray) == grounded.solve(local, ray)


def test_first_dyadic_step_gains_a_physically_identical_heading():
    ray = (0, 7, -24)
    result = prefixes.compare_prefixes(TIP, ray)
    assert grounded.solve(TIP, ray)["grade"] == "NO"
    assert [row["grade"] for row in result["levels"]] == ["OPEN", "YES", "YES", "YES"]
    assert result["witness"]["q1_deg"] == "-85"
    assert {axis["q_deg"][0] for axis in result["witness"]["witness"]["lifts"]} == {-85}


def test_prefix_endpoints_are_closed():
    ray = (0, 3, -4)
    assert grounded.solve(TIP, ray)["grade"] == "NO"
    result = prefixes.compare_prefixes(TIP, ray, levels=1)
    assert result["grade"] == "YES"
    assert result["witness"]["q1_deg"] == "-170"
    assert grounded.solve_world(TIP, ray, q1_deg=170)["grade"] == "YES"


def test_no_sample_witness_does_not_exclude_unvisited_prefixes():
    result = prefixes.compare_prefixes(TIP, (0, 0, -1))
    assert result["grade"] == "OPEN"
    assert result["samples"] and {row["grade"] for row in result["samples"]} == {"NO"}
    assert len(result["levels"][-1]["unexcluded_windows_deg"]) == 16


def test_whole_prefix_exclusion_bypasses_the_sample_oracle():
    def unavailable(*args, **kwargs):
        pytest.fail("a certified inadmissible wrist radius should not query the prefix solver")

    result = prefixes.compare_prefixes(TIP, (0, 0, 1), oracle=unavailable)
    assert result["grade"] == "NO"
    assert result["reason"] == "entire-prefix-elbow-floor"
    assert result["samples"] == []
    assert prefixes.compare_prefixes((0, 0, 909), (0, 0, 1), oracle=unavailable)["reason"] == "empty-elbow-circle"


def test_normal_projection_prunes_the_perpendicular_window_only():
    # A 700 mm wrist close to the upper reach bound leaves only the near-aligned y-bearing.
    wrist = tuple(map(Interval.point, (0, 700, 0)))
    normal_limit = Q(490000)-Q(497900, 800)**2
    assert prefixes.normal_projection_squared(wrist, Q(-10), Q(10)).lo > normal_limit
    assert prefixes.normal_projection_squared(wrist, Q(85), Q(95)).lo == 0
    low, high = Q(-170), Q(-85)
    bound = prefixes.normal_projection_squared(wrist, low, high)
    for angle in range(-170,-84):
        value = (700*cos(radians(angle)))**2
        assert float(bound.lo)-1e-9 <= value <= float(bound.hi)+1e-9
    wrist_mixed = tuple(map(Interval.point, (135, 140, 390)))
    bound_mixed = prefixes.normal_projection_squared(wrist_mixed, low, high)
    for angle in range(-170,-84):
        value = (140*cos(radians(angle))-135*sin(radians(angle)))**2
        assert float(bound_mixed.lo)-1e-9 <= value <= float(bound_mixed.hi)+1e-9


def test_angular_analytical_cap_and_ideal_quantifier_scope():
    bound = prefixes.angular_annulus_bound(TIP, 118)
    assert bound["wrist_annulus_nonexcluded_cosine_band"] == ["-1", "4339/6785"]
    assert bound["continuous_unresolved_area_upper_over_pi_sr"] == "22248/6785"
    assert Q(bound["continuous_excluded_area_lower_over_pi_sr"])+Q(
        bound["continuous_unresolved_area_upper_over_pi_sr"]) == 4
    assert prefixes.angular_annulus_bound((0, 0, 0), 118)["continuous_unresolved_area_upper_over_pi_sr"] == "0"
    ideal = prefixes.strict_ideal_origin()
    assert ideal["free_prefix_full_pointing"] is True
    assert ideal["fixed_prefix_full_pointing"] is False
    assert ideal["stopped_origin_reaches_any_heading"] is False
    with pytest.raises(ValueError, match="strict|ideal"):
        prefixes.strict_ideal_origin(10)
