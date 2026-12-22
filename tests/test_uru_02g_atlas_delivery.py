import pytest

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02f5e.gallery_build import mesh_asset
from grashof_workspace.pointing_families.uru_02g_atlas.gallery_stage import normalize_status,read_js_mesh,inside


def test_diagnostic_and_empty_states_stay_distinct():
    assert normalize_status({"status":"exact empty"})=="exact-empty"
    assert normalize_status({"status":"partial signed contour"})=="partial"
    assert normalize_status({"status":"qualified sampled"})=="qualified-sampled"
    assert normalize_status({"status":"lower-dimensional"})=="lower-dimensional"


def test_offline_mesh_reader_rejects_transplanted_layer(tmp_path):
    path=tmp_path/"view.js"
    mesh_asset(path,"06-narrow-RL",Mesh.empty())
    assert not read_js_mesh(path,"06-narrow-RL").faces.size
    with pytest.raises(ValueError,match="detached"):
        read_js_mesh(path,"06-narrow-FL")


def test_gallery_paths_are_relative_to_release(tmp_path):
    with pytest.raises(ValueError,match="unbound"):
        inside(tmp_path,"../unregistered.obj")


def test_rehashed_archive_with_missing_member_rejects(tmp_path):
    from zipfile import ZipFile
    from grashof_workspace.pointing_families.uru_02g_atlas.release_stage import archive_matches

    proof=tmp_path/"expected.json"
    proof.write_text('{"grade":"NO"}')
    empty=tmp_path/"resealed.zip"
    with ZipFile(empty,"w"):
        pass
    with pytest.raises(ValueError,match="omitted"):
        archive_matches(empty,[(proof,"proofs/expected.json")])


def test_independent_decline_is_not_a_valid_stage_receipt(monkeypatch,tmp_path):
    import uru_through_02g as runner

    monkeypatch.setattr(runner,"hook",lambda *args: lambda *unused: False)
    with pytest.raises(ValueError,match="declined"):
        runner.independent("G1",tmp_path,{})


def test_checksum_ledger_matches_serialized_inventory_key_order():
    from grashof_workspace.pointing_families.uru_02g_atlas.release_stage import checksum_ledger

    files={
        "logs/browser/screenshot.png":{"sha256":"screenshot"},
        "logs/browser.log":{"sha256":"browser"},
    }
    assert checksum_ledger(files)=="browser  logs/browser.log\nscreenshot  logs/browser/screenshot.png\n"
