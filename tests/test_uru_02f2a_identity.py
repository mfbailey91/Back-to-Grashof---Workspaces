"""The selected ray, exact authored physical problems and grid identities round-trip."""
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, reopen_position
from grashof_workspace.pointing_families.uru_02f2.identities import ray_spec

PROFILE = [[-14, 14], None, [80, 140], None, None]
POINT = {"abc": [1, 1, .25], "p": [1, 0, 0], "stops": PROFILE}


def test_ray_identity_preserves_orientation_and_exact_authorship():
    d = ["9/41", "-40/41", 0]
    spec = ray_spec(d)
    assert spec["ratios"] == ["9/40", "-1", "0"]
    assert spec["norm_squared"] == "1681/1600"
    assert spec == ray_spec([9, -40, 0])
    assert spec != ray_spec([-9, 40, 0])
    assert spec != ray_spec([.21951219512195122, -.975609756097561, 0])
    with pytest.raises(ValueError):
        ray_spec([0, 0, 0])


def test_position_and_full_ids_are_invariant_under_heading_changes():
    engine = Engine()
    bare = engine.point(POINT)
    legal = engine.point({**POINT, "heading": [1, 0, 0]})
    deny = engine.point({**POINT, "heading": ["9/41", "-40/41", 0]})
    for key in ("physical_request_id", "authored_request_id", "position_calculation_id", "full_pointing_id"):
        assert bare["identities"][key] == legal["identities"][key] == deny["identities"][key]
    assert bare["identities"]["selected_heading_id"] is None
    assert legal["identities"]["selected_heading_id"] != deny["identities"]["selected_heading_id"]
    assert bare["evidence_hash"] == legal["evidence_hash"] == deny["evidence_hash"]
    assert deny["heading"]["status"] == bare["full_pointing"]["status"] == "NO"
    assert engine.counters()["misses"] == 1
    changed = deepcopy(deny)
    changed["identities"]["selected_ray"] = legal["identities"]["selected_ray"]
    with pytest.raises(ValueError, match="displayed proof fields"):
        reopen_position({**POINT, "heading": ["9/41", "-40/41", 0]}, changed)


def test_literal_turn_and_calibration_are_bound_before_reopening():
    engine = Engine()
    old = engine.point(POINT)
    lifted = {**POINT, "stops": [[346, 374], *PROFILE[1:]]}
    offset = {**lifted, "angles": {"offsets": [360, 0, 0, 0, 0]}}
    lifted_id = engine.point(lifted)["identities"]
    assert old["identities"]["physical_request_id"] != lifted_id["physical_request_id"]
    assert engine.point(offset)["identities"]["authored_request_id"] != lifted_id["authored_request_id"]
    with pytest.raises(ValueError, match="different physical problem"):
        reopen_position(offset, old)


def test_grid_and_reference_have_separate_calculation_ids():
    xy = Grid.create({"abc": POINT["abc"], "stops": PROFILE, "axis": "z", "offset": 0, "n": 27}).metadata()
    yz = Grid.create({"abc": POINT["abc"], "stops": PROFILE, "axis": "x", "offset": 0, "n": 27}).metadata()
    assert xy["grid_calculation_id"] != yz["grid_calculation_id"]
    assert xy["grid_calculation_id"] != xy["reference_calculation_id"]


def test_frozen_volume_calculation_cannot_replace_a_successor_grid(tmp_path):
    import json

    from grashof_workspace.pointing_families.uru_02f.request import digest
    from grashof_workspace.pointing_families.uru_02f2.bank import GridBank

    spec = {"abc": [1, 1, .25], "axis": "volume", "n": 27}
    specs = {"W": spec}
    stale = {key: value for key, value in Grid.create(spec).metadata().items()
             if key not in {"calculation_suite", "grid_calculation_id", "reference_calculation_id"}}
    (tmp_path / "registration.json").write_text(json.dumps({"specs": specs, "metadata": {"W": stale}}))
    (tmp_path / "seal.json").write_text(json.dumps({"registry": digest(specs),
        "datasets": {"W": {"rows": 27**3, "shards": {}}}}))
    with pytest.raises(ValueError, match="stale volume calculation"):
        GridBank(tmp_path)
