import numpy as np
import pytest
import uru_02h4_score as holdout

from grashof_workspace.pointing_families.uru_02h import transfer_area


def test_symmetric_difference_compares_two_set_widths():
    vertices = np.array(((0, .5, 0), (1, .5, 0), (1, 1.5, 0), (0, 1.5, 0)))
    segments = vertices[np.array(((0, 1), (1, 2), (2, 3), (3, 0)))]
    first = [(0.5, 1.0, [(0.0, 1.0)])]
    second = [(x, .5, [(0.0, 1.0)]) for x in (.25, .75)]
    score = transfer_area.symmetric_difference(segments, [first, second], 1., 1., open_chains=0)
    assert score["status"] == "ESTIMATE"
    assert score["model2_estimate"] == pytest.approx(1.)
    assert score["resolution_difference"] == 0.
    opened = transfer_area.symmetric_difference(segments, [first, second], 1., 1., open_chains=1)
    assert opened["status"] == "WIRE_OPEN"
    missing_area = transfer_area.symmetric_difference(segments, [first, second], None, 1., open_chains=0)
    assert missing_area["status"] == "REFERENCE_OPEN"


def test_open_and_wrong_topology_do_not_become_fidelity_approval():
    correct = {"compared": 20, "within_historical_limits": True, "maximum_relative": 0., "p95_nearest_rank": 0.}
    base = {"unseen_lines": [{"grade": "PASS"}], "unseen_planes": [{"status": "ELIGIBLE", "loop_match": True}],
            "historical_lines": [], "historical_area_summary": correct, "unseen_area_summary": correct}
    assert holdout.findings(base, expected_controls={})["scientific_fitness"] == "PASS"
    open_plane = {**base, "unseen_planes": [{"status": "REFERENCE_OPEN", "loop_match": None}]}
    assert holdout.findings(open_plane, expected_controls={})["scientific_fitness"] == "PARTIAL"
    mismatch = {**base, "unseen_planes": [{"status": "ELIGIBLE", "loop_match": False}]}
    assert holdout.findings(mismatch, expected_controls={})["scientific_fitness"] == "FAIL"
