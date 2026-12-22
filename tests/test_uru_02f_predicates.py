"""Controls for independent 02F exclusions and analytical reductions."""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace
from fractions import Fraction as Q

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
from grashof_workspace.pointing_families.uru_02f._predicate_math import SourceDegrees
from grashof_workspace.pointing_families.uru_02f.predicates import analytical_rules, replay_rule

FIVE=((-60,60),(-135,120),(15,145),(-165,165),(-165,165))


def profile(parts: Sequence[Sequence[tuple[int,int]]|None]) -> tuple[LimitProfile,SourceDegrees]:
    joints=[]
    degrees=[]
    for i,rows in enumerate(parts,1):
        if rows is None:
            domain=Unrestricted()
            degrees.append(None)
        elif len(rows)==1 and rows[0][0]==rows[0][1]:
            domain=LockedAngle(math.radians(rows[0][0]))
            degrees.append(((Q(rows[0][0]),Q(rows[0][0])),))
        else:
            domain=LiftedIntervalSet(tuple(LiftedInterval(math.radians(a),math.radians(b)) for a,b in rows))
            degrees.append(tuple((Q(a),Q(b)) for a,b in rows))
        joints.append(PhysicalJointLimit(f"q{i}",i,domain))
    return LimitProfile("test", "A", tuple(joints)),tuple(degrees)


@pytest.mark.parametrize(("elbows","expected"),[
    ([(0,30),(150,180)],"NO"),
    ([(0,180)],"YES"),
])
def test_connected_components_cannot_share_brackets(
    elbows: list[tuple[int,int]],expected: str,
) -> None:
    p,deg=profile(([(0,0)],[(0,0)],elbows,None,None))
    q=ChartQuery((1,1,1),(2,0,0))
    got=analytical_rules(q,p,degrees=deg,names=("first-three-distance",))[0]
    assert got.decision==expected
    assert replay_rule(q,p,got,degrees=deg)
    if got.witness:
        assert p.admits_literal(got.witness.source)
        assert got.witness.independent_error<1e-12
    else:
        assert len(got.certificate["components"])==2


@pytest.mark.parametrize(("yaw","expected"),[(-90,"YES"),(90,"NO")])
def test_signed_strip_discriminates_opposite_base_locks(yaw: int,expected: str) -> None:
    q=ChartQuery((1,1,1),(1,0,0))
    p,deg=profile(([(yaw,yaw)],None,None,[(90,90)],[(0,0)]))
    got=analytical_rules(q,p,degrees=deg,names=("base-wrist-ellipse",))[0]
    assert got.decision==expected
    if got.witness:
        assert got.witness.source[0]==math.radians(yaw)
        assert 2 in got.witness.free and got.witness.fk_error<1e-12
    else:
        assert got.certificate["component_proofs"][0]["cause"]=="signed-lateral-strip"


def test_interior_pitch_and_shifted_lift() -> None:
    q=ChartQuery((1,1,1),(0,0,0))
    p,deg=profile((None,None,None,[(530,550)],[(400,440)]))
    result=analytical_rules(q,p,degrees=deg,names=("base-wrist-ellipse",))[0]
    w=result.witness
    assert result.decision=="YES" and w is not None
    assert math.isclose(math.degrees(w.source[4]),420.)
    assert math.isclose(math.degrees(w.source[3]),540.)
    assert p.admits_literal(w.source)
    assert max(w.fk_error,w.independent_error)<1e-10


@pytest.mark.parametrize(("h","v","expected"),[(0,0,"YES"),(0,180,"NO"),(180,0,"NO"),(180,180,"YES")])
def test_full_extension_requires_same_wrist_signs(h: int,v: int,expected: str) -> None:
    q=ChartQuery((1,1,1),(3,0,0))
    p,deg=profile((None,None,None,[(h,h)],[(v,v)]))
    got=analytical_rules(q,p,degrees=deg,names=("base-wrist-ellipse",))[0]
    assert got.decision==expected


