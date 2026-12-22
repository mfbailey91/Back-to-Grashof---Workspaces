from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02d.evidence import (
    PointRequest,
    evaluate_position,
    pointing_state,
    validate_witness,
)
from grashof_workspace.pointing_families.uru_02d.mesh_audit import Surface, score


def test_request_identity_binds_lifts_provenance_and_effective_grid() -> None:
    q = PointRequest("W", (1, 1, 0.25), (None,) * 5, (1.5, 0, 0))
    for change in (
        {"stops_deg": ((360, 720), None, None, None, None)},
        {"provenance": "derived-section", "expression": "r*cos(theta)"},
        {"effective_grid": 40},
        {"budget": 128},
    ):
        assert replace(q, **change).request_id != q.request_id
    assert PointRequest.from_record(q.record()) == q
    with pytest.raises(ValueError, match="identity"):
        PointRequest.from_record({**q.record(), "target": [1, 0, 0]})


@pytest.mark.parametrize(
    "position,heading,excluded,covered,sampled,expected",
    [
        ("YES", "YES", False, False, True, ("YES", "UNKNOWN", "POSSIBLE")),
        ("YES", "YES", True, False, True, ("YES", "PARTIAL", "EXCLUDED")),
        ("UNKNOWN", "NO", False, False, True, ("UNKNOWN", "UNKNOWN", "EXCLUDED")),
        ("NO", "YES", False, False, False, ("CONFLICT", "CONFLICT", "QUARANTINED")),
        ("UNKNOWN", "YES", False, True, False, ("YES", "FULL", "CONFIRMED")),
    ],
)
def test_evidence_precedence(position, heading, excluded, covered, sampled, expected):
    state = pointing_state(position, heading, full_excluded=excluded, coverage_proved=covered,
                           finite_mask=sampled)
    assert (state.position, state.pointing, state.full_layer) == expected


def test_frozen_position_and_two_fk_routes() -> None:
    q = PointRequest("W", (1, 1, 0.25), ((0, 0),) * 5, (2.25, 0, 0))
    witness = validate_witness(q, (0, 0, 0, 0, 0))
    assert witness is not None
    assert evaluate_position(q)["decision"] == "YES"
    assert validate_witness(q, (0.01, 0, 0, 0, 0)) is None
    assert evaluate_position(replace(q, target=(3, 0, 0)))["decision"] == "NO"


def test_serialized_tetra_audit_distinguishes_boundary_and_open_surface(tmp_path: Path):
    obj = tmp_path / "tetra.obj"
    obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\n"
                   "f 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n")
    tetra = Surface.load(obj)
    assert tetra.defects.open_edges == 0
    assert tetra.parity((0.1, 0.1, 0.1)) == "IN"
    assert tetra.parity((0, 0, 0)) == "AMBIGUOUS"
    assert tetra.parity((2, 2, 2)) == "OUT"
    assert tetra.area_samples(10, 20).shape == (10, 3)
    assert np.array_equal(tetra.area_samples(10, 20), tetra.area_samples(10, 20))
    assert score([("YES", "OUT"), ("NO", "IN"), ("NO", "OPEN"),
                  ("UNKNOWN", "IN")]) == {
        "queries": 4, "false_inclusion": 1, "missed_reach": 1,
        "reference_unknown": 1, "method_open": 1, "membership_ambiguous": 0,
        "conservative_errors": 3,
    }
    obj.write_text(obj.read_text().removesuffix("f 2 3 4\n"))
    assert Surface.load(obj).parity((0.1, 0.1, 0.1)) == "AMBIGUOUS"
