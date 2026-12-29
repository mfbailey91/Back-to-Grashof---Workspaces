"""Canonical trim ownership and materialized Arm 02 incidence."""

from copy import deepcopy
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, tessellation


@pytest.fixture(scope="module")
def baseline():
    graph = arm02.build(arm02.physical_card())
    return graph, tessellation.build(graph, 1)


def test_one_closed_source_shell_and_poles(baseline):
    graph, candidate = baseline
    result = tessellation.reopen(graph, candidate)
    assert result["metrics"]["euler"] == 2
    assert result["target_model_unit"] == "3/1000"
    assert len(result["metrics"]["triangles_by_face"]) == 12
    assert len(result["edges"]) == 28
    poles = [(i, p) for i, p in enumerate(result["vertex_ancestry"])
             if p["kind"] == "graph-vertex" and p["id"].startswith("pole-")]
    assert len(poles) == 2
    for i, pole in poles:
        assert result["vertices"][i] == (0, 0, (-1 if pole["id"].endswith("-n") else 1)*2.6)
        actual_faces = {face for face, tri in zip(result["triangle_faces"], result["triangles"], strict=True)
                        if i in tri}
        [reference] = [row for row in graph["strata"] if row["vertex"] == pole["id"]]
        assert actual_faces == set(reference["incident_faces"])


def test_refinement_selects_more_chords_without_detaching_seams(baseline):
    graph, coarse = baseline
    finer = tessellation.build(graph, 2)
    for a, b in zip(coarse["edges"].values(), finer["edges"].values(), strict=True):
        assert set(a["parameters"]) <= set(b["parameters"])
    assert Fraction(finer["target_model_unit"]) == Fraction(coarse["target_model_unit"])/4
    assert finer["metrics"]["triangles"] > coarse["metrics"]["triangles"]
    assert finer["metrics"]["euler"] == coarse["metrics"]["euler"]


@pytest.mark.parametrize("defect", ("winding", "omitted-face", "seam-junction"))
def test_resealed_mesh_cannot_change_chart_or_incidence(baseline, defect):
    graph, candidate = baseline
    mutated = deepcopy(records.unseal(candidate))
    if defect == "winding":
        mutated["triangles"][0] = mutated["triangles"][0][::-1]
        mutated["triangle_uv"][0] = mutated["triangle_uv"][0][::-1]
    elif defect == "omitted-face":
        mutated["triangle_faces"][0] = "hidden chart"
    else:
        edge = next(iter(mutated["edges"].values()))
        edge["vertices"][0] = edge["vertices"][1]
    with pytest.raises(ValueError):
        tessellation.reopen(graph, records.sealed(mutated))
