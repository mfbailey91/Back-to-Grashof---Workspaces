from fractions import Fraction as Q
from itertools import product
from math import cos, sin

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02g2.sections import typical
from grashof_workspace.pointing_families.uru_02g5 import surface, surface_controls
from grashof_workspace.pointing_families.uru_02g5.section_areas import meridian_grade


def fixture_chart(scale=1):
    from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval
    return typical.Chart("synthetic-physical-reference",tuple(scale*Q(x) for x in ("8/5","6/5","1/5")),
                         Interval.point(scale*Q(4,3)),scale*Q(13,5),"NONEMPTY",{})


def torus(chart, phi, psi, sy=1, sz=1):
    a,b,c=map(float,chart.lengths)
    rho=b-c*cos(psi)
    h,d=rho*cos(phi),c*sin(psi)
    return np.array([-surface.C10*h+surface.S10*d, sy*(surface.S10*h+surface.C10*d), sz*(a+rho*sin(phi))])


@pytest.mark.parametrize("sy,sz",list(product((-1,1),repeat=2)))
def test_torus_projection_keeps_signed_contacts_and_scales(sy,sz):
    chart=fixture_chart()
    for phi,psi in ((0,.17),(-.1,0),(-.2,np.pi/2)):
        p=torus(chart,phi,psi,sy,sz)
        assert surface.as_middle(chart,p)==pytest.approx(p,abs=5e-15)
        midpoint=p*.99997
        projection=surface.as_middle(chart,midpoint)
        assert np.sign(projection[1])==sy and np.sign(projection[2])==sz
        for scale in (Q(1,1000),Q(1000)):
            assert surface.as_middle(fixture_chart(scale),float(scale)*midpoint)/float(scale)==pytest.approx(projection)


def test_one_shared_vertex_preserves_chart_and_face_ancestry():
    chart=fixture_chart()
    vertices=np.array([torus(chart,phi,psi) for phi,psi in ((0,.16),(0,.24),(.1,.20),(-.1,.2))])
    faces=np.array([[0,1,2],[1,0,3]],dtype=np.int32)
    labels=np.array(["lateral-1-1-middle"]*2)
    ids=np.arange(2,dtype=np.int32)
    layer=surface.Layer(vertices,faces,labels,ids,np.array([-1,-1]),ids,2,(),np.empty((0,3)))
    owners=surface.marks_from_pairs(layer,np.array([[0,1]]))
    assert surface.refine(chart,layer,{},True) is layer
    refined=surface.refine(chart,layer,owners,True)
    assert len(refined.vertices)==5 and len(refined.faces)==4
    assert set(refined.labels)==set(labels)
    assert refined.parents.tolist()==[0,0,1,1]
    assert refined.seed.tolist()==[0,0,1,1]
    assert refined.lineage[0].tolist()==[[2,0],[3,0],[4,1],[5,1]]
    assert np.count_nonzero(refined.faces==4)==4
    assert surface.as_middle(chart,refined.vertices[-1])==pytest.approx(refined.vertices[-1])


def test_sagitta_preserves_small_chords_and_chart_names():
    assert surface.sagitta(1e-18,1.)==pytest.approx(1.25e-19,rel=1e-15)
    assert surface.region_kind("side-0-1-middle")==surface.Kind.MIDDLE
    assert surface.region_kind("inner-negative-pole")==surface.Kind.INNER
    assert surface.region_kind("rear-1")==surface.Kind.REAR


def test_genuine_lateral_gap_differs_from_false_gap_even_with_same_endpoint_grades():
    a,b,c=1.6,1.2,.2
    y=.20865
    assert meridian_grade(-.98175,y,a,a,b,c,0.,2.6**2)
    assert not meridian_grade(-.99,y,a,a,b,c,0.,2.6**2)
    p,q=(Q(-1),Q(0),Q(0)),(Q(-1),Q(1),Q(0))
    known=surface_controls.Cut("example","known",p,q,{Q(0):"YES",Q(1):"YES"},())
    high={"crossings":[],"contacts":[],"coplanar_candidates":[],"status":"OK","endpoint_hits":[],
          "samples":[["0","YES"],["1","YES"]]}
    assert surface_controls.grade(known,high,Q(3))["pass"]
    assert not surface_controls.grade(known,{**high,"crossings":["2/5","3/5"]},Q(3))["pass"]
    assert not surface_controls.grade(known,{**high,"contacts":["1/2"]},Q(3))["pass"]


def test_independent_cut_area_separates_axial_and_oblique_references():
    from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
    from grashof_workspace.pointing_families.uru_02g5.section_areas import integrated_area

    physical={"abc":["8/5","6/5","1/5"],"axes":["Z","Y","Y","Z","Y","X"],"family":"A",
              "flange":"coaxial with local +X at the tip, no lateral offset","slots":[0,0,1,2,2,3],
              "stops_deg":[[-170,170],[-90,90],[-135,135],[-180,180],[-120,120],[-360,360]],
              "task":"tip + unit tool axis, roll free"}
    axial=integrated_area(physical,Plane.create((0,0,1),Q(8,5)))
    assert axial["status"]=="MEASURED"
    assert abs(axial["area_model2"]-axial["independent_polar_check_model2"])<=axial["estimated_error_model2"]
    oblique=integrated_area(physical,Plane.create((1,-2,12),Q(3)))
    assert oblique["status"]=="MEASURED" and oblique["area_model2"]>0
    assert "independent_polar_check_model2" not in oblique
    unsupported=integrated_area(physical,Plane.create((1,0,0),Q(1)))
    assert unsupported["status"]=="UNSCORED"
