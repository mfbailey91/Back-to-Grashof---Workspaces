from __future__ import annotations

import importlib.util
import json
import zipfile
from pathlib import Path
from types import ModuleType

import pytest


def _module() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts/build_pointing_work02c_release.py"
    spec = importlib.util.spec_from_file_location("build_pointing_work02c_release", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_release_builder_refuses_existing_destination(tmp_path: Path) -> None:
    module = _module()
    with pytest.raises(FileExistsError):
        module.require_fresh(tmp_path)


def test_checksum_manifest_rejects_a_changed_file(tmp_path: Path) -> None:
    module = _module()
    payload = tmp_path / "payload.txt"
    payload.write_text("reviewed\n", encoding="utf-8")
    manifest = tmp_path / "SHA256SUMS"
    manifest.write_text(f"{module.sha256(payload)}  payload.txt\n", encoding="utf-8")
    assert module.verify_checksum_manifest(tmp_path, manifest) == 1
    payload.write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        module.verify_checksum_manifest(tmp_path, manifest)


def test_checksum_manifest_rejects_unsafe_duplicate_and_incomplete_paths(
    tmp_path: Path,
) -> None:
    module = _module()
    root = tmp_path / "root"
    root.mkdir()
    payload = root / "payload.txt"
    payload.write_text("payload\n", encoding="utf-8")
    manifest = root / "SHA256SUMS"
    digest = module.sha256(payload)

    manifest.write_text(f"{digest}  ../payload.txt\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unsafe checksum path"):
        module.verify_checksum_manifest(root, manifest)

    manifest.write_text(
        f"{digest}  payload.txt\n{digest}  payload.txt\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="duplicate checksum path"):
        module.verify_checksum_manifest(root, manifest)

    (root / "unlisted.txt").write_text("unlisted\n", encoding="utf-8")
    manifest.write_text(f"{digest}  payload.txt\n", encoding="utf-8")
    with pytest.raises(ValueError, match="coverage mismatch"):
        module.verify_checksum_manifest(root, manifest)


def test_copy_tree_rejects_source_symlinks(tmp_path: Path) -> None:
    module = _module()
    source = tmp_path / "source"
    source.mkdir()
    payload = source / "payload.txt"
    payload.write_text("payload\n", encoding="utf-8")
    (source / "alias.txt").symlink_to(payload)
    with pytest.raises(ValueError, match="source tree contains a symlink"):
        module.copy_tree(source, tmp_path / "destination")


def test_reviewed_source_hashes_allow_only_the_declared_readme_overlay(
    tmp_path: Path,
) -> None:
    module = _module()
    root = tmp_path / "root"
    kit = tmp_path / "kit"
    verification = kit / "verification"
    verification.mkdir(parents=True)
    overlay = next(iter(module.POST_REVIEW_OVERLAYS))
    target = root / overlay
    target.parent.mkdir(parents=True)
    target.write_text("reviewed\n", encoding="utf-8")
    reviewed = module.sha256(target)
    target.write_text("documented browser result\n", encoding="utf-8")
    current = module.sha256(target)
    (verification / "patch-files.json").write_text(
        json.dumps({overlay: {"after": reviewed}}), encoding="utf-8"
    )
    hashes, reviewed_hashes, overlays = module.patch_source_hashes(root, kit)
    assert hashes == {overlay: current}
    assert reviewed_hashes == {overlay: reviewed}
    assert overlays == {overlay: {"current": current, "reviewed": reviewed}}

    other = "src/core.py"
    other_target = root / other
    other_target.parent.mkdir(parents=True)
    other_target.write_text("changed\n", encoding="utf-8")
    specification = {
        overlay: {"after": reviewed},
        other: {"after": "0" * 64},
    }
    (verification / "patch-files.json").write_text(
        json.dumps(specification), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="src/core.py"):
        module.patch_source_hashes(root, kit)


def test_offline_zip_is_deterministic_and_reopens(tmp_path: Path) -> None:
    module = _module()
    lab = tmp_path / "lab"
    mesh_data = lab / "mesh-data"
    mesh_data.mkdir(parents=True)
    (lab / "index.html").write_text("<html>index</html>", encoding="utf-8")
    (lab / "review.html").write_text(
        '<script src="mesh-data/summary.js"></script>', encoding="utf-8"
    )
    (lab / "uru.html").write_text("<html>URU</html>", encoding="utf-8")
    (lab / "uru_model.js").write_text(module.MODEL_VERSION, encoding="utf-8")
    (lab / "uru_position.js").write_text("position solver", encoding="utf-8")
    (mesh_data / "summary.js").write_text("const atlasRows=[];", encoding="utf-8")
    (mesh_data / "centroids.csv").write_text("arm,decision\n", encoding="utf-8")
    standalone = tmp_path / "URU_02C.html"
    standalone.write_text("<html>standalone</html>", encoding="utf-8")
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"
    module.build_offline_zip(lab, standalone, first)
    module.build_offline_zip(lab, standalone, second)
    assert module.sha256(first) == module.sha256(second)
    assert module.validate_offline_zip(first) == 9
    with zipfile.ZipFile(first) as archive:
        assert archive.namelist() == sorted(archive.namelist())


def test_browser_capture_validation_checks_the_screenshot_ledger(tmp_path: Path) -> None:
    module = _module()
    names = [f"capture-{index}.png" for index in range(4)]
    hashes = {}
    for index, name in enumerate(names):
        target = tmp_path / name
        target.write_bytes(f"image-{index}".encode())
        hashes[name] = module.sha256(target)
    record = {
        "schema": "uru_02c_offline_browser_v1",
        "model_version": module.MODEL_VERSION,
        "request_solver_version": "uru-02c-direct-position-v3",
        "checks": {
            "review": {
                "default_arm": "09",
                "excluded_centers": 381,
                "downloaded_centers": 1858,
                "open_grid_points": 0,
            },
            "section_handoff": {
                "decision": "NO",
                "geometry_id": "09",
                "solver_version": "uru-02c-direct-position-v3",
            },
            "articulated_lab": {
                "robot": True,
                "workspace_panes": 2,
                "only_limited_route_selected": True,
                "exact_round_trip": True,
            },
            "clean_control": {"arm": "06", "triangles": 64260, "excluded_centers": 0},
            "offline": {"console_errors": 0, "network_requests": 0},
        },
        "screenshots": names,
        "screenshots_sha256": hashes,
    }
    (tmp_path / "browser-record.json").write_text(json.dumps(record), encoding="utf-8")
    assert module.validate_browser_captures(tmp_path) == record
    (tmp_path / names[0]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum mismatch"):
        module.validate_browser_captures(tmp_path)


def test_packaged_lab_mesh_data_must_match_the_explicit_input(tmp_path: Path) -> None:
    module = _module()
    lab = tmp_path / "lab"
    embedded = lab / "mesh-data"
    supplied = tmp_path / "mesh-data"
    embedded.mkdir(parents=True)
    supplied.mkdir()
    (embedded / "summary.js").write_text("same\n", encoding="utf-8")
    (supplied / "summary.js").write_text("same\n", encoding="utf-8")
    assert module.lab_contains_matching_mesh_data(lab, supplied) is True
    (supplied / "summary.js").write_text("different\n", encoding="utf-8")
    with pytest.raises(ValueError, match="different generated mesh-data"):
        module.lab_contains_matching_mesh_data(lab, supplied)

    empty_lab = tmp_path / "empty-lab"
    empty_lab.mkdir()
    assert module.lab_contains_matching_mesh_data(empty_lab, supplied) is False


def test_release_ledger_covers_nested_checksum_manifests(tmp_path: Path) -> None:
    module = _module()
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "payload.txt").write_text("payload\n", encoding="utf-8")
    (nested / "SHA256SUMS").write_text("nested evidence\n", encoding="utf-8")
    assert module.write_sha256_ledger(tmp_path) == 2
    rows = (tmp_path / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    assert any(row.endswith("  nested/SHA256SUMS") for row in rows)
    assert any(row.endswith("  nested/payload.txt") for row in rows)
    assert not any(row.endswith("  SHA256SUMS") for row in rows)
