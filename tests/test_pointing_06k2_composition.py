"""Reopen numerical fields independently of stationary observations and analytical scope."""

import runpy
from pathlib import Path

from grashof_workspace.pointing_families.lwr06k import free

MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts"/"pointing_06k2_composition.py"))


def test_real_same_request_improves_under_nested_and_direct_composition():
    tip = (0, 0, 460)
    ray = (0, 7, -24)
    grades = [MODULE["call_method"](method, tip, ray, 118, 4, free.solve) for method in MODULE["METHODS"]]
    assert [row["grade"] for row in grades] == ["NO", "YES", "YES"]
    assert [row["independent_screw_readback"]["position_error_mm"] < 1e-8 for row in grades[1:]] == [True,True]
    assert grades[1]["independent_screw_readback"]["q_deg"][0] == -85
    assert grades[2]["arcs_rad"]


def test_sampling_preserves_open_geometry_and_separate_analytical_bound():
    roster = MODULE["make_roster"](4, 3, 2)
    fields, timings = MODULE["perform_samples"](roster, free.solve)
    assert len(fields["samples"]) == 12
    assert not fields["summary"]["conflicts"]
    assert not fields["named_conflicts"]
    assert fields["summary"]["nested_reference_progression"][-1]["scheduled_prefixes"] == 5
    assert fields["summary"]["nested_reference_progression"][-1]["sample_count"] == 12
    assert fields["continuous_angular_bound"]["continuous_unresolved_area_upper_over_pi_sr"] == "22248/6785"
    assert set(timings) == {*MODULE["METHODS"], "named-controls"}
    direction = next(control for control in fields["controls"]
                     if control["request"]["id"] == "remaining-prefix-uncertainty")
    assert direction["dyadic-prefix-union"]["grade"] == "OPEN"
    assert direction["direct-free-q1"]["grade"] == "NO"


def test_an_invalid_axial_replay_is_held_without_certifying_its_plot(tmp_path):
    class InvalidProof:
        @staticmethod
        def theorem_packet():
            return {"sha256": "not-admitted"}

        @staticmethod
        def reopen_theorem(_):
            raise ValueError("independent proof failure")

    theorem = MODULE["save_axial_proof"](tmp_path, InvalidProof())
    assert theorem is None
    assert (tmp_path/"axial-proof.json").exists()
    assert "independent proof failure" in (tmp_path/"axial-proof-readback.json").read_text()
    assert not (tmp_path/"axial-sweep.png").exists()
