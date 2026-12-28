from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh, audit
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g_atlas.mesh_checks import vertex_links
from grashof_workspace.pointing_families.uru_02g2.sections import assets
from grashof_workspace.pointing_families.uru_02g3 import rear_seam


PROFILE = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])
POSITIVE = (("-62499/62500", "3/125000", "158337/100000"),
            ("-62499/62500", "3/125000", "104169/62500"), ("0", "1/4", "1/2", "1"))
NEGATIVE = (("-62499/62500", "3/125000", "-52083/31250"),
            ("-62499/62500", "3/125000", "-791661/500000"), ("0", "1/2", "3/4", "1"))


@pytest.fixture(scope="module")
def wires(tmp_path_factory):
    directory = tmp_path_factory.mktemp("rear-seam")
    mesh = rear_seam.build(PROFILE, 3)
    item = assets.candidate(directory, "02-typical90", "FL", 3, mesh)
    return rear_seam.open_wires(directory / item["mesh"], directory / item["obj"], item["key"])


@pytest.mark.parametrize("edge", [POSITIVE, NEGATIVE])
def test_both_serializations_recover_ordered_crossings(edge, wires):
    readback = rear_seam.check_edge(PROFILE, *edge, wires)
    assert readback["physical_rear_interval"]["kind"] == "TWO_CROSSINGS"
    assert sum(row["full"] == "YES" for row in readback["physical_probes"]) == 1
    for observed in readback["wire"].values():
        assert observed["status"] == "OK"
        assert observed["probe_match"]
        assert observed["endpoint_check"]["pass"]
        assert len(observed["crossings"]) == 2
        assert not observed["contacts"]


def test_reflection_and_edge_reversal_preserve_boundary_semantics(wires):
    start, end, probes = POSITIVE
    reflected = lambda p: (Q(p[0]), -Q(p[1]), Q(p[2]))
    result = rear_seam.check_edge(PROFILE, reflected(end), reflected(start),
                                 tuple(1 - Q(t) for t in reversed(probes)), wires)
    assert [p["full"] for p in result["physical_probes"]] == ["NO", "NO", "YES", "NO"]
    assert all(o["probe_match"] and o["endpoint_check"]["pass"] for o in result["wire"].values())


def test_physical_tangency_keep_zero_dimensional_contact_and_exterior():
    interval = rear_seam.rear_interval(PROFILE, (-1, 0, Q(3, 2)), (-1, 0, Q(17, 10)))
    assert interval == {"kind": "CONTACT", "dimension": 0, "discriminant": "0", "sign": 1,
                        "roots": [["1/2", "1/2"]]}
    x = Q(-100001, 100000)
    assert rear_seam.rear_interval(PROFILE, (x, 0, Q(3, 2)), (x, 0, Q(17, 10)))["kind"] == "EMPTY"


def test_physical_rear_interval_rescales_with_model_units():
    start, end, _ = POSITIVE
    old = rear_seam.rear_interval(PROFILE, start, end)
    for unit in (Q(1, 1000), Q(1000)):
        profile = make_profile([unit * Q(length) for length in PROFILE["abc"]], CLASSES["typical90"])
        a = tuple(unit * Q(value) for value in start)
        b = tuple(unit * Q(value) for value in end)
        scaled = rear_seam.rear_interval(profile, a, b)
        assert scaled["kind"] == old["kind"]
        for baseline, current in zip(old["roots"], scaled["roots"], strict=True):
            assert max(Q(baseline[0]), Q(current[0])) <= min(Q(baseline[1]), Q(current[1]))


def test_serialized_candidate_keeps_closed_oriented_shell(wires):
    mesh = wires["JS"]
    candidate = Mesh(mesh.xyz, mesh.faces, mesh.points)
    report = audit(candidate)
    assert len(report["components"]) == 1
    shell = report["components"][0]
    assert shell["euler"] == 2 and shell["winding"] == "outward"
    assert not any(shell[name] for name in ("boundary_edges", "nonmanifold_edges",
                                           "inconsistent_edges", "degenerate_faces"))
    assert vertex_links(candidate) == []
    assert np.isfinite(report["signed_volume_estimate"])
