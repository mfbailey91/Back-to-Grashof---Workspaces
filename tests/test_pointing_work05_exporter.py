"""Fresh-directory and determinism checks for the Work05 source exporter."""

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
        [sys.executable, "-B", str(root / "scripts/run_pointing_work05.py"), str(output)],
        cwd=root,
        check=False,
        env=environment,
        text=True,
        capture_output=True,
        timeout=120,
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fresh_destinations_with_spaces_are_byte_identical(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    first = tmp_path / "first Work05 evidence"
    second = tmp_path / "second Work05 evidence"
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

    baseline = json.loads((first / "data/baseline-discriminator.json").read_text())
    assert baseline["old_behavior"]["admitted"] is False
    assert baseline["proposed_result"]["rotation_residual"] < 2e-15
    reference = json.loads((first / "data/reference-calculations.json").read_text())
    assert len(reference["legacy_geometry"]) == 6
    assert all(item["status"] == "UNCHANGED" for item in reference["legacy_geometry"])
    assert reference["actual_record_semantic_controls"] == {
        "marked_full": 6084,
        "partial_local_lifts": 6,
        "tested": 20736,
    }
    measured = json.loads((first / "data/measured-returns.json").read_text())
    assert measured["status"] == "NOT_RUN" and measured["returns"] == []
    numerical = json.loads((first / "data/new-numerical-estimates.json").read_text())
    assert {item["family"] for item in numerical["planar_lifts"]} == {"A", "B", "C"}
    assert {item["elbow_sign"] for item in numerical["planar_lifts"]} == {-1, 1}
    assert len(numerical["planar_lifts"]) == 36
    for item in numerical["planar_lifts"]:
        assert item["query_id"] in item["id"]
        assert len(item["lengths"]) == 3 and len(item["target"]) == 3
        assert isinstance(item["section_lambda"], float)
        assert item["locally_regular"] is True
        assert item["numerical_return"] == "NOT_RUN"
    gate_rows = (first / "gates.tsv").read_text().splitlines()
    assert any("20736 actual records; 6084 full" in row for row in gate_rows)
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
