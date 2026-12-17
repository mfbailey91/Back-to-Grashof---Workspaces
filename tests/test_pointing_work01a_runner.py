"""Focused contract tests for the maintained Work 01A verifier."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/verify_pointing_work01a.sh"
# The smoke runner fingerprints every pre-existing untracked evidence byte
# before and after execution.  Preserving several full offline releases can
# legitimately make that safety check exceed the old 30-second test deadline.
RUNNER_TIMEOUT_SECONDS = 180


def _tool(path: Path, *, fail_hardening: bool = False) -> Path:
    failure = "exit 9" if fail_hardening else "exit 0"
    path.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"fake tool: $*\"\n"
        "case \"$*\" in\n"
        f"  *check_uru_hardening.cjs*) {failure} ;;\n"
        "esac\n"
        "exit 0\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return path


def _run(
    output: Path,
    python: Path,
    node: Path,
    *extra: str,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            str(RUNNER),
            "--output",
            str(output),
            "--archive-mode",
            "absent",
            "--profile",
            "smoke",
            "--python",
            str(python),
            "--node",
            str(node),
            *extra,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=RUNNER_TIMEOUT_SECONDS,
        check=False,
    )


def _gates(output: Path) -> dict[str, str]:
    rows = output.joinpath("gates.tsv").read_text(encoding="utf-8").splitlines()[1:]
    return {row.split("\t", 2)[0]: row.split("\t", 2)[1] for row in rows}


def test_smoke_runner_supports_paths_with_spaces_and_explicit_absent_mode(
    tmp_path: Path,
) -> None:
    tools = tmp_path / "fake tools"
    tools.mkdir()
    python = _tool(tools / "python executable")
    node = _tool(tools / "node executable")
    output = tmp_path / "evidence with spaces"

    completed = _run(output, python, node)

    assert completed.returncode == 0, completed.stderr
    gates = _gates(output)
    assert gates["environment"] == "PASS"
    assert gates["source_hardening"] == "PASS"
    assert gates["git_diff_check"] == "PASS"
    assert gates["archive_regeneration"] == "SKIP"
    assert gates["repository_writes"] == "PASS"
    manifest = json.loads(output.joinpath("manifest.json").read_text(encoding="utf-8"))
    assert manifest["archive_mode"] == "absent"
    assert manifest["profile"] == "smoke"
    assert manifest["history_actions"] == {"commit": False, "merge": False, "push": False}
    assert manifest["global_certificate_claimed"] is False
    assert output.joinpath("SHA256SUMS").read_text(encoding="utf-8")
    assert not ROOT.joinpath("+").exists()


def test_required_failure_propagates_after_independent_gates_continue(tmp_path: Path) -> None:
    python = _tool(tmp_path / "python")
    node = _tool(tmp_path / "node", fail_hardening=True)
    output = tmp_path / "failed run"

    completed = _run(output, python, node)

    assert completed.returncode != 0
    gates = _gates(output)
    assert gates["source_hardening"] == "FAIL"
    assert gates["git_diff_check"] == "PASS"
    assert gates["archive_regeneration"] == "SKIP"
    assert gates["repository_writes"] == "PASS"
    assert output.joinpath("manifest.json").is_file()


def test_present_mode_with_missing_archive_is_blocked(tmp_path: Path) -> None:
    python = _tool(tmp_path / "python")
    node = _tool(tmp_path / "node")
    output = tmp_path / "missing archive run"
    missing = tmp_path / "missing archive"
    completed = subprocess.run(
        [
            "bash",
            str(RUNNER),
            "--output",
            str(output),
            "--archive-mode",
            "present",
            "--archive-root",
            str(missing),
            "--profile",
            "smoke",
            "--python",
            str(python),
            "--node",
            str(node),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=RUNNER_TIMEOUT_SECONDS,
        check=False,
    )

    assert completed.returncode != 0
    assert _gates(output)["archive_root"] == "BLOCKED"


def test_present_mode_with_corrupt_archive_fails_comparison(tmp_path: Path) -> None:
    python = _tool(tmp_path / "python")
    node = _tool(tmp_path / "node")
    archive = tmp_path / "corrupt archive"
    archive.joinpath(
        "outputs/parameter_atlas/pa-overnight-20261209/confirmation"
    ).mkdir(parents=True)
    archive.joinpath("outputs/parameter_atlas/pa-direct-transect-20261211").mkdir(
        parents=True
    )
    output = tmp_path / "corrupt archive run"
    completed = subprocess.run(
        [
            "bash",
            str(RUNNER),
            "--output",
            str(output),
            "--archive-mode",
            "present",
            "--archive-root",
            str(archive),
            "--profile",
            "smoke",
            "--python",
            str(python),
            "--node",
            str(node),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=RUNNER_TIMEOUT_SECONDS,
        check=False,
    )

    assert completed.returncode != 0
    gates = _gates(output)
    assert gates["archive_root"] == "PASS"
    assert gates["archive_replay_compare"] == "FAIL"
    assert gates["archive_transect_compare"] == "FAIL"


@pytest.mark.parametrize("mode", ["", "automatic", "maybe"])
def test_runner_rejects_missing_or_ambiguous_archive_mode(tmp_path: Path, mode: str) -> None:
    command = ["bash", str(RUNNER), "--output", str(tmp_path / "out")]
    if mode:
        command.extend(["--archive-mode", mode])
    completed = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, timeout=10, check=False
    )
    assert completed.returncode == 2
