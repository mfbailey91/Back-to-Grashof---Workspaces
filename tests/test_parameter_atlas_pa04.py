"""Controlled PA-04 fixtures. None launch a real target continuation."""

import json
import math
import shutil
import sys
import time
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from grashof_workspace.parameter_atlas import uuru_pa04 as pa
from grashof_workspace.parameter_atlas import uuru_pa04_run as run
from grashof_workspace.spatial_fourbar_solver.continuation import (
    IndependentPointAudit,
    SeedStatus,
    SF4ContinuationSettings,
)
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import StalePilotCheckpointError


class Line:
    """Six linear constraints, with a free first coordinate."""

    periodic_coordinates = (True,) * 7

    def residual(self, coordinates):
        return np.asarray(coordinates)[1:]

    def jacobian(self, _coordinates):
        return np.eye(7)[1:]


def _ray():
    return SimpleNamespace(
        events=(),
        points=tuple(
            SimpleNamespace(
                coordinates=(x, *([0.0] * 6)),
                lifted_coordinates=(x + math.tau, *([0.0] * 6)),
                tangent=(1.0, *([0.0] * 6)),
                arclength=float(i),
            )
            for i, x in enumerate((0.025, -0.015))
        ),
    )


def test_local_anchor_encounter_aligns_the_reverse_traversal(monkeypatch):
    monkeypatch.setattr(pa, "physical_state_distance", lambda *_: SimpleNamespace(maximum=0.0))
    monkeypatch.setattr(
        pa, "_independent_audit", lambda *_: IndependentPointAudit(0.0, 0.0, 0.0, 0.0, True)
    )
    monkeypatch.setattr(pa.warm, "_source_passes", lambda *_: True)
    result = pa.anchor_encounter(
        Line(), None, SimpleNamespace(witness=(0.0,) * 7), _ray(), SF4ContinuationSettings()
    )
    assert result["status"] == "numerical_anchor_encounter"
    assert result["orientation_sign"] == -1
    assert result["segment_indices"] == [0, 1]
    assert result["anchor_lift"][0] == pytest.approx(math.tau)


def test_newton_jump_does_not_certify_local_connection(monkeypatch):
    monkeypatch.setattr(pa, "_localize_seed_section", lambda *_: np.array([0.24, *([0.0] * 6)]))

    def cannot_reach_audit(*_):
        pytest.fail("A nonlocal Newton root cannot advance to physical-state validation")

    monkeypatch.setattr(pa, "physical_state_distance", cannot_reach_audit)
    result = pa.anchor_encounter(
        Line(), None, SimpleNamespace(witness=(0.0,) * 7), _ray(), SF4ContinuationSettings()
    )
    assert result["status"] == "component_ambiguous"
    assert result["candidate_segments"][0]["reason"] == "localization_left_segment"


def test_point_selection_excludes_endpoints_and_ties_by_lowest_index():
    points = [{"arclength": x} for x in (0.0, 0.5, 1.5, 4.0)]
    assert pa.selected_point(points) == 1


def test_donor_self_and_bad_receipt_are_rejected():
    target = SimpleNamespace(case_id=next(iter(pa.CONTROL_POINTS)))
    settings = SF4ContinuationSettings()
    with pytest.raises(ValueError, match="target leakage"):
        pa.donor_bank({"case": target.case_id}, target, settings, run.CONFIG_SHA)
    member = {"divisor": 1, "gzip_base64": "bad!"}
    with pytest.raises(ValueError):
        pa.donor_bank(
            {"case": list(pa.CONTROL_POINTS)[1], "receipts": [member]},
            target,
            settings,
            run.CONFIG_SHA,
        )


