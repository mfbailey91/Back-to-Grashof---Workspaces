"""Check analytic closed sets and independent primitive incidence readback."""

from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import incidence, primitives


@pytest.mark.parametrize(("kind", "parameters", "euler", "vertices", "edges", "faces"), [
    ("sphere", {"radius": "5/4"}, [2], 0, 0, 1),
    ("shell", {"inner_radius": "1/4", "outer_radius": "5/4"}, [2, 2], 0, 0, 2),
    ("clipped-sphere", {"radius": "5/4", "height": "3/4"}, [2], 1, 1, 2),
    ("ring-torus", {"major_radius": "2", "minor_radius": "1/2"}, [0], 1, 2, 1),
    ("empty", {}, [], 0, 0, 0),
    ("point-contact", {"point": ("1/2", 0, -1)}, [], 0, 0, 0),
])
def test_primitive_reader_reopens_emitted_geometry(kind, parameters, euler, vertices, edges, faces):
    packet = records.sealed(primitives.build(kind, **parameters))
    graph = records.unseal(packet)
    receipt = primitives.reopen(graph)
    assert receipt["status"] == "ACCEPT"
    assert [shell["euler"] for shell in receipt["incidence"]["shells"]] == euler
    assert (len(graph["vertices"]), len(graph["edges"]), len(graph["faces"])) == (vertices, edges, faces)
    assert [stratum["dimension"] for stratum in graph["strata"]] == ([0] if kind == "point-contact" else [])
    assert len(receipt["geometry"]["side_probes"]) == faces
    if kind == "shell":
        assert {face["orientation"] for face in graph["faces"]} == {1, -1}
        assert sorted(shell["depth"] for shell in graph["shells"]) == [0, 1]


def test_shared_trim_and_periodic_square_have_global_opposing_uses():
    cap = primitives.build("clipped-sphere", radius="5/4", height="3/4")
    assert [face["loops"][0][0]["direction"] for face in cap["faces"]] == [-1, 1]
    assert primitives.edge_point(cap, "trim-circle", "1/4") == (0.0, 1.0, 0.75)
    torus = primitives.build("ring-torus", major_radius=2, minor_radius="1/2")
    use = torus["faces"][0]["loops"][0]
    assert [coedge["direction"] for coedge in use] == [1, 1, -1, -1]
    assert use[0]["edge"] == use[2]["edge"] and use[1]["edge"] == use[3]["edge"]
    assert len(incidence.verify(torus)["shells"][0]["links"]) == 1
    for edge in ("major-seam", "minor-seam"):
        assert primitives.edge_point(torus, edge, "0") == primitives.edge_point(torus, edge, "1")


@pytest.mark.parametrize("fault", ("flipped-coedge", "pcurve", "removed-trim", "faked-pole", "hidden-face", "frame"))
def test_resealed_primitive_mutation_rejected(fault):
    graph = primitives.build("clipped-sphere", radius="5/4", height="3/4")
    if fault == "flipped-coedge":
        graph["faces"][0]["loops"][0][0]["direction"] = 1
    elif fault == "pcurve":
        graph["faces"][0]["loops"][0][0]["pcurve"]["radius_squared"] = "2"
    elif fault == "removed-trim":
        graph["edges"].clear()
    elif fault == "faked-pole":
        graph["vertices"][0]["point"][0] = "2"
    elif fault == "hidden-face":
        graph["faces"].append({**graph["faces"][0], "id": "hidden"})
    else:
        graph["model"]["frame"] = "different"
    with pytest.raises(ValueError):
        primitives.reopen(records.unseal(records.sealed(graph)))


def test_open_incidence_is_explicit_and_keeps_boundary_link():
    graph = deepcopy(primitives.build("clipped-sphere", radius="5/4", height="3/4"))
    graph["faces"].pop()
    shell = graph["shells"][0]
    shell["faces"].pop()
    shell.update(closure="OPEN", open_edges=["trim-circle"], euler=1)
    graph["unresolved"].append({"reason": "planar closure omitted in negative control"})
    receipt = incidence.verify(graph)
    assert receipt["status"] == "PARTIAL"
    assert receipt["shells"][0]["links"][0]["kind"] == "PATH"
    with pytest.raises(ValueError):
        primitives.reopen(graph)


def test_primitive_cards_require_a_real_trim_and_ring_torus():
    for kind, parameters in (
        ("sphere", {"radius": 0}),
        ("shell", {"inner_radius": 1, "outer_radius": 1}),
        ("clipped-sphere", {"radius": 1, "height": -1}),
        ("ring-torus", {"major_radius": 1, "minor_radius": 1}),
        ("point-contact", {"point": (1, 2)}),
        ("point-contact", {"point": "123"}),
        ("ring-torus", {"ordered_lengths": "421"}),
    ):
        with pytest.raises(ValueError):
            primitives.build(kind, **parameters)


def test_periodic_edges_with_a_pinched_link_fail_even_at_correct_euler():
    graph = primitives.build("ring-torus", ordered_lengths=(4, 2, 1))
    assert graph["model"]["parameters"] == {
        "major_radius": "4", "minor_radius": "1", "ordered_lengths": ["4", "2", "1"]}
    assert primitives.reopen(graph)["incidence"]["shells"][0]["euler"] == 0
    loop, = graph["faces"][0]["loops"]
    loop[1], loop[2] = loop[2], loop[1]
    with pytest.raises(ValueError, match="disconnected link"):
        incidence.verify(graph)


def test_scientific_field_names_and_legal_side_are_strict():
    baseline = primitives.build("sphere", radius=2)
    for change in ({"allowed_side": "positive"}, {"estimated": False}):
        graph = deepcopy(baseline)
        graph["faces"][0].update(change)
        with pytest.raises(ValueError):
            primitives.reopen(graph)
