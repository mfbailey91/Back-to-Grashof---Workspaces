from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SF4_RESULTS = ROOT / "results" / "spatial_fourbar" / "sf4"


def _reject_nonfinite(value: str) -> None:
    raise ValueError(f"non-finite JSON constant: {value}")


def _load_strict(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(), parse_constant=_reject_nonfinite)
    assert isinstance(payload, dict)
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _aggregate(paths: list[Path]) -> str:
    lines = []
    for path in sorted(paths):
        relative = path.relative_to(ROOT).as_posix()
        lines.append(f"{_sha256(path)}  {relative}\n")
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def test_sf4_scope_and_identity_are_standalone() -> None:
    baseline = _load_strict(SF4_RESULTS / "baseline.json")
    assert baseline["identity"]["branch"] == "research/spatial-fourbar-family-solvers"
    assert baseline["identity"]["base_commit"] == (
        "b164dca9ab7687949eb4853943f681361a956f59"
    )
    assert baseline["scope"] == {
        "provenance": "mechanism_explorer_only",
        "accepted_for_reconstruction": False,
        "historical_h12_h13_mutated": False,
    }


def test_sf4_config_is_strict_and_keeps_reconstruction_out_of_scope() -> None:
    config = _load_strict(ROOT / "configs" / "sf4" / "solver_v1.json")
    assert config["schema_version"] == "sf4_solver_config_v1"
    assert config["scope"]["provenance"] == "mechanism_explorer_only"
    assert config["scope"]["accepted_for_reconstruction"] is False
    assert config["resources"]["checkpoint_each_case"] is True


def test_family_matrix_has_six_families_and_twelve_scoped_axis_records() -> None:
    status = _load_strict(SF4_RESULTS / "family_status.json")
    assert status["program_status"] == "PARTIAL_WITH_BLOCKERS"
    assert status["task_status"]["SF4-03"] == "ACCEPTED"
    assert status["task_status"]["SF4-04"] == "BLOCKED_AFTER_DOCUMENTED_RECOVERY"
    rows = status["families"]
    assert {row["family"] for row in rows} == {
        "UUUR",
        "UURU",
        "URUU",
        "USRR",
        "URSR",
        "URRS",
    }
    assert len(rows) == 6
    assert sum(len(row["axes"]) for row in rows) == 12
    for row in rows:
        assert [axis["axis"] for axis in row["axes"]] == ["a", "b"]
        assert all(axis["attempted"] == 2 for axis in row["axes"])
        assert all(axis["local_driveable_true"] == 2 for axis in row["axes"])
        assert all(axis["certified_behavior"] == 0 for axis in row["axes"])
        assert row["continuation_resolved"] == 2
        assert row["continuation_attempted"] == 2
        assert row["continuation_deep_control_passed"] is True
        assert row["heldout_attempted"] == 0
        assert row["heldout_resolved"] == 0
        assert row["heldout_release_denominator"] == 64
        assert row["globally_certified_specimens"] == 4
        assert row["global_unresolved_specimens"] == 12
    contract = status["heldout_contract"]
    assert contract["frozen"] is True
    assert contract["manifest_path"] == "configs/sf4/corpus_v1/heldout_manifest.json"
    assert len(contract["manifest_file_sha256"]) == 64
    assert len(contract["corpus_content_sha256"]) == 64
    assert len(contract["domain_content_sha256"]) == 64
    assert contract["release_denominator_per_family"] == 64
    assert contract["attempted_per_family"] == 0
    assert contract["resolved_per_family"] == 0
    assert contract["minimum_resolved_per_family"] == 52
    assert contract["unresolved_cases_remain_in_denominator"] is True


def test_protected_aggregate_hashes_match_baseline() -> None:
    manifest = _load_strict(SF4_RESULTS / "protected_manifest.json")
    aggregates = manifest["aggregate_hashes"]
    groups = {
        "configs_l5_positive_controls": sorted(
            (ROOT / "configs").glob("l5_positive_control*.json")
        ),
        "results_l5_reconstruction_r3a": sorted(
            path
            for path in (ROOT / "results" / "l5_reconstruction" / "r3a").rglob("*")
            if path.is_file()
        ),
        "results_l5_reconstruction_h13h": sorted(
            path
            for path in (ROOT / "results" / "l5_reconstruction" / "h13h").rglob("*")
            if path.is_file()
        ),
    }
    for name, paths in groups.items():
        record = aggregates[name]
        assert len(paths) == record["file_count"]
        assert _aggregate(paths) == record["sha256_of_sorted_shasum_lines"]


def test_protected_key_file_hashes_match_baseline() -> None:
    manifest = _load_strict(SF4_RESULTS / "protected_manifest.json")
    for record in manifest["key_files"]:
        assert _sha256(ROOT / record["path"]) == record["sha256"]


def test_inherited_quality_failures_are_not_reported_as_sf4_passes() -> None:
    baseline = _load_strict(SF4_RESULTS / "baseline.json")
    checks = {check["id"]: check for check in baseline["checks"]}
    assert checks["all_six_starting_gate"]["status"] == "PASS"
    assert checks["ruff_repository"]["status"] == "INHERITED_FAILURE"
    assert checks["ruff_repository"]["violation_count"] == 5
    assert "not repaired" in checks["ruff_repository"]["attribution"]
