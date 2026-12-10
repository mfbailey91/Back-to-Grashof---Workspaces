"""Reference resume fixtures with no continuation jobs."""

import json
import shutil
from dataclasses import asdict
from pathlib import Path

import pytest

from grashof_workspace.parameter_atlas import uuru
from grashof_workspace.parameter_atlas import uuru_pilot as pilot
from grashof_workspace.parameter_atlas import uuru_reference as reference
from grashof_workspace.spatial_fourbar_solver.continuation import SF4ContinuationSettings
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
    _write_checkpoint,
)


@pytest.fixture
def reference_fixture(tmp_path, monkeypatch):
    config = tmp_path / pilot.CONFIG
    config.parent.mkdir(parents=True)
    shutil.copyfile(pilot.CONFIG, config)
    settings = SF4ContinuationSettings.from_solver_config(json.loads(config.read_text()))
    parent = next(parent for parent in uuru.parent_designs() if parent.split == "train")
    geometry = uuru.generate(parent, 0, uuru.source_config(Path.cwd()))["standalone"]["geometry"]
    candidates = {**reference.CONTROLS, "other-pilot-slot": None}
    rows = [
        {
            "case_id": slot,
            "status": "witness_verified",
            "geometry": {"standalone": {"geometry": geometry}},
        }
        for slot in candidates
    ]
    manifest = {"identity": "fixture"}
    archived = {
        "schema": pilot.SCHEMA,
        "manifest": manifest["identity"],
        "case_inputs_sha256": _canonical_sha256(rows),
        "solver_config_sha256": pilot._file_sha(config),
    }
    monkeypatch.setattr(reference, "ARCHIVED_RUN", _canonical_sha256(archived))
    archive = tmp_path / reference.ARCHIVE
    _write_checkpoint(archive / "run.json", kind=pilot.KIND, identity=archived, payload={})
    initial = []
    for row in rows:
        slot = row["case_id"]
        aid = pilot._attempt_identity(archived, row, 1)
        initial.append({**aid, "kind": "initial", "status": "returned_numerical"})
        _write_checkpoint(
            archive / slot / "1/receipt.json",
            kind=pilot.KIND,
            identity=aid,
            payload={
                "status": "returned_numerical",
                "evidence": {
                    "trace": {"settings": asdict(settings)},
                    "behavior": {
                        "axes": [
                            {
                                "axis": "a",
                                "winding": {
                                    "status": "UNKNOWN",
                                    "candidate_value": candidates[slot],
                                },
                            }
                        ],
                    },
                },
            },
        )
    budget = tmp_path / pilot.PARENT / "budget.json"
    _write_checkpoint(
        budget,
        kind=pilot.KIND,
        identity={"schema": pilot.SCHEMA, "caps": pilot.CAPS},
        payload={"jobs": initial},
    )
    monkeypatch.setattr(pilot, "load_inputs", lambda *_, **__: (manifest, rows))
    monkeypatch.setattr(pilot, "run_identity", lambda *_: {"code_sha256": "fixture"})
    monkeypatch.setattr(pilot, "_memory_limit_kib", lambda: 1024)

    def trace(_problem, record, _row, _settings, _config_hash):
        if record["status"] != "returned_numerical":
            raise ValueError("fixture has no returned trace")
        return object()

    monkeypatch.setattr(reference, "_validated_trace", trace)
    return tmp_path


def test_interrupted_reference_publishes_new_summary_and_recorded_audit(
    reference_fixture, monkeypatch
):
    repo = reference_fixture
    destination = repo / reference.DESTINATION
    calls = []

    def worker(_repo, row, *_):
        calls.append((row["case_id"], row["refinement_divisor"]))
        if len(calls) == 1:
            raise KeyboardInterrupt
        return {"status": "partial_trace"}

    monkeypatch.setattr(pilot, "_case_job", worker)
    first = reference.run(repo, launch=True)
    assert first["refinement_jobs_charged"] == 1
    first_path = next((destination / "summaries").glob("*.json"))
    first_bytes = first_path.read_bytes()
    final = reference.run(repo, launch=True)
    assert final["refinement_jobs_charged"] == 4
    assert len(set(calls)) == len(calls) == 4
    assert len(list((destination / "summaries").glob("*.json"))) == 2
    assert first_path.read_bytes() == first_bytes
    assert reference.run(repo, launch=True) == final
    assert len(calls) == 4

    def file_hashes():
        return {
            path: pilot._file_sha(path) for path in (repo / "outputs").rglob("*") if path.is_file()
        }

    monkeypatch.setattr(pilot, "run_identity", lambda *_: {"code_sha256": "changed"})
    with pytest.raises(StalePilotCheckpointError):
        reference.run(repo, launch=True)
    assert len(calls) == 4
    (repo / pilot.PARENT / "worker.lock").unlink()
    (repo / pilot.CONFIG).unlink()
    before = file_hashes()
    assert reference.run(repo, launch=False, recorded=True) == final
    assert reference.run(repo, launch=False, recorded=True) == final
    assert file_hashes() == before
    with pytest.raises(ValueError, match="cannot launch"):
        reference.run(repo, launch=True, recorded=True)


def test_recorded_reference_checks_all_initial_and_shared_receipts(reference_fixture, monkeypatch):
    repo = reference_fixture
    monkeypatch.setattr(pilot, "_case_job", lambda *_: {"status": "partial_trace"})
    reference.run(repo, launch=True)
    for path in (
        repo / reference.ARCHIVE / "other-pilot-slot/1/receipt.json",
        repo / reference.DESTINATION / next(iter(reference.CONTROLS)) / "2/receipt.json",
    ):
        saved = path.read_bytes()
        envelope = json.loads(saved)
        envelope["payload"]["status"] = "damaged"
        path.write_text(json.dumps(envelope))
        with pytest.raises(StalePilotCheckpointError, match="payload hash"):
            reference.run(repo, launch=False, recorded=True)
        path.write_bytes(saved)
    config = repo / pilot.CONFIG
    config.write_text(config.read_text() + "\n")
    with pytest.raises(StalePilotCheckpointError, match="solver configuration changed"):
        reference.run(repo, launch=True)
