from __future__ import annotations

import json
from pathlib import Path

import pytest

from grashof_workspace.spatial_fourbar_solver.global_pilot import (
    StaleCheckpointError,
    advance_global_pilot_ibex,
    audit_global_backend_inventory,
    build_global_pilot_report,
    write_report,
)
from grashof_workspace.spatial_fourbar_solver.ibex_adapter import DEFAULT_IBEXSOLVE

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "2" * 40


class _Clock:
    def __init__(self) -> None:
        self.value = 0.0
        self.calls = 0

    def __call__(self) -> float:
        self.calls += 1
        self.value += 0.125
        return self.value


def test_full_pilot_scopes_denominators_and_resume(tmp_path: Path) -> None:
    checkpoint_dir = tmp_path / "checkpoints"
    first_clock = _Clock()
    report = build_global_pilot_report(ROOT, COMMIT, checkpoint_dir, clock=first_clock)
    selection = report["selection"]
    assert isinstance(selection, dict)
    assert selection["regular_attempted"] == 12
    assert selection["regular_bank_denominator"] == 72
    assert selection["empty_attempted"] == 24
    assert selection["empty_bank_denominator"] == 24
    assert selection["total_attempted"] == 36
    assert selection["total_bank_denominator"] == 96
    assert selection["heldout_outcomes_consulted"] is False
    cases = report["cases"]
    assert isinstance(cases, list)
    regular = [item for item in cases if item["control_kind"] == "regular_full_periodic_candidate"]
    empty = [item for item in cases if item["control_kind"] == "polygon_excluded_full_periodic"]
    assert len(regular) == 12
    assert len(empty) == 24
    assert all(item["accounting"]["evidence_scope"] == "DISCOVERY_ONLY" for item in regular)
    assert all(item["accounting"]["regions"][0]["disposition"] == "UNRESOLVED" for item in regular)
    assert all(item["verification"]["specimen_domain_certified"] is False for item in regular)
    assert all(
        item["accounting"]["evidence_scope"] == "SPECIMEN_DOMAIN_CERTIFIED" for item in empty
    )
    assert all(item["verification"]["no_assembly_supported"] is True for item in empty)
    observed = report["observed"]
    assert isinstance(observed, dict)
    assert observed["regular_discovery_feasible"] == 12
    assert observed["regular_specimen_domain_certified"] == 0
    assert observed["empty_specimen_domain_certified"] == 24
    assert observed["ibex_regular_attempted"] == 6
    assert 0 <= observed["ibex_search_complete"] <= 6
    assert 0 <= observed["ibex_whole_domain_coverage_complete"] <= 6
    assert observed["families_passing_release_global_quota"] == 0
    quotas = report["family_global_quotas"]
    assert isinstance(quotas, list)
    assert len(quotas) == 6
    assert all(item["attempted"] == 6 for item in quotas)
    assert all(item["bank_denominator"] == 16 for item in quotas)
    assert all(item["unattempted"] == 10 for item in quotas)
    assert all(item["specimen_domain_certified"] == 4 for item in quotas)
    assert all(item["attempted_unresolved"] == 2 for item in quotas)
    assert all(item["feasible_full_periodic"] == 0 for item in quotas)
    assert all(item["empty_full_periodic"] == 4 for item in quotas)
    assert all(item["unresolved"] == 12 for item in quotas)
    assert all(item["passes"] is False for item in quotas)
    assert first_clock.calls == 72

    resume_clock = _Clock()
    resumed = build_global_pilot_report(ROOT, COMMIT, checkpoint_dir, clock=resume_clock)
    assert resume_clock.calls == 0
    assert resumed == report
    output = tmp_path / "resumable-report.json"
    write_report(output, report)
    write_report(output, resumed)

    if DEFAULT_IBEXSOLVE.is_file():
        advanced = advance_global_pilot_ibex(
            ROOT,
            COMMIT,
            checkpoint_dir,
            timeout_seconds=0.25,
        )
        assert advanced["stage_index"] == 1
        assert advanced["stage_kind"] == "COV_RESUME"
        assert advanced["parent_cov_sha256"] == advanced["input_cov_sha256"]
        assert any(str(item).startswith("--input=") for item in advanced["command"])
        after_advance = build_global_pilot_report(
            ROOT,
            COMMIT,
            checkpoint_dir,
            clock=_Clock(),
        )
        resume = after_advance["resume"]
        assert isinstance(resume, dict)
        stage_counts = resume["ibex_completed_stage_counts"]
        assert isinstance(stage_counts, dict)
        assert stage_counts["UURU"] == 2
        assert all(stage_counts[family] == 1 for family in stage_counts if family != "UURU")
        assert (checkpoint_dir / "ibex-uuru-regular-00/stage-000/attempt.json").is_file()
        assert (checkpoint_dir / "ibex-uuru-regular-00/stage-001/attempt.json").is_file()


def test_stale_checkpoint_identity_is_rejected(tmp_path: Path) -> None:
    checkpoint_dir = tmp_path / "checkpoints"
    build_global_pilot_report(ROOT, COMMIT, checkpoint_dir, clock=_Clock())
    path = next(checkpoint_dir.glob("*.json"))
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["identity"]["code_commit"] = "3" * 40
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with pytest.raises(StaleCheckpointError, match="hash mismatch"):
        build_global_pilot_report(ROOT, COMMIT, checkpoint_dir, clock=_Clock())


def test_report_writer_refuses_differing_artifact(tmp_path: Path) -> None:
    output = tmp_path / "report.json"
    write_report(output, {"schema_version": "test", "value": 1})
    write_report(output, {"schema_version": "test", "value": 1})
    with pytest.raises(FileExistsError, match="refusing"):
        write_report(output, {"schema_version": "test", "value": 2})


def test_backend_inventory_is_explicit_and_license_scoped() -> None:
    inventory = audit_global_backend_inventory()
    packages = inventory["python_packages"]
    binaries = inventory["binaries"]
    assert isinstance(packages, list)
    assert isinstance(binaries, list)
    assert any(item["name"] == "scipy" and item["available"] for item in packages)
    pinned = next(item for item in binaries if item["name"] == "ibexsolve-pinned")
    if pinned["available"]:
        assert pinned["version"] == "2.9.1.0"
        assert pinned["bundled_lp_backend"] == "SoPlex 4.0.2"
        assert pinned["bundled_lp_license"] == "ZIB Academic License"
        assert pinned["authorized_scope"] == "noncommercial academic research only"
    assert "audited_whole_domain_backend_available" in inventory
