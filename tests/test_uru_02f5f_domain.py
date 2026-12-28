from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5c import disk, verify_disk
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile, physical_id, reduced_key
from grashof_workspace.pointing_families.uru_02f5f import domain, scope, verify_domain


def reseal(body):
    payload={k:v for k,v in body.items() if k!="sha256"}
    return {**payload,"sha256":digest(payload)}


@pytest.fixture
def catalog(tmp_path):
    rows=[]
    for lengths in scope.LENGTHS:
        physical=make_profile(lengths,CLASSES["narrow"])
        rows.append({"case":"same display name on every row","physical":physical,
                     "physical_id":physical_id(physical),"reduced_key":reduced_key(physical)})
    path=tmp_path/"registry.json"
    path.write_bytes(encoded(reseal({"schema":"uru.02f5e.registry.v1","members":rows})))
    return scope.load_registry(path)


def reopen(catalog,lengths,tip):
    query=scope.request(make_profile(lengths,CLASSES["narrow"]),tip,registry=catalog)
    packet=domain.produce(query)
    assert verify_domain.verify(query,packet)
    return query,packet


@pytest.mark.parametrize("sign",[-1,1])
def test_arm_06_correction_has_exact_outward_missing_direction(catalog,sign):
    fail,left=reopen(catalog,scope.CORRECTED,(sign*Q("1.21633"),0,0))
    assert (left["grade"],left["reason"])==("NO","strict-outward-wrist")
    ray=left["proof"]["outward_blocked_ray"]
    assert ray["squares"]==[str(sign),"0","0"]
    exclusion=heading(fail.q,ray)
    assert exclusion["strict_status"]=="NO" and verify_heading(fail.q,ray,exclusion)
    fresh,right=reopen(catalog,scope.CORRECTED,(sign*Q("1.21634"),0,0))
    assert right["proof"]["inside"] and right["proof"]["outward_blocked_ray"] is None
    if sign>0:
        cover=disk.produce(fresh.q,budget=12000,depth=24)
        assert right["grade"]==cover["strict_status"]=="YES" and verify_disk.verify(fresh.q,cover)
    else:
        assert right["grade"]=="OPEN" and right["reason"]=="negative-sheet-needs-mixed-bands"


@pytest.mark.parametrize(("index","point"),[(0,("21/20","-1/50","-1/20")),
                                             (1,("13/10","1/20","7/100")),
                                             (2,("3/4","3/50","-2/25"))])
def test_positive_off_axis_geometry_reopens_whole_sphere(catalog,index,point):
    query,proof=reopen(catalog,scope.LENGTHS[index],point)
    cover=disk.produce(query.q,budget=12000,depth=24)
    assert proof["grade"]==cover["strict_status"]=="YES" and verify_disk.verify(query.q,cover)
    assert list(map(str,query.tip))==proof["tip"]


@pytest.mark.parametrize(("index","x","y"),[(0,"1","3/100"),(1,"131/100","13/100"),(2,"17/25","3/20")])
@pytest.mark.parametrize("sign",[-1,1])
def test_signed_wedge_exclusion_is_checked_off_axis(catalog,index,x,y,sign):
    query,proof=reopen(catalog,scope.LENGTHS[index],(sign*Q(x),sign*Q(y),"1/25"))
    assert (proof["grade"],proof["reason"])==("NO","strict-signed-yaw")
    ray=[sign,-4*sign,0]
    real=heading(query.q,ray)
    assert real["strict_status"]=="NO" and verify_heading(query.q,ray,real)


@pytest.mark.parametrize("lengths",scope.LENGTHS)
def test_outer_contacts_preserve_one_sided_gradings_and_uncertainty(catalog,lengths):
    geometry=domain.geometry(lengths)
    low,high=geometry.radial_upper.lo,geometry.radial_upper.hi
    q1,yes=reopen(catalog,lengths,(low-Q(1,10**10),0,0))
    _,near=reopen(catalog,lengths,((low+high)/2,0,0))
    q2,no=reopen(catalog,lengths,(high+Q(1,10**10),0,0))
    assert yes["grade"]=="YES"
    assert (near["grade"],near["reason"])==("OPEN","unresolved-outer-elbow")
    assert (no["grade"],no["reason"])==("NO","strict-outer-elbow")
    blocked=heading(q2.q,[-1,0,0])
    assert blocked["strict_status"]=="NO" and verify_heading(q2.q,[-1,0,0],blocked)
    assert not verify_domain.verify(q1,no)


@pytest.mark.parametrize(("mutation","value","reason"),[
    ("abc",["6/5","8/5","1/5"],"foreign-ordered-lengths"),
    ("abc",["1600","1200","200"],"foreign-ordered-lengths"),
    ("offsets",[0,0,0,"1/100",0,0],"foreign-calibration"),
    ("length_units","mm","foreign-calibration"),
    ("flange","perpendicular flange","foreign-architecture-or-flange"),
    ("stops_deg",[[-12,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165],[-360,360]],
     "foreign-joint-stops"),
    ("stops_deg",[[-13,13],[-170,170],[[120,175]],[-165,165],[-165,165],[-360,360]],"foreign-joint-stops"),
    ("stops_deg",[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165],[-359,360]],
     "foreign-joint-stops"),
])
def test_foreign_calibration_abstains_even_after_resealing(catalog,mutation,value,reason):
    q,proof=reopen(catalog,scope.LENGTHS[0],("1",0,0))
    moved=scope.request({**q.physical,mutation:value},q.tip,registry=catalog)
    held=domain.produce(moved)
    assert (held["grade"],held["reason"])==("OPEN",reason)
    assert verify_domain.verify(moved,held)
    copied=reseal({**held,"grade":proof["grade"],"reason":proof["reason"],"proof":proof["proof"]})
    assert not verify_domain.verify(moved,copied)
    assert not verify_domain.verify(replace(moved,reason=None),copied)


