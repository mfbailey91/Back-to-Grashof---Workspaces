"""Keep the comparison population and observation hashes away from solver inputs."""

import pytest
from uru_02h1 import nearest, verify_wires


def test_budget_pairing_is_by_physical_identity_and_keeps_nominal_level():
    common = {"case": "02-typical90", "physical_id": "p", "variant": "cartesian"}
    vox = {**common, "method": "V", "level": 3, "triangles": 450}
    chart = [
        {**common, "method": "C", "variant": "R", "level": 1, "triangles": 500},
        {**common, "method": "C", "variant": "R", "level": 3, "triangles": 1100},
        {**common, "method": "C", "variant": "R", "physical_id": "different", "level": 2, "triangles": 450},
    ]
    pairs = nearest([vox, *chart])
    selected = next(pair for pair in pairs if pair["method"] == "C")
    assert selected["nearest"]["level"] == 1
    assert selected["nominal"][0]["level"] == 3
    assert selected["poor_match"] is False
    assert nearest([{**vox, "triangles": 10}, *chart])[0]["poor_match"] is True


def test_reader_rejects_a_replaced_wire_even_if_receipt_is_resealed(tmp_path):
    folder = tmp_path / "meshes"
    folder.mkdir()
    (folder / "a.js").write_bytes(b"js")
    (folder / "a.obj").write_bytes(b"obj")
    from hashlib import sha256

    row = {"source": "run", "directory": "meshes", "wire": {"mesh": "a.js", "obj": "a.obj"},
           "format_sha256": {fmt: sha256(data).hexdigest() for fmt, data in (("JS", b"js"), ("OBJ", b"obj"))}}
    verify_wires(row, tmp_path, tmp_path)
    (folder / "a.obj").write_bytes(b"different")
    with pytest.raises(ValueError, match="raw wire"):
        verify_wires(row, tmp_path, tmp_path)
    with pytest.raises(ValueError, match="unsafe"):
        verify_wires({**row, "directory": "../elsewhere"}, tmp_path, tmp_path)
