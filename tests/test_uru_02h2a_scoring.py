from fractions import Fraction as Q
from itertools import product

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02g2.triangles import TriangleMesh, obj_mesh, vector
from grashof_workspace.pointing_families.uru_02h import comparison
from grashof_workspace.pointing_families.uru_02h.brep import arm02, symbolic


def reference(*, touches=(), isolated=(), endpoints=(), probes=()):
    return {
        "start": ["0", "0", "0"], "finish": ["1", "0", "0"],
        "status": "ACCEPT", "probes": list(probes), "brackets": [],
        "two_yes_tangencies": list(touches), "contacts": list(isolated),
        "endpoint_contacts": list(endpoints),
    }


def observation(*, touches=(), isolated=(), endpoints=(), probes=(), status="OK"):
    return {
        "crossings": [], "contacts": list(isolated),
        "two_yes_tangencies": list(touches), "endpoint_hits": list(endpoints),
        "samples": list(probes), "status": status, "coplanar_candidates": 0,
    }


@pytest.mark.parametrize(("touches", "isolated", "status", "grade", "missed", "extra"), [
    (("1/5",), (), "OK", "PASS", 0, 0),
    ((), (), "OK", "FAIL", 1, 0),
    (("3/10",), (), "OK", "FAIL", 1, 1),
    (("1/5", "1/5"), (), "OK", "FAIL", 0, 1),
    ((), ("1/5",), "OK", "FAIL", 1, 1),
    ((), (), "OPEN", "WIRE_OPEN", 1, 0),
])
def test_internal_touch_scoring_is_independent_of_positive_length_membership(
    touches, isolated, status, grade, missed, extra,
):
    ref = reference(touches=(("1/5", "1/5"),), probes=(("1/5", "YES"), ("1/2", "YES")))
    wire = observation(touches=touches, isolated=isolated, probes=(("1/2", "YES"),), status=status)
    result = comparison.line_grade(ref, wire, Q(3))
    assert result["incidence_grade"] == grade
    assert result["membership_grade"] == ("WIRE_OPEN" if status == "OPEN" else "PASS")
    assert result["missed_contacts"] == missed
    assert result["extra_contacts"] == extra


def test_obj_point_uses_its_literal_decimal_coordinate(tmp_path):
    path = tmp_path / "point.obj"
    path.write_text("g FL\nv 0.1 0.1 0\np 1\n")
    mesh = obj_mesh(path, "FL")
    ref = reference(isolated=(("1/10", "1/10"),))
    ref["start"][1] = ref["finish"][1] = "1/10"
    wire = comparison.observe_line(None, mesh, ref)
    assert wire["contacts"] == ["1/10"]
    assert comparison.line_grade(ref, wire, Q(3))["incidence_grade"] == "PASS"
    path.write_text("g FL\nv 0.1 0.1 0\np 1\np 1\n")
    duplicate = comparison.observe_line(None, obj_mesh(path, "FL"), ref)
    assert duplicate["contacts"] == ["1/10", "1/10"]
    assert comparison.line_grade(ref, duplicate, Q(3))["extra_contacts"] == 1


def test_signed_symbolic_touches_are_scored_separately_and_reverse_exactly():
    graph = arm02.build(arm02.physical_card())
    for sy, sz in product((-1, 1), repeat=2):
        parameters = []
        for start, finish in ((0, "3/10"), ("3/10", 0)):
            packet = symbolic.circle_tangent(graph, start, finish, y_sign=sy, z_sign=sz)
            ref = comparison.symbolic_tangent_line(graph, packet)
            assert ref["span_count"] == 1
            assert not ref["brackets"] and not ref["contacts"]
            lo, hi = map(Q, ref["two_yes_tangencies"][0])
            parameters.append((lo, hi))
            probes = ((t, g) for t, g in ref["probes"])
            hit = observation(touches=(str((lo + hi) / 2),), probes=probes)
            assert comparison.line_grade(ref, hit, 3)["incidence_grade"] == "PASS"
            absent = observation(probes=ref["probes"])
            grade = comparison.line_grade(ref, absent, 3)
            assert (grade["membership_grade"], grade["incidence_grade"]) == ("PASS", "FAIL")
        assert parameters[1] == (1 - parameters[0][1], 1 - parameters[0][0])


def test_exact_reference_open_never_turns_into_a_contact_verdict():
    ref = reference(touches=(("1/5", "1/5"),))
    ref["status"] = "PARTIAL"
    grades = comparison.line_grade(ref, observation(touches=("1/5",)), 3)
    assert (grades["membership_grade"], grades["incidence_grade"]) == ("REFERENCE_OPEN", "REFERENCE_OPEN")


def test_actual_wire_distinguishes_material_and_cavity_vertex_contacts():
    inner = np.array(((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)), dtype=float)
    faces = np.array(((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)), dtype=int)
    no_points = np.empty((0, 3))
    cut = (vector((-1, 1, -1)), vector((1, -1, 1)))

    solid = TriangleMesh(inner, faces, no_points)
    seen = solid.edge(*cut, (), contact_kinds=True)
    assert seen["boundary_status"] == "OK"
    assert seen["contacts"] == ["1/2"] and seen["two_yes_tangencies"] == []

    outside = 16 * inner - 4
    cavity = TriangleMesh(np.vstack([outside, inner]), np.vstack([faces, faces[:, ::-1] + 4]), no_points)
    seen = cavity.edge(*cut, (), contact_kinds=True)
    assert seen["boundary_status"] == "OK"
    assert seen["contacts"] == [] and seen["two_yes_tangencies"] == ["1/2"]
