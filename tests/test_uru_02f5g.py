from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5g import (
    disk_cover,domain,events,reader,roster,scope,topology,
)


@pytest.mark.parametrize("stop",[(180,165,165),(170,180,165),(170,165,180)])
def test_arm10_full_turn_eliminates_obstruction_on_both_sheets(stop):
    m=scope.admits(scope.profile(scope.ARMS["10"],stop))
    for sign in (-1,1):
        tip=(Q(sign),Q(".01"),Q(".02"))
        grade,reason,_=domain.assessment(m,tip)
        assert grade=="YES" and reader.prove(m,tip,grade,reason)


def test_near_full_turn_is_still_not_the_closed_face():
    m=scope.admits(scope.profile(scope.ARMS["10"],(Q("179.99"),165,165)))
    tip=(Q(-1),Q(".01"),Q(".02"))
    assert domain.assessment(m,tip)[0]=="OPEN"
    assert not domain.free_wrist(Q("179.99"),165)


@pytest.mark.parametrize("S,U,V",[(170,165,165),(180,165,175),(170,175,165)])
def test_arm06_double_wrist_exclusion_in_opening_box(S,U,V):
    m=scope.admits(scope.profile(scope.ARMS["06"],(S,U,V)))
    assert domain.wrist_cover(m)[0]
    tip=(Q("1.23"),Q(".001"),Q(".01"))
    grade,reason,_=domain.assessment(m,tip)
    assert grade=="YES" and reader.prove(m,tip,grade,reason)


def test_exact_variable_disk_packet_rejects_changed_stop_tip_and_tree():
    m=scope.admits(scope.profile(scope.ARMS["10"],(180,165,180)))
    tip=(Q(-1),Q(".01"),Q(".03"))
    saved=disk_cover.propose(m,tip)
    assert saved["grade"]=="YES" and disk_cover.verify(m,tip,saved)
    changed=scope.admits(scope.profile(scope.ARMS["10"],(179,165,180)))
    assert not disk_cover.verify(changed,tip,saved)
    assert not disk_cover.verify(m,(Q(-1),Q(".012"),Q(".03")),saved)
    value=roster.seal({**{k:v for k,v in saved.items() if k!="sha256"},"tree":saved["tree"][:-1]})
    assert not disk_cover.verify(m,tip,value)


def test_one_sided_06_floor_event():
    for V,side in ((Q("170.529139"),"below"),(Q("170.531139"),"above")):
        m=scope.admits(scope.profile(scope.ARMS["06"],(170,165,V)))
        assert reader.read_event(m,"wrist",side)
        assert (events.value(m,"wrist").lo>0)==(side=="below")


def test_polar_partitions_cover_whole_range_and_reject_omitted_leaf():
    m=scope.admits(scope.profile(scope.ARMS["10"],scope.BASE))
    assert all(gap.lo>0 for gap in topology.barrier(m))
    for mode in (True,False,"positive-lower"):
        packet,_=topology.cover(m,mode)
        assert packet and Q(topology.reopen(m,packet,mode))>0
        with pytest.raises(ValueError):
            topology.reopen(m,packet[:-1],mode)


def test_profile_keeps_roll_and_disconnected_elbow():
    physical=scope.profile(scope.ARMS["10"],scope.BASE)
    for joint,stop in ((5,[-359,359]),(2,[-175,175]),(0,[-14,14]),(1,[-171,169])):
        changed=deepcopy(physical)
        changed["stops_deg"][joint]=stop
        with pytest.raises(ValueError):
            scope.admits(changed)


def test_each_perturbation_side_occurs_in_each_octant_for_each_feature():
    data=roster.for_arm(scope.ARMS["06"],12)
    keys={(feature,side,tuple(Q(v)>0 for v in tip)) for feature,side,tip in data}
    assert len(keys)==len(data)==64
    assert all(all(Q(v)!=0 for v in tip) for _,_,tip in data)


def test_unequal_wrist_corners_and_planar_strict_interior():
    from grashof_workspace.pointing_families.uru_02f5g import mixed
    m=scope.admits(scope.profile(scope.ARMS["10"],(170,165,175)))
    p=mixed.contact_edges(m)
    assert Q(p["bend_backward_min"][0])>Q(".96")
    # The old equal-stop formula cos(15 degrees)² lies below the true
    # unequal-stop lower bend endpoint.
    assert Q(p["bend_backward_min"][0])>Q(".95")
    assert mixed.strict_patch(m,0,1)=="INSIDE"
    for stops in ((170,180,175),(170,165,180)):
        free=scope.admits(scope.profile(scope.ARMS["10"],stops))
        assert mixed.contact_edges(free) is None
        assert mixed.strict_patch(free,0,1)=="OUTSIDE"


def test_arm06_opening_box_and_free_wrist_join_are_whole_interval():
    from grashof_workspace.pointing_families.uru_02f5g import opening06
    result=opening06.packet()
    assert result["passed"]
    assert Q(result["equatorial_join_margin"][0])>0
    assert opening06.packet(result["covers"])==result
    revoked={**result["covers"],"mixed":result["covers"]["mixed"][:-1]}
    with pytest.raises(ValueError):
        opening06.packet(revoked)
