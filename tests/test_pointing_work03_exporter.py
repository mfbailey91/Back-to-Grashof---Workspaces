"""Fresh-directory and determinism checks for the Work 03 source exporter."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def _run(root: Path, output: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(root / "src")
    return subprocess.run(
        [sys.executable, "-B", str(root / "scripts/run_pointing_work03.py"), str(output)],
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
    first = tmp_path / "first Work 03 evidence"
    second = tmp_path / "second Work 03 evidence"
    first_run, second_run = _run(root, first), _run(root, second)
    assert first_run.returncode == second_run.returncode == 0, (
        first_run.stderr,
        second_run.stderr,
    )
    first_files = sorted(path.relative_to(first) for path in first.rglob("*") if path.is_file())
    second_files = sorted(path.relative_to(second) for path in second.rglob("*") if path.is_file())
    assert first_files == second_files
    for relative in first_files:
        assert (first / relative).read_bytes() == (second / relative).read_bytes()

    baseline = json.loads((first / "data/baseline-old-behavior.json").read_text())
    assert baseline["sampled_full_piece_count"] == 0
    assert baseline["emitted_contact_count"] == 0
    browser = json.loads((first / "data/browser-boundary.json").read_text())
    assert browser["status"] == "PASS"
    assert [event["radius"] for event in browser["rings"]] == [1, 7]
    reference = json.loads((first / "data/reference-calculations.json").read_text())
    assert [event["radius"] for event in reference["cases"][0]["events"]] == [1.0, 7.0]
    measured = json.loads((first / "data/measured-returns.json").read_text())
    assert measured["status"] == "NOT_RUN" and measured["returns"] == []
    for line in (first / "SHA256SUMS").read_text().splitlines():
        digest, relative_name = line.split("  ", 1)
        assert _sha256(first / relative_name) == digest


def test_nonempty_destination_is_not_overwritten(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    output = tmp_path / "occupied"
    output.mkdir()
    marker = output / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    run = _run(root, output)
    assert run.returncode != 0 and "not empty" in run.stderr
    assert marker.read_text(encoding="utf-8") == "keep"
