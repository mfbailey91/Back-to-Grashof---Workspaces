from fractions import Fraction as Q

import numpy as np
import pytest
import uru_02h3_compare as compare

from grashof_workspace.pointing_families.uru_02g2.triangles import TriangleMesh, obj_mesh
from grashof_workspace.pointing_families.uru_02h.brep import arm02


def wire(crossings=(), touches=(), points=(), probes=(), status="OK", endpoints=()):
    return {"crossings": crossings, "contacts": points, "endpoint_hits": endpoints,
            "two_yes_tangencies": touches, "boundary_status": status,
            "status": status, "samples": probes, "coplanar_candidates": 0}


def test_wire_spans_keep_internal_touch_and_do_not_invent_gap():
    observed = compare.interval_diagnostic(wire(touches=("1/2",), probes=(("0", "YES"), ("1", "YES"))), 3)
    assert observed["status"] == "OBSERVED" and observed["spans"] == [["0", "1"]]
    assert observed["internal_touches"] == ("1/2",)
    assert observed["interior_gaps"] == []


def test_splits_need_boundary_completeness_and_consistent_membership():
    options = {"crossings": ("1/10", "1/5"), "probes": (("0", "YES"), ("1", "YES"))}
    gap = compare.interval_diagnostic(wire(**options), .5)
    assert gap["spans"] == [["0", "1/10"], ["1/5", "1"]]
    assert gap["interior_gaps"] == ["1/10"]
    assert gap["gap_width_model_unit_estimates"] == [0.05]
    assert compare.interval_diagnostic(wire(status="OPEN", **options), .5)["status"] == "OPEN"
    options["probes"] = (("0", "YES"), ("3/20", "YES"))
    assert compare.interval_diagnostic(wire(**options), .5)["status"] == "OPEN"


def test_endpoint_only_hit_stays_separate_from_positive_length_intervals():
    result = compare.interval_diagnostic(wire(endpoints=("1",), probes=(("0", "NO"),)), 1)
    assert result["spans"] == []
    assert result["endpoint_neighbor_grades"] == ["NO", "NO"]
    assert result["endpoint_point_grades"] == ["NO", "YES"]


def test_pole_plane_uses_literal_obj_tokens_and_binary64_separately(tmp_path):
    path = tmp_path/"pole.obj"
    path.write_text("g FL\nv 0 0 -2.6\nv 1 0 2.6\nv 0 1 2.6\nf 1 2 3\n")
    literal = obj_mesh(path, "FL")
    source = TriangleMesh(literal.xyz, literal.faces, np.empty((0, 3)))
    assert [x["relationship"] for x in compare.axial_pole_bounds(literal)] == ["EXACT", "EXACT"]
    assert [x["relationship"] for x in compare.axial_pole_bounds(source)] == ["BEYOND_PLANE", "BEYOND_PLANE"]


@pytest.mark.parametrize(("x", "expected", "gap"), [("-99/100", 2, True), ("-3927/4000", 1, False),
                                                   ("-9817693/10000000", 1, False)])
def test_brep_closed_gaps_and_false_gaps_keep_their_separate_claims(x, expected, gap):
    graph = arm02.build(arm02.physical_card())
    spec = {"direction": [[x, "0", "8/5"], [x, "3/10", "8/5"]], "tag": "test"}
    solved = compare.analytical_line(graph, spec)
    assert solved["span_count"] == expected
    assert bool(solved["gap_parameter_enclosures"]) == gap
    if gap:
        lo, hi = map(Q, solved["gap_parameter_enclosures"][0])
        assert 0 < lo <= hi < 1
