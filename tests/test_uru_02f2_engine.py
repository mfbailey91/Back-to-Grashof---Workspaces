"""S1 policy, physical identity and closed section inventory."""
import json

import pytest

from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, reopen_position


def test_wrist_contact_flips_under_exact_physical_stop_edit():
    row = {"abc": [1., 1., .25], "p": [0., .5, 1.],
           "stops": [[-60, 60], [-135, 120], [15, 145], [-90, 90], [-165, 165]]}
    engine = Engine(cache=False)
    wide = engine.point(row)
    assert (wide["status"], wide["strict_status"], wide["method"]) == ("YES", "YES", "lateral-contact")
    assert wide["witness"]["active_stops"][3] == (False, True)
    limited = {**row, "stops": [*row["stops"][:3], [-89, 89], row["stops"][4]]}
    narrow = engine.point(limited)
    assert (narrow["status"], narrow["strict_status"], narrow["witness"]) == ("NO", "NO", None)
    assert wide["ideal"] and narrow["ideal"] and wide["request_id"] != narrow["request_id"]
    assert reopen_position(limited, json.loads(json.dumps(narrow)))["evidence_hash"] == narrow["evidence_hash"]
    with pytest.raises(ValueError, match="different physical problem"):
        reopen_position(limited, wide)


def test_27_center_indexing_and_fixed_ideal_key():
    spec = {"abc": [1., 1., .25], "axis": "x", "offset": 0., "n": 27}
    base = Grid.create(spec)
    other = Grid.create({**spec, "stops": [[-60, 60], [-135, 120], [15, 145], [-89, 89], [-165, 165]]})
    assert base.total == 729 and base.point(19*27+16)["p"] == [0., .5, 1.]
    assert base.metadata()["grid_id"] != other.metadata()["grid_id"]
    assert base.metadata()["ideal_id"] == other.metadata()["ideal_id"]
    with pytest.raises(ValueError, match="index outside"):
        base.point(729)


def test_lattice_intersection_never_rounds_authored_offset():
    g = Grid.create({"abc": [1, 1, ".25"], "axis": "y", "n": 27, "offset": "0.500000000000000000001"})
    assert g.point(13*27+13)["p"] == [0., "0.500000000000000000001", 0.]


def test_reachable_tolerance_candidate_cannot_override_exact_outer_proof():
    row = {"abc": [1, 1, 1], "p": [3, 0, 0],
           "stops": [None, None, ["360.00000001", 370], None, None]}
    result = Engine(False).point(row)
    assert result["strict_status"] == "NO" and result["witness"] is None
    assert result["receipt"]["parent_receipt"]["lanes"]["combined"]["status"] == "YES"
    assert result["method"] == "full-extension-elbow"
    assert reopen_position(row, json.loads(json.dumps(result)))["status"] == "NO"
    with pytest.raises(ValueError, match="missing exact full-extension"):
        reopen_position(row, {**result, "receipt": result["receipt"]["parent_receipt"]})
    admitted = {**row, "stops": [None, None, [360, 370], None, None]}
    assert Engine(False).point(admitted)["strict_status"] == "YES"
