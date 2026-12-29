import sys
from fractions import Fraction as Q
from importlib.util import module_from_spec, spec_from_file_location
from math import pi
from pathlib import Path

import pytest

spec = spec_from_file_location("pointing_06k1_figures", Path(__file__).parents[1]/"scripts/pointing_06k1_figures.py")
figures = module_from_spec(spec)
sys.modules[spec.name] = figures
spec.loader.exec_module(figures)


def test_equal_area_cell_centers_become_reproducible_exact_unit_requests():
    rays = list(figures.sphere_directions(12, 8))
    assert len(rays) == len(set(rays)) == 96
    assert all(sum(v*v for v in direction) == 1 for direction in rays)
    for i, direction in enumerate(rays):
        j = i//12
        assert abs(direction[2] - Q(2*j + 1 - 8, 8)) < Q(1, 10**12)


def test_sampled_open_area_does_not_disappear_or_become_exact():
    summary = figures.sampled_solid_angle(["NO", "YES", "OPEN", "YES"])
    assert summary["sample_count"] == 4
    assert summary["counts"] == {"NO": 1, "OPEN": 1, "YES": 2}
    assert summary["sampled_open_fraction"] == "1/4"
    assert summary["display_estimate_sr"]["OPEN"] == pi
    assert "Continuous angular-area certification is open" in summary["scope"]


def test_figure_roster_keeps_named_endpoints_outside_the_area_denominator():
    roster = figures.make_roster(4, 3, 6)

    def test_oracle(tip, direction, *, q1_deg, tool_mm):
        grade = "OPEN" if direction[0] >= 0 else "YES"
        return {"grade":grade, "reason":"fixture", "branches":[]}

    field = figures.sample(test_oracle, roster)
    assert len(field["named_samples"]) == len(figures.NAMED)
    assert all(item["estimates"]["sample_count"] == 12 for item in field["spheres"])
    assert len(field["section_samples"]) == len(field["section_samples"][0]) == 6
    assert all(item["unresolved_samples"] for item in field["spheres"])
    assert len(field["section_unresolved_samples"]) == 36
    assert all(it["reason"] == "fixture" for it in field["section_unresolved_samples"])


def test_invalid_oracle_grade_cannot_be_plotted_as_a_physical_decision():
    with pytest.raises(ValueError, match="unknown grounded oracle grade"):
        figures.grade_number("EMPTY")
