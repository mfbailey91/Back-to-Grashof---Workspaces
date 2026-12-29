import sys
from copy import deepcopy
from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, arm_support

spec = spec_from_file_location("uru_02h3_wires", Path(__file__).parents[1] / "scripts/uru_02h3_wires.py")
wire = module_from_spec(spec)
sys.modules[spec.name] = wire
spec.loader.exec_module(wire)


def tetra():
    return np.array(((0.1, 0.1, 0.1), (1, 0.1, 0.1), (0.1, 1, 0.1), (0.1, 0.1, 1))), np.array(
        ((0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3))
    )


def test_wire_decoder_retains_literal_decimal_coordinates(tmp_path):
    vertices, faces = tetra()
    descriptor = wire.write_wires(tmp_path, 1, vertices, faces)
    js, js_faces, js_tokens = wire.decoded(tmp_path, descriptor, "JS")
    obj, obj_faces, obj_tokens = wire.decoded(tmp_path, descriptor, "OBJ")
    assert js_tokens is js
    assert np.array_equal(js, obj)
    assert np.array_equal(js_faces, obj_faces)
    assert Fraction(obj_tokens[0][0]) != Fraction(float(js_tokens[0][0]))
    assert wire.validation.audit(js_tokens, faces, expected_shells=1).verdict == "ACCEPT"
    assert wire.validation.audit(obj_tokens, faces, expected_shells=1).verdict == "ACCEPT"
    assert wire.validation.mesh_digest(js_tokens, faces) != wire.validation.mesh_digest(obj_tokens, faces)


def test_wire_byte_change_detaches_manifest(tmp_path):
    vertices, faces = tetra()
    descriptor = wire.write_wires(tmp_path, 1, vertices, faces)
    hashes = wire.wire_hashes(tmp_path, descriptor)
    manifest = {"wire": descriptor, "format_sha256": hashes}
    wire.checked_hashes(tmp_path, manifest)
    obj = tmp_path / descriptor["obj"]
    obj.write_text(obj.read_text().replace("0.10000000149011612", "0.100000001490116120"))
    with pytest.raises(ValueError, match="changed emitted"):
        wire.checked_hashes(tmp_path, manifest)


def test_resealed_obj_decimal_perturbation_rejected_even_with_same_binary_roundtrip(tmp_path):
    vertices, faces = tetra()
    descriptor = wire.write_wires(tmp_path, 1, vertices, faces)
    obj = tmp_path / descriptor["obj"]
    obj.write_text(obj.read_text().replace("0.10000000149011612", "0.100000001490116121"))
    actual_hashes = wire.wire_hashes(tmp_path, descriptor)
    wire.checked_hashes(tmp_path, {"wire": descriptor, "format_sha256": actual_hashes})
    realized, reread, literals = wire.decoded(tmp_path, descriptor, "OBJ")
    assert np.array_equal(realized, vertices.astype("<f4"))
    with pytest.raises(ValueError, match="literal OBJ coordinate differs"):
        wire.check_legacy_mapping("OBJ", vertices, faces, realized, reread, literals)


def test_curved_boundary_seam_vertices_are_shared_and_ordered():
    graph = arm02.build(arm02.physical_card())
    profile = arm_support.bind(graph["model"]["physical"])
    supports = {s["id"]: s for s in graph["supports"]}
    ids, xyz, seams = {}, [], {}
    for edge in graph["edges"]:
        indices = []
        for t, name in enumerate(edge["vertices"]):
            if name not in ids:
                ids[name] = len(xyz)
                xyz.append(arm_support.global_point(profile, edge["curve"], t, supports))
            indices.append(ids[name])
        seams[edge["id"]] = {"parameters": ["0", "1"], "vertices": indices}
    report = wire.check_seams(graph, profile, supports, seams, np.asarray(xyz))
    assert report["edges"] == 28
    assert report["topological_vertices"] == 18
    broken = deepcopy(seams)
    broken[next(iter(seams))]["parameters"] = ["1", "0"]
    with pytest.raises(ValueError, match="canonical ordered"):
        wire.check_seams(graph, profile, supports, broken, np.asarray(xyz))


def test_ancestry_cannot_be_assigned_to_the_wrong_face_or_trim():
    candidate = {
        "vertex_ancestry": [{"kind": "graph-vertex", "id": "corner"},
                            {"kind": "trim", "edge": "joint", "parameter": "1/2"},
                            {"kind": "face", "face": "inner", "uv": [.1, .2]}],
        "edges": {"joint": {"vertices": [0, 1, 0], "parameters": ["0", "1/2", "1"]}},
        "triangle_faces": ["inner"], "triangles": [[0, 1, 2]],
        "triangle_uv": [[[0, 0], [1, 1], [.1, .2]]],
    }
    shared = {"global_vertex_ids": {"corner": 0}}
    wire.check_ancestry(candidate, shared)
    false = deepcopy(candidate)
    false["vertex_ancestry"][1]["parameter"] = "1/3"
    with pytest.raises(ValueError, match="detached shared trim"):
        wire.check_ancestry(false, shared)
    false = deepcopy(candidate)
    false["vertex_ancestry"][2]["face"] = "outer"
    with pytest.raises(ValueError, match="detached interior chart"):
        wire.check_ancestry(false, shared)


def test_oriented_plane_uses_analytic_cap_side():
    graph = arm02.build(arm02.physical_card())
    profile = arm_support.bind(graph["model"]["physical"])
    support = next(row for row in graph["supports"] if row["id"] == "low-p-p")
    vertices = [(0, 0, 0), (1, 0, 0), (0, 0, 1)]
    positive, flipped = wire.orientation(profile, {"low-p-p": support}, vertices,
                                        ((0, 1, 2), (0, 2, 1)), ("low-p-p", "low-p-p"))
    assert positive.lo > 0
    assert flipped.hi < 0


def test_geometry_budget_never_claims_exact_pair_completion():
    vertices, faces = tetra()
    report = wire.validation.audit(vertices, faces, expected_shells=1, max_candidate_pairs=0)
    assert report.verdict == "PARTIAL"
    assert report.candidate_pairs == 0
    assert report.issues[0].kind == "pair-budget"
    packet = records.sealed({"geometry": report.verdict})
    assert records.unseal(packet)["geometry"] == "PARTIAL"
