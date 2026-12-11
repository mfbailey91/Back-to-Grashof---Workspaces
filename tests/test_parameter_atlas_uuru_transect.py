"""Source-only and synthetic checks for the authorized transect."""

import json
import math
import shutil
from pathlib import Path

import pytest

from grashof_workspace.parameter_atlas import uuru
from grashof_workspace.parameter_atlas import uuru_transect as transect
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import StalePilotCheckpointError


def test_transect_freezes_exact_regimes_and_source_witnesses():
    plan = transect._plan(Path.cwd())
    assert len(plan["schedule"]) == 18
    groups = list(plan["groups"].values())
    assert [group["analytical"]["sphere"] for group in groups] == [
        "COMPLETE",
        "PARTIAL",
        "PARTIAL",
    ] * 2
    assert [group["analytical"]["circle"] for group in groups] == ["FULL", "FULL", "PARTIAL"] * 2
    assert [group["analytical"]["arc_rad"] for group in groups] == pytest.approx(
        [math.tau, math.tau, 5.691752310, math.tau, math.tau, 5.728531403], abs=1e-9
    )


def test_arc_disagreement_does_not_fit_away_phase_or_count_wrap_twice():
    extent = transect._intervals(-0.3, 0.7)
    assert transect._arc_difference(extent, transect._intervals(-0.2, 0.8)) == pytest.approx(
        (0.1, 0.1)
    )
    assert transect._arc_difference(
        extent, transect._intervals(-0.3 + math.tau, 0.7 + math.tau)
    ) == pytest.approx((0, 0))
    assert transect._intervals(-0.3, 2 * math.tau) == [[0.0, math.tau]]


def test_charged_slot_without_receipt_is_kept_and_never_retried(tmp_path, monkeypatch):
    repo = Path.cwd()
    for relative in (uuru.SOURCE_CONFIG, transect.pilot.CONFIG, transect.PROPOSAL):
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / relative, tmp_path / relative)
    monkeypatch.setattr(transect, "_authority", lambda: tmp_path / "authority")
    monkeypatch.setattr(transect, "_history", lambda _repo: {"previous_total": 22})
    monkeypatch.setattr(transect.pilot, "_memory_limit_kib", lambda: 4 * 1024**2)
    monkeypatch.setattr(
        transect,
        "_producer",
        lambda _repo, plan: {
            "solver_config_sha256": transect.pa04.CONFIG_SHA,
            "runtime": {"fixture": True},
            "case_inputs_sha256": transect._canonical_sha256(plan["schedule"]),
        },
    )
    transect.freeze(tmp_path)
    destination = tmp_path / transect.DESTINATION
    authority = tmp_path / "authority" / "authorization.json"
    _, plan, state = transect._load(tmp_path, live=True)
    state["charged"].append("1")
    transect._save_ledger(authority, destination, state)

    seen = []

    def interrupted(_repo, row, *_args, **_kwargs):
        seen.append(row)
        return {"status": "interrupted"}

    first = transect.execute(tmp_path, launch=True, runner=interrupted)
    assert [s["status"] for s in first["slots"][:3]] == ["interrupted", "interrupted", "queued"]
    assert first["new_charges"] == 2

    def worker(_repo, row, *_args, **_kwargs):
        seen.append(row)
        return {"status": "time_budget_exhausted"}

    report = transect.execute(tmp_path, launch=True, runner=worker)
    assert seen == plan["schedule"][1:]
    assert report["new_charges"] == 18 and report["cumulative_charges"] == 40
    assert report["dispositions"] == 18 and report["prediction"] == "unresolved"
    assert all(group["comparison"]["status"] == "unresolved" for group in report["groups"].values())
    assert report == transect.execute(tmp_path, launch=True, runner=worker)
    assert seen == plan["schedule"][1:]

    receipt = destination / "2" / "receipt.json"
    envelope = json.loads(receipt.read_bytes())
    envelope["payload"]["status"] = "returned_numerical"
    receipt.write_text(json.dumps(envelope))
    with pytest.raises(StalePilotCheckpointError, match="payload hash"):
        transect.execute(tmp_path, launch=False)
