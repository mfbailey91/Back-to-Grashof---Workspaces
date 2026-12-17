"""Package a verified Work 02C result without changing Git history.

The numerical and browser gates are run before this script.  This builder
checks their immutable inputs, records the dirty source state, and creates a
fresh deterministic review release.  It deliberately keeps reference
calculations, measured returns, and new numerical estimates in separate files.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"
MODEL_VERSION = "uru-02c-position-v3"
RELEASE_DATE = "2026-12-17"
POST_REVIEW_OVERLAYS = {"docs/paper/interactive/pointing_lab/README.md"}
STANDALONE_SHA256 = "408185abd878596db08b1538473f92ddd24bcd7995dea79bfe4d6b29e067db59"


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


def require_fresh(path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"release destination already exists: {path}")


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"expected a JSON object: {path}")
    return value


def read_json_rows(path: Path) -> list[dict[str, Any]]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise TypeError(f"expected a JSON array: {path}")
    rows: list[dict[str, Any]] = []
    for row in value:
        if not isinstance(row, dict):
            raise TypeError(f"expected JSON objects in {path}")
        rows.append(row)
    return rows


def object_member(row: dict[str, Any], key: str) -> dict[str, Any]:
    value = row.get(key)
    if not isinstance(value, dict):
        raise TypeError(f"expected object member {key!r}")
    return value


def int_member(row: dict[str, Any], key: str) -> int:
    value = row.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"expected integer member {key!r}")
    return value


def verify_checksum_manifest(root: Path, manifest: Path) -> int:
    if not manifest.is_file() or manifest.is_symlink():
        raise ValueError(f"missing or unsafe checksum manifest: {manifest}")
    listed: set[str] = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise ValueError(f"invalid checksum line in {manifest}: {line!r}")
        expected, relative = match.groups()
        parts = relative.split("/")
        if (
            relative.startswith("/")
            or "\\" in relative
            or any(part in {"", ".", ".."} for part in parts)
        ):
            raise ValueError(f"unsafe checksum path in {manifest}: {relative!r}")
        if relative in listed:
            raise ValueError(f"duplicate checksum path in {manifest}: {relative!r}")
        listed.add(relative)
        target = root / relative
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"missing or unsafe checksummed file: {target}")
        actual = sha256(target)
        if actual != expected:
            raise ValueError(f"checksum mismatch for {target}: {actual} != {expected}")
    if not listed:
        raise ValueError(f"empty checksum manifest: {manifest}")
    expected_paths: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"checksummed tree contains a symlink: {path}")
        if path.is_file() and path != manifest:
            expected_paths.add(path.relative_to(root).as_posix())
    if listed != expected_paths:
        missing = sorted(expected_paths - listed)
        extra = sorted(listed - expected_paths)
        raise ValueError(
            f"checksum manifest coverage mismatch: missing={missing}, extra={extra}"
        )
    return len(listed)


def copy_tree(source: Path, destination: Path) -> None:
    tree_hashes(source)
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store"),
    )


def tree_hashes(root: Path) -> dict[str, str]:
    if not root.is_dir():
        raise FileNotFoundError(root)
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix()):
        if path.is_symlink():
            raise ValueError(f"source tree contains a symlink: {path}")
        if path.is_file():
            hashes[path.relative_to(root).as_posix()] = sha256(path)
    if not hashes:
        raise ValueError(f"source tree is empty: {root}")
    return hashes


def lab_contains_matching_mesh_data(lab: Path, mesh_data: Path) -> bool:
    embedded = lab / "mesh-data"
    if not embedded.exists():
        return False
    if tree_hashes(embedded) != tree_hashes(mesh_data):
        raise ValueError("source Lab contains different generated mesh-data")
    return True


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def zip_member(name: str, payload: bytes) -> tuple[zipfile.ZipInfo, bytes]:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info, payload


def build_offline_zip(lab: Path, standalone: Path, destination: Path) -> None:
    members: list[tuple[str, bytes]] = []
    for path in sorted(lab.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or path.is_symlink():
            continue
        members.append(
            (f"Pointing_Lab_02C/{path.relative_to(lab).as_posix()}", path.read_bytes())
        )
    members.append(("Pointing_Lab_02C/URU_02C.html", standalone.read_bytes()))
    build_info = json.dumps(
        {
            "entry_points": ["index.html", "review.html", "uru.html", "URU_02C.html"],
            "model_version": MODEL_VERSION,
            "network_resources_required": False,
            "reviewed_head": REVIEWED_HEAD,
            "schema": "pointing_lab_02c_offline_v1",
        },
        allow_nan=False,
        indent=2,
        sort_keys=True,
    ).encode() + b"\n"
    members.append(("Pointing_Lab_02C/BUILD_INFO.json", build_info))
    if len({name for name, _ in members}) != len(members):
        raise ValueError("duplicate offline ZIP member")
    with zipfile.ZipFile(
        destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for name, payload in sorted(members):
            info, data = zip_member(name, payload)
            archive.writestr(
                info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
            )


def validate_offline_zip(path: Path) -> int:
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("offline ZIP failed CRC validation")
        names = archive.namelist()
        if names != sorted(names) or len(names) != len(set(names)):
            raise ValueError("offline ZIP members are not unique and sorted")
        required = {
            "Pointing_Lab_02C/URU_02C.html",
            "Pointing_Lab_02C/index.html",
            "Pointing_Lab_02C/mesh-data/centroids.csv",
            "Pointing_Lab_02C/mesh-data/summary.js",
            "Pointing_Lab_02C/review.html",
            "Pointing_Lab_02C/uru.html",
            "Pointing_Lab_02C/uru_model.js",
            "Pointing_Lab_02C/uru_position.js",
        }
        missing = required - set(names)
        if missing:
            raise ValueError(f"offline ZIP is missing {sorted(missing)}")
        if MODEL_VERSION.encode() not in archive.read("Pointing_Lab_02C/uru_model.js"):
            raise ValueError("offline ZIP does not contain the 02C solver identity")
        if b"mesh-data/summary.js" not in archive.read("Pointing_Lab_02C/review.html"):
            raise ValueError("offline review page is not bound to the mesh review data")
    return len(names)


def write_sha256_ledger(root: Path) -> int:
    files = [
        path
        for path in sorted(root.rglob("*"), key=lambda item: item.as_posix())
        if path.is_file() and path != root / "SHA256SUMS"
    ]
    if any(path.is_symlink() for path in files):
        raise ValueError("release contains a symlink")
    payload = "".join(f"{sha256(path)}  {path.relative_to(root).as_posix()}\n" for path in files)
    (root / "SHA256SUMS").write_text(payload, encoding="utf-8")
    return len(files)


def patch_source_hashes(
    root: Path, kit: Path
) -> tuple[dict[str, str], dict[str, str], dict[str, dict[str, str]]]:
    specification = read_json(kit / "verification/patch-files.json")
    hashes: dict[str, str] = {}
    reviewed_hashes: dict[str, str] = {}
    overlays: dict[str, dict[str, str]] = {}
    for relative, row in specification.items():
        if not isinstance(row, dict) or not isinstance(row.get("after"), str):
            raise TypeError(f"invalid patch hash row for {relative}")
        target = root / relative
        actual = sha256(target)
        reviewed = row["after"]
        if actual != reviewed and relative not in POST_REVIEW_OVERLAYS:
            raise ValueError(f"current source differs from reviewed 02C output: {relative}")
        if actual != reviewed:
            overlays[relative] = {"current": actual, "reviewed": reviewed}
        hashes[relative] = actual
        reviewed_hashes[relative] = reviewed
    return hashes, reviewed_hashes, overlays


def validate_browser_captures(root: Path) -> dict[str, Any]:
    record = read_json(root / "browser-record.json")
    if record.get("schema") != "uru_02c_offline_browser_v1":
        raise ValueError("unexpected 02C browser-record schema")
    if record.get("model_version") != MODEL_VERSION:
        raise ValueError("02C browser record does not use Solver V3")
    if record.get("request_solver_version") != "uru-02c-direct-position-v3":
        raise ValueError("02C browser record does not use the V3 request solver")
    checks = record.get("checks")
    if not isinstance(checks, dict):
        raise TypeError("02C browser record has no checks object")
    review = checks.get("review")
    handoff = checks.get("section_handoff")
    lab = checks.get("articulated_lab")
    control = checks.get("clean_control")
    offline = checks.get("offline")
    if not isinstance(review, dict):
        raise TypeError("02C browser record is missing the review check")
    if not isinstance(handoff, dict):
        raise TypeError("02C browser record is missing the section-handoff check")
    if not isinstance(lab, dict):
        raise TypeError("02C browser record is missing the articulated-Lab check")
    if not isinstance(control, dict):
        raise TypeError("02C browser record is missing the clean-control check")
    if not isinstance(offline, dict):
        raise TypeError("02C browser record is missing the offline check")
    if review.get("default_arm") != "09" or review.get("excluded_centers") != 381:
        raise ValueError("02C browser record does not contain the arm 09 review control")
    if review.get("downloaded_centers") != 1858 or review.get("open_grid_points") != 0:
        raise ValueError("02C browser record does not contain the complete flagged-center download")
    if handoff.get("decision") != "NO" or handoff.get("geometry_id") != "09":
        raise ValueError("02C browser record does not contain the exact arm 09 NO handoff")
    if handoff.get("solver_version") != "uru-02c-direct-position-v3":
        raise ValueError("02C browser handoff used the wrong solver")
    if (
        lab.get("robot") is not True
        or lab.get("workspace_panes") != 2
        or lab.get("only_limited_route_selected") is not True
        or lab.get("exact_round_trip") is not True
    ):
        raise ValueError("02C articulated two-pane Lab control did not pass")
    if control != {"arm": "06", "triangles": 64260, "excluded_centers": 0}:
        raise ValueError("02C browser record does not contain the arm 06 clean control")
    if offline.get("console_errors") != 0 or offline.get("network_requests") != 0:
        raise ValueError("02C browser run was not clean and offline")
    screenshots = record.get("screenshots")
    screenshot_hashes = record.get("screenshots_sha256")
    if not isinstance(screenshots, list) or not isinstance(screenshot_hashes, dict):
        raise TypeError("02C browser record has no screenshot ledger")
    if len(screenshots) != 4 or set(screenshots) != set(screenshot_hashes):
        raise ValueError("02C browser screenshot ledger is incomplete")
    for name in screenshots:
        if not isinstance(name, str) or Path(name).name != name:
            raise ValueError(f"unsafe 02C browser screenshot name: {name!r}")
        target = root / name
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"missing or unsafe 02C browser screenshot: {target}")
        if sha256(target) != screenshot_hashes[name]:
            raise ValueError(f"02C browser screenshot checksum mismatch: {target}")
    return record


def release_data(
    kit: Path, mesh_data: Path
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    verification = kit / "verification"
    python_ledger = read_json(verification / "ledger-python.json")
    js_ledger = read_json(verification / "ledger-js.json")
    full = read_json(verification / "full.json")
    centers = read_json(verification / "centers_after.json")
    surface = read_json(verification / "arm02-surface.json")
    centroid_replay = read_json_rows(verification / "centroid-replay.json")
    expected_replay = {"NO": 136036, "UNKNOWN": 0, "YES": 22349}
    if object_member(python_ledger, "production_counts") != expected_replay:
        raise ValueError("Python historical replay counts do not match Work 02C")
    if object_member(js_ledger, "production_counts") != expected_replay:
        raise ValueError("JavaScript historical replay counts do not match Work 02C")
    if python_ledger.get("rows") != 158385 or js_ledger.get("rows") != 158385:
        raise ValueError("historical replay row count does not match Work 02C")
    if python_ledger.get("disagreements") != 0 or js_ledger.get("disagreements") != 0:
        raise ValueError("historical replay contains a disagreement")
    expected_centers = {
        "inside": 483228,
        "FULL": 0,
        "PARTIAL": 288596,
        "NONE": 194632,
        "UNKNOWN": 0,
        "coverageOpen": 0,
        "positionOpen": 0,
    }
    if object_member(centers, "total") != expected_centers:
        raise ValueError("center-section totals do not match Work 02C")
    full_all = object_member(full, "all")
    if full_all.get("targets") != 5973 or full_all.get("directions") != 56564:
        raise ValueError("FULL challenge dimensions do not match Work 02C")
    if object_member(full_all, "classification").get("UNKNOWN") != 601:
        raise ValueError("mixed-classification UNKNOWN count does not match Work 02C")
    if object_member(full_all, "library").get("UNKNOWN") != 288:
        raise ValueError("direction-solver UNKNOWN count does not match Work 02C")
    if object_member(full_all, "independent").get("YES") != 56564:
        raise ValueError("independent FULL challenge is incomplete")
    if full_all.get("failures") != 0:
        raise ValueError("independent FULL challenge contains a failure")
    triangle_count = sum(int_member(row, "triangles") for row in centroid_replay)
    replay_no = sum(int_member(object_member(row, "audit"), "no") for row in centroid_replay)
    replay_unknown = sum(
        int_member(object_member(row, "audit"), "unknown") for row in centroid_replay
    )
    if len(centroid_replay) != 11 or triangle_count != 734164:
        raise ValueError("centroid replay dimensions do not match Work 02C")
    if replay_no != 1858 or replay_unknown != 0:
        raise ValueError("centroid replay decisions do not match Work 02C")
    centroid_path = mesh_data / "centroids.csv"
    with centroid_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        expected_fields = ["arm", "face_1_based", "x", "y", "z", "decision", "reason"]
        if reader.fieldnames != expected_fields:
            raise ValueError("centroid CSV has an unexpected schema")
        centroid_rows = list(reader)
    if len(centroid_rows) != 1858:
        raise ValueError("centroid CSV does not contain all 1,858 exclusions")
    if any(row.get("decision") != "NO" for row in centroid_rows):
        raise ValueError("centroid CSV contains a decision other than proved NO")
    identities = {(row.get("arm"), row.get("face_1_based")) for row in centroid_rows}
    if len(identities) != len(centroid_rows):
        raise ValueError("centroid CSV contains a duplicate arm/face identity")
    facts: dict[str, Any] = {
        "center_section_samples": expected_centers["inside"],
        "center_position_open": expected_centers["positionOpen"],
        "direction_solver_unknown": object_member(full_all, "library")["UNKNOWN"],
        "full_challenge_directions": full_all["directions"],
        "historical_replay": expected_replay,
        "historical_replay_rows": python_ledger["rows"],
        "mesh_triangle_centers": triangle_count,
        "mixed_unknown": object_member(full_all, "classification")["UNKNOWN"],
        "triangle_centers_excluded": len(centroid_rows),
    }
    reference = {
        "center_sections": centers,
        "full_label_challenge": full,
        "global_certificate_claimed": False,
        "historical_replay_javascript": js_ledger,
        "historical_replay_python": python_ledger,
        "schema": "uru_02c_reference_calculations_v1",
    }
    measured = {
        "measured_returns": [],
        "physical_motion": "NOT_RUN",
        "schema": "uru_02c_measured_returns_v1",
    }
    estimates = {
        "arm02_shift_and_refinement_study": surface,
        "continuous_cell_containment_established": False,
        "excluded_triangle_centers": facts["triangle_centers_excluded"],
        "limited_mesh_quantitative_promotion": "BLOCKED",
        "mesh_interpretation": "visual diagnostic only",
        "sampled_grid_global_certificate": "BLOCKED",
        "schema": "uru_02c_new_numerical_estimates_v1",
    }
    return reference, measured, estimates, facts


def build_release(args: argparse.Namespace) -> dict[str, Any]:
    output = args.output.resolve()
    require_fresh(output)
    source_root = args.source_root.resolve()
    mesh_root = args.mesh_root.resolve()
    mesh_data = args.mesh_data.resolve()
    kit = args.kit_root.resolve()
    lab = args.lab.resolve()
    standalone = args.standalone.resolve()
    browser = args.browser_captures.resolve()
    builder_source = Path(__file__).resolve()
    lab_has_mesh_data = lab_contains_matching_mesh_data(lab, mesh_data)
    mesh_entries = verify_checksum_manifest(mesh_root, mesh_root / "SHA256SUMS")
    reference_entries = verify_checksum_manifest(
        kit / "reference-kit", kit / "reference-kit/SHA256SUMS"
    )
    if mesh_entries != 70:
        raise ValueError(f"expected 70 raw mesh checksum entries, found {mesh_entries}")
    mesh_manifest = read_json(mesh_root / "manifest.json")
    if mesh_manifest.get("model_version") != MODEL_VERSION:
        raise ValueError("mesh export does not use the 02C solver")
    obj_count = len(list((mesh_root / "meshes").glob("*.obj")))
    if obj_count != 59:
        raise ValueError(f"expected 59 OBJ files, found {obj_count}")
    if sha256(standalone) != STANDALONE_SHA256:
        raise ValueError("standalone HTML does not match the reviewed Work 02C input")
    browser_record = validate_browser_captures(browser)
    source_hashes, reviewed_source_hashes, post_review_overlays = patch_source_hashes(
        source_root, kit
    )
    reference, measured, estimates, facts = release_data(kit, mesh_data)
    pytest_match = re.search(
        r"(\d+) passed", (kit / "verification/pytest.log").read_text(encoding="utf-8")
    )
    if pytest_match is None or int(pytest_match.group(1)) != 446:
        raise ValueError("review kit does not record the 446-test selected suite")
    selected_python_passed = int(pytest_match.group(1))
    head = git(source_root, "rev-parse", "HEAD").strip()
    if head != REVIEWED_HEAD:
        raise ValueError(f"unexpected reviewed HEAD: {head}")
    baseline = {
        "branch.txt": git(source_root, "branch", "--show-current"),
        "head.txt": head + "\n",
        "status.txt": git(source_root, "status", "--short", "--branch"),
        "tracked.diff": git(source_root, "diff", "--binary", "--no-ext-diff"),
        "untracked-files.txt": git(
            source_root, "ls-files", "--others", "--exclude-standard"
        ),
    }
    output.mkdir(parents=True)
    for name in (
        "baseline",
        "browser",
        "data",
        "offline",
        "repro",
        "review",
        "standalone",
    ):
        (output / name).mkdir()
    for name, payload in baseline.items():
        (output / "baseline" / name).write_text(payload, encoding="utf-8")
    copy_tree(mesh_root, output / "meshes")
    copy_tree(lab, output / "explorer")
    if not lab_has_mesh_data:
        copy_tree(mesh_data, output / "explorer/mesh-data")
    copy_tree(browser, output / "browser/captures")
    copy_tree(kit / "reference-kit", output / "review/reference-kit")
    copy_tree(kit / "verification", output / "review/verification")
    for name in ("START_HERE.md", "URU_02C_Review.md", "URU_02C.patch"):
        shutil.copy2(kit / name, output / "review" / name)
    browser_note = (
        "# Final browser-gate note\n\n"
        "The preserved `URU_02C_Review.md` records the review-time browser gate as "
        "outstanding. It remains unchanged as historical evidence. The final "
        "assembly subsequently passed the dedicated offline arm 09 refined-atlas "
        "handoff, exact section, articulated two-pane Lab and arm 06 clean-control "
        "regression. See `../browser/captures/browser-record.json` and "
        "`../gates.tsv`.\n"
    )
    (output / "review/FINAL_BROWSER_NOTE.md").write_text(
        browser_note, encoding="utf-8"
    )
    shutil.copy2(standalone, output / "standalone/URU_02C.html")
    packaged_builder = output / "repro/build_pointing_work02c_release.py"
    shutil.copy2(builder_source, packaged_builder)
    write_json(output / "data/reference-calculations.json", reference)
    write_json(output / "data/measured-returns.json", measured)
    write_json(output / "data/new-numerical-estimates.json", estimates)
    replay_counts = facts["historical_replay"]
    gates = (
        "gate\tstatus\tdetail\n"
        "review_reference_checksums\tPASS\t2 immutable replay inputs verified\n"
        f"selected_python_suite\tPASS\t{selected_python_passed} selected tests with MPLBACKEND=Agg\n"
        f"historical_replay\tPASS\t{replay_counts['YES']} YES; {replay_counts['NO']} NO; {replay_counts['UNKNOWN']} UNKNOWN\n"
        f"center_sections\tPASS\t{facts['center_section_samples']} samples; {facts['center_position_open']} open positions\n"
        f"mixed_classification\tUNKNOWN\t{facts['mixed_unknown']} deliberately unresolved classifications remain\n"
        f"direction_solver\tUNKNOWN\t{facts['direction_solver_unknown']} independently reconstructed headings remain UNKNOWN in the project solver\n"
        f"limited_mesh_quantitative_promotion\tBLOCKED\t{facts['triangle_centers_excluded']} serialized triangle centers are excluded\n"
        "offline_browser\tPASS\tarm 09 exact review-to-Lab round trip; arm 06 clean control; 0 network and console errors\n"
        "sampled_grid_global_certificate\tBLOCKED\tno finite grid or local trace is promoted globally\n"
        "physical_motion\tNOT_RUN\tstatic configurations only\n"
    )
    (output / "gates.tsv").write_text(gates, encoding="utf-8")
    offline_zip = output / "offline/Pointing_Lab_02C.zip"
    build_offline_zip(output / "explorer", output / "standalone/URU_02C.html", offline_zip)
    zip_members = validate_offline_zip(offline_zip)
    command = " ".join(
        shlex.quote(str(value))
        for value in (
            args.python,
            "-B",
            packaged_builder,
            output.parent / "future_work02c_release",
            "--source-root",
            source_root,
            "--mesh-root",
            output / "meshes",
            "--mesh-data",
            output / "explorer/mesh-data",
            "--kit-root",
            output / "review",
            "--standalone",
            output / "standalone/URU_02C.html",
            "--browser-captures",
            output / "browser/captures",
            "--lab",
            output / "explorer",
        )
    )
    reproducible = (
        "#!/bin/sh\nset -eu\n"
        f"cd {shlex.quote(str(source_root))}\n"
        f"test ! -e {shlex.quote(str(output.parent / 'future_work02c_release'))}\n"
        f"PYTHONPATH=src MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 {command}\n"
        f"(cd {shlex.quote(str(output.parent / 'future_work02c_release'))} && shasum -a 256 -c SHA256SUMS)\n"
        f"unzip -t {shlex.quote(str(output.parent / 'future_work02c_release/offline/Pointing_Lab_02C.zip'))}\n"
    )
    (output / "reproducible-commands.log").write_text(reproducible, encoding="utf-8")
    manifest = {
        "artifacts": {
            "browser_evidence": "browser/captures/browser-record.json",
            "explorer": "explorer/index.html",
            "final_browser_note": "review/FINAL_BROWSER_NOTE.md",
            "mesh_review": "explorer/review.html",
            "meshes": "meshes",
            "offline_zip": "offline/Pointing_Lab_02C.zip",
            "release_builder": "repro/build_pointing_work02c_release.py",
            "standalone": "standalone/URU_02C.html",
        },
        "assembly_builder_sha256": sha256(packaged_builder),
        "baseline": {
            "branch": baseline["branch.txt"].strip(),
            "head": head,
            "status_record": "baseline/status.txt",
            "tracked_diff": "baseline/tracked.diff",
            "untracked_files": "baseline/untracked-files.txt",
        },
        "evidence_boundaries": {
            "continuous_cell_containment_established": False,
            "general_global_certificate": False,
            "limited_mesh_quantitative_promotion": "BLOCKED",
            "physical_motion": "NOT_RUN",
            "sampled_grid_global_certificate": "BLOCKED",
        },
        "git_history_actions": {
            "commit": False,
            "merge": False,
            "push": False,
            "reset": False,
            "stash": False,
        },
        "model_version": MODEL_VERSION,
        "offline_zip_members": zip_members,
        "offline_zip_sha256": sha256(offline_zip),
        "raw_mesh_checksum_entries": mesh_entries,
        "reference_checksum_entries": reference_entries,
        "release_date": RELEASE_DATE,
        "reviewed_patch_after_sha256": reviewed_source_hashes,
        "schema": "pointing_work02c_release_v1",
        "source_sha256": source_hashes,
        "post_review_overlays": post_review_overlays,
        "tests": {
            "center_section_samples": facts["center_section_samples"],
            "direction_solver_unknown": facts["direction_solver_unknown"],
            "full_challenge_directions": facts["full_challenge_directions"],
            "historical_replay": facts["historical_replay"],
            "historical_replay_rows": facts["historical_replay_rows"],
            "mesh_triangle_centers": facts["mesh_triangle_centers"],
            "mixed_unknown": facts["mixed_unknown"],
            "obj_files": obj_count,
            "python_selected_passed": selected_python_passed,
            "triangle_centers_excluded": estimates["excluded_triangle_centers"],
            "offline_browser": {
                "arm_06_excluded_centers": browser_record["checks"]["clean_control"]["excluded_centers"],
                "arm_09_excluded_centers": browser_record["checks"]["review"]["excluded_centers"],
                "downloaded_centers": browser_record["checks"]["review"]["downloaded_centers"],
                "network_requests": browser_record["checks"]["offline"]["network_requests"],
                "console_errors": browser_record["checks"]["offline"]["console_errors"],
            },
        },
    }
    write_json(output / "manifest.json", manifest)
    manifest["checksum_entries"] = write_sha256_ledger(output)
    write_json(output / "manifest.json", manifest)
    # The manifest changed when its ledger count was added; rebuild the ledger.
    manifest["checksum_entries"] = write_sha256_ledger(output)
    write_json(output / "manifest.json", manifest)
    write_sha256_ledger(output)
    return manifest


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("output", type=Path)
    result.add_argument("--source-root", type=Path, default=ROOT)
    result.add_argument("--mesh-root", type=Path, required=True)
    result.add_argument("--mesh-data", type=Path, required=True)
    result.add_argument("--kit-root", type=Path, required=True)
    result.add_argument("--standalone", type=Path, required=True)
    result.add_argument("--browser-captures", type=Path, required=True)
    result.add_argument(
        "--lab", type=Path, default=ROOT / "docs/paper/interactive/pointing_lab"
    )
    result.add_argument("--python", default=str(Path(sys.executable).resolve()))
    return result


def main() -> None:
    args = parser().parse_args()
    manifest = build_release(args)
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
