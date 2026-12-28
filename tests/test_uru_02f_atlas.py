"""Exact signed arrangement and reopened certificate discriminators."""
import copy
import math
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.limits import (
    LiftedInterval,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.uru_02e.chart import ChartQuery
from grashof_workspace.pointing_families.uru_02e.lifts import FIVE_STOP_PROFILE
from grashof_workspace.pointing_families.uru_02f.arrangement import enumerate_atlas
from grashof_workspace.pointing_families.uru_02f.atlas_check import check_atlas
from grashof_workspace.pointing_families.uru_02f.coordinates import Quad, between
from grashof_workspace.pointing_families.uru_02f.cuts import endpoints
from grashof_workspace.pointing_families.uru_02f.lift import lift_pair

Q=Fraction


def _profile(*stops):
    joints=[]
    for i,x in enumerate(stops,1):
        if x is None:
            d=Unrestricted()
        elif isinstance(x,int):
            d=LockedAngle(math.radians(x))
        else:
            d=LiftedIntervalSet(tuple(LiftedInterval(math.radians(lo),math.radians(hi)) for lo,hi in x))
        joints.append(PhysicalJointLimit(f"q{i}",i,d))
    return LimitProfile("signed-test","A",tuple(joints))


def _cardinal(profile):
    z=((1,0),(0,1),(-1,0),(0,-1))
    return {k:tuple(map(Q,z[round(k[1]/(math.pi/2))%4])) for k in endpoints(profile)}


def test_quadratic_ordering_tangent_and_small_positive_cell():
    a=Quad(Q(0),Q(1),Q(2))
    same=Quad(Q(0),Q(1,2),Q(8))
    assert a==same
    assert not Quad(Q(1),Q(-1),Q(1))
    b=a+Q(1,10**27)
    assert a<between(a,b)<b


@pytest.mark.parametrize("yaw,expected",[(-90,"YES"),(90,"NO")])
def test_signed_lateral_lock_has_opposite_outcomes(yaw,expected):
    q=ChartQuery((1,1,1),(1,0,0))
    profile=_profile(yaw,None,None,90,0)
    exact=_cardinal(profile)
    result=enumerate_atlas(q,profile,endpoint_directions=exact)
    assert result.status==expected
    assert result.evidence["coverage"]=="COMPLETE_EXACT_RATIONAL_DIRECTIONS"
    assert check_atlas(q,profile,result.as_dict(),endpoint_directions=exact)["status"]=="VERIFIED"
    if expected=="YES":
        assert result.witness is not None and 2 in result.witness.free


def test_split_elbow_rejects_each_component_and_filled_accepts():
    q=ChartQuery((1,1,1),(2,0,0))
    negative_profile=_profile(0,0,((0,30),(150,180)),None,None)
    # Endpoints 30 and 150 degrees are not rational cosine and sine pairs.
    assert enumerate_atlas(q,negative_profile).status=="OPEN"
    exact_profile=_profile(0,0,((0,180),),None,None)
    exact=_cardinal(exact_profile)
    r=enumerate_atlas(q,exact_profile,endpoint_directions=exact)
    assert r.status=="YES"
    assert r.witness is not None
    assert abs(r.witness.source[2]-math.pi/3)<1e-12
    assert check_atlas(q,exact_profile,r.as_dict(),endpoint_directions=exact)["exact_coverage"]


@pytest.mark.parametrize("h,v,expected",[(0,0,"YES"),(0,180,"NO"),(180,0,"NO"),(180,180,"YES")])
def test_outer_shell_couples_wrist_angles(h,v,expected):
    q=ChartQuery((1,1,1),(3,0,0))
    profile=_profile(None,None,None,h,v)
    exact=_cardinal(profile)
    r=enumerate_atlas(q,profile,endpoint_directions=exact)
    assert r.status==expected
    assert {row["dimension"] for row in r.evidence["strata"]}=={0}
    assert check_atlas(q,profile,r.as_dict(),endpoint_directions=exact)["exact_coverage"]


def test_simultaneous_free_families_at_zero_tool():
    q=ChartQuery((1,1,0),(0,0,0))
    profile=_profile(((0,90),),((270,360),),180,720,90)
    r=enumerate_atlas(q,profile,endpoint_directions=_cardinal(profile))
    assert r.status=="YES"
    w=r.witness
    assert w is not None
    assert w.free==(1,2,4,5)
    assert w.fk_error<2e-15
    assert w.source[3]==4*math.pi


def test_distal_collapse_exposes_whole_requested_elbow():
    profile=_profile(0,0,((30,75),),180,0)
    ws=lift_pair(ChartQuery((1,1,1),(1,0,0)),profile,-1,0)
    assert any(w.free==(3,) and w.contact=="distal-collapse" for w in ws)


def test_rechecked_rejections_cannot_swap_wrist_or_drop_vertical_fiber():
    q=ChartQuery((1,1,1),(3,0,0))
    profile=_profile(None,None,None,180,180)
    exact=_cardinal(profile)
    data=enumerate_atlas(q,profile,endpoint_directions=exact).as_dict()
    edited=copy.deepcopy(data)
    edited["strata"].clear()
    with pytest.raises(ValueError,match="missing required fiber"):
        check_atlas(q,profile,edited,endpoint_directions=exact)
    edited=copy.deepcopy(data)
    edited["alternatives"][0]["wrist"]=1
    edited["witness"]["wrist"]=1
    with pytest.raises(ValueError,match="stored signed branch"):
        check_atlas(q,profile,edited,endpoint_directions=exact)


def test_named_degrees_stay_open_on_no_candidate():
    q=ChartQuery((1.5,.75,.75),(-.35826923076923073,-.47769230769230764,.17913461538461536))
    r=enumerate_atlas(q,FIVE_STOP_PROFILE)
    assert r.status=="OPEN"
    assert r.evidence["counts"]["dim1"]>0
    assert r.evidence["counts"]["dim2"]>0
    assert check_atlas(q,FIVE_STOP_PROFILE,r.as_dict())["status"]=="VERIFIED"


def test_exact_noncardinal_endpoint_and_disjoint_sectors():
    phi=math.atan2(3,4)
    joints=[PhysicalJointLimit(f"q{i}",i,d) for i,d in enumerate((
        LockedAngle(0.),LockedAngle(0.),
        LiftedIntervalSet((LiftedInterval(0.,phi),LiftedInterval(math.pi-phi,math.pi))),
        Unrestricted(),Unrestricted(),
    ),1)]
    profile=LimitProfile("rational components","A",tuple(joints))
    endpoint_directions={
        (1,0.):(Q(1),Q(0)),(2,0.):(Q(1),Q(0)),(3,0.):(Q(1),Q(0)),
        (3,phi):(Q(4,5),Q(3,5)),(3,math.pi-phi):(Q(-4,5),Q(3,5)),(3,math.pi):(Q(-1),Q(0)),
    }
    q=ChartQuery((1,1,1),(2,0,0))
    result=enumerate_atlas(q,profile,endpoint_directions=endpoint_directions)
    assert result.status=="NO"
    assert check_atlas(q,profile,result.as_dict(),endpoint_directions=endpoint_directions)["exact_coverage"]
