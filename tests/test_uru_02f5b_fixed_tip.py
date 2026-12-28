"""Independent scope and geometry controls for the B5 certificates."""
from __future__ import annotations

from fractions import Fraction as Q
import json

import pytest

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.strict_math import direction_member
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5a.geometry import seal
from grashof_workspace.pointing_families.uru_02f5b import fixed_tip, verify_fixed_tip

CENTERED=[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]


def query(p=("23/25",0,0),abc=("2/3","4/3","1/5"),stops=None,angles=None):
    body={"abc":list(abc),"p":list(p),"stops":CENTERED if stops is None else stops}
    if angles is not None:
        body["angles"]=angles
    return physical_input(body)


def reseal(item):
    return seal({key:value for key,value in item.items() if key!="sha256"})


@pytest.mark.parametrize("scale", [Q(1,10),Q(1),Q(10)])
@pytest.mark.parametrize("sign", [-1,1])
def test_closed_domain_and_interior_on_both_sheets(scale,sign):
    q=query(tuple(map(str,(Q(9,10)*sign*scale,Q(0),Q(1,5)*scale))),
            tuple(map(str,(Q(2,3)*scale,Q(4,3)*scale,Q(1,5)*scale))))
    dom=fixed_tip.domain(q)
    assert verify_fixed_tip.verify_domain(q,dom)
    assert {(c["kind"],c["sheet"]) for c in dom["proof"]["contacts"]}=={
        (kind,side) for kind in ("yaw","outer","simultaneous") for side in (-1,1)}
    point=fixed_tip.evaluate(q)
    assert verify_fixed_tip.verify(q,point)
    assert point["proof"]["yaw_sheet"]==sign
    assert point["physical_scale"]==str(scale)


@pytest.mark.parametrize("sign",[-1,1])
@pytest.mark.parametrize("value,confirmed",[("0.889082",False),("0.889084",True),
                                          ("0.954699",True),("0.954701",False)])
def test_neighbourhood_of_algebraic_edges(sign,value,confirmed):
    q=query((str(sign*Q(value)),0,0))
    packet=fixed_tip.evaluate(q)
    assert (packet is not None)==confirmed
    assert not confirmed or verify_fixed_tip.verify(q,packet)


@pytest.mark.parametrize("b",["99/100","1","101/100"])
def test_wrist_bound_both_signs_of_b_squared_minus_a_squared(b):
    q=query(("4/5",0,0),("1",b,"1/20"),[[-13,13],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]])
    packet=fixed_tip.evaluate(q)
    assert verify_fixed_tip.verify(q,packet)
    assert packet["proof"]["wrist_average_bound"]==("monotone" if Q(b)>=1 else "concave")


@pytest.mark.parametrize("change", ["elbow","wrist","lift","calibration"])
def test_unsupported_families_abstain(change):
    stops=json.loads(json.dumps(CENTERED))
    angles=None
    if change=="elbow":
        stops[2]=[[120,175]]
    elif change=="wrist":
        stops[3],stops[4]=[-160,160],[-170,170]
    elif change=="lift":
        stops[3]=[195,525]
    else:
        angles={"units":"degrees","signs":[-1,1,1,1,1],"offsets":[0]*5}
    q=query(stops=stops,angles=angles)
    assert fixed_tip.evaluate(q) is None
    assert fixed_tip.domain(q) is None
    assert not verify_fixed_tip.verify(q,fixed_tip.evaluate(query()))
    assert not verify_fixed_tip.verify_domain(q,fixed_tip.domain(query()))


@pytest.mark.parametrize("field,forged", [
    ("shoulder_sign_guard","none"),
    ("paired_elbows",[1]),
    ("paired_wrist_forms",[1]),
    ("wrist_endpoint_orientation",["near-antiparallel","far-parallel"]),
    ("wrist_average_bound","sampled")
])
@pytest.mark.parametrize("sheet",[-1,1])
def test_resealed_packet_mutations_fail(field,forged,sheet):
    q=query((str(sheet*Q(23,25)),0,0))
    packet=fixed_tip.evaluate(q)
    packet["proof"][field]=forged
    assert not verify_fixed_tip.verify(q,reseal(packet))


