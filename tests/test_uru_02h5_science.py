"""Binding regressions for separate analytical and presentation evidence."""

from copy import deepcopy
from fractions import Fraction as Q

import pytest
from uru_02h5_science import named_sections, point_row, verify_download

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h import point as reader
from grashof_workspace.pointing_families.uru_02h.brep import arm02, arm_support


@pytest.fixture
def control():
    physical = arm02.physical_card("06-typical90")
    case = "06-typical90"
    profile = arm_support.bind(physical)
    row = point_row(case, physical)
    xyz = ["3000001/1000000", "0", "0"]
    _, _, features, clearance = reader._meridian(profile, tuple(map(Q, xyz)))
    point = {
        "schema":reader.SCHEMA, "case":case, "physical_id":profile.identity, "physical":physical, "tip":xyz,
        "task":"full-pointing", "frame":"shoulder-xyz", "units":"model", "reach":"NO", "full_pointing":"NO",
        "status":"COMPLETE", "active_features":features, "clearance":clearance,
        "authority":{"reach":"typical90-closed-cap-and-meridian.v1",
                     "full_pointing":"typical90-closed-radial-angular.v1", "missing_heading":None},
        "full_certificate":None, "missing_heading":None, "position_witness":None,
    }
    graph = arm02.build(physical)
    planes = named_sections(graph, profile)
    section = next(p for p in planes if p["id"] == "equator")
    science = {"cases":{case:{"pointRow":row, "sections":planes,
                              "boundary":{"graph_sha256":records.digest(graph)}}},
               "provenance":{"02H.4":{"members":{"handoff.json":"a"*64}}}}
    analysis = {
        "schema":"uru.02h5.inspection.v1", "point":point,
        "selection":{"case":case, "physical_id":profile.identity, "section_id":"equator",
                     "section_sha256":section["proof_sha256"], "mesh_sha256":None, "method":"analytical",
                     "variant":None, "level":None, "layer":"both", "format":None},
        "presentation":{"plane":"XY", "offset":"0"},
    }
    catalog = {"schema":"uru.02h5.research-comparisons.v1", "parent_handoff_sha256":"a"*64,
               "rows":{case:{"B":{"3":{"variant":"B-rep", "level":3, "physical_id":profile.identity,
                                      "formats":{"JS":{"wire_sha256":"b"*64}, "OBJ":{"wire_sha256":"c"*64}}}}}}}
    return science, analysis, catalog


def test_analytical_readback_reconstructs_named_exact_section(control):
    science, report, _ = control
    verified = verify_download(report, science)
    assert verified["scientific_readback"]["tip"] == ["3000001/1000000", "0", "0"]
    assert verified["section_sha256"] == report["selection"]["section_sha256"]
    assert verified["section_status"] == "ACCEPT"
    assert verified["presentation_authority"] == "display only"


def test_custom_plane_gets_a_separate_held_readback(control):
    science, report, _ = control
    report["selection"].update(section_id=None, section_sha256=None)
    report["presentation"].update(plane="YZ", offset="1/3")
    verified = verify_download(report, science)
    assert verified["section_status"] == "PARTIAL"
    assert verified["section_unresolved"]


@pytest.mark.parametrize(("field", "change"), [
    ("point", {"reach":"YES"}),
    ("selection", {"section_sha256":"0"*64}),
    ("presentation", {"offset":"1/3"}),
    ("selection", {"mesh_sha256":"f"*64}),
])
def test_forged_binding_rejected(control, field, change):
    science, report, _ = control
    report[field].update(change)
    with pytest.raises(ValueError):
        verify_download(report, science)


def test_literal_obj_hash_follows_actual_format_and_parent(control):
    science, report, catalog = control
    selected = report["selection"]
    selected.update(method="B", level=3, variant="B-rep", format="OBJ", mesh_sha256="c"*64)
    assert verify_download(report, science, catalog)["mesh_sha256"] == "c"*64
    forged = deepcopy(report)
    forged["selection"]["mesh_sha256"] = "b"*64
    with pytest.raises(ValueError, match="wire identity"):
        verify_download(forged, science, catalog)
    catalog["parent_handoff_sha256"] = "e"*64
    with pytest.raises(ValueError, match="handoff"):
        verify_download(report, science, catalog)


@pytest.fixture
def failure_control(control):
    science, report, catalog = control
    chosen = report["selection"]
    chosen.update(method="B", level=3, variant="B-rep", format="JS", mesh_sha256="b"*64,
                  source_stage="02H.4", candidate="B-06-typical90-L3")
    catalog["rows"][chosen["case"]]["B"]["3"].update(source_stage="02H.4", candidate=chosen["candidate"])
    archived_request, current_request = "d"*64, "e"*64
    observation = {key:chosen[key] for key in ("source_stage", "physical_id", "candidate", "method",
                                                "variant", "level", "format")}
    observation.update(request_id=current_request, wire_sha256=chosen["mesh_sha256"], grade="FAIL")
    archived = dict(observation, source_stage="02H.3", request_id=archived_request, grade="PASS")
    science["failures"] = {"onset":[{
        "id":"test-line", "physical_id":chosen["physical_id"], "request_id":archived_request,
        "current_request_id":current_request, "current_observations":[observation],
        "historical_observations":[archived],
    }]}
    report["schema"] = "uru.02h5.inspection.v2"
    report["presentation"]["failure_id"] = "test-line"
    report["failure_inspection"] = {
        "id":"test-line", "physical_id":chosen["physical_id"], "request_id":archived_request,
        "current_request_id":current_request, "status":"MATCHED", "observation":dict(observation),
    }
    return science, report, catalog


def test_failure_inspection_reopens_actual_wire_request_and_stage(failure_control):
    science, report, catalog = failure_control
    verified = verify_download(report, science, catalog)
    assert verified["source_stage"] == "02H.4"
    assert verified["failure_inspection"] == report["failure_inspection"]
    assert verified["failure_inspection"]["observation"]["grade"] == "FAIL"


@pytest.mark.parametrize("change", [
    {"source_stage":"02H.3"}, {"request_id":"d"*64}, {"physical_id":"1"*64},
    {"candidate":"B-L3"}, {"variant":"RL"}, {"format":"OBJ"}, {"level":2},
    {"wire_sha256":"a"*64}, {"grade":"PASS"},
])
def test_failure_inspection_rejects_mutated_identity_or_grade(failure_control, change):
    science, report, catalog = failure_control
    report["failure_inspection"]["observation"].update(change)
    with pytest.raises(ValueError, match="failure observation"):
        verify_download(report, science, catalog)


def test_missing_current_wire_cannot_borrow_archived_grade(failure_control):
    science, report, catalog = failure_control
    science["failures"]["onset"][0]["current_observations"][0]["wire_sha256"] = "a"*64
    with pytest.raises(ValueError, match="failure observation"):
        verify_download(report, science, catalog)
    report["failure_inspection"].update(status="UNAVAILABLE", observation=None)
    assert verify_download(report, science, catalog)["failure_inspection"]["status"] == "UNAVAILABLE"


@pytest.mark.parametrize("change", [{"source_stage":"02H.3"}, {"candidate":"B-L3"}])
def test_current_numerical_export_rejects_changed_source_candidate(failure_control, change):
    science, report, catalog = failure_control
    report["selection"].update(change)
    with pytest.raises(ValueError, match="source stage or candidate"):
        verify_download(report, science, catalog)
