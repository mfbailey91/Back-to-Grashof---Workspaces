from copy import deepcopy
from fractions import Fraction
import math

import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Request,digest
from grashof_workspace.pointing_families.uru_02f1.verify import rotation_product
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from grashof_workspace.pointing_families.uru_02f5a.contact import (
    _distinct_cyclic,
    _root_angles,
    find,
    proposals,
    verify,
)


def physical(p=("-91267209/101000000","0","921891/5050000"), *, yaw=13,
             shoulder=170, pitch=165, scale=1, calibrated=False):
    stops=[[-yaw,yaw],[-shoulder,shoulder],[[-175,-120],[120,175]],[-165,165],[-pitch,pitch]]
    options={}
    if calibrated:
        signs=(-1,1,-1,-1,1)
        offsets=(360,720,-360,360,-720)
        options={"signs":signs,"offsets":offsets}
        def shifted(row,sign,offset):
            return list(sorted(offset+sign*a for a in row))
        for j,(sign,offset) in enumerate(zip(signs,offsets,strict=True)):
            stops[j]=[shifted(row,sign,offset) for row in stops[j]] if j==2 else shifted(stops[j],sign,offset)
    lengths=tuple(Fraction(x)*scale for x in ("4/3","2/3","1/5"))
    return Request.create(lengths,tuple(Fraction(t)*scale for t in p),stops=stops,units="degrees",**options)


@pytest.mark.parametrize(("p","yaw","length_scale"),[
    (("-91267209/101000000","0","921891/5050000"),13,1),
    (("-90407889/101000000","0","913211/5050000"),14,1),
    (("-90407889/101000000","0","913211/5050000"),15,1),
    (("-212956608043179/101000101000000","-212956821/50500050500","-2151079/5050000"),13,Fraction(7,3)),
    (("-91267117732791/101000101000000","91267209/50500050500","921891/5050000"),13,1),
])
def test_meridian_contact_finds_an_exact_exclusion_without_a_heading(p,yaw,length_scale):
    request=(physical(p,yaw=yaw) if length_scale==1 else Request.create(
        tuple(Fraction(v)*length_scale for v in ("4/3","2/3","1/5")), tuple(map(Fraction,p)),
        stops=[[-yaw,yaw],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]],units="degrees"))
    packet=find(request)
    assert packet is not None
    assert verify(request,packet)
    assert packet["status"]=="NO" and not packet["heading"]["witness"]
    rows=packet["heading"]["certificate"]["branches"]
    assert {tuple(row["excluded"]) for row in rows}=={(1,),(2,),(4,),(5,)}
    dx,dy,_=map(Fraction,packet["missing_ray"]["squares"])
    px,py,_=map(Fraction,p)
    assert abs(dx)*py*py==abs(dy)*px*px


def test_calibrated_lifts_reflection_and_positive_scale_keep_the_proof_exact():
    q=physical()
    ray=find(q)["missing_ray"]
    for changed in (physical(calibrated=True),physical(scale=Fraction(1,10)),physical(scale=10)):
        packet=find(changed)
        assert verify(changed,packet)
        assert packet["missing_ray"]==ray
        assert packet["physical_id"]!=q.identity
    reflected=physical(("-91267209/101000000","0","-921891/5050000"))
    p=find(reflected)
    assert verify(reflected,p)
    assert p["missing_direction"][2]<0


@pytest.mark.parametrize(("shoulder","pitch"),[(175,165),(170,180)])
def test_relaxed_controls_admit_old_ray_and_entire_sphere(shoulder,pitch):
    base=physical()
    old=find(base)
    assert verify(base,old)
    q=physical(shoulder=shoulder,pitch=pitch)
    assert find(q) is None
    assert not verify(q,old)
    d=old["missing_ray"]
    checked=heading(q,d)
    assert checked["strict_status"]=="YES" and verify_heading(q,d,checked)
    sphere=full_pointing(q,FullPolicy(cells=384,depth=5,use_probes=False,
                                     use_family=False,use_obstructions=False,auto_refine=False))
    assert sphere["strict_status"]=="YES" and verify_full(q,sphere)


def reseal(packet):
    return {**packet,"sha256":digest({k:v for k,v in packet.items() if k!="sha256"})}


def test_resealed_no_cannot_drop_a_wrist_representation_or_insert_a_ray():
    q=physical()
    packet=find(q)
    omitted=deepcopy(packet)
    omitted["heading"]["certificate"]["branches"].pop()
    assert not verify(q,reseal(omitted))
    injected=deepcopy(packet)
    inserted=parse_ray([0,0,1])[0]
    injected["trace"]["gaps"][injected["candidate"]]["ray"]=inserted
    injected["missing_ray"]=inserted
    assert not verify(q,reseal(injected))
    changed=deepcopy(packet)
    changed["strict_status"]="YES"
    assert not verify(q,reseal(changed))


def test_numerical_contact_trace_does_not_authorize_a_verdict(monkeypatch):
    q=physical()
    from grashof_workspace.pointing_families.uru_02f5a import contact

    monkeypatch.setattr(contact,"proposals",lambda q:{"gaps":[]})
    assert find(q) is None
    monkeypatch.setattr(contact,"proposals",lambda q:{"gaps":[{"ray":[1,0,0]}]})
    monkeypatch.setattr(contact,"patch_conditions",lambda q,bounds:{"kind":"COVERED"})
    assert find(q) is None


def test_tangencies_coincident_equations_and_periodic_seam_are_distinct():
    assert _root_angles(1,1)==("tangent",(0.0,))
    assert _root_angles(0,0)==("coincident-equation",())
    assert _root_angles(0,1)==("zero-coefficient",())
    assert _root_angles(1,2)==("outside-unit-circle",())
    merged=_distinct_cyclic([(0.,0),(math.tau-1e-13,1),(math.pi,2)])
    assert merged==[(0.,[0,1]),(math.pi,[2])]
    assert proposals(physical(("0","0","1/2"))) is None


@pytest.mark.parametrize(("angles","joint","endpoint"),[
    ((10,-25,105,0,-35),"shoulder","-25"),
    ((10,-25,120,0,-35),"elbow","120"),
    ((10,-25,105,0,-35),"wrist-pitch","-35"),
    ((10,-25,105,180,-35),"wrist-pitch","-35"),
    ((10,-25,105,0,-90),"wrist-pole","-90"),
])
def test_contact_equations_match_both_forward_products(angles,joint,endpoint):
    abc=(1.2,.9,.2)
    source_angles=tuple(map(math.radians,angles))
    direct=fk("A",abc,source_angles)
    tip,direction=rotation_product(abc,source_angles)
    assert math.dist(direct.position,tip)<1e-12 and math.dist(direct.direction,direction)<1e-12
    q=Request.create(abc,tip,stops=[[-15,15],[-25,170],[[100,120]],[-180,180],[-90,-35]],units="degrees")
    x,y,_=tip
    orient=1 if x>0 or (x==0 and y>0) else -1
    dx,dy,dz=direction
    heading_phi=math.atan2(-dz,orient*(x*dx+y*dy)/math.hypot(x,y))
    roots=[root for row in proposals(q)["equations"] if row["joint"]==joint and row["endpoint"]==endpoint
           for root in row["roots"]]
    assert roots and any(abs(math.remainder(heading_phi-root,math.tau))<1e-11 for root in roots)
