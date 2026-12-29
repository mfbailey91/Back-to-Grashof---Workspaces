"""The transfer enriches shared pole schedules while preserving H3 replay."""

from fractions import Fraction

from grashof_workspace.pointing_families.uru_02h.brep import arm02, tessellation


def test_grading_is_opt_in_and_materializes_canonical_segments():
    graph = arm02.build(arm02.physical_card())
    uniform = tessellation.build(graph, 1)
    graded = tessellation.build(graph, 1, grade_poles=True)
    reopened = tessellation.reopen(graph, graded)
    assert reopened["boundary_sha256"] == uniform["boundary_sha256"]
    assert reopened["metrics"]["euler"] == 2
    assert reopened["metrics"]["triangles"] > uniform["metrics"]["triangles"]
    assert reopened["metrics"]["shared_trim_segments"] > uniform["metrics"]["shared_trim_segments"]
    assert len([p for p in graded["vertex_ancestry"] if p.get("id","").startswith("pole-")]) == 2
    for key, edge in uniform["edges"].items():
        old = set(map(Fraction, edge["parameters"]))
        new = set(map(Fraction, graded["edges"][key]["parameters"]))
        assert old <= new
    assert uniform == tessellation.build(graph, 1, grade_poles=False)
