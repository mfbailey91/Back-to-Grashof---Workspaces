"""Requested-ray controls with exact transport and independent replay."""
from __future__ import annotations

from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f3.directions import heading, patch_conditions, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import SCHEMA, parse_ray

D_PLUS = {"schema": SCHEMA, "squares": ["-9/64", "0", "55/64"]}
D_MINUS = {"schema": SCHEMA, "squares": ["-9/64", "0", "-55/64"]}
RAYS = ((1,0,0),D_PLUS,D_MINUS,("9/41","-40/41",0))


def w5(alpha, elbow):
    return Request.create((1,1,"1/4"),(1,0,0),
                          stops=((-alpha,alpha),(-170,170),elbow,(-165,165),(-165,165)))


@pytest.mark.parametrize("alpha,elbow,list_expected", [
    (15, ((100,140),), ("YES","NO","YES","YES")),
    (15, ((-140,-100),), ("YES","YES","NO","YES")),
    (15, ((-140,-100),(100,140)), ("YES","YES","YES","YES")),
    (14, ((-140,-100),(100,140)), ("YES","YES","YES","NO")),
])
def test_w5_exact_rays(alpha, elbow, list_expected):
    query = w5(alpha,elbow)
    for ray, expected in zip(RAYS,list_expected,strict=True):
        answer = heading(query,ray,probe_excluded=True)
        assert answer["status"] == answer["strict_status"] == expected
        assert verify_heading(query,ray,answer)
        assert not answer["quarantine"]
        if expected == "YES":
            assert answer["witness"]["direction_residuals"][1] <= 1e-10
            if ray == D_PLUS:
                assert answer["witness"]["elbow_sign"] == -1
            elif ray == D_MINUS:
                assert answer["witness"]["elbow_sign"] == 1
        else:
            assert answer["witness"] is None
            assert all(branch["excluded"] for branch in answer["certificate"]["branches"])


def test_exact_ray_normalization_without_display_roundoff():
    spec,bounds,visible = parse_ray(("9/41","-40/41",0))
    assert spec["squares"] == ["81/1681","-1600/1681","0"]
    assert bounds[0].lo == bounds[0].hi
    assert 0.21 < visible[0] < 0.23
    assert parse_ray(spec)[0] == parse_ray((9,-40,0))[0]
    assert parse_ray(D_PLUS)[0] != parse_ray(D_MINUS)[0]
    with pytest.raises(ValueError, match="exactly"):
        parse_ray({"schema": SCHEMA,"squares":["-1/2",0,"1/3"]})
    with pytest.raises(ValueError, match="nonzero"):
        parse_ray([0,0,0])


def test_resealed_scope_witness_and_omitted_branch_rejected():
    q = w5(15,((100,140),))
    blocked = heading(q,D_PLUS)
    assert blocked["status"] == "NO"
    removed = deepcopy(blocked)
    removed["certificate"]["branches"].pop()
    assert not verify_heading(q,D_PLUS,removed)
    assert not verify_heading(q,D_MINUS,blocked)
    changed = w5(15,((-140,-100),(100,140)))
    assert not verify_heading(changed,D_PLUS,blocked)
    affirmative = heading(changed,D_PLUS)
    affirmative["witness"]["elbow_sign"] = 1
    assert not verify_heading(changed,D_PLUS,affirmative)
    affirmative = heading(changed,D_PLUS)
    affirmative["witness"]["source"] = (0.,0.,0.,0.,0.)
    assert not verify_heading(changed,D_PLUS,affirmative)


def test_cardinal_contact_with_paired_reversal_and_lifted_reflected_calibration():
    q = Request.create((2,1,"1/4"),("5/4",0,0),
                       stops=((360,360),(0,0),(180,180),(-180,-180),(0,0)),
                       signs=(1,1,1,-1,1))
    answer = heading(q,(1,0,0))
    assert answer["status"] == answer["strict_status"] == "YES"
    assert answer["witness"]["turns"][0] == 1
    assert verify_heading(q,(1,0,0),answer)


