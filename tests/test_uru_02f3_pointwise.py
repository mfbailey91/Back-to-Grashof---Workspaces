"""Pointwise bridge contract and logical implications."""
import copy
import json
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.evidence import verify_effective
from grashof_workspace.pointing_families.uru_02f3.full import verify_full
from grashof_workspace.pointing_families.uru_02f1.request import physical_input

BANK = json.loads((Path(__file__).resolve().parents[1]/"configs/uru_02f3/w5_controls.json").read_bytes())


def test_selected_ray_does_not_change_full_calculation():
    pure = BANK["requests"]["W5-union-15"]
    pos = Pointwise()
    base,_ = pos.point(pure,False)
    selected = {**pure,"heading":BANK["rays"]["d-plus"]}
    hit,unselected = pos.point(selected,False)
    assert base["full_pointing"]==hit["full_pointing"]==unselected["full_pointing"]
    assert base["request_id"]==hit["request_id"]
    assert hit["heading"]["witness"] is not None
    assert base["heading"] is None
    assert reopen_point(selected,json.loads(json.dumps(hit)))["heading"]["status"]=="YES"
    modified=copy.deepcopy(hit)
    modified["heading"]["exact_ray"]["squares"][2]="-55/64"
    with pytest.raises(ValueError,match="direction receipt|displayed"):
        reopen_point(selected,modified)


def test_position_exclusion_and_direction_remain_separate():
    case={"abc":[1,1,1],"p":[3,0,0],"stops":[None,["1e-8",10],None,None,None]}
    request={**case,"heading":[1,0,0]}
    record,unselected=Pointwise().point(request,False)
    assert record["strict_status"]=="NO"
    assert record["heading"]["strict_status"]=="NO"
    assert record["heading"]["witness"] is None
    assert unselected["heading"] is None
    assert verify_full(physical_input(case),record["base_full"])
    assert verify_effective(physical_input(case),record["effective_full"])
    assert reopen_point(request,record)["position_evidence"]["strict_status"]=="NO"
