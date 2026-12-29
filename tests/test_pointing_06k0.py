"""Physical admission and checkable negative controls for KUKA B.2/B.5."""

import numpy as np
import pytest

from grashof_workspace.pointing_families.lwr06k import mdh, model, screws


def test_source_model_and_terminal_tool():
    physical = model.physical_card()
    assert len(physical["joints"]) == 7 and len(physical["primary_source"]["sha256"]) == 64
    assert tuple(row["d_mm"] for row in physical["joints"]) == (0,0,400,0,390,0,0)
    final = mdh.forward([0]*7)
    assert final.tip == pytest.approx([0,0,908], abs=1e-12)
    np.testing.assert_allclose(final.rotation,np.eye(3),atol=1e-12)
    assert len({model.admitted_tool(c)["sha256"] for c in model.TOOL_OFFSETS_MM}) == 5


def test_closed_stops_do_not_wrap():
    for i,(lo,hi) in enumerate(model.STOPS_DEG):
        q=[0]*7
        for angle in (lo,hi):
            q[i]=angle
            assert mdh.legal(q)
        q[i]=hi+360
        assert not mdh.legal(q)
        q[i]=hi+1e-12
        assert not mdh.legal(q)


@pytest.mark.parametrize("j,angle", ((1,120),(3,-120),(5,130),(6,170),(6,-170)))
def test_signed_stop_poses_reopen_through_independent_fk(j,angle):
    q = [23,-55,71,65,83,-119,141]
    q[j]=angle
    a,b=mdh.forward(q), screws.forward(q)
    np.testing.assert_allclose(a.tip,b.tip,atol=1e-8,rtol=0)
    np.testing.assert_allclose(a.direction,b.direction,atol=1e-10,rtol=0)
    assert mdh.legal(q)


def test_terminal_motion_changes_roll_with_inline_tool_and_other_tasks_under_perturbation():
    a=np.array([40,-55,30,60,10,66,-70])
    b=a.copy()
    b[-1]=89
    s,t=mdh.forward(a),mdh.forward(b)
    assert np.linalg.norm(s.rotation-t.rotation)>1
    np.testing.assert_allclose(s.tip,t.tip,atol=1e-10)
    np.testing.assert_allclose(s.direction,t.direction,atol=1e-10)
    p,q=mdh.forward(a,lateral_mm=1),mdh.forward(b,lateral_mm=1)
    assert np.linalg.norm(p.tip-q.tip)>1
    np.testing.assert_allclose(p.direction,q.direction,atol=1e-10)
    p,q=mdh.forward(a,tilt_deg=15),mdh.forward(b,tilt_deg=15)
    np.testing.assert_allclose(p.tip,q.tip,atol=1e-10)
    assert np.linalg.norm(p.direction-q.direction)>.3


def test_frame_and_repository_assumptions_are_explicit():
    with pytest.raises(ValueError):
        mdh.forward([0]*7,base_rotation=np.diag([-1,1,1]))
    with pytest.raises(ValueError):
        model.admitted_tool(42)
    assert model.physical_card()["tool"]["roll_zero"]=="terminal frame without offset twist"
