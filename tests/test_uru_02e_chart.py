"""Pair, event and re-entry regressions for the 02E shape."""

import math
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.limits import (
    LiftedIntervalSet,
    LimitProfile,
    PhysicalJointLimit,
)
from grashof_workspace.pointing_families.uru_02e.chart import ChartQuery, evaluate_pair
from grashof_workspace.pointing_families.uru_02e.events import chart_domain, pitch_slice
from grashof_workspace.pointing_families.uru_02e.lifts import (
    FIVE_STOP_PROFILE,
    FIVE_STOPS,
    FREE_PROFILE,
    pair_witnesses,
)
from grashof_workspace.pointing_families.uru_02e.periodic_bounds import (
    padding_proved,
    supports_integer_bound,
)
from grashof_workspace.pointing_families.uru_02e.region import (
    find_position,
    inspect_region,
    rotated_triangle_certificate,
)


def rad(*values):
    return tuple(map(math.radians,values))


def test_required_fixed_pair_nonprincipal_wrist():
    q=ChartQuery((1,4,5),(0,-1,1))
    p=evaluate_pair(q,*rad(0,90))
    assert p.X*q.scale==pytest.approx(-4.5)
    assert p.J*q.scale==pytest.approx(-1.)
    all_lifts=pair_witnesses(q,*rad(0,90))
    assert {(p.assembly,p.wrist) for p in all_lifts}=={(-1,1),(-1,-1),(1,1),(1,-1)}
    [w]=pair_witnesses(q,*rad(0,90),FIVE_STOP_PROFILE)
    assert w.assembly==1 and w.wrist==-1
    assert w.source==pytest.approx(rad(0,90,75.5224878140701,12.528807709151513,157.21350200040283))
    assert w.fk_error<1e-12 and w.independent_error<1e-12


def test_seam_negative_calibration_turn_ranges_and_lock():
    old=FIVE_STOP_PROFILE.joints
    joints=(PhysicalJointLimit(old[0].name,1,LiftedIntervalSet.one(*rad(350,370)),-1,0),*old[1:])
    p=LimitProfile("negative calibration and seam","A",joints)
    domain=chart_domain(p.joints[0],0.)
    assert len(domain)==2
    assert domain[0]==pytest.approx(rad(0,10))
    assert domain[1]==pytest.approx(rad(350,360))
    q=ChartQuery((1,4,5),(0,-1,1))
    [w]=pair_witnesses(q,*rad(0,90),p)
    assert w.turns[0]==-1 and w.physical[0]==math.tau
    assert p.admits_literal(w.source)


@pytest.mark.parametrize(
    ("abc","p","free","contact"),
    [
        ((1,3,5),(1,4,0),(3,),"free-elbow"),
        ((1,1,1),(0,0,-1),(4,),"wrist-pole"),
        ((1,1,0),(1,0,-1),(4,5),"zero-terminal"),
    ],
)
def test_exact_free_families(abc,p,free,contact):
    result=pair_witnesses(ChartQuery(abc,p),0.,0.,FIVE_STOP_PROFILE)
    assert result
    assert result[0].free==free and set(result[0].free_domains)==set(free)
    assert result[0].contact==contact
    assert FIVE_STOP_PROFILE.admits_literal(result[0].source)


def test_tangent_locks_and_exact_reach_exclusion():
    profile=LimitProfile.from_degrees(name="locked straight",family="A",intervals=[(0,0)]*5)
    q=ChartQuery((1,1,1),(3,0,0))
    [w]=pair_witnesses(q,0.,0.,profile)
    assert w.incident_assemblies==(-1,1)
    assert w.active_stops==((True,True),)*5
    s=pitch_slice(q,0.,profile)
    assert not s.arcs and len(s.events)==1 and s.points[0].witnesses
    strict=ChartQuery((1,1,1),("3.00000000000000001",0,0))
    assert not strict.ideal_reachable
    assert not pair_witnesses(strict,0.,0.,profile)


def test_event_cuts_record_poles_wrist_elbow_and_no_fake_yaw_slabs():
    q=ChartQuery((1,1,1),(0.25,0.1,1))
    s=pitch_slice(q,0.,FIVE_STOP_PROFILE)
    causes={label.split("@")[0] for p in s.events for label in p.causes}
    assert {"reach-fold","wrist-yaw","elbow","wrist-pitch"}<=causes
    assert all(a.lower<a.probe<a.upper for a in s.arcs)
    samples=inspect_region(q,FIVE_STOP_PROFILE,yaw_count=5)
    assert len(samples["open_yaw_slabs"])==4
    assert len(samples["fixed_yaw_slices"])==5


def test_rotated_triangle_exclusion_and_wrong_yaw_premise():
    query=ChartQuery((5,6,2),(0,-1,1))
    cert=rotated_triangle_certificate(query,FIVE_STOP_PROFILE)
    assert cert and Fraction(cert["strict_squared_gap"])>0
    assert find_position(query,FIVE_STOP_PROFILE,use_bounds=False).status=="UNKNOWN"
    assert find_position(query,FIVE_STOP_PROFILE,use_bounds=True).status=="NO"
    assert rotated_triangle_certificate(query,FREE_PROFILE) is None
    off_axis=ChartQuery(query.exact_lengths,(Fraction(1,10**19),-1,1))
    assert rotated_triangle_certificate(off_axis,FIVE_STOP_PROFILE) is None


def test_zero_terminal_reachable_away_from_cardinal_pitch():
    q=ChartQuery((1,1,0),(1,1,0))
    decision=find_position(q,FREE_PROFILE)
    assert decision.status=="YES"
    assert decision.witness is not None
    assert decision.witness.free==(4,5)
    assert decision.witness.fk_error<1e-12


@pytest.mark.parametrize("scale",[1e-6,1.,1e6])
def test_unit_scaling_preserves_alternate_branch(scale):
    q=ChartQuery((1*scale,4*scale,5*scale),(0.,-scale,scale))
    [w]=pair_witnesses(q,*rad(0,90),FIVE_STOP_PROFILE)
    assert w.wrist==-1 and w.source[4]==pytest.approx(rad(157.21350200040283)[0])


def test_periodic_profile_recovers_bound_under_shift_without_wider_promotion():
    shifted=LimitProfile.from_degrees(name="shifted",family="A",
        intervals=[(lo+360,hi+360) for lo,hi in FIVE_STOPS])
    wide=LimitProfile.from_degrees(name="wide",family="A",
        intervals=[*FIVE_STOPS[:3],(-166,166),FIVE_STOPS[4]])
    assert padding_proved()
    assert supports_integer_bound(shifted)
    assert not supports_integer_bound(wide)
    negative=ChartQuery((5,6,2),(0,-1,1))
    assert find_position(negative,shifted,use_bounds=True).status=="NO"
    positive=ChartQuery((1,1,1.5),(0,-1.2,1))
    witness=find_position(positive,shifted,use_bounds=True).witness
    assert witness is not None
    assert shifted.admits_literal(witness.source)
    assert witness.fk_error<1e-10
