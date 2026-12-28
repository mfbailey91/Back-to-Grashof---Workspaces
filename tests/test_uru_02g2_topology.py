"""Physical topology and exact semantic-mutation controls."""
from copy import deepcopy
from fractions import Fraction as Q
from types import SimpleNamespace

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, admits, profile
from grashof_workspace.pointing_families.uru_02g1 import parameter_experiments, records
from grashof_workspace.pointing_families.uru_02g2 import topology_math, topology_reader, topology_stage


def model(arm, S, U, V):
    return admits(profile(ARMS[arm], (S, U, V)))


@pytest.fixture(scope="module")
def matched():
    return parameter_experiments.comparisons()


def counterfeit_disk(disk):
    disk.update(grade="OPEN", reason="disk-guard-open", examined=0, tree="")
    disk["sha256"]=digest({key:value for key,value in disk.items() if key!="sha256"})


@pytest.mark.parametrize("victim",[(lane,i) for lane in ("D","E","F") for i in (0,1)]+[None])
def test_uru_02g2_m09_semantic_rejection(victim,matched,tmp_path):
    edited=deepcopy(matched)
    for lane,pair in edited.items():
        for i,row in enumerate(pair):
            if victim is None or (lane,i)==victim:
                counterfeit_disk(row["disk"])
    assert parameter_experiments.verify_comparisons(edited)
    assert topology_reader.read_matched(matched)==6
    with pytest.raises(ValueError,match="must prove full pointing"):
        topology_reader.read_matched(edited)
    # The same changed raw packet also reaches the final D07 stage input
    # reader with a new seal over its legitimate JSON fields.
    stage=tmp_path/"stages/C07"
    stage.mkdir(parents=True)
    (tmp_path/"stages/C02").mkdir()
    for marker in (stage/"stage.json",tmp_path/"stages/C02/stage.json"):
        records.write(marker,records.sealed({}))
    records.write(stage/"held_guards.json",records.sealed({"matched_stops":edited}))
    with pytest.raises(ValueError,match="must prove full pointing"):
        topology_stage.prior_proofs(SimpleNamespace(parent=tmp_path))


@pytest.mark.parametrize("arm",("02","06","10"))
@pytest.mark.parametrize(("U","V"),topology_math.WRIST_PAIRS)
def test_closed_full_shoulder_components(arm,U,V):
    physical=model(arm,180,U,V)
    packet=topology_math.full_shoulder(physical)
    checked=topology_reader.read_wrist(physical,packet)
    assert checked["components"]==2
    assert checked["attainment"]==(arm=="06" and U==V==150)


def test_uru_02g2_m25_two_disks_do_not_prove_topology():
    physical=model("02",180,150,150)
    packet=topology_math.full_shoulder(physical)
    assert topology_reader.read_wrist(physical,packet)["components"]==2
    packet["bounds"]={}
    with pytest.raises(ValueError,match="analytical radius"):
        topology_reader.read_wrist(physical,packet)


def test_uru_02g2_m26_shoulders_must_cover_the_circle():
    full=model("06",180,150,150)
    restricted=model("06",170,150,150)
    packet=topology_math.full_shoulder(full)
    packet["physical_id"]=restricted.identity
    with pytest.raises(ValueError,match="only exact full shoulder"):
        topology_reader.read_wrist(restricted,packet)


def test_uru_02g2_m27_outward_ray_is_insufficient():
    physical=model("06",180,150,150)
    packet=topology_math.full_shoulder(physical)
    bounds=packet["bounds"]
    assert Q("1.267")>Q(bounds["outward_radius"][1])
    assert Q("1.267")<Q(bounds["second_radius"][0])
    assert Q("1.268")>Q(bounds["second_radius"][1])
    assert packet["endpoint"]=="closed"
    directions=topology_math.ray_controls()
    topology_reader.read_heading_controls(directions)
    outward_only=deepcopy(directions)
    outward_only[5]=outward_only[4]
    with pytest.raises(ValueError,match="outward alone"):
        topology_reader.read_heading_controls(outward_only)
    bounds["r_inner"]=bounds["outward_radius"]
    with pytest.raises(ValueError,match="analytical radius"):
        topology_reader.read_wrist(physical,packet)


@pytest.mark.parametrize("arm,S,remove",[
    ("06",160,"shoulder-shoulder"),
    ("02",160,"shoulder-positive-wrist-negative"),
])
def test_uru_02g2_m28_local_guards_do_not_remove_other_pairs(arm,S,remove):
    physical=model(arm,S,150,150)
    packet=topology_math.coupled(physical)
    assert remove in topology_reader.read_coupled(physical,packet)["remaining"]
    packet["remaining"].remove(remove)
    packet["eliminated"].append(remove)
    with pytest.raises(ValueError,match="insufficient guard"):
        topology_reader.read_coupled(physical,packet)


def test_planar_backward_02_shortcut_has_no_yaw_lift():
    physical=model("02",160,150,150)
    diagnostic=topology_math.coupled(physical)["planar_five_degree"]
    assert diagnostic["radius"]=="1241/1000"
    assert Q(diagnostic["absolute_height"][0])>Q(diagnostic["yaw_maximum_height"][1])
