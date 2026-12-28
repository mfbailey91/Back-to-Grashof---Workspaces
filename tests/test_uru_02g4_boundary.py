from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g4 import boundary, boundary_reader


LENGTHS = tuple(map(Q,("8/5","6/5","1/5")))
PHYSICAL = make_profile(LENGTHS, CLASSES["typical90"])


@pytest.mark.parametrize("sign",(-1,1))
@pytest.mark.parametrize("scale",(Q(1,1000),Q(1),Q(1000)))
def test_exact_rear_singleton_and_adverse_neighbors(sign,scale):
    physical = make_profile(tuple(x*scale for x in LENGTHS),CLASSES["typical90"])
    start,end = ((-scale,0,sign*scale*z) for z in (Q(3,2),Q(17,10)))
    receipt = boundary.cut(physical,start,end)
    assert boundary_reader.reopen(physical,receipt) == receipt
    assert receipt["contacts"] == [
        {"parameter":["1/2","1/2"],"features":["rear-cap"],"closed":True,"dimension":0}
    ]
    assert receipt["intervals"] == receipt["unresolved"] == []
    for direction in (-1,1):
        x = (Q(-1) + Q(direction,10000))*scale
        pair = ((x,0,p[2]) for p in (start,end))
        neighbor = boundary.cut(physical,*pair)
        assert boundary_reader.reopen(physical,neighbor) == neighbor
        assert neighbor["contacts"] == []
        assert len(neighbor["intervals"]) == int(direction == 1)


def test_reversed_rear_interval_and_closed_endpoint():
    p,q = ((Q(-9999,10000),0,z) for z in (Q(3,2),Q(17,10)))
    forward, reverse = (boundary.cut(PHYSICAL,a,b) for a,b in ((p,q),(q,p)))
    for result in (forward,reverse):
        assert boundary_reader.reopen(PHYSICAL,result)["status"] == "ACCEPT"
    early = forward["intervals"][0]["start"]
    late = reverse["intervals"][0]["finish"]
    assert tuple(map(Q,early)) == tuple(1-Q(t) for t in reversed(late))

    front = boundary.cut(PHYSICAL,(-1,0,Q(8,5)),(-1,0,Q(17,10)))
    assert boundary_reader.reopen(PHYSICAL,front) == front
    assert front["contacts"][0]["parameter"] == ["0","0"]


def test_generic_cut_retains_both_disconnected_spans():
    result = boundary.cut(PHYSICAL,(Q(-49,50),0,Q(-17,10)),(Q(-49,50),0,Q(17,10)))
    assert boundary_reader.reopen(PHYSICAL,result)["status"] == "ACCEPT"
    assert len(result["intervals"]) == 2
    assert result["intervals"][0]["start"] == ["0","0"]
    assert result["intervals"][1]["finish"] == ["1","1"]
    assert Q(result["intervals"][0]["finish"][1]) < Q(1,2) < Q(result["intervals"][1]["start"][0])


def test_tampering_inside_resealed_packet_is_rejected():
    contact = boundary.cut(PHYSICAL,(-1,0,Q(3,2)),(-1,0,Q(17,10)))
    body = records.unseal(contact)
    body["contacts"][0]["dimension"] = 1
    with pytest.raises(ValueError,match="contact semantics"):
        boundary_reader.reopen(PHYSICAL, records.sealed(body))

    interval = boundary.cut(PHYSICAL,(Q(-99,100),0,Q(7,5)),(Q(-99,100),0,Q(9,5)))
    body = deepcopy(records.unseal(interval))
    body["intervals"][0]["start"] = ["0","1"]
    with pytest.raises(ValueError,match="stratum enclosure"):
        boundary_reader.reopen(PHYSICAL, records.sealed(body))

    rescaled = make_profile(tuple(x*2 for x in LENGTHS), CLASSES["typical90"])
    with pytest.raises(ValueError,match="physical cut field"):
        boundary_reader.reopen(rescaled, interval)


def test_patch_inventory_uses_closed_physical_mechanism():
    result = boundary.describe(PHYSICAL)
    assert result["closed"] and result["task"] == "full-pointing"
    assert result["frame"] == "shoulder-xyz"
    assert {p["kind"] for p in result["patches"]} == {
        "radial-sphere","rear-cap","lateral-transition","shared-seam"
    }
    assert {p["sign"] for p in result["patches"] if p["kind"]=="rear-cap"} == {-1,1}
