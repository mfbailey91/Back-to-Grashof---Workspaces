"""Fresh section identity and direct double-format checks on a closed tetrahedron."""
from collections import Counter
from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, BASE, profile
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02g2 import surface_checks as fresh, triangles
from grashof_workspace.pointing_families.uru_02g2.sections.assets import candidate
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane


def tetrahedron():
    points=np.array(((0.,0.,0.),(2.,0.,0.),(0.,2.,0.),(0.,0.,2.)))
    faces=np.array(((0,2,1),(0,1,3),(0,3,2),(1,2,3)))
    return triangles.TriangleMesh(points,faces,np.empty((0,3)))


def mechanism():
    return profile(ARMS["02"],BASE)


def test_fresh_sections_change_with_sealed_candidate_and_reject_duplicate_planes():
    first=fresh.fresh_planes(mechanism(),{"wire":"original"})
    assert Counter(kind for kind,_ in first)=={k:8 for k in ("near-event","reflected","oblique","interior")}
    assert len({plane for _,plane in first})==32
    withheld=first[0][1]
    alias={"normal":[str(2*v) for v in withheld.normal],"offset":str(2*withheld.offset)}
    second=fresh.fresh_planes(mechanism(),{"wire":"original"},excluded=[alias])
    assert len({plane for _,plane in second})==32
    assert withheld not in {plane for _,plane in second}
    assert fresh.fresh_planes(mechanism(),{"wire":"modified"})!=first


def test_actual_tetrahedron_regular_and_closed_contact_sections():
    mesh=tetrahedron()
    plane=Plane.create((0,0,1),Q(1,2))
    segments,loops,open_ends,points,spans=fresh.section(mesh,plane)
    assert (loops,open_ends,points,spans)==(1,0,0,0)
    assert fresh.section_area(segments,plane.normal)==pytest.approx(9/8)
    assert fresh.membership(segments,plane,(Q(1,4),Q(1,4),Q(1,2)),1e-12)=="YES"
    assert fresh.membership(segments,plane,(1,1,Q(1,2)),1e-12)=="NO"
    assert fresh.membership(segments,plane,(0,0,Q(1,2)),1e-12)=="OPEN"
    cap=fresh.section(mesh,Plane.create((0,0,1),2))
    assert len(cap[0])==0 and cap[3]==1


def test_both_serialized_forms_are_measured_without_promoting_the_surface(tmp_path):
    mesh=tetrahedron()
    row=candidate(tmp_path,"02-narrow","FL",1,Mesh(mesh.xyz,mesh.faces,mesh.points))
    report=fresh.audit_layer("02-narrow","FL",mechanism(),tmp_path/row["mesh"],tmp_path/row["obj"],row["key"])
    assert report["planes_per_format"]==32
    assert report["qualification"]=="PARTIAL" and report["first_unresolved"]
    assert all(r["wire_observations_equal"] for r in report["section_observations"])
    for volume in report["component_volumes"].values():
        assert volume["full_wire_integral_model3"]==pytest.approx(4/3)
        assert volume["within_shell_sum_tolerance"]
