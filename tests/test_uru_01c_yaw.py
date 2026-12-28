import math

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.yaw_turn import classify_yaw_turn, yaw_path


@pytest.mark.parametrize(("geometry","target","R","poles"),[
    ((1,1,1),(.6,0,1),1,False),
    ((2,1,1),(1,0,1),1,True),
    ((1,1,1.5),(.9,0,0),1.2,False),
    ((1,1,1),(1,0,0),0,True),
    ((1,1,1),(0,0,1),None,False),
    ((1,1,0),(0,0,1),None,False),
])
def test_constant_diagonal_yaw(geometry,target,R,poles):
    q=Query(geometry,target)
    assert classify_yaw_turn(q,R).status=="YES"
    for elbow_sign in (-1,1):
        path=yaw_path(q,R,elbow_sign=elbow_sign)
        assert path is not None
        receipt=replay(q,path,360)
        assert receipt["winding"][0]==1 and receipt["status"]=="VERIFIED"
        assert receipt["max_scaled_position_error"]<1e-10
        if poles:
            assert len([e for e in receipt["events"] if e["kind"]=="dwell"])==2


def test_incomplete_yaw_and_rotated_target():
    assert classify_yaw_turn(Query((1,1,3),(1,0,.5))).status=="NO"
    assert yaw_path(Query((1,1,0),(1,0,0))) is None
    q=Query.from_elevation((1,1,1),1,45,azimuth=math.pi/3)
    path=yaw_path(q)
    assert path is not None
    for steps in (360,720,1440):
        assert replay(q,path,steps)["status"]=="VERIFIED"
