"""Work 02B regressions written before the direct position implementation."""

from __future__ import annotations

import importlib.util
import json
import math
import zipfile
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from grashof_workspace.pointing_families import limited_a
from grashof_workspace.pointing_families.limited_a_inverse import direction
from grashof_workspace.pointing_families.limited_a_position import (
    FiveStopFullPointingExclusion,
    position,
    radial_shell,
)
from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = json.loads(
    (ROOT / "docs/paper/interactive/pointing_lab/uru_02b_controls.json").read_text()
)


def _release_runner() -> ModuleType:
    path = ROOT / "scripts/run_pointing_work02b.py"
    spec = importlib.util.spec_from_file_location("run_pointing_work02b", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _profile(name: str) -> LimitProfile:
    raw = CONTROLS["profiles"][name]
    return LimitProfile.from_degrees(name=name, family="A", intervals=raw)


def test_locked_wrist_shell_is_exact_and_independent_of_direction_sampling() -> None:
    control = CONTROLS["locked_wrist_shell"]
    limits = LimitProfile.from_degrees(
        name="q5-locked-zero", family="A", intervals=control["limits"]
    )
    shell = radial_shell(tuple(control["lengths"]), limits)
    assert shell.status == "EXACT"
    np.testing.assert_allclose(shell.intervals, (tuple(control["radii"]),), atol=0.0)
    assert shell.volume == pytest.approx(control["volume"], rel=2e-14)
    for direction_count in (6, 54, 126, 254):
        result = position(
            tuple(control["lengths"]),
            tuple(control["witness_position"]),
            limits,
            direction_count=direction_count,
        )
        assert result.decision == "YES"
        assert result.direction_count_used == 0
        assert result.production_position_error < 2e-12
        assert result.independent_position_error < 2e-12


def test_locked_wrist_source_witness_matches_the_shared_control() -> None:
    control = CONTROLS["locked_wrist_shell"]
    q = np.deg2rad(control["witness_q_degrees"])
    pose = fk("A", tuple(control["lengths"]), q)
    np.testing.assert_allclose(pose.position, control["witness_position"], atol=2e-14)


def test_shared_authored_decimal_boundary_requests() -> None:
    for control in CONTROLS["boundary_requests"]:
        result = direction(
            tuple(control["lengths"]),
            np.asarray(control["position"]),
            np.asarray(control["direction"]),
            _profile(control["profile"]),
        )
        assert result.decision == control["expected"], control["id"]


def test_shared_narrow_direction_set_classifications() -> None:
    lengths = (1.0, 1.0, 0.25)
    yaw = (-math.radians(15), math.radians(15))
    elbow = (math.radians(80), math.radians(140))
    for control in CONTROLS["narrow_classification"]:
        result = limited_a.classify(lengths, control["position"], yaw, elbow)
        assert result.kind == control["expected"]


def test_shared_alternate_wrist_branch() -> None:
    control = CONTROLS["alternate_wrist"]
    result = direction(
        tuple(control["lengths"]),
        np.asarray(control["position"]),
        np.asarray(control["direction"]),
        LimitProfile.from_degrees(
            name="alternate-wrist", family="A", intervals=control["limits"]
        ),
    )
    assert result.decision == "YES"
    assert result.witness is not None and result.witness.source_angles is not None
    np.testing.assert_allclose(
        np.rad2deg(result.witness.source_angles),
        control["expected_q_degrees"],
        atol=2e-10,
    )


def test_reopening_wrist_pitch_retains_the_exact_ideal_shell() -> None:
    lengths = (1.0, 1.0, 0.25)
    for half_width in (0.0, 0.1, 1.0):
        joints = [None, None, None, None, (-half_width, half_width)]
        profile = LimitProfile.from_degrees(
            name=f"q5-plus-minus-{half_width}", family="A", intervals=joints
        )
        shell = radial_shell(lengths, profile)
        assert shell.status in {"EXACT", "CONSTRUCTIVE_LOWER_BOUND"}
        np.testing.assert_allclose(shell.intervals, ((0.25, 2.25),), atol=0.0)
        assert shell.volume_lower_bound == pytest.approx(47.647488579445195, rel=2e-14)


def test_five_stop_proof_excludes_full_pointing_but_not_reach() -> None:
    proof = FiveStopFullPointingExclusion.from_profile(
        (1.4, 1.1, 0.5), _profile("five")
    )
    assert proof.applicable
    case = CONTROLS["case03_exclusion"]
    exclusion = proof.excluded_direction(tuple(case["position"]))
    assert exclusion.decision == "NO"
    assert exclusion.direction == pytest.approx(tuple(case["direction"]), abs=3e-15)
    reach = position(
        tuple(case["lengths"]), tuple(case["position"]), _profile("five")
    )
    assert reach.decision == "YES"


def test_position_record_keeps_proof_witness_sample_and_unknown_separate() -> None:
    profile = LimitProfile.from_degrees(
        name="q5-pole-lock",
        family="A",
        intervals=[None, None, None, None, [90, 90]],
    )
    record = position((1.0, 1.0, 0.25), (0.0, 0.0, 0.25), profile)
    assert record.decision in {"YES", "UNKNOWN"}
    assert record.proof_status in {"PROVED", "NOT_PROVED"}
    assert record.sample_status in {"NOT_USED", "OBSERVED"}
    if record.decision == "UNKNOWN":
        assert record.unresolved_reason


def test_release_determinism_normalizes_nested_output_and_scopes_browser_rasters() -> None:
    runner = _release_runner()
    root = Path("/reviewed/worktree")
    output = root / "results/pointing_program/02b/release"
    kit = Path("/reviewed/kit")
    raw = f"{output}/meshes {kit}/reference {root}/src"
    assert runner.normalize(raw, root=root, output=output, kit=kit) == (
        "<output>/meshes <kit>/reference <worktree>/src"
    )
    screenshots = ["locked.png", "five-stop.png"]
    assert runner.deterministic_exclusions(screenshots) == {
        "browser/browser-record.json",
        "browser/locked.png",
        "browser/five-stop.png",
    }


def test_release_review_index_prefers_the_v2_robot_shell(tmp_path: Path) -> None:
    runner = _release_runner()
    index = tmp_path / "index.html"
    runner.build_review_index(index)
    html = index.read_text(encoding="utf-8")
    assert "v2/index.html?lab=v2&amp;family=A" in html
    assert "articulated V2 laboratory" in html
    assert 'href="uru-02b.html"' in html


def test_release_manifest_traces_the_v2_robot_shell_sources() -> None:
    runner = _release_runner()
    required = {
        "docs/paper/interactive/pointing_lab/check_v2_browser.cjs",
        "docs/paper/interactive/pointing_lab/v3.css",
        "docs/paper/interactive/pointing_lab/v3_base.js",
        "docs/paper/interactive/pointing_lab/articulated_robot.js",
        "docs/paper/interactive/pointing_lab/v2_preview.css",
        "docs/paper/interactive/pointing_lab/v2_preview.js",
        "docs/paper/interactive/pointing_lab/v2_direction_sphere.js",
        "docs/paper/interactive/pointing_lab/v2_pose.js",
        "docs/paper/interactive/pointing_lab/v2_overlays.js",
        "docs/paper/interactive/pointing_lab/workspace_atlas/mesh_view.js",
    }
    assert required <= set(runner.SOURCE_PATHS)


def test_offline_zip_leads_with_and_reopens_the_v2_shell(tmp_path: Path) -> None:
    runner = _release_runner()
    lab = tmp_path / "lab"
    lab.mkdir()
    (lab / "v2.html").write_text(
        '<script>const query=new URLSearchParams();query.set("lab","v2");</script>',
        encoding="utf-8",
    )
    (lab / "uru.html").write_text('<script src="uru_position.js"></script>', encoding="utf-8")
    (lab / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (lab / "uru_position.js").write_text("// solver", encoding="utf-8")
    (lab / "uru_request.js").write_text("// request", encoding="utf-8")
    explorer = tmp_path / "explorer.html"
    explorer.write_text("<!doctype html>", encoding="utf-8")
    offline = tmp_path / "Pointing_Lab_02B.zip"
    runner.build_offline_zip(lab, explorer, offline, {"v2.html": "test"})
    assert "primary V2 shell" in runner.validate_offline_zip(offline)
    with zipfile.ZipFile(offline) as archive:
        build_info = json.loads(archive.read("Pointing_Lab_02B/BUILD_INFO.json"))
    assert build_info["entry_points"][0] == "v2.html"
