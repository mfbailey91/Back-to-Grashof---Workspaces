import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import (
    CLASSES,
    make_profile,
    physical_id,
)

scripts = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(scripts))
spec = spec_from_file_location("uru_02h4_wires", scripts / "uru_02h4_wires.py")
transfer = module_from_spec(spec)
spec.loader.exec_module(transfer)


def model_row(lengths):
    stops = CLASSES["typical90"]
    return {"ordered_lengths": list(lengths), "literal_stops_deg": stops,
            "physical_id": physical_id(make_profile(lengths, stops))}


def test_scope_binds_the_ordered_physical_model():
    row = model_row(("6/5", "6/5", "3/5"))
    scope = transfer.read_scope("01-typical90", {"01-typical90": row}, "table")
    assert scope.physical_id == row["physical_id"]
    assert scope.case == "01-typical90"
    assert scope.stage == "02H.4"
    assert scope.models_sha256 == "table"
    row = model_row(("19/10", "9/10", "1/5"))
    row["ordered_lengths"].reverse()
    with pytest.raises(ValueError, match="detached transfer model"):
        transfer.read_scope("06-typical90", {"06-typical90": row}, "table")


def test_same_encoder_uses_each_bound_case_without_changing_predecessor_defaults(tmp_path):
    xyz = np.array(((0.1, 0.1, 0.1), (1, 0.1, 0.1), (0.1, 1, 0.1), (0.1, 0.1, 1)))
    faces = np.array(((0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)))
    row = model_row(("19/10", "9/10", "1/5"))
    scope = transfer.read_scope("06-typical90", {"06-typical90": row}, "table")
    data = {"boundary_sha256": "graph", "physical_id": scope.physical_id}
    source = tmp_path / "candidate.json"
    source.write_text(json.dumps(data))
    prior = transfer.common.write_wires(tmp_path, 1, xyz, faces)
    legacy = transfer.common.manifest_body(tmp_path, prior, source, data, {})
    export = transfer.common.write_wires(tmp_path, 1, xyz, faces, case=scope.case)
    manifest = transfer.common.manifest_body(tmp_path, export, source, data, {}, scope=scope)
    assert prior["key"] == "02-typical90-FL-L1" and legacy["stage"] == "02H.3" and "case" not in legacy
    assert export["key"] == "06-typical90-FL-L1"
    assert (manifest["case"], manifest["stage"], manifest["models_sha256"]) == ("06-typical90", "02H.4", "table")
    js, indexes, _ = transfer.common.decoded(tmp_path, export, "JS")
    obj, obj_indexes, literal = transfer.common.decoded(tmp_path, export, "OBJ")
    assert np.array_equal(js, obj) and np.array_equal(indexes, obj_indexes)
    transfer.common.check_legacy_mapping("OBJ", xyz, faces, obj, obj_indexes, literal)
