from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request,digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,verify_full
from grashof_workspace.pointing_families.uru_02f5b import transverse
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise


def q(stops=90,p=("119997/23530","120/2353","0"),lift=0):
    return Request.create(("17/3","68/15","17/15"),p,
                          stops=[[-15,15],[-170,170],[[-140,-100],[100,140]],
                                 [lift-stops,lift+stops],[-165,165]],units="degrees")


@pytest.mark.parametrize("lift",[0,360,-360])
def test_transverse_proposal_reopens_on_literal_lifts(lift):
    request=q(lift=lift)
    packet=transverse.find(request)
    assert packet and transverse.verify(request,packet)
    assert len(packet["proposals"])==2
    assert all(verify_heading(request,ray,heading(request,ray)) for ray in packet["proposals"])
    result=Pointwise(coupled=False).calculate_full(request)
    assert result["strict_status"]=="NO" and result["method"]=="transverse-ray-exclusion"
    assert verify_full(request,result)


def test_vertical_and_zero_tip_abstain():
    for p in [("0","0","0"),("0","0","1/100")]:
        request=q(p=p)
        assert transverse.proposals(request)==()
        assert transverse.find(request) is None


def test_forged_provenance_or_partial_branch_rejected():
    request=q()
    proof=transverse.find(request)
    bad=deepcopy(proof)
    bad["missing_ray"]={"schema":"uru.02f3.signed-squares.v1","squares":["0","0","1"]}
    bad["sha256"]=digest({k:v for k,v in bad.items() if k!="sha256"})
    assert not transverse.verify(request,bad)
    bad=deepcopy(proof)
    bad["heading"]["certificate"]["branches"].pop()
    bad["sha256"]=digest({k:v for k,v in bad.items() if k!="sha256"})
    assert not transverse.verify(request,bad)


def test_relaxed_packet_cannot_borrow_an_exclusion():
    proof=transverse.find(q())
    relaxed=q(165)
    assert not transverse.verify(relaxed,proof)
    assert transverse.find(relaxed) is None
    assert Pointwise(coupled=False).calculate_full(relaxed)["strict_status"]=="YES"


def test_nondecisive_tangents_provide_no_positive_and_disabled_probes_keep_fallback():
    relaxed=q(165)
    assert transverse.find(relaxed) is None
    no_probe=Pointwise(FullPolicy(use_probes=False),coupled=False).calculate_full(q())
    assert no_probe["method"]!="transverse-ray-exclusion"
    assert verify_full(q(),no_probe)
