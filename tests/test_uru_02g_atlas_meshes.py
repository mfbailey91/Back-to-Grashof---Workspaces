from fractions import Fraction as Q
from math import hypot,sin,cos,sqrt

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.mesh_manifest import write_obj
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh,audit
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile
from grashof_workspace.pointing_families.uru_02g_atlas import mesh_checks,partial,signed


@pytest.mark.parametrize("sheet",[-1,1])
def test_yaw_wall_inverts_exact_bound_and_preserves_model_radius(sheet):
    r,z,c=1.36,0.72,0.2
    for side in (-1,1):
        x,y,h=signed.mapped(r,z,side,sheet,c)
        assert (x<0)==(sheet<0)
        assert y*side>0
        assert hypot(hypot(x,y),h)==pytest.approx(r)
        assert abs(x)*sin(signed.ALPHA)-abs(y)*cos(signed.ALPHA)==pytest.approx(c)
    assert signed.mapped(r,z,0,sheet,c)[1]==0


@pytest.mark.parametrize("sheet",[-1,1])
def test_collapsed_yaw_apex_produces_one_closed_outward_shell(tmp_path,sheet):
    c=.2
    ra=c/sin(signed.ALPHA)
    shell=[(ra,0.,0.,True,True)]
    for rb in (1.,1.2):
        z=sqrt(rb**2-ra**2)
        shell.append((rb,-z,z,True,True))
    geo=signed.Geometry()
    signed.sweep_chart(geo,shell,sheet,c,6,6,"only","whole")
    mesh=geo.mesh()
    assert sum(v==(sheet*ra,0,0) for v in geo.vertices)==1
    path=tmp_path/"signed branch.obj"
    write_obj(path,{"FL":mesh})
    reopened=mesh_checks.read_obj(path,"FL")
    assert np.array_equal(reopened.faces,mesh.faces)
    checked=mesh_checks.inspect(reopened,{"only":[sheet*1.1,0,0]})
    assert checked["witness_bijection"]
    assert not checked["nonmanifold_vertex_links"]
    assert not checked["contacts"]["possible_unintended_intersections"]
    assert checked["topology"]["components"][0]["winding"]=="outward"


def test_detached_obj_point_or_layer_rejected(tmp_path):
    path=tmp_path/"bad.obj"
    mesh=Mesh(np.empty((0,3)),np.empty((0,3),dtype=int),np.asarray([[0,0,0.]]))
    write_obj(path,{"FL":mesh})
    with pytest.raises(ValueError,match="membership"):
        mesh_checks.read_obj(path,"RL")
    assert mesh_checks.read_obj(path,"FL").points.tolist()==[[0,0,0]]
    path.write_text(path.read_text().replace("p 1","p 2"))
    with pytest.raises(ValueError,match="strata"):
        mesh_checks.read_obj(path,"FL")


def test_intersection_detects_unintended_crossing_and_rejects_disjoint():
    a=np.array([[[-1.,0,0],[1,0,0],[0,1,0]]])
    b=np.array([[[0.,.3,-1],[0,.3,1],[0,-.3,1]]])
    assert mesh_checks.intersect(a,b).tolist()==[True]
    assert mesh_checks.intersect(a,b+[0,4,0]).tolist()==[False]


def test_02_typical_reach_regression_follows_transverse_sections():
    physical=make_profile((Q(8,5),Q(6,5),Q(1,5)),CLASSES["typical90"])
    records=partial.aperture(physical)
    axis=records[0]
    assert axis["first"]["grades"]==["YES","NO"]
    assert axis["last"]["grades"]==["NO","YES"]
    low=-float(Q(axis["first"]["x_bracket"][0]))
    high=-float(Q(axis["last"]["x_bracket"][0]))
    assert low==pytest.approx(1.080716660,abs=1e-8)
    assert high==pytest.approx(1.151754097,abs=1e-8)
    assert len(records)==6


@pytest.mark.parametrize("tip",[
    ("9/5",0,0),("-9/5",0,0),(0,0,"9/5"),(0,0,"-9/5"),
    ("36/25",0,"27/25"),("-36/25",0,"27/25"),("36/25",0,"-27/25"),("-36/25",0,"-27/25"),
    ("27/25",0,"36/25"),("-27/25",0,"36/25"),("27/25",0,"-36/25"),("-27/25",0,"-36/25"),
])
def test_equal_link_outer_contact_keeps_both_elbow_lifts(tip):
    from copy import deepcopy
    from grashof_workspace.pointing_families.uru_02f.request import Profile,Request
    from grashof_workspace.pointing_families.uru_02g_atlas import reach_contact

    abc=(Q(6,5),Q(6,5),Q(3,5))
    physical=make_profile(abc,CLASSES["narrow"])
    profile=Profile.create(physical["stops_deg"][:5],units="degrees")
    target=tuple(map(Q,tip))
    q=Request.from_profile(abc,target,profile)
    packet=reach_contact.propose(physical,q,14)
    assert reach_contact.independently_read(physical,q,14,packet)=="Y"
    shifted=Request.from_profile(abc,tuple(Q("1.000001")*a for a in target),profile)
    assert reach_contact.propose(physical,shifted,14) is None
    with pytest.raises(ValueError,match="detached"):
        reach_contact.independently_read(physical,shifted,14,packet)
    wrong=deepcopy(packet)
    wrong["proof"]["outer_contact"]["branch_pairs"][0]["bend"]=0
    with pytest.raises(ValueError,match="wrist"):
        reach_contact.independently_read(physical,q,14,wrong)
    blocked=deepcopy(physical)
    blocked["stops_deg"][5]=[-10,10]
    with pytest.raises(ValueError,match="detached"):
        reach_contact.independently_read(blocked,q,14,packet)


def test_07_narrow_axis_stop_contact_has_a_strict_geometry_proposed_heading():
    from grashof_workspace.pointing_families.uru_02f.request import Profile,Request
    from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
    from grashof_workspace.pointing_families.uru_02g_atlas import reach_contact

    abc=tuple(map(Q,("8/5","3/5","4/5")))
    tip=tuple(map(Q,("-73329/250000","-63183/100000","1/50000")))
    model=make_profile(abc,CLASSES["narrow"])
    profile=Profile.create(model["stops_deg"][:5],units="degrees")
    q=Request.from_profile(abc,tip,profile)
    ray=next(reach_contact.one_sided_rays(model,q))
    receipt=heading(q,ray)
    assert receipt["strict_status"]=="YES" and verify_heading(q,ray,receipt)
    reflected=Request.from_profile(abc,(tip[0],tip[1],-tip[2]),profile)
    assert not verify_heading(reflected,ray,receipt)
