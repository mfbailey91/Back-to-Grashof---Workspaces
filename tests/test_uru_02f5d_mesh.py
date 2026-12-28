"""Exact dimensional handling and independently audited URU contours."""
from fractions import Fraction
import numpy as np

from grashof_workspace.pointing_families.uru_02f5d.atlas_model import closed_wedges, ideal, p155_height, radial
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.intervals import RadialSet
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.isosurface import contour, section
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.mesh_manifest import reopen_obj, write_obj
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.sampling import Cartesian
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import audit, surface_distances


def test_radius_point_and_sphere_stay_zero_volume(tmp_path):
    m, a = radial([{"lo":"0","hi":"0"},{"lo":"3/5","hi":"3/5"}], "test exact computation")
    assert len(m.points) == 1 and m.points[0].tolist() == [0,0,0]
    assert np.allclose(np.linalg.norm(m.vertices, axis=1), .6)
    assert a["dimensions"] == ["point","sphere"] and a["analytic_volume"] == 0
    assert a["topology"]["signed_volume_estimate"] is None
    target=tmp_path/"test.obj"
    write_obj(target,{"F0":m})
    assert reopen_obj(target,{"F0":m})["exact_roundtrip"]


def test_radial_cavity_orients_inward():
    model=RadialSet(({"lo":"1","hi":"2"},),"test exact")
    m=model.mesh()
    checks=audit(m)
    assert checks["valid_winding"]
    assert sorted(p["winding"] for p in checks["components"])==["inward","outward"]
    assert all(not p["boundary_edges"] for p in checks["components"])
    assert abs(checks["signed_volume_estimate"]/model.volume()-1) < .01


def test_unrestricted_bracket_keeps_exact_dimensional_legacy_case():
    # a=1.2, b=0.6, c=0.6 gives a singleton at the origin and a sphere.
    abc=("6/5","3/5","3/5")
    assert ideal(abc)["F0"]==[{"lo":"0","hi":"0"},{"lo":"6/5","hi":"6/5"}]


def test_unknown_grid_vertex_is_not_negative():
    t=Cartesian.enclosed(((-1.2,1.2),)*3,(14,)*3)
    xyz=t.matrices()
    data=.64-sum(v*v for v in xyz)
    known=np.ones(data.shape,dtype=bool)
    known[(data > 0) & (np.broadcast_to(xyz[0],data.shape)>0)]=False
    mesh, diagnostics=contour(t,data,known)
    assert diagnostics["unknown_cells_omitted"]>0
    assert diagnostics["topology"]["signed_volume_estimate"] is None
    assert audit(mesh)["components"][0]["boundary_edges"]>0


def test_two_pitch_validation_round_trip_and_sections():
    def sample(n):
        grid=Cartesian.enclosed(((-1.2,1.2),)*3,(n,)*3)
        xyz=grid.matrices()
        return contour(grid,1-sum(x*x for x in xyz))
    m0,k0=sample(12)
    m1,k1=sample(22)
    assert k0["safe_closed_border"] and k1["safe_closed_border"]
    assert surface_distances(m0,m1)["fine_to_coarse"]["p95"] < .18
    assert len(section(m1,2,0)) > 25
    assert all(z==0 for seg in section(m1,2,0) for _,_,z in seg)


def test_w5_whole_shoulder_domain_covers_both_lobes():
    row={"abc":["1","1","1/4"],"stops":[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}
    _, layer=closed_wedges(row,"test-only admitted centered predicate")
    parts=layer["topology"]["components"]
    bounds=layer["topology"]["bounds"]
    assert len(parts)==2 and bounds[0][0]<-1 and bounds[1][0]>1
    assert all(p["boundary_edges"]==p["nonmanifold_edges"]==0 and p["winding"]=="outward" for p in parts)
    assert all(all(d["faces_all_known_outside"]) for t in layer["signed_sheet_diagnostics"].values() for d in t["two_pitch"])


def test_p155_numerical_contour_contact_matches_independent_sections():
    from grashof_workspace.pointing_families.uru_02f5d.verify_contact import monotone_height
    r=np.array([.89,.90,.91,.93,.95])
    independent=[monotone_height(Fraction(str(x))**2) for x in r]
    for value,expected in zip(p155_height(r),independent,strict=True):
        assert abs(value-float((expected.lo+expected.hi)/2)) < 2e-10