def test_wrist_widening_preserves_separately_eligible_distance_partition() -> None:
    q=ChartQuery((1,1,.25),(0,1,0))
    p,deg=profile(tuple([row] for row in (*FIVE[:3],(-166,166),FIVE[4])))
    record=analytical_rules(q,p,degrees=deg,names=("five-stop-boxes",))[0]
    assert record.decision=="NO"
    thresholds=record.certificate["wrist_thresholds"]
    assert thresholds[0]<71_796_769_724 and thresholds[1]>933_012_701_890
    assert replay_rule(q,p,record,degrees=deg)
    assert not replay_rule(q,p,replace(record,certificate={**record.certificate,"leaves":()}),degrees=deg)
    wide=LimitProfile("wrists-free","A",(*p.joints[:3],PhysicalJointLimit("q4",4,Unrestricted()),
                                        PhysicalJointLimit("q5",5,Unrestricted())))
    distance=analytical_rules(q,wide,names=("first-three-boxes",))[0]
    assert distance.decision=="NO"
    assert distance.certificate["wrist_thresholds"] is None


def test_near_outer_zero_pitch_retains_exact_factored_discriminant() -> None:
    q=ChartQuery((1,1,1.5),(-2.2396344263892343,-2.6103736563533975,0.6480640480294824))
    p,deg=profile((None,None,None,None,[(0,0)]))
    result=analytical_rules(q,p,degrees=deg,names=("fixed-wrist-pitch",))[0]
    assert result.decision=="YES" and result.witness is not None
    assert abs(result.witness.source[2])>1e-9
    assert max(result.witness.fk_error,result.witness.independent_error)<1e-10


def test_mixed_contact_literal_binary_differs_from_decimal() -> None:
    target=(-.2666320624530034,-.14903397769758067,-.395848729647696)
    binary=ChartQuery((.5,2,1),target)
    decimal=ChartQuery((.5,2,1),tuple(map(str,target)))
    assert binary.ideal_reachable and not decimal.ideal_reachable
    p,deg=profile((None,None,None,[(335,515)],[(0,360)]))
    got=analytical_rules(binary,p,degrees=deg,names=("base-wrist-ellipse",))[0]
    assert got.decision=="YES" and got.witness is not None
    assert p.admits_literal(got.witness.source)


def test_zero_terminal_proves_both_bearings_and_elbows_at_held_pin() -> None:
    q=ChartQuery(("11/9","17/12",0),(-.1770201187154927,.13652673424676198,.7964134892857262))
    p,deg=profile(tuple([pair] for pair in FIVE))
    r=analytical_rules(q,p,degrees=deg,names=("zero-terminal-proximal",))[0]
    assert r.decision=="NO"
    assert len(r.certificate["branches"])==4
    assert all(False in row["source_membership"] for row in r.certificate["branches"])
    assert replay_rule(q,p,r,degrees=deg)


def test_zero_terminal_constructs_free_wrists_with_locks_and_seam() -> None:
    q=ChartQuery((1,1,0),(1,0,-1))
    p,deg=profile(([(350,370)],[(-135,120)],[(15,145)],[(210,210)],[(-240,-230)]))
    r=analytical_rules(q,p,degrees=deg,names=("zero-terminal-proximal",))[0]
    assert r.decision=="YES" and r.witness is not None
    assert r.witness.source[0]==math.tau
    assert r.witness.free==(4,5) and p.admits_literal(r.witness.source)
    assert max(r.witness.independent_error,r.witness.fk_error)<1e-10


def test_zero_terminal_origin_preserves_angle_semantics() -> None:
    q=ChartQuery((1,1,0),(0,0,0))
    p,deg=profile(([(30,40)],[(-50,-40)],[(180,180)],None,None))
    named=analytical_rules(q,p,degrees=deg,names=("zero-terminal-proximal",))[0]
    literal=analytical_rules(q,p,names=("zero-terminal-proximal",))[0]
    assert named.decision=="YES" and named.witness is not None
    assert named.witness.free==(1,2,4,5)
    assert literal.decision=="NO"
