"""Fixture-driven checks of the overnight allocation without research workers."""

import json
import platform
import shutil
import subprocess
from dataclasses import asdict, replace
from importlib.metadata import version

import pytest

from grashof_workspace.parameter_atlas import uuru_confirmation as confirmation
from grashof_workspace.parameter_atlas import uuru_frozen_worker as frozen
from grashof_workspace.parameter_atlas import uuru_pilot as pilot
from grashof_workspace.parameter_atlas import uuru_reference as reference
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.behavior import build_component_behavior
from grashof_workspace.spatial_fourbar_solver.continuation import (
    ContinuationEvent,
    EventKind,
    IndependentPointAudit,
    SeedCorrection,
    SeedStatus,
    SF4BranchPoint,
    SF4ComponentTrace,
    SF4ContinuationSettings,
    SF4RayTrace,
    TerminationReason,
    refinement_settings,
)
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
            "geometry": {"standalone": {"geometry": geometry}, "standalone_witness": [0.0] * 7},
        }
        for case in reference.CONTROLS
        for divisor in reference.DIVISORS
    ]
    manifest = {"identity": "training-fixture"}
    provenance = {
        "historical_jobs": 12,
        "schedule_sha256": _canonical_sha256(schedule),
        "generation_manifest": manifest["identity"],
    }
    producer = {
        "manifest": manifest["identity"],
        "case_inputs_sha256": provenance["schedule_sha256"],
        "solver_config_sha256": pilot._file_sha(path),
        "code_sha256": "fixture",
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "numpy": version("numpy"),
            "scipy": version("scipy"),
        },
    }
    monkeypatch.setattr(confirmation, "_inputs", lambda _: (manifest, schedule, provenance))
    monkeypatch.setattr(pilot, "run_identity", lambda *_: dict(producer))
    monkeypatch.setattr(confirmation, "_authority", lambda _: tmp_path / "shared")
    monkeypatch.setattr(pilot, "_memory_limit_kib", lambda: 4 * 1024**2)
    destination = repo / confirmation.DESTINATION
    confirmation.freeze(repo, destination)
    return repo, destination, producer, provenance


def test_confirmation_interrupts_and_resumes_only_uncharged_jobs(allocation):
    repo, destination, producer, _ = allocation
    calls = []

    def worker(_repo, row, *_, **_kwargs):
        calls.append((row["case_id"], row["refinement_divisor"]))
        if len(calls) == 1:
            raise KeyboardInterrupt
        return {"status": "worker_failed"}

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

    def lost(*_, **_kwargs):
        raise RuntimeError("fixture lost worker")

    with pytest.raises(RuntimeError, match="lost worker"):
        confirmation.execute(repo, destination, launch=True, runner=lost)
    assert confirmation.execute(repo, destination, launch=False)["charged_jobs"] == 1
    first_case = next(iter(reference.CONTROLS))
    finished = confirmation.execute(
        repo, destination, launch=True, runner=lambda *_, **_kwargs: {"status": "worker_failed"}
    )
    assert finished["controls"][first_case]["attempts"][0]["status"] == "interrupted"
    provenance["schedule_sha256"] = "different"
    with pytest.raises(StalePilotCheckpointError, match="Frozen allocation"):
        confirmation.execute(repo, destination, launch=False)


def test_confirmation_rejects_receipt_tampering(allocation):
    repo, destination, _, _ = allocation
    confirmation.execute(
        repo, destination, launch=True, runner=lambda *_, **_kwargs: {"status": "worker_failed"}
    )
    path = next(destination.glob("*/1/receipt.json"))
    forged = json.loads(path.read_text())
    forged["payload"]["status"] = "returned_numerical"
    path.write_text(json.dumps(forged))
    with pytest.raises(StalePilotCheckpointError, match="payload hash"):
        confirmation.execute(repo, destination, launch=False)


