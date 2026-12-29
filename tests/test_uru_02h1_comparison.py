"""Matched scoring controls for local widths, both types of contact and incomplete evidence."""

from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g5 import surface_controls
from grashof_workspace.pointing_families.uru_02h import comparison

ARM = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])


def _observation(crossings=(), contacts=(), ends=(), probes=(), status="OK"):
    return {
        "crossings": list(crossings), "contacts": list(contacts), "endpoint_hits": list(ends),
        "samples": [list(p) for p in probes], "coplanar_candidates": 0, "status": status,
    }


def _ref(crossings=(), contacts=(), touches=(), probes=(), status="ACCEPT"):
    return {
        "start": ["0", "0", "0"], "finish": ["1", "0", "0"],
        "brackets": [list(p) for p in crossings], "contacts": [list(p) for p in contacts],
        "endpoint_contacts": list(touches), "probes": [list(p) for p in probes], "status": status,
    }


def test_end_cell_can_veto_common_width_that_legacy_accepts():
    roots = (("1/10000", "1/10000"), ("1/2", "1/2"))
    wire = _observation(("3/20000", "1/2"))
    common = comparison.line_grade(_ref(roots), wire, Q(3))
    legacy = comparison.line_grade(_ref(roots), wire, Q(3), include_end_cells=False)
    assert common["local_width_parameter"] == "1/10000"
    assert common["absolute_pass"] and not common["local_pass"] and common["grade"] == "FAIL"
    assert legacy["grade"] == "PASS"
    historical = surface_controls.Cut(
        "registered", "two-roots-near-end", (Q(0),)*3, (Q(1), Q(0), Q(0)), {},
        tuple(tuple(map(Q, bracket)) for bracket in roots),
    )
    assert surface_controls.grade(historical, wire, Q(3))["pass"]


def test_closed_request_endpoint_and_interior_isolated_contact_are_retained():
    ref = _ref(contacts=(("1/4", "1/4"),), touches=("0",))
    assert comparison.line_grade(ref, _observation(contacts=["1/4"], ends=["0"]), Q(3))["grade"] == "PASS"
    result = comparison.line_grade(ref, _observation(ends=["0"]), Q(3))
    assert result["grade"] == "FAIL" and result["missed_contacts"] == 1


@pytest.mark.parametrize("start,end,spans,contacts,touches", (
    (("13/5", 0, 0), ("27/10", 0, 0), 0, 1, ["0"]),
    (("13/5", 0, 0), ("5/2", 0, 0), 1, 0, ["0"]),
    ((-1, 0, "8/5"), (-1, "3/10", "8/5"), 1, 1, ["0"]),
))
def test_independent_cut_preserves_strata(start, end, spans, contacts, touches):
    reference = comparison.exact_line(ARM, start, end)
    assert reference["span_count"] == spans
    assert len(reference["contacts"]) == contacts
    assert reference["endpoint_contacts"] == touches


def test_open_analytical_or_wire_never_promotes():
    ref = _ref(probes=(("1/2", "YES"),), status="PARTIAL")
    assert comparison.line_grade(ref, _observation(probes=(("1/2", "YES"),)), Q(3))["grade"] == "REFERENCE_OPEN"
    result = comparison.line_grade(_ref(), _observation(status="OPEN"), Q(3))
    assert result["grade"] == "WIRE_OPEN"


def test_area_threshold_keeps_nearest_rank_and_signed_bias():
    expected = {"area_model2": 1.0, "status": "MEASURED"}
    high = comparison.area_grade(1.019, expected, Q(3))
    low = comparison.area_grade(.994, expected, Q(3))
    rows = [high, low, *[comparison.area_grade(1.0, expected, Q(3)) for _ in range(18)]]
    metrics = comparison.area_summary(rows)
    assert high["signed_error_model2"] > 0 > low["signed_error_model2"]
    assert metrics["compared"] == 20
    assert metrics["maximum_relative"] < .02
    assert metrics["p95_nearest_rank"] > .005
    assert not metrics["within_historical_limits"]
