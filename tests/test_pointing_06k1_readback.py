from copy import deepcopy

import pytest
from pointing_06k1_readback import (
    check_result,
    compare_ideal_ruu,
    exact_oracle,
    ideal_grounded_point,
    ideal_wrist,
)

from grashof_workspace.pointing_families.lwr06k import grounded, lifts, model


def request(tip, direction, tool=118, prefix=0):
    return {"tip_mm":list(map(str,tip)),"direction":list(map(str,direction)),
            "tool_mm":str(tool),"q1_deg":str(prefix)}


def run(req):
    result = grounded.solve(req["tip_mm"],req["direction"],q1_deg=req["q1_deg"],tool_mm=req["tool_mm"])
    return result, check_result(req,result)


@pytest.mark.parametrize("tip,direction,count,shape", [
    ((0,0,908),(0,0,1),1,"both-straight"),
    ((0,118,790),(0,1,0),1,"elbow-straight"),
    ((0,508,400),(0,3,0),1,"wrist-straight"),
    ((390,0,518),(0,0,1),2,None),
])
def test_valid_lifts_branches_and_singular_families_reopen(tip,direction,count,shape):
    result, independent = run(request(tip,direction,prefix=-170))
    assert result["grade"] == independent["independent"]["grade"] == "YES"
    assert len(result["branches"]) == count
    assert independent["fk_probes"] >= 3
    if shape:
        assert any(family["kind"] == shape for branch in result["branches"] if branch["lift"]
                   for family in branch["lift"]["families"])
        assert independent["free_family_probes"] >= 2


def test_independent_quadratic_geometry_includes_floor_contact_and_axial_exclusion():
    boundary = request((20,186,466),(0,0,1))
    result, independent = run(boundary)
    assert result["grade"] == independent["independent"]["grade"] == "YES"
    assert all(row["elbow_stop_contact"] for row in independent["independent"]["branches"])
    axial = request((0,607,0),(0,1,0))
    result, independent = run(axial)
    assert result["grade"] == independent["independent"]["grade"] == "NO"
    assert independent["independent"]["reason"] == "axial-empty"
    unresolved = exact_oracle(request((0,"1/10000000000000",0),(1,2,3)))
    assert unresolved["grade"] == "NO"


def test_rational_prefix_checks_the_literal_stop_before_numeric_fk():
    result, independent = run(request((0,508,400),(0,1,0),prefix="1/3"))
    assert result["grade"] == independent["source_grade"] == "YES"
    assert result["branches"][0]["lift"]["lifts"][0]["q_deg"][0] == 1/3
    with pytest.raises(ValueError,match="closed travel"):
        grounded.solve((0,508,400),(0,1,0),q1_deg="170.00000000000000000001")


def test_approved_result_rejects_wrong_elbow_stop_sign_and_bounds():
    req = request((0,508,400),(0,1,0),prefix=170)
    result, _ = run(req)
    raw = deepcopy(result)
    raw["branches"][0]["lift"]["lifts"][0]["q_deg"][2] *= -1
    with pytest.raises(ValueError,match="signed screw FK"):
        check_result(req,raw)
    raw = deepcopy(result)
    raw["branches"][0]["proof"]["shoulder_mm"] = ["1","1"]
    with pytest.raises(ValueError,match="branch bounds"):
        check_result(req,raw)
    raw = deepcopy(result)
    raw["proof"]["circle_discriminant_mm4"] = ["1","1"]
    with pytest.raises(ValueError,match="enclosure"):
        check_result(req,raw)
    raw = deepcopy(result)
    raw["branches"][0]["lift"]["families"] = []
    with pytest.raises(ValueError,match="zero-bend"):
        check_result(req,raw)


def test_cone_sufficiency_fails_when_the_axial_bearing_travel_is_narrowed():
    req = request((0,508,400),(0,1,0))
    exact = exact_oracle(req)
    assert exact["grade"] == "YES" and len(exact["branches"]) == 1
    assert exact["branches"][0]["elbow_mm"] == [["0","0"],["0","0"],["400","400"]]
    # Only J3=+90 or -90 permits this transverse f with a signed right bend.
    narrowed = list(model.STOPS_DEG)
    narrowed[2] = (-10,10)
    report = lifts.lifts(0,(0,0,400),(0,390,400),(0,1,0),stops_deg=narrowed,certified=("wrist-zero",))
    assert report["status"] == "NO" and not report["lifts"]


def test_ideal_torus_matches_original_ruu_including_closed_degeneracy():
    assert len(compare_ideal_ruu()["cases"]) == 63
    assert ideal_grounded_point((400,0,0),390) == "YES"
    assert ideal_grounded_point((400,"1/10",0),390) == "NO"
    assert ideal_grounded_point((672,0,0),118) == "YES"
    assert ideal_grounded_point(("672.0001",0,0),118) == "NO"
    assert ideal_wrist((790,0,0)) == "YES" and ideal_wrist(("790.0001",0,0)) == "NO"
