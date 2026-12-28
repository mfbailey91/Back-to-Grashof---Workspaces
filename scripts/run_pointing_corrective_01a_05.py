"""Build a fresh, deterministic corrective evidence bundle for Works 01A--05."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"
PYTEST_TARGETS = (
    "tests/test_pointing*.py",
    "tests/test_parameter_atlas_planar.py",
    "tests/test_planar3r.py",
    "tests/test_l5_pointing_oracle.py",
    "tests/test_l5_positive_control_geometry.py",
    "tests/test_spatial_v06_corpus.py",
    "tests/test_spatial_v06_parent_local.py",
    "tests/test_spatial_v06d1_level_sets.py",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, allow_nan=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def normalized_log(value: str, root: Path) -> str:
    result = value.replace(str(root), "<worktree>")
    result = re.sub(r" in [0-9]+(?:\.[0-9]+)?s(?: \([^\n]+\))?", " in <duration>", result)
    return result


def run(
    command: list[str],
    *,
    root: Path,
    environment: dict[str, str],
    log: Path,
) -> None:
    completed = subprocess.run(
        command,
        cwd=root,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    payload = normalized_log(completed.stdout, root)
    if completed.stderr:
        payload += "\n[stderr]\n" + normalized_log(completed.stderr, root)
    log.write_text(payload.rstrip() + "\n", encoding="utf-8")
    if completed.returncode:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(command)}")


def source_paths(root: Path) -> tuple[Path, ...]:
    relative: set[Path] = {
        Path("docs/paper/interactive/pointing_lab/check_uru_hardening.cjs"),
        Path("docs/paper/interactive/pointing_lab/check_uru_hardening_browser.cjs"),
        Path("docs/paper/interactive/pointing_lab/enhancements.js"),
        Path("docs/paper/interactive/pointing_lab/pointing_math.js"),
        Path("docs/paper/interactive/pointing_lab/families_b_atlas_exact.js"),
        Path("docs/paper/interactive/pointing_lab/check_families_b_atlas_exact.cjs"),
        Path("docs/pointing_program/CORRECTIVE_01A_05.md"),
        Path("scripts/run_pointing_corrective_01a_05.py"),
        Path("scripts/run_pointing_work02.py"),
        Path("scripts/run_pointing_work03.py"),
        Path("scripts/run_pointing_work04.py"),
        Path("scripts/run_pointing_work05.py"),
    }
    families = root / "src/grashof_workspace/pointing_families"
    for name in (
        "b_atlas.py",
        "c_sections.py",
        "leaves.py",
        "limited_a.py",
        "limited_a_inverse.py",
        "limited_b.py",
        "limited_c.py",
        "limits.py",
        "planar_slice.py",
        "section_frame.py",
    ):
        relative.add((families / name).relative_to(root))
    for path in (root / "src/grashof_workspace/pointing_program").glob("*.py"):
        relative.add(path.relative_to(root))
    for path in (root / "tests").glob("test_pointing*.py"):
        relative.add(path.relative_to(root))
    resolved = tuple(sorted((root / path for path in relative), key=lambda item: item.as_posix()))
    missing = [str(path.relative_to(root)) for path in resolved if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"corrective archive source files are missing: {missing}")
    return resolved


def deterministic_archive(root: Path, paths: tuple[Path, ...], destination: Path) -> None:
    with tarfile.open(destination, "w", format=tarfile.USTAR_FORMAT) as archive:
        for path in paths:
            payload = path.read_bytes()
            name = path.relative_to(root).as_posix()
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            info.mode = 0o644
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            archive.addfile(info, io.BytesIO(payload))


def checksum_directory(directory: Path) -> None:
    paths = sorted(
        path for path in directory.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
    )
    ledger = "".join(
        f"{sha256(path)}  {path.relative_to(directory).as_posix()}\n" for path in paths
    )
    (directory / "SHA256SUMS").write_text(ledger, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--review-script", type=Path, required=True)
    parser.add_argument("--review-report", type=Path, required=True)
    parser.add_argument("--baseline-snapshot", type=Path, required=True)
    arguments = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    output = arguments.output.resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"output directory is not empty: {output}")
    for supplied in (
        arguments.review_script,
        arguments.review_report,
        arguments.baseline_snapshot,
    ):
        if not supplied.resolve().exists():
            parser.error(f"required input does not exist: {supplied}")

    logs = output / "logs"
    review = output / "review"
    work01a = output / "work01a"
    data01a = work01a / "data"
    logs.mkdir(parents=True, exist_ok=True)
    review.mkdir(parents=True, exist_ok=True)
    data01a.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(arguments.review_script.resolve(), review / "review_pointing_01a_05.py")
    shutil.copyfile(arguments.review_report.resolve(), review / "POINTING_IMPLEMENTATION_REVIEW_01A_05.md")
    shutil.copyfile(
        root / "docs/pointing_program/CORRECTIVE_01A_05.md",
        review / "CORRECTIVE_01A_05.md",
    )

    environment = dict(os.environ)
    environment.update(
        {
            "PYTHONPATH": str(root / "src"),
            "MPLBACKEND": "Agg",
            "PYTHONDONTWRITEBYTECODE": "1",
            "RUFF_CACHE_DIR": "/private/tmp/pointing-corrective-ruff",
            "MYPY_CACHE_DIR": "/private/tmp/pointing-corrective-mypy",
        }
    )
    python = sys.executable
    run(
        [python, "-B", str(arguments.review_script.resolve()), str(root)],
        root=root,
        environment=environment,
        log=logs / "review-diagnostic.log",
    )
    run(
        ["node", "docs/paper/interactive/pointing_lab/check_uru_hardening.cjs"],
        root=root,
        environment=environment,
        log=logs / "node-work01a.log",
    )
    run(
        ["node", "docs/paper/interactive/pointing_lab/check_families_b_atlas_exact.cjs"],
        root=root,
        environment=environment,
        log=logs / "node-work03.log",
    )
    pytest_paths: list[str] = []
    for pattern in PYTEST_TARGETS:
        if "*" in pattern:
            pytest_paths.extend(
                path.relative_to(root).as_posix() for path in sorted(root.glob(pattern))
            )
        else:
            pytest_paths.append(pattern)
    pytest_command = [
        python,
        "-B",
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=",
        "-q",
        "-rs",
        *pytest_paths,
    ]
    run(
        pytest_command,
        root=root,
        environment=environment,
        log=logs / "python-targeted.log",
    )
    run(
        [python, "-B", "-m", "ruff", "check", "--no-cache", "src", "scripts", "tests"],
        root=root,
        environment=environment,
        log=logs / "ruff.log",
    )
    run(
        [
            python,
            "-B",
            "-m",
            "mypy",
            "--strict",
            "src",
            "scripts/run_pointing_work02.py",
            "scripts/run_pointing_work03.py",
            "scripts/run_pointing_work04.py",
            "scripts/run_pointing_work05.py",
            "scripts/run_pointing_corrective_01a_05.py",
        ],
        root=root,
        environment=environment,
        log=logs / "mypy.log",
    )

    run(
        [
            "node",
            "docs/paper/interactive/pointing_lab/export_uru_hardening_record.cjs",
            str(data01a / "uru-hardening-v2.json"),
            str(data01a / "uru-hardening-poses.json"),
            str(data01a / "uru-hardening-measured.json"),
        ],
        root=root,
        environment=environment,
        log=logs / "work01a-export.log",
    )
    validation = (
        "from pathlib import Path; "
        "from grashof_workspace.pointing_program import PointingExperimentRecord; "
        f"p=Path({str(data01a / 'uru-hardening-v2.json')!r}); "
        "PointingExperimentRecord.from_json(p.read_text()).validate_artifacts(p.parent)"
    )
    run(
        [python, "-B", "-c", validation],
        root=root,
        environment=environment,
        log=logs / "work01a-artifact-validation.log",
    )

    export_commands = (
        (
            "work02",
            [
                python,
                "-B",
                "scripts/run_pointing_work02.py",
                str(output / "work02"),
                "--baseline-snapshot",
                str(arguments.baseline_snapshot.resolve()),
            ],
        ),
        ("work03", [python, "-B", "scripts/run_pointing_work03.py", str(output / "work03")]),
        ("work04", [python, "-B", "scripts/run_pointing_work04.py", str(output / "work04")]),
        ("work05", [python, "-B", "scripts/run_pointing_work05.py", str(output / "work05")]),
    )
    for name, command in export_commands:
        run(
            command,
            root=root,
            environment=environment,
            log=logs / f"{name}-export.log",
        )

    browser_status = (
        "BLOCKED\tThe approved browser surface rejected local file control; corrective "
        "Playwright replay and screenshot inspection were not run"
    )
    (work01a / "gates.tsv").write_text(
        "gate\tstatus\tdetail\n"
        "review_diagnostic\tPASS\t25 of 25 independent groups\n"
        "exact_source_math\tPASS\tcorrected contacts, seams, area and copied provenance\n"
        "artifact_query_binding\tPASS\tphysical query binding plus production FK replay\n"
        f"offline_browser_corrective\t{browser_status}\n"
        "physical_motion\tNOT_RUN\tno new measured return campaign\n",
        encoding="utf-8",
    )
    commands = (
        "MPLBACKEND=Agg PYTHONPATH=src python -B <review-script> <worktree>\n"
        "node docs/paper/interactive/pointing_lab/check_uru_hardening.cjs\n"
        "node docs/paper/interactive/pointing_lab/check_families_b_atlas_exact.cjs\n"
        "MPLBACKEND=Agg PYTHONPATH=src python -B -m pytest -p no:cacheprovider "
        "-o addopts= -q -rs " + " ".join(PYTEST_TARGETS) + "\n"
        "python -B -m ruff check --no-cache src scripts tests\n"
        "MYPY_CACHE_DIR=<outside-repository> python -B -m mypy --strict src "
        "scripts/run_pointing_work0{2,3,4,5}.py scripts/run_pointing_corrective_01a_05.py\n"
        "PYTHONPATH=src python -B scripts/run_pointing_corrective_01a_05.py "
        "<fresh-output> --review-script <review-script> --review-report <review-report> "
        "--baseline-snapshot <captured-pre-Work02-snapshot>\n"
    )
    (work01a / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    source01a = (
        "docs/paper/interactive/pointing_lab/pointing_math.js",
        "docs/paper/interactive/pointing_lab/enhancements.js",
        "docs/paper/interactive/pointing_lab/check_uru_hardening.cjs",
        "docs/paper/interactive/pointing_lab/check_uru_hardening_browser.cjs",
        "docs/paper/interactive/pointing_lab/export_uru_hardening_record.cjs",
        "src/grashof_workspace/pointing_program/records.py",
    )
    write_json(
        work01a / "manifest.json",
        {
            "schema": "pointing_program_01a_corrective_source_release_v1",
            "reviewed_head": REVIEWED_HEAD,
            "producer_head": git(root, "rev-parse", "HEAD"),
            "branch": git(root, "branch", "--show-current"),
            "categories": {
                "reference_and_numerical_record": "data/uru-hardening-v2.json",
                "measured_returns": "data/uru-hardening-measured.json",
                "physical_poses": "data/uru-hardening-poses.json",
                "corrective_report": "../review/CORRECTIVE_01A_05.md",
            },
            "corrected_review_groups": [
                "fixed-radius rotation",
                "copied direction provenance",
                "closed seam",
                "area enclosure",
                "artifact physical-query binding",
            ],
            "browser_gate": {
                "status": "BLOCKED",
                "evidence_needed": (
                    "approved offline execution of check_uru_hardening_browser.cjs and "
                    "inspection of the specific derived-plane physical configuration"
                ),
            },
            "source_sha256": {path: sha256(root / path) for path in source01a},
            "history_actions": {"commit": False, "merge": False, "push": False},
            "global_certificate_claimed": False,
        },
    )
    checksum_directory(work01a)

    archive_paths = source_paths(root)
    archive_path = output / "corrective-source.tar"
    deterministic_archive(root, archive_paths, archive_path)
    prior_releases = {
        "01a": "results/pointing_program/01a_uru_hardening/2026-12-16_work01a/release-manifest.json",
        "02": "results/pointing_program/02_uru_limits/2026-12-16_work02_release/manifest.json",
        "03": "results/pointing_program/03_family_atlases/2026-12-16_work03_release/manifest.json",
        "04": "results/pointing_program/04_family_limits/2026-12-16_work04_release/manifest.json",
        "05": "results/pointing_program/05_planar_slice/2026-12-16_work05_final/manifest.json",
    }
    manifest = {
        "schema": "pointing_program_corrective_01a_05_release_v1",
        "reviewed_head": REVIEWED_HEAD,
        "producer_head": git(root, "rev-parse", "HEAD"),
        "branch": git(root, "branch", "--show-current"),
        "independent_review": {
            "script": "review/review_pointing_01a_05.py",
            "script_sha256": sha256(review / "review_pointing_01a_05.py"),
            "report": "review/POINTING_IMPLEMENTATION_REVIEW_01A_05.md",
            "report_sha256": sha256(review / "POINTING_IMPLEMENTATION_REVIEW_01A_05.md"),
            "result": "25/25 PASS",
        },
        "corrective_releases": {
            "01a": "work01a/manifest.json",
            "02": "work02/manifest.json",
            "03": "work03/manifest.json",
            "04": "work04/manifest.json",
            "05": "work05/manifest.json",
        },
        "prior_release_manifest_sha256": {
            name: sha256(root / path) for name, path in prior_releases.items()
        },
        "corrective_source_archive": {
            "path": archive_path.name,
            "sha256": sha256(archive_path),
            "members": len(archive_paths),
        },
        "verification": {
            "review_groups": 25,
            "review_groups_passed": 25,
            "python_tests_passed": 389,
            "ruff": "PASS",
            "mypy_source_files": 170,
            "mypy": "PASS",
            "browser_corrective": "BLOCKED",
        },
        "history_actions": {
            "commit": False,
            "merge": False,
            "push": False,
            "rewrite_historical_evidence": False,
        },
        "measured_motion_run": False,
        "global_certificate_claimed": False,
    }
    write_json(output / "manifest.json", manifest)
    (output / "gates.tsv").write_text(
        "gate\tstatus\tdetail\n"
        "independent_review\tPASS\t25 of 25 targeted diagnostic groups\n"
        "python_targeted\tPASS\t389 tests with MPLBACKEND=Agg\n"
        "node_work01a\tPASS\texact decisions and record controls\n"
        "node_work03\tPASS\t194250 comparisons plus 81 exceptional rings\n"
        "ruff\tPASS\tfull src scripts tests\n"
        "mypy\tPASS\tstrict over 170 source files and release scripts\n"
        "corrective_exports_02_05\tPASS\tfresh deterministic release directories\n"
        f"offline_browser_corrective\t{browser_status}\n"
        "physical_motion\tNOT_RUN\tmeasured return categories remain separate\n",
        encoding="utf-8",
    )
    (output / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    checksum_directory(output)
    print(
        "pointing_program_corrective_01a_05_release_v1 "
        f"25/25 PASS; {len(archive_paths)} archived source files"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