def test_task_and_exact_rational_encodings_do_not_alias(catalog):
    q,proof=reopen(catalog,scope.LENGTHS[0],("1","1/100",0))
    equivalent=scope.request({**q.physical,"abc":["1.6","12/10","0.2"]},["1.0","0.01","0/2"],registry=catalog)
    assert proof==domain.produce(equivalent)
    forward=scope.request(q.physical,q.tip,registry=catalog,task="directed-heading",ray=[3,4,0])
    scaled=scope.request(q.physical,q.tip,registry=catalog,task="directed-heading",ray=["3/5","4/5",0])
    opposite=scope.request(q.physical,q.tip,registry=catalog,task="directed-heading",ray=[-3,-4,0])
    reach=scope.request(q.physical,q.tip,registry=catalog,task="reach")
    assert forward.query_id==scaled.query_id
    assert len({item.query_id for item in (q,reach,forward,opposite)})==4
    assert all(item.q.identity==q.q.identity for item in (reach,forward,opposite))
    for other in (forward,opposite,reach):
        held=domain.produce(other)
        assert held["grade"]=="OPEN" and held["reason"]=="task-outside-full-pointing"
        assert verify_domain.verify(other,held) and not verify_domain.verify(other,proof)
    with pytest.raises(ValueError,match="directed-heading"):
        scope.request(q.physical,q.tip,registry=catalog,ray=[1,0,0])
    with pytest.raises(ValueError,match="nonzero"):
        scope.request(q.physical,q.tip,registry=catalog,task="directed-heading",ray=[0,0,0])
    with pytest.raises(ValueError,match="exact finite rationals"):
        scope.request(q.physical,(1.1,0,0),registry=catalog)
    with pytest.raises(ValueError,match="explicitly reopened"):
        scope.request(q.physical,q.tip,registry=None)


def test_bad_packets_fail_after_fresh_seals(catalog):
    q,correct=reopen(catalog,scope.CORRECTED,("-1.21633",0,0))
    for key,value in (("task","reach"),("method","old reader"),("policy",{"false":True}),
                      ("grade","YES"),("ray",{"schema":scope.RAY,"squares":["1","0","0"]})):
        assert not verify_domain.verify(q,reseal({**correct,key:value}))
    for key,value in (
        ("radius_squared","2"),("sector",1),("inside",True),("lemma","unsupported proof"),
        ("outward_blocked_ray",{"schema":scope.RAY,"squares":["1","0","0"]}),
    ):
        altered=deepcopy(correct)
        altered["proof"][key]=value
        assert not verify_domain.verify(q,reseal(altered))
    altered=deepcopy(correct)
    altered["proof"]["margins"]["outward-wrist"]=["-90","100"]
    assert not verify_domain.verify(q,reseal(altered))


def test_exact_zero_and_very_large_tips_are_checked(catalog):
    _,origin=reopen(catalog,scope.CORRECTED,(0,0,0))
    assert origin["grade"]=="NO" and origin["proof"]["outward_blocked_ray"]["squares"]==["1","0","0"]
    _,huge=reopen(catalog,scope.CORRECTED,(10**40,10**40,10**40))
    assert huge["grade"]=="NO" and huge["proof"]["outward_blocked_ray"] is None


def test_arm_06_uses_exact_outward_ray_off_axis(catalog):
    u,v=Q(1,100),Q(1,13)
    d=1+u*u+v*v
    direction=((1-u*u-v*v)/d,2*u/d,-2*v/d)
    assert sum(part*part for part in direction)==1
    query,body=reopen(catalog,scope.CORRECTED,tuple(Q("1.21633")*v for v in direction))
    assert body["reason"]=="strict-outward-wrist"
    exact=body["proof"]["outward_blocked_ray"]
    assert exact["squares"]==[str(v*abs(v)) for v in direction]
    reduced=heading(query.q,exact)
    assert reduced["strict_status"]=="NO" and verify_heading(query.q,exact,reduced)


def test_registry_scope_rejects_a_copied_case_label(tmp_path):
    path=tmp_path/"foreign.json"
    rows=[]
    for i,lengths in enumerate(scope.LENGTHS):
        candidate=make_profile(lengths if i else tuple(reversed(lengths)),CLASSES["narrow"])
        rows.append({"case":("02-narrow","06-narrow","10-narrow")[i],"physical":candidate,
                     "physical_id":physical_id(candidate),"reduced_key":reduced_key(candidate)})
    path.write_bytes(encoded(reseal({"schema":"uru.02f5e.registry.v1","members":rows})))
    with pytest.raises(ValueError,match="each locked physical"):
        scope.load_registry(path)
