"""Regressions for authorized position evidence and literal physical inputs."""
from fractions import Fraction
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice, registered_studies
from grashof_workspace.pointing_families.uru_02f4.history import HistoricalPosition
from grashof_workspace.pointing_families.uru_02f4.parameters import _limits, parameter_tile, verify_parameter_tile


@pytest.mark.parametrize("yaw", ["14", {"1": 0, "4": 0}, [True, 14], [14], [14, 14, 14], [15,14], [14,float("inf")]])
def test_parameter_domain_requires_explicit_endpoints(yaw):
    with pytest.raises((TypeError, ValueError)):
        parameter_tile(yaw, ["1/4", "1/4"], True)
    control = parameter_tile(["14", "14"], ["1/4", "1/4"], True)
    assert control["status"] == "NONEMPTY" and verify_parameter_tile(control)


def test_resealed_open_tile_requires_a_corner_object():
    boundary = sum(_limits(Fraction(14))) / 2
    genuine = parameter_tile([14,14], [boundary,boundary], True)
    assert genuine["status"] == "OPEN" and verify_parameter_tile(genuine)
    altered = {key:value for key,value in genuine.items() if key!="sha256"}
    altered["corners"] = []
    altered["sha256"] = digest(altered)
    assert not verify_parameter_tile(altered)


def test_named_contact_must_be_a_checked_named_pose():
    standard = [-180,180]
    named = physical_input({"abc":[1,1,"1/4"],"p":[-1,0,"3/4"],"stops":[standard]*5})
    control = heading(named,[0,0,-1])
    examples = [control["witness"],*control["alternatives"]]
    assert any(pose and pose["contact"]=="named-direction-contact" for pose in examples)
    assert verify_heading(named,[0,0,-1],control)
    ordinary = physical_input({"abc":[1,1,"1/4"],"p":[1,0,0],
                               "stops":[[-15,15],[-170,170],[120,160],[-165,165],[-165,165]]})
    packet=heading(ordinary,[40,9,1])
    assert packet["witness"]["contact"] is None and verify_heading(ordinary,[40,9,1],packet)
    altered=deepcopy(packet)
    altered["witness"]["contact"]="named-direction-contact"
    assert not verify_heading(ordinary,[40,9,1],altered)


def test_constructed_position_cannot_replace_a_certified_sphere():
    model=Evaluator(Lattice.create(registered_studies({})["w5-14-axial"]))
    index=1267
    genuine,_=model.row(index)
    assert genuine["full"]["status"]=="FULL" and model.verify_row(genuine)[0]
    assert genuine["p"]==["517/500","0","0"]
    for identity in ("","0"*64):
        detached=HistoricalPosition(index=index,request_id=genuine["request_id"],status="NO",
                  strict_status="NO",method="unverified",pose_status="NONE",
                  evidence_id=identity,source="frozen-02F2-position",shard_sha256=identity)
        with pytest.raises(ValueError):
            model.row(index,archive=detached)
        assert not model.verify_row(genuine,archive=detached)[0]