def test_shared_ledger_excludes_another_destination_and_overlapping_launch(allocation):
    repo, destination, _, _ = allocation
    copied = repo / "portable"
    shutil.copytree(destination, copied)
    assert confirmation.status(repo, copied)["charged_jobs"] == 0
    with pytest.raises(ValueError, match="canonical"):
        confirmation.freeze(repo, copied)
    with pytest.raises(ValueError, match="canonical"):
        confirmation.execute(repo, copied, launch=True)
    other = repo / "another-worktree"
    other_destination = other / confirmation.DESTINATION
    shutil.copytree(destination, other_destination)
    calls = []

    def worker(*_, **_kwargs):
        calls.append(1)
        with pytest.raises(BlockingIOError):
            confirmation.execute(other, other_destination, launch=True)
        with pytest.raises(BlockingIOError):
            confirmation.execute(repo, destination, launch=True)
        return {"status": "worker_failed"}

    confirmation.execute(repo, destination, launch=True, runner=worker)
    assert len(calls) == 6
    with pytest.raises(StalePilotCheckpointError, match="another worktree"):
        confirmation.freeze(other, other_destination)
    with pytest.raises(StalePilotCheckpointError, match="another worktree"):
        confirmation.execute(other, other_destination, launch=True)


def test_worker_mismatch_is_charged_and_stops_further_dispatch(allocation):
    repo, destination, _, _ = allocation

    def worker(*_, expected, **_kwargs):
        old = {**expected, "input_sha256": "wrong"}
        return {"status": "returned_numerical", "observed_producer": old}

    report = confirmation.execute(repo, destination, launch=True, runner=worker)
    assert report["charged_jobs"] == 1
    first = report["controls"][next(iter(reference.CONTROLS))]["attempts"][0]
    assert first["status"] == "producer_mismatch"
    assert first["observed_producer"]["input_sha256"] == "wrong"
    assert confirmation.status(repo, destination) == report


def test_edits_to_checkout_between_slots_do_not_change_loaded_source_or_config(allocation):
    repo, destination, _, _ = allocation
    stub = repo / "src/grashof_workspace/parameter_atlas/uuru_pilot.py"
    stub.parent.mkdir(parents=True)
    (stub.parent / "__init__.py").touch()
    (stub.parent.parent / "__init__.py").touch()
    stub.write_text(
        "import json\n"
        "def _worker(_input, output, *, row, config_bytes, observed_producer):\n"
        '    output.write_text(json.dumps({"status": "partial_trace",\n'
        '        "observed_producer": observed_producer,\n'
        '        "marker": "frozen", "config": json.loads(config_bytes)["continuation"]["initial_step"]}))\n'
    )
    confirmation.freeze(repo, destination)
    seen = []

    def worker(_repo, row, directory, _lock, *, producer_dir, expected):
        result = isolated_fixture_worker(row, directory, producer_dir, expected)
        seen.append((result["evidence"]["marker"], result["evidence"]["config"]))
        if len(seen) == 1:
            stub.write_text("raise RuntimeError('live source cannot be used')\n")
            (repo / pilot.CONFIG).write_text('{"continuation":{"initial_step":123}}')
        return result

    report = confirmation.execute(repo, destination, launch=True, runner=worker)
    assert report["charged_jobs"] == 6
    assert seen == [("frozen", 0.04)] * 6
    assert all(
        attempt["observed_producer"] == attempt["expected_producer"]
        for control in report["controls"].values()
        for attempt in control["attempts"]
    )


def isolated_fixture_worker(row, directory, producer_dir, expected):
    input_path, output = directory / "fixture-input.json", directory / "fixture-output.json"
    input_path.write_text(json.dumps(row))
    subprocess.run(
        (*frozen.command(producer_dir, expected), str(input_path), str(output)),
        check=True,
        timeout=15,
    )
    evidence = json.loads(output.read_text())
    observed = directory / frozen.OBSERVATION
    return {
        "status": evidence["status"],
        "evidence": evidence,
        "observed_producer": json.loads(observed.read_text()) if observed.exists() else None,
    }