def test_reversed_arm_rejects_proof_at_identical_tip():
    p=("-89/100",0,"1/25")
    forward,swapped=query(p),query(p,("4/3","2/3","1/5"))
    assert verify_fixed_tip.verify(forward,fixed_tip.evaluate(forward))
    assert fixed_tip.evaluate(swapped) is None
    assert fixed_tip.domain(swapped) is None
    assert not verify_fixed_tip.verify_domain(swapped,fixed_tip.domain(forward))
    assert not verify_fixed_tip.verify(swapped,fixed_tip.evaluate(forward))


@pytest.mark.parametrize("sign",[-1,1])
def test_endpoint_and_interior_pose_roundtrip(sign):
    q=query((str(sign*Q(23,25)),0,0))
    for ray in ((sign,0,0),(-sign,0,0),(1,2,3)):
        proof=heading(q,ray)
        assert proof["strict_status"]=="YES" and verify_heading(q,ray,proof)
        assert max(proof["witness"]["direction_residuals"])<1e-12
        assert proof["witness"]["independent_error"]<1e-12


def _trig_half_angle(t):
    return (1-t*t)/(1+t*t),2*t/(1+t*t)


@pytest.mark.parametrize(("j","k","pole"),[("-2","69/20",-1),("9/20","69/20",-1),
                                         ("-2","11/5",1),("9/20","11/5",1)])
def test_exact_rational_wrist_poles(j,k,pole):
    a,b,c=Q(2,3),Q(4,3),Q(1,5)
    cq,sq=_trig_half_angle(Q(j))
    ce,se=_trig_half_angle(Q(k))
    assert direction_member(tuple(map(Interval.point,(cq,sq))),((-170,170),),True)
    assert direction_member(tuple(map(Interval.point,(ce,se))),((120,175),),True)
    cf,sf=cq*ce-sq*se,cq*se+sq*ce
    ray=(-pole*sf,0,-pole*cf)
    point=(a*cq+b*cf+c*ray[0],0,-a*sq-b*sf+c*ray[2])
    q=query(tuple(map(str,point)))
    assert verify_fixed_tip.verify(q,fixed_tip.evaluate(q))
    proof=heading(q,list(map(str,ray)))
    assert proof["strict_status"]=="YES"
    assert verify_heading(q,list(map(str,ray)),proof)


@pytest.mark.parametrize("radius",["-49/50","49/50"])
def test_foreign_tip_cannot_carry_an_interior_proof(radius):
    proof=fixed_tip.evaluate(query())
    outside=query((radius,0,0))
    assert fixed_tip.evaluate(outside) is None
    proof["physical_id"]=outside.identity
    assert not verify_fixed_tip.verify(outside,reseal(proof))


def test_strict_guard_boundaries():
    for side,radius,key in [
            (1,Q(13,15),"shoulder_guards"),
            (-1,Q(9,5),"shoulder_guards")]:
        before,exact,after=[fixed_tip.diagnostics(query((str(side*(radius+delta)),0,0)))[key]
                            for delta in (-Q(1,10**6),Q(0),Q(1,10**6))]
        assert exact==["0","0"]
        if side==1:
            assert Q(before[1])<0<Q(after[0])
        else:
            assert Q(after[1])<0<Q(before[0])
        assert fixed_tip.evaluate(query((str(side*radius),0,0))) is None



def test_negative_forearm_difference_rejects_monotone_argument():
    q=query(("4/5",0,0),("1","99/100","1/20"),
            [[-13,13],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]])
    proof=fixed_tip.evaluate(q)
    assert verify_fixed_tip.verify(q,proof)
    proof["proof"]["wrist_average_bound"]="monotone"
    assert not verify_fixed_tip.verify(q,reseal(proof))


@pytest.mark.parametrize("sign",[-1,1])
def test_rounding_a_symbolic_outer_contact_outward_is_rejected(sign):
    q=query()
    proof=fixed_tip.domain(q)
    contact=next(item for item in proof["proof"]["contacts"]
                 if item["sheet"]==sign and item["kind"]=="outer")
    contact["tip"][0]=str(sign*Q("0.95470054"))
    assert not verify_fixed_tip.verify_domain(q,reseal(proof))
    outside=query(tuple(contact["tip"]))
    assert fixed_tip.evaluate(outside) is None
