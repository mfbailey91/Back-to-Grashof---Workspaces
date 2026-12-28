"""Physical branch identity, periodic seams, explicit starts and dwell records."""

from dataclasses import replace
from math import acos, dist, pi, remainder

import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import (
    angle_image,
    motion_labels,
    pitch_sweep,
    trace,
    trace_any,
    trace_from_pose,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Lift, Query, validate_lift
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import (
    lift_wrist,
    wrist_lifts_from_contact,
    wrist_rounded_status,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.yaw_turn import yaw_path


@pytest.mark.parametrize("z,R", [(1,0), (1,1), (1,2), (-1,0), (-1,1), (-1,2), (0,1)])
@pytest.mark.parametrize("sign", [-1, 1])
def test_axial_yaw_preserves_certified_diagonal_and_elbow_sheet(z, R, sign):
    query = Query((1,1,1),(0,0,z))
    path = yaw_path(query,R,elbow_sign=sign)
    assert path is not None
    expected_angle = sign*acos((R*R-2)/2)
    for t in (0., pi/3, pi, path.parameter_end):
        pose = path.at(t)
        assert pose[2] == pytest.approx(expected_angle,abs=1e-13)
        physical = fk("A",query.lengths,pose)
        assert dist(physical.position,query.target) < 1e-13
        assert dist(physical.centers[2],physical.centers[0]) == pytest.approx(R,abs=1e-13)
    assert replay(query,path,360)["winding"] == (1,0,0,0,0)


def test_axial_worst_yaw_interval_rejects_outside_and_accepts_zero_offset_fold():
    with pytest.raises(ValueError,match="outside the exact worst-yaw"):
        yaw_path(Query((1,1,1),(0,0,1)),"2.00000000001",elbow_sign=-1)
    path = yaw_path(Query((1,1,0),(0,0,0)),0,elbow_sign=-1)
    assert path and path.at(0.)[2] == -pi


def test_selected_assembly_cannot_silently_change_to_an_existential_turn():
    query = Query((".25",2,1),(2,0,0))
    ordinary = trace_any(query,2)
    assert ordinary
    start = Lift(ordinary.at(0.),"fixture","start")
    different = Lift(ordinary.at(1.1),"fixture","other angle")
    assert validate_lift(query,different)
    assert trace_from_pose(query,2,different) is None
    assert trace(query,2,different) is None
    selected = trace_from_pose(query,2,start)
    assert selected and selected.at(0.) == start.angles
    axial = Query((1,1,1),(0,0,1))
    branch = yaw_path(axial,1,elbow_sign=-1)
    assert branch
    seed = Lift(branch.at(1.9),"fixture","negative elbow")
    selected = trace_from_pose(axial,1,seed)
    assert selected and selected.at(0.) == seed.angles


@pytest.mark.parametrize("query", [Query((1,2,2),("2.5",0,0)),
                                   Query((1,1,".25"),(".25",0,"1e-8"))])
def test_wrist_pitch_dwell_event_segment_and_free_axis_agree(query):
    path = trace_any(query,5)
    assert path and path.dwell
    result = replay(query,path,360,audit_samples=True)
    assert result["status"] == "VERIFIED"
    pauses = [event for event in result["events"] if event["dwell"]]
    assert len(pauses) == 2
    assert sum(segment["dwell"] for segment in result["segments"]) == 2
    for event in pauses:
        first,last = event["sample_indices"]
        old,new = (result["audit_angles"][i] for i in (first,last))
        assert old[4] == new[4]
        assert abs(new[3]-old[3]) == pytest.approx(pi)
        assert old[:3] == new[:3]
    wrong = replace(path,events=tuple(replace(event,dwell=False) for event in path.events))
    with pytest.raises(ValueError,match="dwell event intervals disagree"):
        replay(query,wrong,360)


def test_exact_contact_replays_independently_of_infeasible_rounded_origin_pair():
    query = Query((1,1,1),(0,0,0))
    endpoint = angle_image(query,5).arcs[0][0]
    source = lift_wrist(query,5,endpoint)[0]
    contact = source.wrist_contact
    assert contact is not None
    q4,q5 = source.angles[-2:]
    rounded = 1.0471975511965972
    assert wrist_rounded_status(query,q4,rounded) is False
    restored = wrist_lifts_from_contact(query,q4,rounded,contact)
    assert restored
    for actual,expected in zip(restored[0].angles,source.angles,strict=True):
        assert abs(remainder(actual-expected,2*pi)) < 1e-13
    with pytest.raises(ValueError,match="does not identify"):
        wrist_lifts_from_contact(query,0.,q5,contact)
    with pytest.raises(ValueError,match="different query"):
        wrist_lifts_from_contact(query,q4,q5,replace(contact,query_id="tampered"))


def test_public_motion_labels_distinguish_open_sweep_and_winding():
    query = Query((1,1,"1.5"),("1.2",0,1))
    labels = motion_labels(query,2,angle_image(query,2).kind)
    assert labels["category"] == "OPEN_SWEEP_ONLY"
    assert labels["component_full"] == labels["monotone_sweep"] == "YES"
    assert labels["nonzero_winding"] == labels["one_turn"] == labels["regular_turn"] == "NO"
    assert labels["from_selected_pose"] == "UNKNOWN"
    assert trace_any(query,2) is None
    path = pitch_sweep(query)
    assert path
    result = replay(query,path,360)
    assert result["status"] == "VERIFIED" and not result["closed"]
    assert result["winding"] is None and result["closure_rad"] is None
    assert result["displacement_rad"][1] == pytest.approx(2*pi)
    assert abs(result["endpoint_mismatch_rad"][0]) == pytest.approx(pi)