def test_worker_refuses_frozen_bytes_changed_after_parent_check(allocation):
    repo, destination, _, _ = allocation

    def tamper(_repo, row, directory, _lock, *, producer_dir, expected):
        config = producer_dir / frozen.CONFIG
        original = config.read_bytes()
        config.write_bytes(original + b"\n")
        try:
            return isolated_fixture_worker(row, directory, producer_dir, expected)
        finally:
            config.write_bytes(original)

    report = confirmation.execute(repo, destination, launch=True, runner=tamper)
    assert report["charged_jobs"] == 1
    first = report["controls"][next(iter(reference.CONTROLS))]["attempts"][0]
    assert first["status"] == "producer_mismatch"
    assert (
        first["observed_producer"]["solver_config_sha256"]
        != (first["expected_producer"]["solver_config_sha256"])
    )


def test_supersession_preserves_charge_and_qualifies_complete_single_producer_triple(allocation):
    repo, destination, producer, _ = allocation
    policy = SF4ContinuationSettings.from_solver_config(
        json.loads((repo / pilot.CONFIG).read_text())
    )

    def successful(_repo, row, *_args, expected, **_kwargs):
        geometry = confirmation.SpatialFourBarGeometry.from_json_dict(
            row["geometry"]["standalone"]["geometry"]
        )
        problem = confirmation.FastLoopProblem(geometry)
        settings = refinement_settings(policy, row["refinement_divisor"])
        zero = (0.0,) * 7
        tangent = (1.0, *zero[1:])
        point = SF4BranchPoint(
            0.0,
            zero,
            zero,
            tangent,
            0.0,
            0,
            0.0,
            1.0,
            IndependentPointAudit(0.0, 0.0, 0.0, 0.0, True),
        )
        end = replace(point, arclength=2.0)
        event = ContinuationEvent(
            EventKind.PHYSICAL_RETURN,
            2.0,
            zero,
            (
                ("physical_distance", "0"),
                ("u_cross_distance", "0"),
                ("section", "0"),
                ("tangent_dot", "1"),
            ),
        )
        ray = SF4RayTrace(1, (point, end), (), (event,), TerminationReason.RETURNED_PHYSICAL, True)
        trace = SF4ComponentTrace(
            problem.problem_id,
            geometry.geometry_sha256,
            SeedCorrection(SeedStatus.ACCEPTED, zero, zero, 0.0, 0.0, 0, None),
            tangent,
            (ray, replace(ray, direction=-1)),
            settings,
        )
        behavior = build_component_behavior(
            problem,
            trace,
            solver_config_sha256=expected["solver_config_sha256"],
            component_id=row["case_id"] + ":seed",
        ).to_json_dict()
        sample = {name: 0.0 for name in pilot.SOURCE_RESIDUALS.values()}
        rays = [[sample, sample], [sample, sample]]
        return {
            "status": "returned_numerical",
            "observed_producer": expected,
            "evidence": {
                "case": row,
                "trace": json.loads(json.dumps(asdict(trace))),
                "output_samples": rays,
                "source_verification": pilot._source_verification(rays, geometry.reference_length),
                "behavior_status": "numerical_record_verified",
                "behavior": behavior,
                "observed_producer": expected,
            },
        }

    old = confirmation.execute(
        repo, destination, launch=True, runner=lambda *_, **_kw: {"status": "interrupted"}
    )
    producer["code_sha256"] = "corrected"
    confirmation.freeze(repo, destination)
    final = confirmation.execute(repo, destination, launch=True, runner=successful)
    first, second = final["controls"].values()
    assert first["attempts"][0]["producer_run"] == old["allocation_sha256"]
    assert first["issues"] == ["Mixed producer triple"]
    assert second["status"] == "qualified_numerical" and second["signed_winding"] == 0
    assert final["charged_jobs"] == 6
    assert confirmation.status(repo, destination) == final
