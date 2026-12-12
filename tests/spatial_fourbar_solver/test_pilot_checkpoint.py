from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.constraints import (
    FastLoopProblem,
    IndependentBodyProblem,
)
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SF4ContinuationSettings,
    trace_component,
)
from grashof_workspace.spatial_fourbar_solver.corpus import (
    CorpusCase,
    CorpusSplit,
    generate_regular_case,
)
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry
from grashof_workspace.spatial_fourbar_solver.pilot import (
    ContinuationEvidencePolicy,
    PilotCaseRun,
)
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import (
    PilotCaseEvidence,
    animation_partial_path,
    animation_sidecar_path,
    build_pilot_report,
    render_resumable_animation,
    run_or_resume_pilot,
    write_deterministic_report,
)

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "a" * 40


def _short_case_run(
    case: CorpusCase,
    settings: SF4ContinuationSettings,
) -> PilotCaseRun:
    trace = trace_component(
        FastLoopProblem(case.geometry),
        IndependentBodyProblem(case.geometry),
        np.zeros(7),
        settings,
    )
    return PilotCaseRun(case, trace, 123.0, None, None, None, None)


def test_json_checkpoints_resume_to_byte_identical_report(tmp_path: Path) -> None:
    calls = {"case": 0, "deep": 0, "recovery": 0}

    def case_runner(
        case: CorpusCase,
        settings: SF4ContinuationSettings,
    ) -> PilotCaseRun:
        calls["case"] += 1
        return _short_case_run(case, settings)

    def deep_runner(
        run: PilotCaseRun,
        _settings: SF4ContinuationSettings,
        evidence_policy: ContinuationEvidencePolicy,
    ) -> dict[str, object]:
        calls["deep"] += 1
        return {
            "case_id": run.case.case_id,
            "family": run.case.family.value,
            "overlap_tolerance": evidence_policy.overlap_tolerance,
        }

    def recovery_runner(
        _settings: SF4ContinuationSettings,
    ) -> tuple[dict[str, object], ...]:
        calls["recovery"] += 1
        return ({"control_id": "test-control", "passed": True},)

    checkpoint_dir = tmp_path / "checkpoints"
    settings = SF4ContinuationSettings(maximum_steps_per_ray=1)
    first = run_or_resume_pilot(
        ROOT,
        COMMIT,
        checkpoint_dir,
        cases_per_family=1,
        include_deep_controls=True,
        settings=settings,
        case_runner=case_runner,
        deep_runner=deep_runner,
        recovery_runner=recovery_runner,
        enforce_source_identity=False,
    )
    assert calls == {"case": 6, "deep": 6, "recovery": 1}
    reproduction = {
        "working_directory": str(ROOT),
        "resume_command": "exact resume",
        "clean_reproduction_command": "exact clean reproduction",
    }
    first_report = build_pilot_report(
        first,
        ROOT,
        COMMIT,
        reproduction=reproduction,
    )
    output = tmp_path / "report.json"
    write_deterministic_report(output, first_report)
    first_bytes = output.read_bytes()

    resumed = run_or_resume_pilot(
        ROOT,
        COMMIT,
        checkpoint_dir,
        cases_per_family=1,
        include_deep_controls=True,
        settings=settings,
        case_runner=case_runner,
        deep_runner=deep_runner,
        recovery_runner=recovery_runner,
        enforce_source_identity=False,
    )
    assert calls == {"case": 6, "deep": 6, "recovery": 1}
    resumed_report = build_pilot_report(
        resumed,
        ROOT,
        COMMIT,
        reproduction=reproduction,
    )
    write_deterministic_report(output, resumed_report)

    assert output.read_bytes() == first_bytes
    assert resumed_report == first_report
    assert b"wall_seconds" not in first_bytes
    assert len(tuple((checkpoint_dir / "cases").glob("*.json"))) == 6
    assert len(tuple((checkpoint_dir / "deep_controls").glob("*.json"))) == 6
    assert not tuple(checkpoint_dir.rglob("*.pickle"))
    assert not tuple(checkpoint_dir.rglob("*.pkl"))


