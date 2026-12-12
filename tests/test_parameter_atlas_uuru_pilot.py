"""Exact mapping and checkpoint fixtures without solver jobs."""

import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from grashof_workspace.parameter_atlas.uuru import generate, parent_designs, source_config
from grashof_workspace.parameter_atlas.uuru_pilot import (
    _source_verification,
    _trace_status,
    _worker,
    execute,
    summarize,
    write_summary,
)
from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import MechanismGeometryRecord
from grashof_workspace.spatial_experiments.l5_behavior_atlas.uuru_geometry import (
    UURU_GEOMETRY_SCHEMA_ID,
    reconstruct_uuru_problem,
)
from grashof_workspace.spatial_fourbar_solver.constraints import (
    coordinate_slices,
    joint_transition_matrix,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SeedCorrection,
    SeedStatus,
    SF4ComponentTrace,
    SF4RayTrace,
    TerminationReason,
)
from grashof_workspace.spatial_fourbar_solver.geometry import _body_frame_from_world_attachments
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import StalePilotCheckpointError
from grashof_workspace.spatial_fourbar_solver.source_uuru import (
    _u_frame,
    adapt_source_uuru_problem,
    lift_fixed_lambda_coordinates,
)


def test_finite_angle_correspondence_of_both_open_paths():
    cfg = source_config(Path("."))
    parents = [p for p in parent_designs() if p.split == "train"]
    rng = np.random.default_rng(282)
    offsets = np.vstack((np.zeros(7), 0.1 * np.eye(7), rng.uniform(-2.5, 2.5, (20, 7))))
    for parent in (parents[0], parents[-1]):
        for slot in range(4):
            case = generate(parent, slot, cfg)
            record = MechanismGeometryRecord.from_payload(
                geometry_schema_id=UURU_GEOMETRY_SCHEMA_ID, payload=case["source"]
            )
            source = reconstruct_uuru_problem(record)
            x = np.array(case["query"].source_coordinates)
            exact = adapt_source_uuru_problem(source, x, fixed_lambda_map=True)
            physical_zero = source.independent_chain.evaluate(source.physical_q(x))
            shoulder = physical_zero.axes
            ground = _body_frame_from_world_attachments(
                shoulder[0].r, source.p_star, _u_frame(shoulder[1].w, shoulder[0].w)
            )
            world_from_ground = np.eye(4)
            world_from_ground[:3, :3], world_from_ground[:3, 3] = (
                ground.rotation,
                ground.translation,
            )
            tool = exact.geometry.joints[0]
            planted = exact.assembly.pose(tool.body_b)
            body_to_source = (np.asarray(ground.rotation) @ planted.rotation).T @ physical_zero.R
            tip = np.array((*tool.attachment_b.translation, 1.0))
            slices = coordinate_slices(exact.geometry)
            for offset in offsets:
                moved = lift_fixed_lambda_coordinates(x, offset)
                parts = [
                    joint_transition_matrix(j, offset[s])
                    for j, s in zip(exact.geometry.joints, slices, strict=True)
                ]
                virtual_pose = world_from_ground @ parts[0]
                physical_pose = world_from_ground @ np.linalg.inv(parts[1] @ parts[2] @ parts[3])
                expected = source.independent_chain.evaluate(source.physical_q(moved))
                assert virtual_pose[:3, :3] @ body_to_source == pytest.approx(
                    source.virtual_R(moved), abs=1e-12
                )
                assert physical_pose[:3, :3] @ body_to_source == pytest.approx(
                    expected.R, abs=1e-12
                )
                assert (physical_pose @ tip)[:3] == pytest.approx(expected.p, abs=1e-12)
            legacy = adapt_source_uuru_problem(source, x)
            legacy_motion = world_from_ground @ joint_transition_matrix(
                legacy.geometry.joints[0], np.array([0.12, 0.0])
            )
            moved_beta = lift_fixed_lambda_coordinates(x, [0.12, 0, 0, 0, 0, 0, 0])
            assert (
                np.linalg.norm(
                    legacy_motion[:3, :3] @ body_to_source - source.virtual_R(moved_beta)
                )
                > 0.01
            )


