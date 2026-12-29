import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

spec = spec_from_file_location("uru_02h2a_timings", Path(__file__).parents[1] / "scripts/uru_02h2a_timings.py")
timings = module_from_spec(spec)
sys.modules[spec.name] = timings
spec.loader.exec_module(timings)


def candidate():
    return {"case": "renamed", "level": 1, "method": "V", "variant": "cartesian",
            "directory": "results/voxel/renamed/grid", "physical_id": "physical",
            "format_sha256": {"JS": "js-wire", "OBJ": "obj-wire"}, "triangles": 12}


def test_shared_peaks_are_separate_from_fresh_process_medians():
    batch = {"cold_to_both_serialized_s": 1.5, "process_peak_rss_bytes": 20}
    saved = {"process_peak_rss_bytes": 999, "per_format": {"JS": {"serialized_bytes": 10}}}
    row = timings.frozen_columns(saved, [batch, {**batch, "process_peak_rss_bytes": 40},
                                        {**batch, "process_peak_rss_bytes": 60}])
    assert row["shared_readback_peak_rss_bytes"] == 999
    assert row["fresh_build_process_median_peak_rss_bytes"] == 40
    no_cold = timings.frozen_columns(saved, [])
    assert no_cold["cold_construction_runs"] == 0
    assert no_cold["fresh_build_process_median_peak_rss_bytes"] is None
    assert no_cold["cold_to_both_median_s"] is None
    assert no_cold["independent_readback_s"] is None


def audited(fmt, status, mesh="mesh"):
    return ({"format": fmt, "physical_id": "physical", "wire_sha256": fmt.lower() + "-wire",
             "geometry": {"checked_faces": 12, "verdict": status, "mesh_sha256": mesh,
                          "issues": [] if status == "ACCEPT" else [{"kind": "pair-budget"}]}},
            {"path": fmt + ".json", "sha256": fmt + "-record"})


def parity():
    return ({"physical_id": "physical", "file_hashes": {"JS": "js-wire", "OBJ": "obj-wire"},
             "faces": 12, "preexport_js_and_literal_obj_identical": True},
            {"path": "parity.json", "sha256": "parity-hash"})


def test_geometry_uses_matching_audit_and_coordinate_equivalence():
    row = candidate()
    direct, bounded = audited("JS", "ACCEPT"), audited("OBJ", "PARTIAL")
    assert timings.voxel_geometry(row, [direct, bounded], [])[0] == "PARTIAL"
    assert timings.voxel_geometry(row, [direct, bounded], [parity()])[0] == "ACCEPT"
    assert timings.voxel_geometry(row, [direct, audited("OBJ", "PARTIAL", "other-mesh")], [parity()])[0] == "PARTIAL"
    assert timings.voxel_geometry(row, [direct, audited("OBJ", "ACCEPT")], [])[0] == "ACCEPT"
    row["format_sha256"]["JS"] = "detached-reseal"
    assert timings.voxel_geometry(row, [direct, bounded], [parity()])[0] == "PARTIAL"


def test_known_case_label_does_not_approve_missing_audit():
    row = {**candidate(), "case": "02-typical90"}
    assert timings.voxel_geometry(row, [], [parity()])[0] == "PARTIAL"


def test_hash_mismatch_cannot_be_resealed_as_a_reference(tmp_path):
    path = tmp_path / "audit.json"
    path.write_text("{}")
    ledger = tmp_path / "SHA256SUMS"
    ledger.write_text(f"{timings.records.sha(path)}  audit.json\n")
    archive = timings.Archive(tmp_path, timings.records.sha(ledger))
    assert archive.read("audit.json") == {}
    path.write_text('{"verdict":"ACCEPT"}')
    with pytest.raises(ValueError, match="changed archived"):
        archive.read("audit.json")


def test_orientation_counterexample_binds_ancestry_and_both_wires():
    row = {**candidate(), "method": "C1"}
    ancestry = {"ownership_sha256": "owners", "source_sha256": "seeded-arrays"}
    counterexample = {
        "case": "renamed", "level": 1, "physical_id": "physical", "triangles": 12,
        "format_sha256": {"JS": "js-wire", "OBJ": "obj-wire"}, **ancestry,
        "whole_mesh_validity": "REJECT_RADIAL_ORIENTATION",
        "radial_orientation": {"status": "REJECT", "final": {
            "source": {"wrong_facing_inner": 2}, "JS": {"wrong_facing_inner": 2},
            "OBJ": {"wrong_facing_inner": 2}}},
    }
    ref = {"path": "audit.json", "sha256": "audit"}
    assert timings.c1_geometry(row, ancestry, [(counterexample, ref)]) == ("REJECT", [ref])
    with pytest.raises(ValueError, match="orientation audit differs"):
        timings.c1_geometry(row, {**ancestry, "ownership_sha256": "another"},
                            [(counterexample, ref)])
