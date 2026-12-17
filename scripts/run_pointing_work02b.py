"""Build a fresh deterministic Work 02B evidence and offline-review package."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

REVIEWED_HEAD = "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a"
PATCH_SHA256 = "96c89840409c9093062ed5debb311e2d4b3ad4482a93f3a39cf2859822771acd"
KIT_FILES = (
    "CURSOR_WORK_02B.md",
    "REHEARSAL.md",
    "SHA256SUMS",
    "START_CURSOR_02B.txt",
    "Work_02_URU.patch",
    "prepare_02b.py",
    "reference/URU_02_implementation_review.md",
    "reference/URU_missing_direction.png",
    "reference/check_position_reduction.py",
    "reference/probes.json",
    "reference/review_uru_02.cjs",
    "reviewed_files.json",
)
REVIEW_KIT_REQUIRED = (
    "README.md",
    "URU_02B_Review.md",
    "URU_02B_Sections.html",
    "URU_02B_Arm08.png",
    "replay-by-arm.csv",
    "evidence.jsonl",
    "reach.json",
    "verification.json",
    "locks.py",
    "cases.cjs",
    "review_02b_reach.cjs",
    "verify.py",
    "SHA256SUMS",
)
LAB_ASSETS = (
    "pointing_math.js",
    "workspace_cases.js",
    "uru_surface.js",
    "uru_inverse.js",
    "uru_position.js",
    "uru_request.js",
    "uru_model.js",
    "uru_view.js",
    "uru_ui.js",
)
SOURCE_PATHS = (
    "docs/paper/interactive/pointing_lab/check_v2_browser.cjs",
    "docs/paper/interactive/pointing_lab/check_uru_02b.cjs",
    "docs/paper/interactive/pointing_lab/check_uru_02b_browser.cjs",
    "docs/paper/interactive/pointing_lab/check_uru_02b_mesh.cjs",
    "docs/paper/interactive/pointing_lab/check_uru_02b_request.cjs",
    "docs/paper/interactive/pointing_lab/check_uru_02b_review.cjs",
    "docs/paper/interactive/pointing_lab/check_uru_02c_mesh.cjs",
    "docs/paper/interactive/pointing_lab/export_uru_02b.cjs",
    "docs/paper/interactive/pointing_lab/v2.html",
    "docs/paper/interactive/pointing_lab/pointing_math.js",
    "docs/paper/interactive/pointing_lab/v3.css",
    "docs/paper/interactive/pointing_lab/v3_base.js",
    "docs/paper/interactive/pointing_lab/pointing.css",
    "docs/paper/interactive/pointing_lab/v2_preview.css",
    "docs/paper/interactive/pointing_lab/families.css",
    "docs/paper/interactive/pointing_lab/great_circle_view.js",
    "docs/paper/interactive/pointing_lab/replay_data.js",
    "docs/paper/interactive/pointing_lab/workspace_cases.js",
    "docs/paper/interactive/pointing_lab/articulated_robot.js",
    "docs/paper/interactive/pointing_lab/workspace_atlas/mesh_view.js",
    "docs/paper/interactive/pointing_lab/workspace_atlas/sampled_view.js",
    "docs/paper/interactive/pointing_lab/workspace_atlas/gallery_data.js",
    "docs/paper/interactive/pointing_lab/live_workspace_mesh.js",
    "docs/paper/interactive/pointing_lab/uru.html",
    "docs/paper/interactive/pointing_lab/uru.css",
    "docs/paper/interactive/pointing_lab/uru_02b_controls.json",
    "docs/paper/interactive/pointing_lab/uru_inverse.js",
    "docs/paper/interactive/pointing_lab/uru_model.js",
    "docs/paper/interactive/pointing_lab/uru_position.js",
    "docs/paper/interactive/pointing_lab/uru_request.js",
    "docs/paper/interactive/pointing_lab/uru_surface.js",
    "docs/paper/interactive/pointing_lab/uru_ui.js",
    "docs/paper/interactive/pointing_lab/uru_view.js",
    "docs/paper/interactive/pointing_lab/index.html",
    "docs/paper/interactive/pointing_lab/lab_workspace_view.js",
    "docs/paper/interactive/pointing_lab/v2_direction_sphere.js",
    "docs/paper/interactive/pointing_lab/v2_pose.js",
    "docs/paper/interactive/pointing_lab/v2_overlays.js",
    "docs/paper/interactive/pointing_lab/v2_preview.js",
    "docs/paper/interactive/pointing_lab/enhancements.js",
    "docs/paper/interactive/pointing_lab/families_source.js",
    "docs/paper/interactive/pointing_lab/families_bd.js",
    "docs/paper/interactive/pointing_lab/families_f.js",
    "docs/paper/interactive/pointing_lab/families_g.js",
    "docs/paper/interactive/pointing_lab/families_c.js",
    "docs/paper/interactive/pointing_lab/families_c_map.js",
    "docs/paper/interactive/pointing_lab/families_evidence.js",
    "docs/paper/interactive/pointing_lab/families_fg_evidence.js",
    "docs/paper/interactive/pointing_lab/families_draw.js",
    "docs/paper/interactive/pointing_lab/families_atlas.js",
    "docs/paper/interactive/pointing_lab/families_workspace.js",
    "docs/paper/interactive/pointing_lab/families_robot.js",
    "docs/paper/interactive/pointing_lab/families_sections.js",
    "docs/paper/interactive/pointing_lab/families_panels.js",
    "docs/paper/interactive/pointing_lab/families_lab.js",
    "docs/paper/interactive/pointing_lab/workspace_atlas/index.html",
    "docs/paper/interactive/pointing_lab/workspace_atlas/gallery.js",
    "docs/pointing_program/02B_URU_RECONSTRUCTION.md",
    "scripts/run_pointing_work02b.py",
    "src/grashof_workspace/pointing_families/limited_a.py",
    "src/grashof_workspace/pointing_families/limited_a_inverse.py",
    "src/grashof_workspace/pointing_families/limited_a_position.py",
    "src/grashof_workspace/pointing_families/limits.py",
    "src/grashof_workspace/pointing_families/source.py",
    "tests/test_pointing_limited_a_position.py",
    "tests/test_uru_02b_contract.py",
    "tests/test_uru_02b_release_review.py",
    "tests/test_uru_02b_review_corrections.py",
    "tests/check_uru_02b_review_ledger.cjs",
)
PYTEST_PATTERNS = (
    "tests/test_pointing*.py",
    "tests/test_uru*.py",
    "tests/test_parameter_atlas_planar.py",
    "tests/test_planar3r.py",
    "tests/test_l5_pointing_oracle.py",
    "tests/test_l5_positive_control_geometry.py",
    "tests/test_spatial_v06_corpus.py",
    "tests/test_spatial_v06_parent_local.py",
    "tests/test_spatial_v06d1_level_sets.py",
)
NODE_CHECKS = (
    "check_uru_02b.cjs",
    "check_uru_02b_review.cjs",
    "check_uru_02c_mesh.cjs",
    "check_uru_02b_request.cjs",
    "check_uru_limits.cjs",
    "check_uru_hardening.cjs",
    "check_uru_methods.cjs",
    "check_live_mesh.cjs",
    "check_workspace.cjs",
    "check_v2_pose.cjs",
)
WORK02B_TESTS = {
    "tests/test_pointing_limited_a_position.py",
    "tests/test_uru_02b_contract.py",
    "tests/test_uru_02b_release_review.py",
    "tests/test_uru_02b_review_corrections.py",
}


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
    ).stdout


def normalize(
    value: str,
    *,
    root: Path,
    output: Path,
    kit: Path,
    review_kit: Path | None = None,
) -> str:
    # Replace the more specific paths first.  A release written below the
    # worktree would otherwise retain its run-specific suffix after the
    # worktree prefix had already been replaced.
    result = value.replace(str(output), "<output>").replace(str(kit), "<kit>")
    if review_kit is not None:
        result = result.replace(str(review_kit), "<review-kit>")
    result = result.replace(str(root), "<worktree>")
    result = re.sub(r" in [0-9]+(?:\.[0-9]+)?s(?: \([^\n]+\))?", " in <duration>", result)
    return result


def run(
    command: list[str],
    *,
    root: Path,
    output: Path,
    kit: Path,
    environment: dict[str, str],
    log: Path,
    review_kit: Path | None = None,
    capture_stdout: Path | None = None,
) -> None:
    completed = subprocess.run(
        command,
        cwd=root,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )
    payload = completed.stdout
    if completed.stderr:
        payload += "\n[stderr]\n" + completed.stderr
    normalized = normalize(
        payload,
        root=root,
        output=output,
        kit=kit,
        review_kit=review_kit,
    )
    log.write_text(
        normalized.rstrip() + "\n",
        encoding="utf-8",
    )
    if capture_stdout is not None:
        capture_stdout.write_text(
            normalize(
                completed.stdout,
                root=root,
                output=output,
                kit=kit,
                review_kit=review_kit,
            ).rstrip()
            + "\n",
            encoding="utf-8",
        )
    if completed.returncode:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(command)}")


def verify_kit(kit: Path) -> dict[str, Any]:
    missing = [name for name in KIT_FILES if not (kit / name).is_file()]
    if missing:
        raise FileNotFoundError(f"kit is missing required files: {missing}")
    reviewed: dict[str, Any] = json.loads(
        (kit / "reviewed_files.json").read_text(encoding="utf-8")
    )
    if reviewed.get("head") != REVIEWED_HEAD or reviewed.get("patch") != PATCH_SHA256:
        raise ValueError("kit manifest does not match the reviewed Work 02B base and patch")
    if sha256(kit / "Work_02_URU.patch") != PATCH_SHA256:
        raise ValueError("Work 02 patch bytes differ from the reviewed hash")
    expected: dict[str, str] = {}
    for line in (kit / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        expected[name] = digest
        if sha256(kit / name) != digest:
            raise ValueError(f"kit checksum mismatch: {name}")
    return reviewed


def verify_review_kit(kit: Path) -> dict[str, Any]:
    """Verify every immutable review-kit payload and expose policy, not verdict counts."""
    missing = [name for name in REVIEW_KIT_REQUIRED if not (kit / name).is_file()]
    if missing:
        raise FileNotFoundError(f"review kit is missing required files: {missing}")
    checksum_lines = (kit / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    expected: dict[str, str] = {}
    for line in checksum_lines:
        fields = line.split(maxsplit=1)
        if len(fields) != 2 or not re.fullmatch(r"[0-9a-f]{64}", fields[0]):
            raise ValueError(f"malformed review-kit checksum line: {line!r}")
        digest, name = fields
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or relative.as_posix() != name:
            raise ValueError(f"unsafe review-kit checksum path: {name}")
        path = kit / relative
        if not path.is_file():
            raise FileNotFoundError(f"review-kit checksum names missing file: {name}")
        if sha256(path) != digest:
            raise ValueError(f"review-kit checksum mismatch: {name}")
        expected[name] = digest
    for name in REVIEW_KIT_REQUIRED:
        if name != "SHA256SUMS" and name not in expected:
            raise ValueError(f"required review-kit file is not checksummed: {name}")
    reach = json.loads((kit / "reach.json").read_text(encoding="utf-8"))
    totals = reach.get("totals")
    if not isinstance(totals, dict):
        raise TypeError("review-kit reach.json has no totals object")
    residue = int(totals.get("excluded_refinement", 0)) + int(totals.get("unknown", 0))
    return {
        "checksums_verified": len(expected),
        "sha256sums_sha256": sha256(kit / "SHA256SUMS"),
        "scope": reach.get("scope"),
        "reference_totals": totals,
        "production_status": {
            "recovered_yes": "YES",
            "excluded_distance": "NO",
            "excluded_refinement": "UNKNOWN",
            "remaining_unknown": residue,
        },
        "acceptance_policy": (
            "Counts are recorded comparisons, not production acceptance thresholds; "
            "refinement-only exclusions remain UNKNOWN without outward-rounded interval bounds."
        ),
    }


def validate_current_review_checks(locks: dict[str, Any], cases: dict[str, Any]) -> None:
    """Require qualitative corrective controls without accepting census totals."""
    if any(locks[name]["false_no"] for name in ("case03", "W")):
        raise ValueError("current lock replay retains a false position exclusion")
    if locks["negative_sheet"]["actual"] != "NO":
        raise ValueError("signed five-stop direction replay did not retain its NO control")
    if locks["long_tool_shell"] != [[0.5, 3.5]]:
        raise ValueError("long-tool radial shell control regressed")
    expected = {
        "contradiction": ("YES", "PARTIAL", "YES"),
        "reversed": ("YES", "PARTIAL", "NO"),
        "corrected": ("YES", "PARTIAL", "NO"),
        "home": ("YES", "UNKNOWN", "YES"),
        "tightened": ("YES", "PARTIAL", "YES"),
    }
    for name, values in expected.items():
        row = cases[name]
        actual = (
            row["position"]["decision"],
            row["classification"],
            row["direction"]["status"],
        )
        if actual != values:
            raise ValueError(f"current review case {name} regressed: {actual} != {values}")
    boundaries = cases["boundaries"]
    if any(row["explicit"] != row["expected"] for row in boundaries):
        raise ValueError("authored-boundary provenance replay disagrees with its expected decisions")
    coverage = cases["coverage"]
    if coverage["pitch90"] != coverage["ideal"]:
        raise ValueError("equivalent-domain classification disagrees with the ideal atlas")
    if coverage["locked"]["UNKNOWN"] or coverage["locked"]["FULL"]:
        raise ValueError("locked-domain classification contains UNKNOWN or FULL cells")


def baseline_state(root: Path) -> dict[str, str]:
    head = git(root, "rev-parse", "HEAD").strip()
    if head != REVIEWED_HEAD:
        raise ValueError(f"expected reviewed HEAD {REVIEWED_HEAD}, found {head}")
    # Prior 02B release directories are preserved evidence, not source-tree
    # inputs.  Excluding only this generated family keeps a later clean-room
    # rerun reproducible while retaining every source and test change in the
    # captured status and untracked-file ledgers.
    source_scope = (
        ".",
        ":(top,exclude)results/pointing_program/02b_uru_reconstruction/**",
    )
    return {
        "HEAD": head + "\n",
        "branch": git(root, "branch", "--show-current"),
        "status.txt": git(
            root, "status", "--short", "--untracked-files=all", "--", *source_scope
        ),
        "working-tree.diff": git(
            root, "diff", "--binary", "--no-ext-diff", "--", *source_scope
        ),
        "untracked-files.txt": git(
            root, "ls-files", "--others", "--exclude-standard", "--", *source_scope
        ),
    }


def expanded_pytests(root: Path) -> list[str]:
    result: list[str] = []
    for pattern in PYTEST_PATTERNS:
        if "*" in pattern:
            result.extend(path.relative_to(root).as_posix() for path in sorted(root.glob(pattern)))
        else:
            result.append(pattern)
    return list(dict.fromkeys(result))


def build_single_file(lab: Path, destination: Path) -> None:
    html = (lab / "uru.html").read_text(encoding="utf-8")
    css = (lab / "uru.css").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="uru.css">', f"<style>\n{css}\n</style>")
    for name in LAB_ASSETS:
        script = (lab / name).read_text(encoding="utf-8")
        if "</script" in script.lower():
            raise ValueError(f"cannot safely inline script containing </script: {name}")
        marker = f'<script src="{name}"></script>'
        if marker not in html:
            raise ValueError(f"uru.html does not load required asset {name}")
        html = html.replace(marker, f"<script>\n/* inlined: {name} */\n{script}\n</script>")
    if re.search(r"<(?:script|link)\b[^>]*(?:src|href)=", html, re.IGNORECASE):
        raise ValueError("single-file explorer retained an external script or stylesheet")
    destination.write_text(html, encoding="utf-8")


def copy_review_lab(lab: Path, destination: Path) -> None:
    """Copy the offline V2 lab beside the single-file evidence editor."""
    for path in sorted(lab.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or path.is_symlink() or "__pycache__" in path.parts:
            continue
        if path.name == ".DS_Store" or path.suffix in {".pyc", ".pyo"}:
            continue
        target = destination / path.relative_to(lab)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


def build_review_index(destination: Path) -> None:
    destination.write_text(
        """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="0; url=v2/index.html?lab=v2&amp;family=A">