def test_interruption_resume_and_stale_receipt(tmp_path):
    rows = [
        {"case_id": "known", "status": "witness_verified"},
        {"case_id": "interrupted", "status": "witness_verified"},
        {"case_id": "no-geometry", "status": "generation_rejected", "reason": "fixture"},
    ]
    calls = []

    def first(_repo, row, _attempt, _lock):
        calls.append(row["case_id"])
        if row["case_id"] == "interrupted":
            raise KeyboardInterrupt
        return {"status": "partial_trace"}

    def recovered(_repo, row, _attempt, _lock):
        calls.append(row["case_id"])
        return {"status": "returned_numerical"}

    run = tmp_path / "run"
    meta = (Path.cwd(), run, tmp_path / "parent", {"identity": "fixture"}, rows)
    identity = {"digest": "code-config-a"}
    initial = execute(*meta, identity, limit=8, retry_interrupted=False, runner=first)
    assert [job["status"] for job in initial["jobs"]] == ["partial_trace", "interrupted"]
    snapshot = write_summary(run, summarize(run, rows, identity, initial))
    snapshot_bytes = snapshot.read_bytes()
    resumed = execute(*meta, identity, limit=8, retry_interrupted=True, runner=recovered)
    summary = summarize(run, rows, identity, resumed)
    assert write_summary(run, summary) != snapshot
    assert snapshot.read_bytes() == snapshot_bytes
    assert calls == ["known", "interrupted", "interrupted"]
    assert summary["charged_by_allocation"] == {"initial": 2, "shared": 1}
    assert summary["status_counts"] == {
        "partial_trace": 1,
        "returned_numerical": 1,
        "generation_rejected": 1,
    }
    with pytest.raises(StalePilotCheckpointError, match="stale"):
        execute(
            *meta, {"digest": "code-config-b"}, limit=8, retry_interrupted=True, runner=recovered
        )
    path = run / "known" / "1" / "receipt.json"
    damaged = json.loads(path.read_text())
    damaged["payload"]["status"] = "returned_numerical"
    path.write_text(json.dumps(damaged))
    with pytest.raises(StalePilotCheckpointError, match="payload hash"):
        execute(*meta, identity, limit=8, retry_interrupted=True, runner=recovered)
    assert len(calls) == 3


def test_unclean_exit_consumes_attempt_and_leaves_interrupted_receipt(tmp_path):
    rows = [{"case_id": "lost", "status": "witness_verified"}]
    run = tmp_path / "run"
    meta = (Path.cwd(), run, tmp_path / "parent", {"identity": "fixture"}, rows)

    def crash(*_):
        raise RuntimeError("crash after charge")

    with pytest.raises(RuntimeError, match="after charge"):
        execute(*meta, {}, limit=8, retry_interrupted=False, runner=crash)
    budget = execute(*meta, {}, limit=8, retry_interrupted=False, runner=crash)
    assert len(budget["jobs"]) == 1
    assert summarize(run, rows, {}, budget)["status_counts"] == {"interrupted": 1}


@pytest.mark.parametrize(
    ("seed_status", "status"),
    [
        (SeedStatus.PHYSICAL_SINGULAR, "physical_singular_witness"),
        (SeedStatus.CORRECTOR_FAILED, "continuation_seed_rejected"),
        (SeedStatus.ACCEPTED, "empty_trace"),
        (None, "invalid_witness"),
    ],
)
def test_worker_records_seed_disposition_without_source_samples(
    tmp_path, monkeypatch, seed_status, status
):
    from grashof_workspace.parameter_atlas import uuru_pilot
    from grashof_workspace.spatial_fourbar_solver import constraints, continuation

    case = generate(parent_designs()[0], 0, source_config(Path.cwd()))
    source_path = tmp_path / "input.json"
    output = tmp_path / "output.json"
    source_path.write_text(
        json.dumps(
            {
                "case_id": "fixture",
                "geometry": {
                    "source": case["source"],
                    "standalone": case["standalone"],
                    "standalone_witness": case["standalone_witness"],
                    "query": asdict(case["query"]),
                },
            }
        )
    )
    monkeypatch.setattr(uuru_pilot.signal, "alarm", lambda _: None)
    if seed_status is None:
        monkeypatch.setattr(constraints.FastLoopProblem, "residual", lambda *_: np.ones(6))

    def fixture_trace(fast, _independent, seed, settings):
        assert seed_status is not None
        correction = SeedCorrection(seed_status, tuple(seed), tuple(seed), 0.0, 0.0, 0, None)
        rays = tuple(
            SF4RayTrace(direction, (), (), (), TerminationReason.INVALID_SEED, False)
            for direction in (1, -1)
        )
        return SF4ComponentTrace(
            fast.problem_id, fast.geometry.geometry_sha256, correction, None, rays, settings
        )

    monkeypatch.setattr(continuation, "trace_component", fixture_trace)
    _worker(source_path, output)
    evidence = json.loads(output.read_text())
    assert evidence["status"] == status
    assert evidence["witness_admission"]["passed"] == (seed_status is not None)
    assert evidence["continuation_seed_status"] == seed_status
    assert evidence["source_verification"] == {
        "passed": False,
        "status": "not_evaluated",
        "sample_count": 0,
        "max_position_m": None,
        "max_orientation_rad": None,
        "max_pointing_norm": None,
    }


@pytest.mark.parametrize(
    ("position", "returned", "status"),
    [
        (0.0, False, "partial_trace"),
        (0.0, True, "returned_numerical"),
        (2.1e-8, True, "source_verification_failed"),
        (None, True, "source_verification_failed"),
    ],
)
def test_trace_verification_counts_every_sample(position, returned, status):
    passing = {
        "position_residual_m": 0.0,
        "orientation_residual_rad": 0.0,
        "pointing_residual_norm": 0.0,
    }
    rays = [[passing, {**passing, "position_residual_m": position}], [passing]]
    verification = _source_verification(rays, reference_length=2.0)
    trace = SimpleNamespace(
        seed=SimpleNamespace(status=SeedStatus.ACCEPTED),
        returned=returned,
        rays=[SimpleNamespace(points=ray) for ray in rays],
    )
    assert verification["sample_count"] == 3
    assert verification["passed"] == (position == 0.0)
    assert _trace_status(trace, verification) == status
