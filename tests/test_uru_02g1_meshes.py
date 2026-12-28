from fractions import Fraction as Q
from copy import deepcopy

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile,physical_id
from grashof_workspace.pointing_families.uru_02g_atlas.mesh_checks import inspect
from grashof_workspace.pointing_families.uru_02g1 import recover08,typical01_stage
from grashof_workspace.pointing_families.uru_02g1.typical01 import domain,events,surface


PHYSICAL=make_profile((domain.A,domain.B,domain.C),CLASSES["typical90"])


def test_registered_edge_has_two_isolated_crossings():
    a,b=typical01_stage.FIRST,typical01_stage.LAST
    knots=events.chart_events(a,b)
    active=[v for v in knots if v["event"] in ("outer","lateral")]
    assert len(active)==2 and all(row["kind"]=="isolated" for row in active)
    actual=[float(events.coordinate(a,b,Q(row["range"][0]))[1]) for row in active]
    assert actual==pytest.approx([-.89686955,-.83407287],abs=1e-8)
    assert [domain.classify(PHYSICAL,events.coordinate(a,b,t)) for t in (Q(0),Q(1,2),Q(1))]==["NO","YES","NO"]


def test_same_endpoints_and_midpoint_still_have_an_off_center_interval():
    a=tuple(map(Q,("-1.275","-.91","-.9")))
    b=tuple(map(Q,("-1.275","-.6","-.9")))
    assert [domain.classify(PHYSICAL,events.coordinate(a,b,t)) for t in (Q(0),Q(1,2),Q(1))]==["NO"]*3
    rows=typical01_stage.root_free(a,b,events.chart_events(a,b),PHYSICAL)
    assert any(x["original"]==x["algebraic"]=="YES" for x in rows)


def test_closed_outer_tangent_and_coincident_height():
    a,b=(Q(9,5),Q(-1,100),Q(0)),(Q(9,5),Q(1,100),Q(0))
    rows=events.chart_events(a,b)
    assert {"event":"outer","kind":"exact","range":["1/2","1/2"],"multiplicity":2} in rows
    assert {"event":"z","kind":"coincident","range":["0","1"]} in rows
    assert domain.classify(PHYSICAL,events.coordinate(a,b,Q(1,2)))=="YES"
    assert all(domain.classify(PHYSICAL,t)=="NO" for t in (a,b))


def test_integer_comparison_retains_closed_outer_boundary_without_a_float_pad():
    data=np.array([[-800000,-1600000,-200000],[-800000,-1600000,-200001]],np.int64)
    assert bytes(domain.predict(data,1_000_000))==b"YN"


def test_closed_patch_has_exactly_one_endpoint_vertex_at_each_pole_and_manifold_seams():
    mesh,patches=surface.boundary((5,5,8))
    assert sum(p.startswith("rear") for p in patches)>0
    for z in (-1.8,1.8):
        assert np.count_nonzero(np.all(mesh.vertices==[0.,0.,z],axis=1))==1
    output=inspect(mesh,{"inside":[1.65,0,0]})
    assert output["witness_bijection"] and not output["nonmanifold_vertex_links"]
    assert not output["contacts"]["possible_unintended_intersections"]
    broken=deepcopy(mesh)
    n=next(i for i,name in enumerate(patches) if name.startswith("rear"))
    broken.faces=np.delete(mesh.faces,n,axis=0)
    assert inspect(broken,{})["topology"]["components"][0]["boundary_edges"]==3


def test_reach08_batches_reject_translated_ticks_and_omissions():
    physical=make_profile((Q(9,10),Q(7,10),Q(7,5)),CLASSES["narrow"])
    member={"physical":physical,"physical_id":physical_id(physical)}
    batch=(44,0,1,[(2,(6,0,0)),(3,(7,0,0))])
    recover08.initialize(physical)
    first=recover08.produce((batch,member))
    assert len(recover08.readback(first,batch,member))==2
    for defect in ("ticks","omitted","duplicated"):
        second=deepcopy(first)
        if defect=="ticks":
            second["rows"][0]["ticks"]=[7,0,0]
        elif defect=="omitted":
            second["rows"].pop()
        else:
            second["rows"][1]=second["rows"][0]
        second["sha256"]=digest({k:v for k,v in second.items() if k!="sha256"})
        with pytest.raises(ValueError):
            recover08.readback(second,batch,member)


def test_reach08_rejects_relabel_of_unattempted_tick_as_proven_no():
    physical=make_profile((Q(9,10),Q(7,10),Q(7,5)),CLASSES["narrow"])
    member={"physical":physical,"physical_id":physical_id(physical)}
    batch=(44,0,1,[(2,(6,0,0))])
    recover08.initialize(physical)
    first=recover08.produce((batch,member))
    # Change both address and task outcome envelope after manufacturing a new seal.
    first["rows"][0]["ticks"]=[7,0,0]
    first["rows"][0]["receipt"].update(index=3,tip=["7","0","0"])
    first["sha256"]=digest({k:v for k,v in first.items() if k!="sha256"})
    with pytest.raises(ValueError):
        recover08.readback(first,(44,0,1,[(3,(7,0,0))]),member)


def test_dropped_root_is_rejected_after_rebuilding_the_report(tmp_path):
    from types import SimpleNamespace
    path=tmp_path/"contracts"
    path.mkdir()
    (path/"edge_inputs.csv").write_text(
        "case,layer,edge,x0,y0,z0,xm,ym,zm,x1,y1,z1\n"
        "01-typical90,FL,edge,-1.275,-.9,-.9,-1.275,-.8625,-.9,-1.275,-.825,-.9\n")
    ctx=SimpleNamespace(kit=tmp_path)
    valid=typical01_stage.event_study(PHYSICAL,ctx)
    assert typical01_stage.verify_edges_file(valid,PHYSICAL,ctx)==valid
    valid[0]["events"]=[r for r in valid[0]["events"] if r["event"]!="outer"]
    with pytest.raises(ValueError,match="root completeness"):
        typical01_stage.verify_edges_file(valid,PHYSICAL,ctx)


def test_02_local_reach_hole_survives_and_stale_qualified_metadata_is_rejected():
    from grashof_workspace.pointing_families.uru_02g1 import geometry_audit_stage as audit,section02
    model=make_profile(section02.ABC,CLASSES["typical90"])
    proof=section02.evaluate(model)
    assert proof["named_control"]["grade"]=="NO"
    original={"case":"02-typical90","layer":"RL","qualification":"partial","physical_id":section02.ID}
    audit.verify_attachment_roster([original],[original])
    promoted={**original,"qualification":"qualified-sampled"}
    with pytest.raises(ValueError,match="reclassified"):
        audit.verify_attachment_roster([promoted],[original])


def test_reversed_cavity_is_rejected_despite_closed_edge_incidence():
    from grashof_workspace.pointing_families.uru_02f5d.reconstruct.intervals import sphere
    from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import combine,audit
    from grashof_workspace.pointing_families.uru_02g1.geometry_audit_stage import cavity_roles
    outside,inside=sphere(2.,8),sphere(1.,8)
    wrong=combine([outside,inside])
    facts=audit(wrong)
    assert all(not row["boundary_edges"] for row in facts["components"])
    assert any(not row["pass"] for row in cavity_roles(wrong,facts))
    inside.faces=inside.faces[:,::-1]
    right=combine([outside,inside])
    assert all(row["pass"] for row in cavity_roles(right,audit(right)))