def test_one_provisional_correction_and_fallback_share_deadline(tmp_path, monkeypatch):
    clock = count(0, 0.25)
    monkeypatch.setenv("PA_JOB_DEADLINE", "30")
    monkeypatch.setattr(pa, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    target = SimpleNamespace(witness=(0.0,) * 7, geometry=object(), source=object())
    result = SimpleNamespace(
        status=SeedStatus.ACCEPTED,
        coordinates=(0.1, *([0.0] * 6)),
        initial_residual_norm=1e-3,
        final_residual_norm=0.0,
        iterations=1,
    )
    monkeypatch.setattr(pa.warm, "Case", SimpleNamespace(from_capsule=lambda *_: target))
    monkeypatch.setattr(pa, "CountedFast", lambda _: SimpleNamespace(counts={}))
    monkeypatch.setattr(pa, "IndependentBodyProblem", lambda _: None)
    monkeypatch.setattr(pa.warm, "_admit_anchor", lambda *_, **_kwargs: None)
    monkeypatch.setattr(pa, "donor_bank", lambda *_: (1,))
    monkeypatch.setattr(pa.warm, "_nearest", lambda *_: (0.09, "peer", 1))
    monkeypatch.setattr(pa.warm, "_transfer", lambda *_: np.asarray(result.coordinates))
    monkeypatch.setattr(pa, "correct_arbitrary_seed", lambda *_: result)
    monkeypatch.setattr(
        pa.pilot,
        "_audit_witness",
        lambda *_: (
            {"passed": True, "fast_residual_norm": 0.0},
            IndependentPointAudit(0.0, 0.0, 0.0, 0.0, True),
        ),
    )
    monkeypatch.setattr(pa.warm, "_source_passes", lambda *_: True)
    monkeypatch.setattr(pa, "physical_state_distance", lambda *_: SimpleNamespace(maximum=0.1))
    seen = []

    def trace(_row, seed, *_, correction=None, **_kwargs):
        seen.append((list(seed), correction is not None))
        return {"status": "returned_numerical"}

    monkeypatch.setattr(pa.pilot, "_trace_evidence", trace)
    monkeypatch.setattr(
        pa,
        "_compare_winding",
        lambda *_, provisional: (
            {"status": "component_ambiguous"}
            if provisional
            else {"status": "direct_anchor", "aligned_a_winding": 0}
        ),
    )
    row = {
        "case_id": "fixture",
        "method": "assisted",
        "geometry": {},
        "refinement_divisor": 2,
        "donor": {"point_index": 1},
    }
    output = tmp_path / "result.json"
    pa.worker(
        None,
        output,
        row=row,
        config_bytes=Path(pa.pilot.CONFIG).read_bytes(),
        observed_producer={"fixture": True},
    )
    out = json.loads(output.read_bytes())["outcome"]
    assert seen == [(list(result.coordinates), True), ([0.0] * 7, False)]
    assert out["candidate"]["correspondence"]["status"] == "component_ambiguous"
    assert out["fallback_reason"] == "component_ambiguous"
    assert 0 < out["remaining_seconds"] < out["fallback_remaining_seconds"] < 30
    assert (tmp_path / "candidate-evidence.json").is_file()


def test_outer_watchdog_stops_a_worker_that_never_returns(tmp_path, monkeypatch):
    monkeypatch.setitem(pa.pilot.CAPS, "seconds", 0.12)
    monkeypatch.setattr(pa.pilot, "_memory_limit_kib", lambda: 1024**2)
    monkeypatch.setattr(
        pa.pilot.subprocess, "run", lambda *_, **_kwargs: SimpleNamespace(stdout="32")
    )
    started = time.monotonic()
    with (tmp_path / "lock").open("w") as lock:
        result = pa.pilot._case_job(
            tmp_path,
            {"protocol": pa.ALLOCATION, "refinement_divisor": 2},
            tmp_path,
            lock.fileno(),
            worker_command=(sys.executable, "-B", "-c", "import time; time.sleep(5)"),
        )
    assert time.monotonic() - started < 2
    assert result["status"] == "time_budget_exhausted"


@pytest.fixture
def allocation(tmp_path, monkeypatch):
    config = tmp_path / pa.pilot.CONFIG
    config.parent.mkdir(parents=True)
    shutil.copyfile(pa.pilot.CONFIG, config)
    protocol = {
        "schedule": [{"case_id": slot, "method": mode} for slot, mode in pa.SCHEDULE],
        "scoring_only": {
            slot: {"signed_a_winding": i - 1} for i, slot in enumerate(pa.CONTROL_POINTS)
        },
    }
    monkeypatch.setattr(run, "_authority", lambda _: tmp_path / "shared")
    monkeypatch.setattr(run, "_check_historical", lambda _: {})
    monkeypatch.setattr(run, "_inputs", lambda *_: protocol)
    monkeypatch.setattr(pa.pilot, "_memory_limit_kib", lambda: 1024**2)
    monkeypatch.setattr(
        pa.pilot,
        "run_identity",
        lambda _, manifest, rows: {
            "case_inputs_sha256": pa._canonical_sha256(rows),
            "solver_config_sha256": run.CONFIG_SHA,
            "manifest": manifest["identity"],
            "runtime": {"fixture": True},
        },
    )
    destination = tmp_path / run.DESTINATION
    run.freeze(tmp_path, destination)
    return tmp_path, destination


def test_resume_spends_only_remaining_slots_and_scores_complete_receipts(allocation):
    repo, destination = allocation
    slots = []

    def worker(_repo, row, *_args, expected, **_kwargs):
        slots.append((row["case_id"], row["method"]))
        if len(slots) == 1:
            raise KeyboardInterrupt
        winding = -1 if row["case_id"] == pa.SCHEDULE[0][0] else 0
        return {
            "status": "returned_numerical",
            "observed_producer": expected,
            "evidence": {
                "observed_producer": expected,
                "status": "returned_numerical",
                "outcome": {"result": {"status": "direct_anchor", "aligned_a_winding": winding}},
                "final_evidence": {
                    "status": "returned_numerical",
                    "behavior_status": "numerical_record_verified",
                    "witness_admission": {"passed": True},
                    "source_verification": {"passed": True},
                },
            },
        }

    first = run.execute(repo, destination, launch=True, runner=worker)
    assert first["new_charges"] == 1 and first["slots"][1]["status"] == "queued"
    report = run.execute(repo, destination, launch=True, runner=worker)
    assert slots == list(pa.SCHEDULE)
    assert report["new_charges"] == 4 and report["cumulative_jobs"] == 22
    assert report["attempt_counts"] == {"attempted": 4, "completed": 3, "scored": 3}
    assert all(slot["agrees_with_reference"] for slot in report["slots"][1:])
    assert run.execute(repo, destination, launch=False) == report
    with pytest.raises(ValueError, match="canonical"):
        run.freeze(repo, repo / "disallowed")


def test_mismatched_worker_stops_after_its_charged_slot(allocation):
    repo, destination = allocation
    report = run.execute(
        repo,
        destination,
        launch=True,
        runner=lambda *_, **_kwargs: {
            "status": "returned_numerical",
            "observed_producer": {"bad": "hash"},
        },
    )
    assert report["new_charges"] == 1
    assert report["slots"][0]["status"] == "producer_mismatch"
    assert report["slots"][1]["status"] == "queued"
    receipt = destination / "1/receipt.json"
    data = json.loads(receipt.read_bytes())
    data["payload"]["status"] = "forged"
    receipt.write_text(json.dumps(data))
    with pytest.raises(StalePilotCheckpointError, match="payload hash"):
        run.execute(repo, destination, launch=False)


def test_prepare_over_deadline_never_dispatches(tmp_path, monkeypatch):
    clock = iter((100.0, 220.0, 220.0))
    monkeypatch.setattr(pa.pilot, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    monkeypatch.setattr(pa.pilot, "_memory_limit_kib", lambda: 1024**2)
    monkeypatch.setattr(
        pa.pilot.subprocess, "Popen", lambda *_a, **_k: pytest.fail("expired launch")
    )
    result = pa.pilot._case_job(
        tmp_path,
        {"protocol": pa.ALLOCATION, "refinement_divisor": 2},
        tmp_path,
        -1,
        worker_command=(sys.executable, "-B"),
    )
    assert result["status"] == "time_budget_exhausted"
    assert result["rss_samples"] == 0


def test_copied_canonical_checkout_and_lost_worker_cannot_replenish_slots(allocation):
    repo, destination = allocation
    other = repo / "other-checkout"
    other_destination = other / run.DESTINATION
    shutil.copytree(destination, other_destination)
    calls = []

    def lost(_repo, row, *_args, **_params):
        calls.append(row["method"])
        with pytest.raises(BlockingIOError):
            run.execute(other, other_destination, launch=True)
        raise RuntimeError("lost fixture worker")

    with pytest.raises(RuntimeError, match="lost fixture worker"):
        run.execute(repo, destination, launch=True, runner=lost)
    assert run.execute(repo, destination, launch=False)["slots"][0]["status"] == "started"
    report = run.execute(
        repo, destination, launch=True, runner=lambda *_, **_kwargs: {"status": "worker_failed"}
    )
    assert report["slots"][0]["status"] == "interrupted"
    assert report["new_charges"] == 4 and len(calls) == 1
    with pytest.raises(StalePilotCheckpointError, match="does not own"):
        run.execute(other, other_destination, launch=True)


def test_wrapped_sign_flip_at_pi_is_not_a_zero_anchor_crossing(monkeypatch):
    first, second = _ray().points
    first.coordinates = (math.pi - 0.02, *([0.0] * 6))
    second.coordinates = (-math.pi + 0.02, *([0.0] * 6))
    first.lifted_coordinates = first.coordinates
    second.lifted_coordinates = (math.pi + 0.02, *([0.0] * 6))
    monkeypatch.setattr(pa, "_localize_seed_section", lambda *_: pytest.fail("periodic cut"))
    trace = SimpleNamespace(points=(first, second), events=())
    result = pa.anchor_encounter(
        Line(), None, SimpleNamespace(witness=(0.0,) * 7), trace, SF4ContinuationSettings()
    )
    assert result == {"status": "component_ambiguous", "candidate_segments": []}


def test_unresolved_event_prevents_anchor_correspondence(monkeypatch):
    trace = _ray()
    trace.events = (SimpleNamespace(kind=pa.EventKind.SINGULAR_BRACKET),)
    monkeypatch.setattr(
        pa, "branch_tangent", lambda *_: pytest.fail("unresolved connecting portion")
    )
    result = pa.anchor_encounter(
        Line(), None, SimpleNamespace(witness=(0.0,) * 7), trace, SF4ContinuationSettings()
    )
    assert result["status"] == "component_ambiguous"


def test_worker_deadline_cannot_be_inherited_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("PA_JOB_DEADLINE", "9999999999")
    monkeypatch.setattr(pa.pilot, "_memory_limit_kib", lambda: 1024**2)
    now = time.monotonic()
    seen = []

    class EmptyWorker:
        returncode = 1

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def poll(self):
            return self.returncode

        def wait(self, **_kwargs):
            return self.returncode

    def popen(_command, *, env, **_kwargs):
        seen.append(float(env["PA_JOB_DEADLINE"]))
        return EmptyWorker()

    monkeypatch.setattr(pa.pilot.subprocess, "Popen", popen)
    with (tmp_path / "lock").open("w") as lock:
        pa.pilot._case_job(
            tmp_path,
            {"protocol": pa.ALLOCATION, "refinement_divisor": 2},
            tmp_path,
            lock.fileno(),
            worker_command=(sys.executable, "-B"),
        )
    assert len(seen) == 1 and now + 119.99 <= seen[0] < now + 121


@pytest.mark.parametrize(
    ("status", "final_evidence"),
    [
        ("time_budget_exhausted", False),
        ("time_budget_exhausted", True),
        ("interrupted", False),
        ("producer_mismatch", False),
        ("memory_budget_exhausted", False),
        ("invalid_target", False),
        ("returned_numerical", False),
    ],
)
def test_incomplete_winding_is_retained_as_diagnostic_only(allocation, status, final_evidence):
    repo, destination = allocation
    identity, protocol, state = run._load_run(repo, destination, live=False)
    case = protocol["schedule"][0]["case_id"]
    winding = protocol["scoring_only"][case]["signed_a_winding"]
    partial = {"status": "direct_anchor", "aligned_a_winding": winding}
    record = {
        "status": status,
        "worker_progress": {"phase": "complete", "outcome": {"result": partial}},
    }
    if final_evidence:
        # Even completed worker evidence cannot override the enclosing receipt.
        record["evidence"] = {
            "status": "returned_numerical",
            "outcome": {"result": partial},
            "final_evidence": {
                "status": "returned_numerical",
                "behavior_status": "numerical_record_verified",
                "witness_admission": {"passed": True},
                "source_verification": {"passed": True},
            },
        }
    state["jobs"]["1"] = status
    report = run._report(identity, protocol, state, {"1": record})
    assert report["attempt_counts"] == {"attempted": 1, "completed": 0, "scored": 0}
    slot = report["slots"][0]
    assert slot["status"] == status
    assert slot["aligned_a_winding"] is None
    assert slot["agrees_with_reference"] is None
    assert slot["partial_result"] == partial


def test_completed_return_can_remain_unscored(allocation):
    repo, destination = allocation
    identity, protocol, state = run._load_run(repo, destination, live=False)
    status = "returned_numerical"
    state["jobs"]["1"] = status
    receipt = {
        "status": status,
        "evidence": {
            "status": status,
            "outcome": {"result": {"status": "component_ambiguous", "raw_a_winding": -1}},
            "final_evidence": {
                "status": status,
                "behavior_status": "numerical_record_verified",
                "witness_admission": {"passed": True},
                "source_verification": {"passed": True},
            },
        },
    }
    report = run._report(identity, protocol, state, {"1": receipt})
    assert report["attempt_counts"] == {"attempted": 1, "completed": 1, "scored": 0}
    assert report["slots"][0]["partial_result"] == receipt["evidence"]["outcome"]["result"]