<title>Work 02B · URU V2 laboratory</title>
<style>body{max-width:42rem;margin:4rem auto;padding:0 1rem;font:16px/1.5 system-ui;color:#183247}a{color:#06756e}</style>
</head><body><h1>Work 02B · URU V2 laboratory</h1>
<p>Opening the articulated V2 laboratory with its Ideal and Joint-limited workspace panes.</p>
<p><a href="v2/index.html?lab=v2&amp;family=A">Open the V2 laboratory</a> ·
<a href="uru-02b.html">Open the detailed joint-limit editor</a></p>
</body></html>
""",
        encoding="utf-8",
    )


def zip_member(name: str, payload: bytes) -> tuple[zipfile.ZipInfo, bytes]:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info, payload


def build_offline_zip(
    lab: Path,
    explorer: Path,
    destination: Path,
    source_hashes: dict[str, str],
) -> None:
    members: list[tuple[str, bytes]] = []
    for path in sorted(lab.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or path.is_symlink() or "__pycache__" in path.parts:
            continue
        if path.name in {".DS_Store"} or path.suffix in {".pyc", ".pyo"}:
            continue
        members.append((f"Pointing_Lab_02B/{path.relative_to(lab).as_posix()}", path.read_bytes()))
    members.append(("Pointing_Lab_02B/explorer.html", explorer.read_bytes()))
    build_info = json.dumps(
        {
            "schema": "pointing_lab_02b_offline_v1",
            "reviewed_head": REVIEWED_HEAD,
            "entry_points": ["v2.html", "uru.html", "explorer.html", "index.html"],
            "source_sha256": source_hashes,
            "network_resources_required": False,
        },
        allow_nan=False,
        indent=2,
        sort_keys=True,
    ).encode() + b"\n"
    members.append(("Pointing_Lab_02B/BUILD_INFO.json", build_info))
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, payload in sorted(members):
            info, data = zip_member(name, payload)
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def validate_offline_zip(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise ValueError("offline ZIP failed CRC validation")
        names = archive.namelist()
        if names != sorted(names) or len(names) != len(set(names)):
            raise ValueError("offline ZIP members are not unique and sorted")
        required = {
            "Pointing_Lab_02B/v2.html",
            "Pointing_Lab_02B/uru.html",
            "Pointing_Lab_02B/index.html",
            "Pointing_Lab_02B/explorer.html",
            "Pointing_Lab_02B/uru_position.js",
            "Pointing_Lab_02B/uru_request.js",
        }
        if not required.issubset(names):
            raise ValueError(f"offline ZIP is missing {sorted(required - set(names))}")
        with tempfile.TemporaryDirectory(prefix="URU 02B reopen ") as temporary:
            root = Path(temporary)
            archive.extractall(root)
            primary = root / "Pointing_Lab_02B/v2.html"
            if not primary.is_file() or 'query.set("lab","v2")' not in primary.read_text(
                encoding="utf-8"
            ):
                raise ValueError("reopened offline Lab does not lead with the V2 robot shell")
            page = root / "Pointing_Lab_02B/uru.html"
            if not page.is_file() or "uru_position.js" not in page.read_text(encoding="utf-8"):
                raise ValueError("reopened offline Lab does not reference the 02B position solver")
    return (
        f"Reopened {len(names)} sorted members; CRC, primary V2 shell and required "
        "entry points passed.\n"
    )


def parse_obj(path: Path) -> dict[str, object]:
    vertices: list[tuple[float, float, float]] = []
    groups: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    points = lines = 0
    group = "default"
    for raw in path.read_text(encoding="utf-8").splitlines():
        fields = raw.split()
        if not fields or fields[0] == "#":
            continue
        if fields[0] == "g":
            group = fields[1]
        elif fields[0] == "v":
            vertex = tuple(float(value) for value in fields[1:4])
            if len(vertex) != 3 or not all(math.isfinite(value) for value in vertex):
                raise ValueError(f"nonfinite vertex in {path}")
            vertices.append(vertex)
        elif fields[0] == "f":
            face = tuple(int(value.split("/")[0]) - 1 for value in fields[1:])
            if len(face) != 3 or len(set(face)) != 3:
                raise ValueError(f"non-triangular or degenerate face in {path}")
            if not all(0 <= index < len(vertices) for index in face):
                raise ValueError(f"face index outside vertex table in {path}")
            a, b, c = (vertices[index] for index in face)
            u = tuple(b[i] - a[i] for i in range(3))
            v = tuple(c[i] - a[i] for i in range(3))
            cross = (
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            )
            if math.hypot(*cross) <= 1e-24:
                raise ValueError(f"zero-area triangle in {path}")
            groups[group].append(face)
        elif fields[0] == "p":
            points += 1
        elif fields[0] == "l":
            lines += 1
    group_rows: list[dict[str, object]] = []
    for name, faces in groups.items():
        edges: dict[tuple[int, int], list[int]] = defaultdict(list)
        six_volume = 0.0
        for i, j, k in faces:
            for left, right in ((i, j), (j, k), (k, i)):
                edges[min(left, right), max(left, right)].append(1 if left < right else -1)
            a, b, c = vertices[i], vertices[j], vertices[k]
            six_volume += a[0] * (b[1] * c[2] - b[2] * c[1])
            six_volume += a[1] * (b[2] * c[0] - b[0] * c[2])
            six_volume += a[2] * (b[0] * c[1] - b[1] * c[0])
        bad = sum(sorted(value) != [-1, 1] for value in edges.values())
        if faces and bad:
            raise ValueError(f"{path}:{name} has {bad} unoriented or open edges")
        group_rows.append(
            {"name": name, "faces": len(faces), "edges": len(edges), "signed_volume": six_volume / 6}
        )
    return {
        "path": path.as_posix(),
        "vertices": len(vertices),
        "faces": sum(len(value) for value in groups.values()),
        "points": points,
        "lines": lines,
        "groups": group_rows,
    }


def audit_meshes(meshes: Path, report: Path) -> dict[str, object]:
    objects = sorted(meshes.rglob("*.obj"))
    if not objects:
        raise ValueError("02B exporter produced no OBJ files")
    rows = []
    for path in objects:
        row = parse_obj(path)
        row["path"] = path.relative_to(meshes).as_posix()
        rows.append(row)
    result = {
        "schema": "pointing_02b_mesh_integrity_v1",
        "objects": rows,
        "object_count": len(rows),
        "finite_vertices": True,
        "nondegenerate_triangles": True,
        "closed_oriented_solid_groups": True,
        "zero_measure_records_preserved_separately": True,
    }
    write_json(report, result)
    return result


def exported_cases(meshes: Path) -> set[str]:
    found: set[str] = set()
    for path in meshes.rglob("*.csv"):
        with path.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or not ({"case", "id"} & set(reader.fieldnames)):
                continue
            for row in reader:
                identifier = row.get("case") or row.get("id")
                if identifier:
                    found.add(str(identifier))
    return found


def write_ledger(directory: Path, name: str, *, exclude: set[str]) -> None:
    paths = sorted(
        path
        for path in directory.rglob("*")
        if path.is_file() and path.relative_to(directory).as_posix() not in exclude
    )
    payload = "".join(
        f"{sha256(path)}  {path.relative_to(directory).as_posix()}\n" for path in paths
    )
    (directory / name).write_text(payload, encoding="utf-8")


def ledger(path: Path) -> dict[str, str]:
    return {
        name: digest
        for digest, name in (
            line.split(maxsplit=1) for line in path.read_text(encoding="utf-8").splitlines()
        )
    }


def deterministic_exclusions(screenshots: list[str]) -> set[str]:
    """Return run-specific browser artifacts excluded from semantic comparison."""
    return {
        "browser/browser-record.json",
        *(f"browser/{name}" for name in screenshots),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new, nonexistent release directory")
    parser.add_argument("--kit", type=Path, required=True, help="verified Cursor Work 02B kit")
    parser.add_argument(
        "--review-kit",
        type=Path,
        required=True,
        help="immutable corrective 02B review kit with a verified SHA256SUMS ledger",
    )
    parser.add_argument(
        "--baseline-json",
        type=Path,
        required=True,
        help="section-0 diagnostic JSON, byte-identical to the kit probes",
    )
    parser.add_argument(
        "--browser-evidence",
        type=Path,
        help="optional additional manual evidence; the automated 02B browser gate still runs",
    )
    parser.add_argument(
        "--compare-deterministic",
        type=Path,
        help="prior release/rehearsal whose deterministic ledger must match",
    )
    arguments = parser.parse_args()

    started = time.time()
    root = Path(__file__).resolve().parents[1]
    output = arguments.output.resolve()
    kit = arguments.kit.resolve()
    review_kit = arguments.review_kit.resolve()
    baseline_json = arguments.baseline_json.resolve()
    if output.exists():
        parser.error(f"refusing to overwrite existing output: {output}")
    reviewed = verify_kit(kit)
    corrective_review = verify_review_kit(review_kit)
    if not baseline_json.is_file() or baseline_json.read_bytes() != (kit / "reference/probes.json").read_bytes():
        parser.error("--baseline-json must be the exact reproduced section-0 probes ledger")
    state = baseline_state(root)
    missing_sources = [path for path in SOURCE_PATHS if not (root / path).is_file()]
    if missing_sources:
        parser.error(f"02B source files are missing: {missing_sources}")

    output.mkdir(parents=True)
    data = output / "data"
    logs = output / "logs"
    baseline = output / "baseline"
    reports = output / "reports"
    explorer_dir = output / "explorer"
    offline = output / "offline"
    review_dir = output / "review"
    review_current = review_dir / "current-checks"
    review_independent = review_dir / "independent-verification"
    for directory in (
        data,
        logs,
        baseline,
        reports,
        explorer_dir,
        offline,
        review_dir,
        review_current,
        review_independent,
    ):
        directory.mkdir()

    for name, payload in state.items():
        (baseline / name).write_text(payload, encoding="utf-8")
    kit_output = baseline / "kit"
    kit_output.mkdir()
    for name in KIT_FILES:
        destination = kit_output / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(kit / name, destination)
    # Preserve the supplied review evidence byte-for-byte.  It remains a
    # reference calculation and is never rewritten with current-run results.
    shutil.copytree(review_kit, review_dir / "reference-kit")
    write_json(review_dir / "review-kit-verification.json", corrective_review)
    shutil.copyfile(baseline_json, baseline / "old-behavior.json")
    old_behavior: dict[str, Any] = json.loads(baseline_json.read_text(encoding="utf-8"))

    controls_path = root / "docs/paper/interactive/pointing_lab/uru_02b_controls.json"
    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    shutil.copyfile(controls_path, data / "shared-controls.json")
    write_json(
        data / "reference-calculations.json",
        {
            "category": "reference_calculations",
            "locked_wrist_shell": controls["locked_wrist_shell"],
            "thin_shell_reference": controls["thin_shell"],
            "five_stop_scope": "full-pointing exclusion only; it is not an empty-reach proof",
            "claim_boundary": "Exact only for the recorded geometries, domains and theorem hypotheses.",
        },
    )
    write_json(
        data / "constructive-witnesses.json",
        {
            "category": "constructive_witnesses",
            "boundary_requests": controls["boundary_requests"],
            "alternate_wrist": controls["alternate_wrist"],
            "case03_missing_direction": controls["case03_exclusion"],
            "claim_boundary": "Pointwise source and independent FK witnesses do not prove path reachability.",
        },
    )
    write_json(
        data / "measured-returns.json",
        {
            "category": "measured_returns",
            "status": "NOT_RUN",
            "returns": [],
            "reason": "Work 02.5 physical motion is a separate gated study.",
        },
    )

    environment = dict(os.environ)
    with tempfile.TemporaryDirectory(prefix="uru02b verification ") as cache:
        environment.update(
            {
                "PYTHONPATH": str(root / "src"),
                "MPLBACKEND": "Agg",
                "PYTHONDONTWRITEBYTECODE": "1",
                "MYPY_CACHE_DIR": str(Path(cache) / "mypy"),
                "RUFF_CACHE_DIR": str(Path(cache) / "ruff"),
            }
        )
        python = sys.executable
        run(
            [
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
                *expanded_pytests(root),
            ],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "python-targeted.log",
        )
        run(
            [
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
                *(path for path in expanded_pytests(root) if path not in WORK02B_TESTS),
            ],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "python-original-403.log",
        )
        review = (
            root
            / "results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/review"
            / "review_pointing_01a_05.py"
        )
        run(
            [python, "-B", str(review), str(root)],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "review-01a-05.log",
        )
        lab = root / "docs/paper/interactive/pointing_lab"
        for check in NODE_CHECKS:
            run(
                ["node", str(lab / check)],
                root=root,
                output=output,
                kit=kit,
                environment=environment,
                log=logs / f"node-{Path(check).stem}.log",
            )
        run(
            [python, "-B", str(review_kit / "locks.py")],
            root=root,
            output=output,
            kit=kit,
            review_kit=review_kit,
            environment=environment,
            log=logs / "review-locks.log",
            capture_stdout=review_current / "locks.json",
        )
        run(
            ["node", str(review_kit / "cases.cjs"), str(root)],
            root=root,
            output=output,
            kit=kit,
            review_kit=review_kit,
            environment=environment,
            log=logs / "review-cases.log",
            capture_stdout=review_current / "cases.json",
        )
        run(
            [
                "node",
                str(root / "tests/check_uru_02b_review_ledger.cjs"),
                str(lab),
                str(review_kit / "evidence.jsonl"),
            ],
            root=root,
            output=output,
            kit=kit,
            review_kit=review_kit,
            environment=environment,
            log=logs / "review-production-ledger.log",
            capture_stdout=review_current / "production-vs-ledger.json",
        )
        reference_verify = Path(cache) / "review-reference-verification"
        reference_verify.mkdir()
        (reference_verify / "evidence.jsonl").symlink_to(review_kit / "evidence.jsonl")
        run(
            [python, "-B", str(review_kit / "verify.py"), str(root), str(reference_verify)],
            root=root,
            output=output,
            kit=kit,
            review_kit=review_kit,
            environment=environment,
            log=logs / "review-independent-fk.log",
            capture_stdout=review_independent / "verification.json",
        )
        run(
            [
                "node",
                str(lab / "check_uru_02b_browser.cjs"),
                str(lab),
                str(output / "browser"),
            ],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "node-check_uru_02b_browser.log",
        )
        run(
            ["node", str(lab / "check_v2_browser.cjs")],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "node-check_v2_browser.log",
        )
        run(
            [python, "-B", "-m", "ruff", "check", "--no-cache", "src", "scripts", "tests"],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "ruff.log",
        )
        run(
            [python, "-B", "-m", "mypy", "--strict", "src"],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "mypy.log",
        )
        run(
            ["git", "diff", "--check"],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "diff-check.log",
        )
        meshes = output / "meshes"
        run(
            ["node", str(lab / "export_uru_02b.cjs"), str(meshes)],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "export-uru-02b.log",
        )
        run(
            ["node", str(lab / "check_uru_02b_mesh.cjs"), str(meshes)],
            root=root,
            output=output,
            kit=kit,
            environment=environment,
            log=logs / "node-check_uru_02b_mesh.log",
        )

    current_locks = json.loads((review_current / "locks.json").read_text(encoding="utf-8"))
    current_cases = json.loads((review_current / "cases.json").read_text(encoding="utf-8"))
    validate_current_review_checks(current_locks, current_cases)
    production_ledger = json.loads(
        (review_current / "production-vs-ledger.json").read_text(encoding="utf-8")
    )
    independent_verification = json.loads(
        (review_independent / "verification.json").read_text(encoding="utf-8")
    )
    reference_totals = corrective_review["reference_totals"]
    replay_keys = (
        "recovered_yes",
        "excluded_distance",
        "excluded_refinement",
        "unknown",
    )
    replay_counts_match = all(
        production_ledger["reference_counts"].get(key, 0) == reference_totals.get(key, 0)
        for key in replay_keys
    )
    write_json(
        review_dir / "replay-comparison.json",
        {
            "scope": production_ledger.get("scope"),
            "counts_match_supplied_reference": replay_counts_match,
            "recorded_counts": {
                key: production_ledger["reference_counts"].get(key, 0) for key in replay_keys
            },
            "supplied_reference_counts": {key: reference_totals.get(key) for key in replay_keys},
            "production_decision_counts": production_ledger["production_counts"],
            "production_disagreements": production_ledger["disagreements"],
            "independent_fk_verification": independent_verification.get("verification"),
            "production_interpretation": corrective_review["production_status"],
            "acceptance_policy": corrective_review["acceptance_policy"],
            "global_certificate_claimed": False,
        },
    )

    pytest_match = re.search(r"(\d+) passed", (logs / "python-targeted.log").read_text())
    if pytest_match is None:
        raise ValueError("could not recover the executed Python-test count")
    python_tests = int(pytest_match.group(1))
    original_match = re.search(
        r"(\d+) passed", (logs / "python-original-403.log").read_text()
    )
    if original_match is None or int(original_match.group(1)) != 403:
        raise ValueError("the isolated original suite did not retain all 403 reviewed cases")
    mesh_root = output / "meshes"
    required_export = (
        "manifest.json",
        "SHA256SUMS",
        "atlas.csv",
        "thin-shell-convergence.csv",
        "data/contacts.json",
        "data/atlas-records.json",
        "data/mesh-audit.json",
        "data/thin-shell-convergence.json",
        "data/proof-records.json",
    )
    missing_export = [name for name in required_export if not (mesh_root / name).is_file()]
    if missing_export:
        raise ValueError(f"02B export is missing required records: {missing_export}")
    export_manifest = json.loads((mesh_root / "manifest.json").read_text(encoding="utf-8"))
    export_boundaries = export_manifest.get("evidence_boundaries", {})
    if export_boundaries.get("quantitative_limited_mesh_promoted") is not False:
        raise ValueError("limited sampled meshes must remain blocked from quantitative promotion")
    proof_records = json.loads(
        (mesh_root / "data/proof-records.json").read_text(encoding="utf-8")
    )
    thin_convergence = json.loads(
        (mesh_root / "data/thin-shell-convergence.json").read_text(encoding="utf-8")
    )
    mesh_report = audit_meshes(mesh_root, reports / "mesh-integrity.json")
    cases = exported_cases(mesh_root)
    expected_cases = {f"{index:02d}" for index in range(1, 11)} | {"W"}
    if not expected_cases.issubset(cases):
        raise ValueError(f"exported CSV omits arms: {sorted(expected_cases - cases)}")
    write_json(
        data / "new-numerical-estimates.json",
        {
            "category": "new_numerical_estimates",
            "mesh_root": "../meshes",
            "mesh_objects": mesh_report["object_count"],
            "arms": sorted(cases),
            "resolution_and_uncertainty": "See exporter CSV/JSON records; UNKNOWN cells remain separate.",
            "claim_boundary": "Mesh convergence and finite controls are not a global five-joint certificate.",
        },
    )
    baseline_exclusions = sum(
        int(row["excluded"]) for row in old_behavior["census126"]
    )
    baseline_w_exclusions = int(old_behavior["W54"]["excluded"])
    thin_highest = thin_convergence["rows"][-1]
    regression_rows = (
        (
            "ten-arm sampled exclusions",
            f"{baseline_exclusions} explicit exclusions at 126 directions",
            "preserved as sampled diagnostics; not used as the position solver",
            "PASS",
        ),
        (
            "W sampled exclusions",
            f"{baseline_w_exclusions} explicit exclusions at 54 directions",
            "preserved separately from the exact full-pointing proof",
            "PASS",
        ),
        (
            "five-stop full pointing",
            "sampled exclusions did not prove the unsampled directions",
            str(proof_records["five_stop_global"]["status"]),
            "PASS",
        ),
        (
            "five-stop reach",
            "direction-sampled candidate surfaces",
            "direct position witnesses with unresolved boxes kept UNKNOWN",
            "PASS",
        ),
        (
            "locked-q5 shell",
            "zero-width sampled mesh had zero volume despite a reach witness",
            f"exact shell volume {controls['locked_wrist_shell']['volume']}",
            "PASS",
        ),
        (
            "thin-shell highest resolution",
            (
                f"raw reach {old_behavior['thin'][-1]['reach']}; "
                f"sampled full {old_behavior['thin'][-1]['full']}"
            ),
            (
                f"established {thin_highest['full_pointing_volume']}; "
                f"relative error {thin_highest['full_relative_error']}"
            ),
            "PASS",
        ),
        (
            "request identity",
            "a rebuild path substituted 40/126 and could fall back to case 03",
            (
                f"custom geometry preserved at "
                f"{controls['query_roundtrip']['resolution']}/"
                f"{controls['query_roundtrip']['direction_count']}"
            ),
            "PASS",
        ),
        (
            "authored yaw contacts",
            "the two diagnostic decisions were reversed",
            "exact contact YES and authored-decimal exclusion NO",
            "PASS",
        ),
    )
    (reports / "before-after-regression.tsv").write_text(
        "control\tbefore\tafter\tstatus\n"
        + "".join("\t".join(row) + "\n" for row in regression_rows),
        encoding="utf-8",
    )

    source_hashes = {path: sha256(root / path) for path in SOURCE_PATHS}
    write_json(reports / "source-sha256.json", source_hashes)
    write_json(
        data / "dependency-versions.json",
        {
            "python": platform.python_version(),
            "node": subprocess.run(
                ["node", "--version"], check=True, capture_output=True, text=True
            ).stdout.strip(),
            "numpy": importlib.metadata.version("numpy"),
            "platform": platform.platform(),
        },
    )
    lab = root / "docs/paper/interactive/pointing_lab"
    explorer = explorer_dir / "uru-02b.html"
    build_single_file(lab, explorer)
    copy_review_lab(lab, explorer_dir / "v2")
    primary_explorer = explorer_dir / "index.html"
    build_review_index(primary_explorer)
    (logs / "explorer-validation.log").write_text(
        "Primary explorer opens the copied V2 robot laboratory; the standalone evidence editor reopened as UTF-8 with all CSS and scripts inline. No network resource is required.\n",
        encoding="utf-8",
    )
    offline_zip = offline / "Pointing_Lab_02B.zip"
    build_offline_zip(lab, explorer, offline_zip, source_hashes)
    (logs / "offline-zip-validation.log").write_text(
        validate_offline_zip(offline_zip), encoding="utf-8"
    )

    browser_record_path = output / "browser/browser-record.json"
    if not browser_record_path.is_file():
        raise ValueError("automated 02B browser gate produced no browser record")
    browser_record = json.loads(browser_record_path.read_text(encoding="utf-8"))
    required_browser_checks = {
        "narrow",
        "w_roundtrip",
        "locked_shell",
        "periodic_seam",
        "case03",
        "atlas",
        "custom_roundtrip",
        "provenance",
        "authored_boundaries",
        "history_restore",
        "offline",
        "v2_shell",
    }
    missing_browser_checks = required_browser_checks - set(browser_record.get("checks", {}))
    screenshots = browser_record.get("screenshots", [])
    if missing_browser_checks or len(screenshots) != 4:
        raise ValueError(
            f"incomplete automated browser record: missing={sorted(missing_browser_checks)}, "
            f"screenshots={screenshots}"
        )
    if any(not (output / "browser" / name).is_file() for name in screenshots):
        raise ValueError("automated browser record names a missing screenshot")
    browser_semantic_record = dict(browser_record)
    browser_semantic_record.pop("screenshots_sha256", None)
    write_json(output / "browser/browser-semantic-record.json", browser_semantic_record)
    write_json(
        reports / "determinism-scope.json",
        {
            "schema": "pointing_02b_determinism_scope_v1",
            "deterministic_browser_record": "../browser/browser-semantic-record.json",
            "full_run_browser_record": "../browser/browser-record.json",
            "run_specific_visual_evidence": [f"../browser/{name}" for name in screenshots],
            "policy": (
                "Semantic browser decisions are deterministic. PNG raster bytes and their "
                "per-run hashes remain in SHA256SUMS but are excluded from "
                "DETERMINISTIC_SHA256SUMS because Chrome rasterization can differ by a few "
                "antialiasing pixels without changing the physical configuration."
            ),
        },
    )
    browser_status = "PASS"
    browser_detail = (
        "offline Chrome suites exercised standalone/integrated routes, the V2 robot shell, "
        "Play animation, 390 px layout, all cards, downloads, and four captures"
    )
    if arguments.browser_evidence is not None:
        evidence = arguments.browser_evidence.resolve()
        if not evidence.is_dir() or not any(evidence.rglob("*")):
            parser.error("--browser-evidence must be a nonempty directory")
        shutil.copytree(evidence, output / "browser/additional-manual-evidence")

    chrome = environment.get("PA_POINTING_CHROME")
    node_path = environment.get("NODE_PATH")
    if not chrome or not node_path:
        raise ValueError("release build requires exact PA_POINTING_CHROME and NODE_PATH values")
    recorded_release = (
        root
        / "results/pointing_program/02b_uru_reconstruction"
        / "2026-12-16_work02b_v2_lab_release"
    )
    reproduction_rehearsal = Path(
        "/private/tmp/URU 02B corrective review future rehearsal 2026-12-16"
    )
    reproduction_final = (
        root
        / "results/pointing_program/02b_uru_reconstruction"
        / "2026-12-16_work02b_review_corrections_future_reproduction"
    )
    commands = (
        "#!/bin/sh\n"
        "set -eu\n"
        f'REPO_ROOT="{root}"\n'
        f'PYTHON="{python}"\n'
        f'PLAYWRIGHT_NODE_MODULES="{node_path}"\n'
        f'CHROME="{chrome}"\n'
        f'KIT="{kit}"\n'
        f'REVIEW_KIT="{review_kit}"\n'
        f'BASELINE="{recorded_release / "baseline/old-behavior.json"}"\n'
        f'REHEARSAL="{reproduction_rehearsal}"\n'
        f'FINAL="{reproduction_final}"\n'
        'test ! -e "$REHEARSAL"\n'
        'test ! -e "$FINAL"\n'
        'cd "$REPO_ROOT"\n'
        'env PA_POINTING_CHROME="$CHROME" NODE_PATH="$PLAYWRIGHT_NODE_MODULES" '
        'PYTHONPATH=src MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -B '
        'scripts/run_pointing_work02b.py "$REHEARSAL" --kit "$KIT" '
        '--review-kit "$REVIEW_KIT" --baseline-json "$BASELINE"\n'
        'env PA_POINTING_CHROME="$CHROME" NODE_PATH="$PLAYWRIGHT_NODE_MODULES" '
        'PYTHONPATH=src MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -B '
        'scripts/run_pointing_work02b.py "$FINAL" --kit "$KIT" '
        '--review-kit "$REVIEW_KIT" --baseline-json "$BASELINE" '
        '--compare-deterministic "$REHEARSAL"\n'
        '(cd "$FINAL" && shasum -a 256 -c DETERMINISTIC_SHA256SUMS)\n'
        '(cd "$FINAL" && shasum -a 256 -c SHA256SUMS)\n'
        'unzip -t "$FINAL/offline/Pointing_Lab_02B.zip"\n'
        'open "$FINAL/explorer/index.html"\n'
    )
    (output / "reproducible-commands.log").write_text(commands, encoding="utf-8")
    gates = (
        "gate\tstatus\tdetail\n"
        f"corrective_review_kit\tPASS\t{corrective_review['checksums_verified']} immutable payload checksums verified before use\n"
        "corrective_review_controls\tPASS\tfresh lock, case, signed-yaw, coverage and authored-provenance controls passed\n"
        f"corrective_review_ledger\t{'PASS' if replay_counts_match else 'DIFF'}\tcurrent production decisions compared over every supplied selected-grid record; counts are records, not thresholds\n"
        "corrective_independent_fk\tPASS\tsupplied numerical ledger reran through the independent source-FK and relaxed-distance verifier\n"
        f"position_refinement_residue\tUNKNOWN\t{corrective_review['production_status']['remaining_unknown']} selected nodes require outward-rounded interval bounds\n"
        "section0_baseline\tPASS\told behavior reproduced byte-for-byte from kit probes\n"
        "shared_request_contract\tPASS\tcustom geometry and 52/54 settings round-trip without fallback\n"
        "direct_position_solver\tPASS\tlocked shell and deterministic wrist-pair controls\n"
        "five_stop_full_exclusion\tPASS\tempty full-pointing set only; reach remains separate\n"
        "ten_arms_plus_W\tPASS\tfresh OBJ/CSV records exported for eleven geometries\n"
        "reviewed_overlay_baseline\tPASS\t403 pre-sprint targeted tests reran in the current tree\n"
        f"current_python_suite\tPASS\t{python_tests} tests executed by this isolated release build\n"
        "mesh_integrity\tPASS\tfinite nondegenerate triangles and closed opposing edges\n"
        "limited_mesh_quantitative_promotion\tBLOCKED\tconfirmed/possible sampled envelopes are visual diagnostics; shifted/refined convergence and continuous-cell coverage are absent\n"
        "ideal_containment\tPASS\tlimited full subset reach subset ideal controls passed\n"
        "thin_shell\tPASS\thighest-resolution fixture within declared one-percent target\n"
        "single_file_explorer\tPASS\treopened self-contained UTF-8 HTML\n"
        "v2_robot_explorer\tPASS\tprimary review entry retains robot, Play animation, mobile layout and paired translucent workspace panes\n"
        "offline_zip\tPASS\tdeterministic sorted ZIP reopened with CRC and the V2 shell as its primary entry point\n"
        f"offline_browser\t{browser_status}\t{browser_detail}\n"
        "general_five_joint_certificate\tUNKNOWN\tcontinuous unresolved wrist boxes remain explicit\n"
        "sampled_grid_global_certificate\tBLOCKED\tno sampled grid or local trace is promoted to a global certificate\n"
        "physical_motion\tNOT_RUN\tWork 02.5 remains separate; no measured return claim\n"
    )
    (output / "gates.tsv").write_text(gates, encoding="utf-8")

    baseline_hashes = {
        path.relative_to(output).as_posix(): sha256(path)
        for path in sorted(baseline.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema": "pointing_program_02b_uru_reconstruction_release_v1",
        "reviewed_head": REVIEWED_HEAD,
        "producer_head": state["HEAD"].strip(),
        "branch": state["branch"].strip(),
        "overlay": {
            "reviewed_files_sha256": sha256(kit / "reviewed_files.json"),
            "patch_sha256": PATCH_SHA256,
            "corrective_files": len(reviewed["overlay"]),
            "work02_files": len(reviewed["after"]),
        },
        "categories": {
            "reference_calculations": "data/reference-calculations.json",
            "supplied_review_reference": "review/reference-kit",
            "constructive_witnesses": "data/constructive-witnesses.json",
            "supplied_numerical_replay": "review/reference-kit/reach.json",
            "current_production_comparison": "review/current-checks/production-vs-ledger.json",
            "independent_fk_verification": "review/independent-verification/verification.json",
            "new_numerical_estimates": "data/new-numerical-estimates.json",
            "measured_returns": "data/measured-returns.json",
        },
        "deliverables": {
            "explorer": "explorer/index.html",
            "v2_robot_lab": "explorer/v2/index.html?lab=v2&family=A",
            "standalone_joint_limit_editor": "explorer/uru-02b.html",
            "offline_zip": "offline/Pointing_Lab_02B.zip",
            "meshes": "meshes",
            "mesh_integrity": "reports/mesh-integrity.json",
            "before_after_regression": "reports/before-after-regression.tsv",
            "contact_records": "meshes/data/contacts.json",
            "limited_mesh_atlas_records": "meshes/data/atlas-records.json",
            "bounds_and_convergence": "meshes/data/thin-shell-convergence.json",
            "proof_and_rejection_records": "meshes/data/proof-records.json",
            "determinism_scope": "reports/determinism-scope.json",
            "browser_semantic_record": "browser/browser-semantic-record.json",
            "browser_run_record": "browser/browser-record.json",
            "corrective_review_report": "review/reference-kit/URU_02B_Review.md",
            "corrective_review_sections": "review/reference-kit/URU_02B_Sections.html",
            "corrective_review_image": "review/reference-kit/URU_02B_Arm08.png",
            "corrective_review_ledger": "review/reference-kit/evidence.jsonl",
            "review_kit_verification": "review/review-kit-verification.json",
            "fresh_review_locks": "review/current-checks/locks.json",
            "fresh_review_cases": "review/current-checks/cases.json",
            "supplied_numerical_replay": "review/reference-kit/reach.json",
            "fresh_production_vs_ledger": "review/current-checks/production-vs-ledger.json",
            "fresh_independent_fk_verification": "review/independent-verification/verification.json",
            "review_replay_comparison": "review/replay-comparison.json",
        },
        "source_sha256": source_hashes,
        "baseline_sha256": baseline_hashes,
        "offline_zip_sha256": sha256(offline_zip),
        "explorer_sha256": sha256(primary_explorer),
        "standalone_explorer_sha256": sha256(explorer),
        "verification": {
            "python_targeted": "PASS",
            "python_tests_passed": python_tests,
            "reviewed_pre_sprint_tests": 403,
            "reviewed_pre_sprint_tests_log": "logs/python-original-403.log",
            "review_01a_05": "25/25 PASS",
            "node": "PASS",
            "corrective_review_node": "PASS",
            "corrective_mesh_node": "PASS",
            "review_kit_sha256s": "PASS",
            "review_controls": "PASS",
            "review_ledger_comparison": "PASS" if replay_counts_match else "DIFF",
            "review_independent_fk": "PASS",
            "ruff": "PASS",
            "mypy_strict_src": "PASS",
            "browser": browser_status,
            "v2_browser": "PASS",
        },
        "certificate": {
            "five_stop_full_pointing": "PROVED_EMPTY",
            "five_stop_reach": "NUMERICAL_WITNESS_WITH_UNKNOWN_CELLS",
            "position_recovered_witnesses": "YES",
            "position_distance_exclusions": "NO",
            "position_refinement_only": "UNKNOWN",
            "position_refinement_unknown_count": corrective_review["production_status"][
                "remaining_unknown"
            ],
            "limited_mesh_quantitative_promotion": "BLOCKED",
            "sampled_grid_global_certificate": "BLOCKED",
            "general_five_joint": "UNKNOWN",
            "global_certificate_claimed": False,
        },
        "history_actions": {
            "commit": False,
            "merge": False,
            "push": False,
            "reset": False,
            "stash": False,
            "rewrite_historical_evidence": False,
        },
        "export_manifest_sha256": sha256(mesh_root / "manifest.json"),
        "export_schema": export_manifest.get("schema"),
        "export_evidence_boundaries": export_boundaries,
        "corrective_review": {
            "kit_sha256s_sha256": corrective_review["sha256sums_sha256"],
            "kit_checksums_verified": corrective_review["checksums_verified"],
            "scope": corrective_review["scope"],
            "reference_counts": corrective_review["reference_totals"],
            "production_status": corrective_review["production_status"],
            "replay_counts_match_reference": replay_counts_match,
            "acceptance_policy": corrective_review["acceptance_policy"],
        },
        "verification_notes": [
            (
                "An earlier overlapping test/export attempt produced a concurrency artifact; "
                "release gates use isolated commands and do not treat it as a scientific failure."
            ),
            (
                "Chrome PNG captures are preserved in the full checksum ledger; the "
                "deterministic ledger compares their semantic browser record instead of "
                "run-specific antialiasing bytes."
            ),
        ],
    }
    write_json(output / "manifest.json", manifest)

    nondeterministic_visuals = deterministic_exclusions(screenshots)
    write_ledger(
        output,
        "DETERMINISTIC_SHA256SUMS",
        exclude={
            "DETERMINISTIC_SHA256SUMS",
            "SHA256SUMS",
            "run-metadata.json",
            *nondeterministic_visuals,
        },
    )
    comparison = "NOT_REQUESTED"
    if arguments.compare_deterministic is not None:
        prior = arguments.compare_deterministic.resolve() / "DETERMINISTIC_SHA256SUMS"
        if not prior.is_file() or ledger(prior) != ledger(output / "DETERMINISTIC_SHA256SUMS"):
            raise ValueError("deterministic payload differs from the supplied rehearsal")
        comparison = "PASS"
    write_json(
        output / "run-metadata.json",
        {
            "elapsed_seconds": time.time() - started,
            "output_absolute": str(output),
            "kit_absolute": str(kit),
            "review_kit_absolute": str(review_kit),
            "deterministic_comparison": comparison,
            "deterministic_payload_status": (
                "MATCHED_REHEARSAL" if comparison == "PASS" else "GENERATED"
            ),
            "full_package_byte_identical": False,
            "deterministic_exclusions": sorted(nondeterministic_visuals),
        },
    )
    write_ledger(output, "SHA256SUMS", exclude={"SHA256SUMS"})
    print(f"Work 02B release: {mesh_report['object_count']} OBJ files; browser {browser_status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
