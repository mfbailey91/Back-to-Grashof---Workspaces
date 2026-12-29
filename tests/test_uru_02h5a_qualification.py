"""Qualification requires the frozen physical controls for the candidate arm."""

import pytest

import uru_02h4_score as holdout

CONTROLS = {
    "connected": "historical-connected",
    "true-gap": "historical-true-gap",
    "5be02e6ca7cd0e27768eeac687dc5c8553f3c6ab1cfaaf4206917732b3ac1cba": "historical-false-gap",
    "3e847e9087d3445b1274e750f66a9a7f28c556fdd289165ab16728903437822b": "historical-false-gap",
}
FALSE_GAPS = tuple(key for key, family in CONTROLS.items() if family == "historical-false-gap")


def evaluation():
    area = {"compared": 20, "within_historical_limits": True}
    return {
        "unseen_lines": [{"grade": "PASS"}],
        "unseen_planes": [{"status": "ELIGIBLE", "loop_match": True}],
        "historical_lines": [{"request_id": key, "family": family, "grade": "PASS"}
                             for key, family in CONTROLS.items()],
        "historical_area_summary": area,
        "unseen_area_summary": area,
    }


@pytest.mark.parametrize("failures", [(FALSE_GAPS[0],), (FALSE_GAPS[1],), FALSE_GAPS])
def test_either_false_gap_prevents_qualification(failures):
    item = evaluation()
    for row in item["historical_lines"]:
        if row["request_id"] in failures:
            row["grade"] = "FAIL"
    result = holdout.findings(item, expected_controls=CONTROLS)
    assert result["scientific_fitness"] == "FAIL"
    assert result["historical_control_requirements"]["failed"] == sorted(failures)


@pytest.mark.parametrize("state", ["missing", "REFERENCE_OPEN", "WIRE_OPEN"])
def test_required_control_missing_or_open(state):
    item = evaluation()
    if state == "missing":
        item["historical_lines"].pop()
    else:
        item["historical_lines"][-1]["grade"] = state
    result = holdout.findings(item, expected_controls=CONTROLS)
    assert result["scientific_fitness"] == "PARTIAL"
    assert result["historical_control_requirements"]["missing" if state == "missing" else "unresolved"] == [FALSE_GAPS[-1]]


@pytest.mark.parametrize("change", ["duplicate", "substitute", "relabel"])
def test_required_controls_reject_detached_registrations(change):
    item = evaluation()
    rows = item["historical_lines"]
    if change == "duplicate":
        rows.append(dict(rows[-1]))
    elif change == "substitute":
        rows[-1]["request_id"] = "different-request"
    else:
        rows[-1]["family"] = "historical-connected"
    with pytest.raises(ValueError, match="historical line (request|family)"):
        holdout.findings(item, expected_controls=CONTROLS)


def test_complete_control_roster_and_other_arms_can_pass():
    item = evaluation()
    assert holdout.findings(item, expected_controls=CONTROLS)["scientific_fitness"] == "PASS"
    item["historical_lines"] = []
    assert holdout.findings(item, expected_controls={})["scientific_fitness"] == "PASS"


def test_detached_measurement_cannot_cover_missing_required_control():
    item = evaluation()
    item["historical_lines"].pop()
    item["historical_lines"][1]["grade"] = "FAIL"
    result = holdout.findings(item, expected_controls=CONTROLS)
    assert result["scientific_fitness"] == "FAIL"
    assert result["historical_control_requirements"]["missing"] == [FALSE_GAPS[-1]]