def test_axial_yaw_lock_keeps_heading_in_same_pose():
    restricted = Request.create((1,1,"1/4"),(0,0,"5/4"),
                                stops=((37,37),(-170,170),(80,140),None,None))
    answer = heading(restricted,(0,0,1))
    assert answer["strict_status"] == "YES"
    assert verify_heading(restricted,(0,0,1),answer)
    generic = Request.create((1,1,"1/4"),(0,0,"5/4"),
                             stops=((35,38),(-170,170),(80,140),None,None))
    answer = heading(generic,(0,0,1))
    assert answer["status"] == "YES"
    assert answer["strict_status"] == "OPEN"
    assert answer["reason"] == "axial-yaw-family-not-enumerated"
    assert verify_heading(generic,(0,0,1),answer)


def test_folded_equal_link_family_is_not_sampled_for_negative_proof():
    q = Request.create((1,1,"1/4"),("1/4",0,0), stops=(None,None,None,None,None))
    answer = heading(q,(1,0,0))
    assert answer["strict_status"] == "OPEN"
    assert "folded-family" in answer["reason"]
    assert verify_heading(q,(1,0,0),answer)
    blocked = Request.create((1,1,"1/4"),("1/4",0,0), stops=(None,None,(0,90),None,None))
    answer = heading(blocked,(1,0,0))
    assert answer["status"] == "NO"
    assert verify_heading(blocked,(1,0,0),answer)


def test_wrist_pole_allows_literal_locked_yaw():
    q = Request.create((1,1,"1/4"),(2,0,"-1/4"),
                       stops=((0,0),(0,0),(0,0),(37,37),(90,90)))
    answer = heading(q,(0,0,-1))
    assert answer["strict_status"] == "YES"
    assert answer["witness"] is not None
    assert any(b.get("wrist_form")==0 and b["checks"]==[True]*5 for b in answer["certificate"]["branches"])
    assert verify_heading(q,(0,0,-1),answer)


def test_patch_uses_same_directed_conditions_at_exact_contact():
    q = w5(15,((-140,-100),(100,140)))
    _,box,_ = parse_ray(D_PLUS)
    result = patch_conditions(q,box)
    assert result["kind"] == "COVERED"
    assert any(row.get("elbow_sign")==-1 and row["checks"]==[True]*5 for row in result["branches"])


def test_exact_outer_single_outward_tool_ray_at_arbitrarily_small_edit():
    q = Request.create((1,1,"1/4"),("9/4",0,0),stops=(None,None,None,None,None))
    ray = (1,"1/100000000000000000000",0)
    exact = heading(q,ray)
    assert exact["status"] == exact["strict_status"] == "NO"
    assert exact["reason"] == "exact-outer-reach-all-links-aligned"
    assert verify_heading(q,ray,exact)
    assert heading(q,(1,0,0))["strict_status"] == "YES"
    if (probe := heading(q,ray,probe_excluded=True))["status"] == "CONFLICT":
        assert probe["witness"] is None and probe["quarantine"]
        assert verify_heading(q,ray,probe)


def test_scale_does_not_change_a_checked_heading():
    original = w5(15,((-140,-100),(100,140)))
    scaled = Request.create((11,11,"11/4"),(11,0,0),
                            stops=((-15,15),(-170,170),((-140,-100),(100,140)),(-165,165),(-165,165)))
    one,two = (heading(q,D_PLUS) for q in (original,scaled))
    assert one["strict_status"] == two["strict_status"] == "YES"
    assert one["certificate"] == two["certificate"]
    assert verify_heading(scaled,D_PLUS,two)
    assert not verify_heading(scaled,D_PLUS,one)



def test_quadratic_missing_rays_remain_exact_on_selection():
    q = w5(15,((100,140),))
    equivalent = {"schema":"uru.02f3.quadratic-ray.v1","rational":["-3/8",0,0],
                  "radical":[0,0,1],"radicand":"55/64"}
    answer = heading(q,equivalent)
    assert answer["strict_status"] == "NO"
    assert answer["requested"] == D_PLUS
    assert verify_heading(q,D_PLUS,answer)
    assert verify_heading(q,equivalent,answer)
    changed = {**equivalent,"radicand":"54/64"}
    assert not verify_heading(q,changed,answer)
    mixed = {"schema":"uru.02f3.quadratic-ray.v1","rational":["1/2","1/2",0],
             "radical":["1/2","-1/2",0],"radicand":"1"}
    assert parse_ray(mixed)[0] == parse_ray((1,0,0))[0]
    irrational = {**mixed,"rational":["1/4","1/4",0],"radicand":"7/4"}
    assert parse_ray(irrational)[0]["schema"] == "uru.02f3.quadratic-ray.v1"
