"""Fixture-driven checks of the overnight allocation without research workers."""

import json
import shutil

import pytest

from grashof_workspace.parameter_atlas import uuru_confirmation as confirmation
from grashof_workspace.parameter_atlas import uuru_pilot as pilot
from grashof_workspace.parameter_atlas import uuru_reference as reference
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.geometry import make_planted_reference
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import (
    StalePilotCheckpointError,
    _canonical_sha256,
)


@pytest.fixture
def allocation(tmp_path, monkeypatch):
    repo = tmp_path
    path = repo / pilot.CONFIG
    path.parent.mkdir(parents=True)
    shutil.copyfile(pilot.CONFIG, path)
    geometry = make_planted_reference(OrderedFamily.UURU).geometry.to_json_dict()
    schedule = [
        {
            "case_id": case,
            "refinement_divisor": divisor,
            "geometry": {"standalone": {"geometry": geometry}},
        }
        for case in reference.CONTROLS
        for divisor in reference.DIVISORS
    ]
    provenance = {"historical_jobs": 12, "schedule_sha256": _canonical_sha256(schedule)}
    manifest = {"identity": "training-fixture"}
    producer = {
        "manifest": manifest["identity"],
        "case_inputs_sha256": provenance["schedule_sha256"],
        "solver_config_sha256": pilot._file_sha(path),
        "code_sha256": "fixture",
    }
    monkeypatch.setattr(confirmation, "_inputs", lambda _: (manifest, schedule, provenance))
    monkeypatch.setattr(pilot, "run_identity", lambda *_: dict(producer))
    destination = repo / confirmation.DESTINATION
    confirmation.freeze(repo, destination)
    return repo, destination, producer, provenance


def test_confirmation_interrupts_and_resumes_only_uncharged_jobs(allocation):
    repo, destination, producer, _ = allocation
    calls = []

    def worker(_repo, row, *_):
        calls.append((row["case_id"], row["refinement_divisor"]))
        if len(calls) == 1:
            raise KeyboardInterrupt
        return {"status": "partial_trace"}

    first = confirmation.execute(repo, destination, launch=True, runner=worker)
    assert first["charged_jobs"] == 1
    early = next((destination / "summaries").glob("*.json"))
    original = early.read_bytes()
    final = confirmation.execute(repo, destination, launch=True, runner=worker)
    assert final["charged_jobs"] == 6
    assert final["cumulative_jobs"] == 18
    assert len(calls) == len(set(calls)) == 6
    assert all(slot["status"] == "insufficient_evidence" for slot in final["controls"].values())
    assert early.read_bytes() == original
    confirmation.execute(repo, destination, launch=True, runner=worker)
    assert len(calls) == 6
    producer["code_sha256"] = "changed"
    with pytest.raises(StalePilotCheckpointError, match="producer changed"):
        confirmation.execute(repo, destination, launch=True, runner=worker)
    files = {path: pilot._file_sha(path) for path in destination.rglob("*") if path.is_file()}
    assert confirmation.execute(repo, destination, launch=False) == final
    assert files == {
        path: pilot._file_sha(path) for path in destination.rglob("*") if path.is_file()
    }


def test_confirmation_recovers_lost_worker_and_rejects_drift(allocation):
    repo, destination, _, provenance = allocation

    def lost(*_):
        raise RuntimeError("fixture lost worker")

    with pytest.raises(RuntimeError, match="lost worker"):
        confirmation.execute(repo, destination, launch=True, runner=lost)
    assert confirmation.execute(repo, destination, launch=False)["charged_jobs"] == 1
    first_case = next(iter(reference.CONTROLS))
    finished = confirmation.execute(
        repo, destination, launch=True, runner=lambda *_: {"status": "worker_failed"}
    )
    assert finished["controls"][first_case]["attempts"][0]["status"] == "interrupted"
    provenance["schedule_sha256"] = "different"
    with pytest.raises(StalePilotCheckpointError, match="Frozen allocation"):
        confirmation.execute(repo, destination, launch=False)


def test_confirmation_rejects_receipt_tampering(allocation):
    repo, destination, _, _ = allocation
    confirmation.execute(repo, destination, launch=True, runner=lambda *_: {"status": "failed"})
    path = next(destination.glob("*/1/receipt.json"))
    forged = json.loads(path.read_text())
    forged["payload"]["status"] = "returned_numerical"
    path.write_text(json.dumps(forged))
    with pytest.raises(StalePilotCheckpointError, match="payload hash"):
        confirmation.execute(repo, destination, launch=False)
