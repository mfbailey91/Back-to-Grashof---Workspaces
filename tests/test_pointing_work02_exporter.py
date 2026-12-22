"""Deterministic fresh-directory controls for the Work 02 exporter."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from grashof_workspace.pointing_program import PointingLimitRecord


def _run(
    root: Path, output: Path, baseline: Path | None = None
) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(root / "src")
    arguments = [
        sys.executable,
        "-B",
        str(root / "scripts/run_pointing_work02.py"),
        str(output),
    ]
    if baseline is not None:
        arguments.extend(("--baseline-snapshot", str(baseline)))
    return subprocess.run(
        arguments,
        cwd=root,
        check=False,
        env=environment,
        text=True,
        capture_output=True,
        timeout=30,
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fresh_destinations_with_spaces_are_byte_identical(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    first = tmp_path / "first evidence run"
    second = tmp_path / "second evidence run"
    first_run = _run(root, first)
    second_run = _run(root, second)
    assert first_run.returncode == second_run.returncode == 0, (
        first_run.stderr,
        second_run.stderr,
    )
    first_files = sorted(path.relative_to(first) for path in first.rglob("*") if path.is_file())
    second_files = sorted(path.relative_to(second) for path in second.rglob("*") if path.is_file())
    assert first_files == second_files
    for relative in first_files:
        assert (first / relative).read_bytes() == (second / relative).read_bytes(), relative

    record = PointingLimitRecord.from_json(
        (first / "data/work02-record.json").read_text(encoding="utf-8")
    )
    assert record.measured_returns["status"] == "NOT_RUN"
    assert len(record.reference_calculations["cases"]) == 10  # type: ignore[arg-type]
    assert len(record.new_numerical_estimates["cases"]) == 5  # type: ignore[arg-type]
    discriminator = (first / "data/baseline-discriminator.json").read_text(
        encoding="utf-8"
    )
    assert '"limited_all_branch_api_present": false' in discriminator
    assert '"admitted_by_profile": true' in discriminator
    for line in (first / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        assert _sha256(first / relative) == digest


def test_nonempty_destination_fails_without_overwriting(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / "occupied"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")
    result = _run(root, output)
    assert result.returncode != 0
    assert "not empty" in result.stderr
    assert marker.read_text(encoding="utf-8") == "preserve"


@pytest.mark.parametrize("relative", ["data/reference-calculations.json", "gates.tsv"])
def test_named_release_files_exist(tmp_path: Path, relative: str) -> None:
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / "release"
    assert _run(root, output).returncode == 0
    assert (output / relative).is_file()


def test_prework_snapshot_is_copied_and_bound_by_checksums(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    snapshot = tmp_path / "captured baseline"
    snapshot.mkdir()
    names = (
        "HEAD",
        "branch",
        "status.txt",
        "tracked-through-work01a.diff",
        "tracked-through-work01a.stat",
        "untracked-files.txt",
        "work01a-release-hash.log",
    )
    for index, name in enumerate(names):
        (snapshot / name).write_text(f"fixture {index}\n", encoding="utf-8")
    output = tmp_path / "release with baseline"
    run = _run(root, output, snapshot)
    assert run.returncode == 0, run.stderr
    for name in names:
        assert (output / "baseline" / name).read_bytes() == (snapshot / name).read_bytes()
    for line in (output / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, relative = line.split("  ", 1)
        assert _sha256(output / relative) == digest
