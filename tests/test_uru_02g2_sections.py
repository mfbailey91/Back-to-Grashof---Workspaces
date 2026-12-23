"""Closed analytical strata and exact sections of serialized coordinates."""
from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02g2.section_stage import event_controls,triangle_controls
from grashof_workspace.pointing_families.uru_02g2.sections.events import P, sphere_cut
from grashof_workspace.pointing_families.uru_02g2.sections.triangles import triangle_cut
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane


def test_reversal_and_off_midpoint_thin_intervals():
    rows=event_controls()["reversed_thin_shell_and_separated_ball"]
    assert len([c for c in rows[0]["open_cells"] if c["grade"]=="YES"])==3
    assert rows[0]["open_cells"][4]["grade"]=="NO"
    assert rows[0]["endpoints"][1]["grade"]=="YES"
    assert rows[1]["endpoints"][-2]["grade"]=="YES"


def test_zero_width_contact_and_coincident_plane():
    record=event_controls()["tangent_and_coincident"]
    assert {(e["kind"],e.get("multiplicity")) for e in record["events"]}=={("coincident",None),("exact",2)}
    assert all(row["grade"]=="NO" for row in record["open_cells"])
    assert record["endpoints"][1]=={"t":"1/2","grade":"YES"}


def test_axis_rescaling_retains_tangent_and_equator():
    for scale in (Q(1,1000),Q(1),Q(1000)):
        assert sphere_cut(Plane.create((0,0,-3),-3*scale),scale**2)["dimension"]==0
        assert sphere_cut(Plane.create((0,0,1),0),scale**2)["dimension"]==1
        assert sphere_cut(Plane.create((0,0,1),scale+Q(1,1000000)),scale**2)["dimension"]==-1
    with pytest.raises(ValueError,match="zero section normal"):
        Plane.create((0,0,0),0)


def test_oblique_exact_and_coplanar_serialized_triangles():
    verified=triangle_controls()
    assert len(verified["oblique"]["loops"])==1
    assert verified["coplanar_and_isolated"]["points"]==[["2","2","0"]]


def test_tangent_vertex_has_zero_volume_and_present_coordinate():
    vertices=np.asarray([(0,0,0),(1,0,1),(0,1,1),(-1,-1,1)],float)
    mesh=Mesh(vertices,np.asarray([(0,1,2),(0,2,3),(0,3,1),(1,3,2)]),np.empty((0,3)))
    cut=triangle_cut(mesh,Plane.create((0,0,1),0))
    assert cut["points"]==[(0,0,0)]
    assert not cut["segments"]
    assert cut["area_model2"]==0