def _forbidden_renderer(
    _geometry: SpatialFourBarGeometry,
    _coordinates: tuple[tuple[float, ...], ...],
    _output: Path,
    *,
    maximum_frames: int,
    fps: int,
    dpi: int,
    label: str | None = None,
) -> Path:
    del maximum_frames, fps, dpi, label
    raise AssertionError("verified animation resume must not rerender")


def _invalid_renderer(
    _geometry: SpatialFourBarGeometry,
    _coordinates: tuple[tuple[float, ...], ...],
    output: Path,
    *,
    maximum_frames: int,
    fps: int,
    dpi: int,
    label: str | None = None,
) -> Path:
    del maximum_frames, fps, dpi, label
    Image.new("RGB", (1, 1)).save(output, format="GIF")
    return output


def test_gif_sidecar_rejects_renderer_that_violates_contract(tmp_path: Path) -> None:
    case = generate_regular_case(OrderedFamily.UURU, CorpusSplit.PILOT, 0)
    run = _short_case_run(case, SF4ContinuationSettings(maximum_steps_per_ray=3))
    evidence = PilotCaseEvidence(
        case=case,
        report_fragment={"case_id": case.case_id},
        animation_coordinates=run.animation_coordinates(),
        animation_source="direct_sf4_continuation",
        checkpoint_payload_sha256="b" * 64,
    )
    with pytest.raises(ValueError, match="render contract"):
        render_resumable_animation(
            evidence,
            tmp_path / "invalid.gif",
            ROOT,
            {"schema_version": "test", "code_commit": COMMIT},
            maximum_frames=4,
            fps=4,
            dpi=60,
            renderer=_invalid_renderer,
        )


def test_gif_sidecar_reuses_and_promotes_prepared_bytes(tmp_path: Path) -> None:
    case = generate_regular_case(OrderedFamily.UURU, CorpusSplit.PILOT, 0)
    run = _short_case_run(case, SF4ContinuationSettings(maximum_steps_per_ray=3))
    coordinates = run.animation_coordinates()
    evidence = PilotCaseEvidence(
        case=case,
        report_fragment={"case_id": case.case_id},
        animation_coordinates=coordinates,
        animation_source="direct_sf4_continuation",
        checkpoint_payload_sha256="b" * 64,
    )
    output = tmp_path / "motion.gif"
    run_identity = {"schema_version": "test", "code_commit": COMMIT}
    first_record = render_resumable_animation(
        evidence,
        output,
        ROOT,
        run_identity,
        maximum_frames=4,
        fps=4,
        dpi=60,
    )
    first_bytes = output.read_bytes()
    sidecar = animation_sidecar_path(output)
    first_sidecar_bytes = sidecar.read_bytes()

    resumed_record = render_resumable_animation(
        evidence,
        output,
        ROOT,
        run_identity,
        maximum_frames=4,
        fps=4,
        dpi=60,
        renderer=_forbidden_renderer,
    )
    assert resumed_record == first_record
    assert output.read_bytes() == first_bytes
    assert sidecar.read_bytes() == first_sidecar_bytes

    sidecar_payload = json.loads(sidecar.read_text(encoding="utf-8"))
    sidecar_payload["state"] = "PREPARED"
    sidecar.write_text(
        json.dumps(sidecar_payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    partial = animation_partial_path(output)
    output.replace(partial)
    promoted_record = render_resumable_animation(
        evidence,
        output,
        ROOT,
        run_identity,
        maximum_frames=4,
        fps=4,
        dpi=60,
        renderer=_forbidden_renderer,
    )

    assert promoted_record == first_record
    assert output.read_bytes() == first_bytes
    assert not partial.exists()
    completed = json.loads(sidecar.read_text(encoding="utf-8"))
    assert completed["state"] == "COMPLETE"
    assert completed["artifact"]["file_sha256"] == first_record["file_sha256"]
    provenance = completed["identity"]["render_provenance"]
    assert provenance["matplotlib_version"]
    assert provenance["pillow_version"]
    assert provenance["font_file_sha256"]
    assert provenance["pose_contract"].startswith("raw solved body poses")
