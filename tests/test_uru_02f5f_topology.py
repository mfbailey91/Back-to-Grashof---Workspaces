"""Strict physical scope, full-cover inventory and a discrete disk witness boundary."""
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile, physical_id
from grashof_workspace.pointing_families.uru_02f5f import topology, verify_topology


@pytest.fixture(scope="module")
def arm02():
    profile=make_profile(("8/5","6/5","1/5"),CLASSES["narrow"])
    return profile,topology.produce(profile),topology.witnesses(profile)["witnesses"]


def reseal(packet):
    return {**packet,"sha256":digest({k:v for k,v in packet.items() if k!="sha256"})}


def test_whole_negative_reduction_survives_rational_spelling(arm02):
    profile,cover,points=arm02
    same={**profile,"abc":["16/10","12/10","20/100"]}
    proof=verify_topology.reopen(same,cover)
    assert proof["negative_sheet"]=="whole-shell-and-wedge"
    assert len(points)==2 and all(verify_topology.verify_witness(same,p) for p in points)


def test_resealed_cover_cannot_drop_a_closed_subinterval(arm02):
    profile,cover,_=arm02
    with pytest.raises(ValueError,match="partition has a gap"):
        verify_topology.reopen(profile,reseal({**cover,"cover":cover["cover"][:-1]}))
    box=deepcopy(cover["box"])
    box[1][0]="0"
    with pytest.raises(ValueError,match="omitted part"):
        verify_topology.reopen(profile,reseal({**cover,"box":box}))


def test_resealed_cover_cannot_reuse_a_changed_roll_stop(arm02):
    profile,cover,_=arm02
    altered=deepcopy(profile)
    altered["stops_deg"][5]=[-359,359]
    with pytest.raises(ValueError,match="foreign calibrated"):
        verify_topology.reopen(altered,reseal({**cover,"physical_id":physical_id(altered)}))


def test_witness_cannot_cross_signed_bands(arm02):
    profile,_,points=arm02
    with pytest.raises(ValueError,match="independent topology and disk"):
        verify_topology.verify_witness(profile,{**points[0],"band":points[1]["band"]})
