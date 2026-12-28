from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f._predicate_math import trig
from grashof_workspace.pointing_families.uru_02f5f import baseline as io
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS,admits,profile
from grashof_workspace.pointing_families.uru_02g1 import c07,parameter,parameter_experiments,parameter_verify


@pytest.mark.parametrize("arm,S,U,V",[
    ("02",160,150,180),("02",170,180,150),("10",160,180,150),
    ("06",180,150,180),("06",170,150,180),("06",160,150,180),("06",160,180,150),
])
def test_closed_wrist_turn_and_checked_component_witnesses(arm,S,U,V):
    model=admits(profile(ARMS[arm],(S,U,V)))
    packet=parameter.produce(model)
    assert parameter_verify.reopen(model,packet)
    assert packet["count"]==2
    assert len(packet["witnesses"])==4
    join=packet["equatorial_join"]
    if arm=="06" and S<180:
        assert join["radius"]=="7/5" and join["tip"]==["-7/5","0","0"]
        assert join["disk"]["grade"]=="YES"
    else:
        assert join is None


@pytest.mark.parametrize("changed",[(160,Q("179.99"),150),(160,150,Q("179.99"))])
def test_only_full_axis_cannot_be_replaced_by_near_turn(changed):
    actual=(160,180,150) if changed[1]>150 else (160,150,180)
    proof=parameter.produce(admits(profile(ARMS["06"],actual)))
    near=admits(profile(ARMS["06"],changed))
    relabel={**proof,"physical_id":near.identity,"half_ranges":list(map(str,changed))}
    relabel.pop("sha256")
    assert not parameter_verify.reopen(near,io.seal(relabel))
    assert parameter.produce(near) is None


def test_delete_join_witness_rejects_corridor_count():
    model=admits(profile(ARMS["06"],(160,180,150)))
    value=parameter.produce(model)
    changed={k:v for k,v in value.items() if k not in ("sha256","equatorial_join")}
    assert not parameter_verify.reopen(model,io.seal(changed))
    assert not parameter_verify.reopen(model,io.seal({**changed,"equatorial_join":None}))


def test_independent_signed_height_witnesses_cannot_be_duplicated():
    model=admits(profile(ARMS["06"],(160,150,180)))
    value=deepcopy(parameter.produce(model))
    value["witnesses"][-1]=deepcopy(value["witnesses"][0])
    value.pop("sha256")
    assert not parameter_verify.reopen(model,io.seal(value))


def test_backward_heading_and_pole_original_closed_representations():
    def wrist(q4,q5):
        cu,su=trig(Q(q4),True)
        cv,sv=trig(Q(q5),True)
        return (cu*cv,su*cv,-sv)

    assert [x.json() for x in wrist(180,0)]==[["-1","-1"],["0","0"],["0","0"]]
    assert wrist(180,0)==wrist(0,180)
    assert wrist(160,90)==wrist(-120,90)
    observed=c07.outside_wrist_packet()["checks"]
    assert len(observed)==8
    for row in observed:
        U,V=map(Q,row["wrist"])
        assert row["principal_legal"]==(U==180)
        assert row["alternate_legal"]==(V==180)


def test_certified_tighter_projection_and_no_topology_promotion():
    model=admits(profile(ARMS["10"],(160,165,165)))
    proposed=parameter_experiments.propose(model)
    checked=parameter_experiments.reopen(model,proposed)
    assert Q(checked["projection_lower"])>Q(".0012")
    assert checked["first_unsupported"]=="coupled-failure-band-connectivity"
    altered={k:v for k,v in proposed.items() if k!="sha256"}
    altered["forward_partition"]=altered["forward_partition"][:-1]
    with pytest.raises(ValueError,match="omitted"):
        parameter_experiments.reopen(model,io.seal(altered))


def test_c07_requires_a_scientific_c02_disposition():
    science={"stage":"C02","status":"PARTIAL"}
    good={"science":science,"science_sha256":c07.records.digest(science)}
    assert c07.stage_dependency({"C02":good})
    assert not c07.stage_dependency({})
    assert not c07.stage_dependency({"C02":{**good,"science":{**science,"status":"ACCEPT"}}})
