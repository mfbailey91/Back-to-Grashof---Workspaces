"""Physical chart boundaries, scope guards and numerical wire regressions."""
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e import typical_verify
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS
from grashof_workspace.pointing_families.uru_02g2 import section_stage
from grashof_workspace.pointing_families.uru_02g2.sections import positive, reach_distance, signed_surface, typical
from grashof_workspace.pointing_families.uru_02g2.sections.triangles import line_intervals_xy, triangle_cut
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane,vector


@pytest.mark.parametrize("case,tip",tuple(section_stage.ADVERSE.items()))
def test_positive_signed_intervals_exist_before_and_after_tessellation(case,tip):
    profile=make_profile(ARMS[case[:2]],CLASSES["narrow"])
    chart=positive.admit(profile)
    x,y,z=vector(tip)
    evidence=positive.x_interval(chart,y,z)
    assert evidence["status"]=="INTERVAL"
    assert Q(evidence["lower"][1])<x<Q(evidence["upper"][0])
    assert positive.x_interval(chart,-y,-z)==evidence
    mesh,_=signed_surface.positive_mesh(chart,(2,128,32))
    wire=triangle_cut(mesh,Plane.create((0,0,1),z))
    readback=line_intervals_xy(wire,y)
    assert readback["status"]=="COMPLETE"
    assert any(Q(a)<x<Q(b) for a,b in readback["intervals"])
    assert abs(wire["area_model2"]/positive.numerical_area(chart,float(z))-1)<.01


def test_arm06_correction_is_required():
    profile=make_profile(ARMS["06"],CLASSES["narrow"])
    chart=positive.admit(profile)
    assert Q("1.21")<chart.lower.lo<chart.lower.hi<Q("1.22")
    assert positive.x_interval(chart,Q(0),Q(0))["features"]==["inner","outer"]
    with pytest.raises(ValueError,match="calibrated signed Narrow stops"):
        from grashof_workspace.pointing_families.uru_02f5g.scope import profile as model
        positive.admit(model(ARMS["06"],(180,180,180)))


@pytest.mark.parametrize("scale",(Q(1,1000),Q(1),Q(1000)))
def test_unequal_typical_cartesian_closed_radius_poles_and_rescaling(scale):
    abc=tuple(scale*x for x in ARMS["02"])
    profile=make_profile(abc,CLASSES["typical90"])
    typed=typical.bind(profile)
    assert typed.shell=="NONEMPTY"
    for point,answer in (((typed.outer,0,0),"YES"),((0,0,typed.outer),"YES"),
                         ((0,0,-typed.outer),"YES"),((0,0,0),"NO"),
                         ((typed.outer+scale*Q(1,1000),0,0),"NO")):
        assert typical.classify(typed,point)==typical_verify.read_point(profile,point)[1]==answer


def test_typical_scope_rejects_a_changed_shoulder():
    with pytest.raises(ValueError,match="calibrated Typical90"):
        typical.bind(make_profile(ARMS["02"],CLASSES["typical180"]))


def test_reach_gap_and_lipschitz_cover_preserve_the_small_unreachable_region():
    physical=make_profile(ARMS["02"],CLASSES["typical90"])
    chart=reach_distance.admit(physical)
    q=(Q(-27,20),Q(-33,1000),Q(-159,80))
    expected=reach_distance.evaluate(chart,physical,q)
    assert expected["grade"]=="NO"
    assert reach_distance.evaluate(chart,physical,(q[0],-q[1],-q[2]))["grade"]=="NO"
    p=(Q(-27,20),Q(-9,250),Q(-81,40))
    r=(Q(-27,20),Q(-3,100),Q(-39,20))
    span=reach_distance.cover(chart,p,r)
    kinds={row["grade"] for row in span["cells"]}
    assert {"YES","NO","OPEN"}<=kinds
    ticks=span["cells"]
    assert ticks[0]["range"][0]=="0" and ticks[-1]["range"][1]=="1"
    assert all(a["range"][-1]==b["range"][0] for a,b in zip(ticks[:-1],ticks[1:],strict=True))


def test_signed_checkpoint_requires_current_physical_binding_and_real_triangles(tmp_path):
    from grashof_workspace.pointing_families.uru_02g2 import records,signed_stage
    from grashof_workspace.pointing_families.uru_02g2.sections import assets

    chart=positive.admit(make_profile(ARMS["10"],CLASSES["narrow"]))
    resolution=(1,8,6)
    mesh,_=signed_surface.positive_mesh(chart,resolution)
    old=tmp_path/"D04-interrupted"
    old.mkdir()
    item=assets.candidate(old,"10-narrow","FL",1,mesh)
    binding={"policy":list(resolution),"physical_id":chart.physical_id,"recipe":"baseline"}
    payload={"binding":binding,"level":item,"next_level":2,
             "files":{name:records.sha(old/name) for name in signed_stage.checkpoint_paths(item)}}
    records.write(old/"interruption.json",records.sealed(payload))
    target=tmp_path/"D04-resume"
    target.mkdir()
    assert signed_stage.recover_first_level(target,tmp_path,binding,item,mesh)
    assert records.sha(target/item["mesh"])==records.sha(old/item["mesh"])
    other={**binding,"physical_id":"unrelated"}
    assert not signed_stage.recover_first_level(target,tmp_path,other,item,mesh)
    mesh.faces[0]=mesh.faces[0,::-1]
    assert not signed_stage.recover_first_level(target,tmp_path,binding,item,mesh)


def test_narrow_adaptive_enclosure_keeps_unproved_inclusions_open():
    from grashof_workspace.pointing_families.uru_02g2.sections import reach_cells
    physical=make_profile(ARMS["10"],CLASSES["narrow"])
    enclosure=reach_cells.enclosure(physical,"narrow",depth=3)
    counts=enclosure["counts"]
    assert counts["YES"]["cells"]==0
    assert counts["NO"]["cells"]>0 and counts["OPEN"]["cells"]>0
    assert sum(Q(row["volume_model3"]) for row in counts.values())==8*sum(ARMS["10"])**3
    leaves=enclosure["leaf_partition"]
    assert all("path" in row and "guard" in row and "bound" in row for row in leaves)
