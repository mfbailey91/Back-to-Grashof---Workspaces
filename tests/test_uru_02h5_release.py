import base64
import gzip
import json
import struct
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records

spec = spec_from_file_location("uru_02h5_release", Path(__file__).parents[1] / "scripts/uru_02h5_release.py")
release = module_from_spec(spec)
sys.modules[spec.name] = release
spec.loader.exec_module(release)


def robot():
    arms = ["1.6", "1.2", "0.2"]
    axes = ["Z", "Y", "Y", "Z", "Y", "X"]
    nodes = [{"name": "root", "extras": {"id": "02", "abc": arms}}]
    spans = (0, 0, 1.6, 1.2, 0, 0.2)
    nodes.extend({"name": f"J{i}", "translation": [d, 0, 0], "extras": {"axis": a}}
                 for i, (a, d) in enumerate(zip(axes, spans, strict=True), 1))
    document = {"scenes": [{"nodes": [0]}], "scene": 0, "nodes": nodes}
    mesh = json.dumps(document).encode()
    mesh += b" " * (-len(mesh) % 4)
    glb = struct.pack("<III", 0x46546C67, 2, len(mesh)+20) + struct.pack("<I4s", len(mesh), b"JSON") + mesh
    wrapped = ('UruModel("02",' + json.dumps(base64.b64encode(gzip.compress(glb)).decode()) + ");").encode()
    return glb, wrapped, {"axes": axes, "abc": ["8/5", "6/5", "1/5"]}


def test_exact_robot_wrapper_matches_admitted_ordered_physical_card():
    raw, wrapper, card = robot()
    receipt = release.robot_binding("02", raw, wrapper, card)
    assert receipt["abc"] == card["abc"]
    assert receipt["axes"] == card["axes"]
    with pytest.raises(ValueError, match="wrapper arm identity"):
        release.robot_binding("02", raw, wrapper.replace(b'"02"', b'"01"', 1), card)
    with pytest.raises(ValueError, match="ordered physical arm"):
        release.robot_binding("02", raw, wrapper, {**card, "abc": card["abc"][::-1]})


def test_remote_or_unavailable_startup_dependency_is_rejected():
    files = {"index.html", "app.js", "style.css"}
    html = '<link rel="stylesheet" href="style.css"><script defer src="app.js"></script>'
    assert release.check_entry(html, files) == ["app.js", "style.css"]
    with pytest.raises(ValueError, match="offline dependency"):
        release.check_entry('<script src="https://example.invalid/app.js"></script>', files)
    with pytest.raises(ValueError, match="offline dependency"):
        release.check_entry('<script src="../app.js"></script>', files)
    with pytest.raises(ValueError, match="offline dependency"):
        release.check_entry('<script src="missing.js"></script>', files)


def test_resealed_inventory_cannot_add_or_replace_delivered_files(tmp_path):
    src = tmp_path / "input.js"
    src.write_bytes(b"window.example=true;\n")
    chosen = {"app.js": src}
    manifest = records.sealed({"files": {"app.js": records.sha(src)}})
    dest = tmp_path / "delivery"
    release.build(dest, chosen, manifest)
    release.reopen(dest, chosen, manifest)
    (dest/"app.js").write_bytes(b"window.example=false;\n")
    fake = records.sealed({"files": {"app.js": records.sha(dest/"app.js")}})
    records.write(dest/"release.json", fake)
    with pytest.raises(ValueError, match="release manifest"):
        release.reopen(dest, chosen, manifest)
    with pytest.raises(FileExistsError):
        release.build(dest, chosen, manifest)


def test_offline_archive_recovers_exact_members_and_rejects_escape(tmp_path):
    source = tmp_path / "source.js"
    source.write_text("window.fixture=1;\n")
    files = {"nested/asset.js": source}
    manifest = records.sealed({"files": {"nested/asset.js": records.sha(source)}})
    destination = tmp_path / "delivery"
    release.build(destination, files, manifest)
    archive = tmp_path / "good.zip"
    release.package(SimpleNamespace(action="package", archive=archive, recover_to=None, output=destination),
                    files, manifest)
    replay = tmp_path / "replay"
    release.recover_archive(archive, replay, files, manifest)
    assert records.inventory(destination) == records.inventory(replay)
    wrong = tmp_path / "escape.zip"
    with ZipFile(wrong, "x") as out:
        out.writestr("../outside.js", "unexpected")
    with pytest.raises(ValueError, match="unsafe archive member"):
        release.recover_archive(wrong, tmp_path / "blocked", files, manifest)
    assert not (tmp_path / "outside.js").exists()
