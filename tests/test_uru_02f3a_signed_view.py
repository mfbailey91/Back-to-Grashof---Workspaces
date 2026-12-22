"""Calibration-aware signed elbow projection and independent readback controls."""
from copy import deepcopy
from dataclasses import asdict
from fractions import Fraction
from math import degrees

import pytest

from grashof_workspace.pointing_families.uru_02f._predicate_math import PI_HI, PI_LO
from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f3.cover import CoverPolicy, cover, verify_cover
from grashof_workspace.pointing_families.uru_02f3.directions import heading, patch_conditions, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from grashof_workspace.pointing_families.uru_02f3.signed_view import project_elbow, verify_projection

POLICY = {"cells": 768, "depth": 7, "mode": "map"}


def _profile(elbow, *, yaw=(-15,15), wrist=(-165,165), pitch=(-165,165), units="degrees", sign=1, offset=0):
    return Request.create((1,1,"1/4"),(1,0,0),stops=[yaw,[-170,170],elbow,wrist,pitch],
                          units=units, signs=(1,1,sign,1,1), offsets=(0,0,offset,0,0))


def _reseal(candidate):
    candidate["sha256"] = digest({k:v for k,v in candidate.items() if k!="sha256"})
    return candidate


@pytest.mark.parametrize(("angle","turn"), ((0,0), (180,1), (-180,-1), (540,3)))
def test_collinear_locks_are_shared_by_both_incident_views(angle, turn):
    q = _profile([angle,angle])
    for branch in ("positive","negative"):
        proof = project_elbow(q,branch,POLICY)
        assert verify_projection(q,proof,branch,POLICY)
        assert proof["components"][0]["spans"] == []
        assert proof["components"][0]["collinear_half_turns"] == [turn]
        assert proof["entire_elbow_domain"] is True


def test_closed_collinear_inverse_stays_visible_from_both_signs():
    q = Request.create((1,1,"1/4"),("9/4",0,0),stops=[None,None,[0,0],None,None])
    _, bounds, _ = parse_ray([1,0,0])
    for sign in (1,-1):
        result = patch_conditions(q,bounds,elbow_sign=sign)
        assert result["kind"] == "COVERED"
        admitted = [item for item in result["branches"] if item["checks"]==[True]*5]
        assert all(item["elbow_sign"]==0 for item in admitted)


def test_lifted_reflected_domains_preserve_original_endpoints_and_turns():
    q = _profile([[-470,-430],[-130,-120]],sign=-1,offset=30)
    proof = project_elbow(q,"positive",POLICY)
    assert verify_projection(q,proof,"positive",POLICY)
    components = proof["components"]
    assert proof["entire_elbow_domain"] is True
    assert [(c["component_id"],c["source"],c["physical_endpoint_sides"]) for c in components] == [
        (0,["460","500"],[1,0]), (1,["150","160"],[1,0])]
    assert [c["spans"][0]["turn"] for c in components] == [1,0]
    record = heading(q,(1,0,0))
    assert verify_heading(q,(1,0,0),record)
    assert record["strict_status"] == "YES"
    assert record["witness"]["elbow_sign"] == 1
    assert degrees(record["witness"]["physical"][2]) == pytest.approx(-465.9513743259)


def test_crossing_component_uses_sign_at_each_phase():
    q = _profile([[-20,140],[155,160]])
    proof = project_elbow(q,"positive",POLICY)
    assert verify_projection(q,proof,"positive",POLICY)
    first = proof["components"][0]
    assert [(i["sign"],i["admitted"]) for i in first["spans"]] == [(-1,False),(1,True)]
    assert first["collinear_half_turns"] == [0]
    assert [(i["closed"][0],i["closed"][1]) for i in first["spans"]] == [(True,False),(False,True)]
    _, bounds, _ = parse_ray([1,0,0])
    assert patch_conditions(q,bounds,elbow_sign=1)["kind"] == "COVERED"
    assert patch_conditions(q,bounds,elbow_sign=-1)["kind"] == "EXCLUDED"


def test_touching_authored_intervals_preserve_the_canonical_parent_union():
    q = _profile([[-20,0],[0,140]])
    proof = project_elbow(q,"negative",POLICY)
    assert verify_projection(q,proof,"negative",POLICY)
    assert len(proof["components"]) == 1
    assert proof["components"][0]["collinear_half_turns"] == [0]
    assert [s["admitted"] for s in proof["components"][0]["spans"]] == [True,False]


def test_free_elbow_uses_unbounded_periodic_predicate():
    q = _profile(None)
    for branch,expected in (("positive",0),("negative",1)):
        proof = project_elbow(q,branch,POLICY)
        assert verify_projection(q,proof,branch,POLICY)
        assert proof["components"]["admitted_half_turn_parity"] == expected
        assert proof["components"]["integer_turns"] == "all"


def test_directed_radian_crossing_and_uncertain_endpoint():
    q = _profile([str(PI_LO-Fraction(1,10**10)),str(PI_HI+Fraction(1,10**10))],
                 units="radians",yaw=None)
    proof = project_elbow(q,"positive",POLICY)
    assert verify_projection(q,proof,"positive",POLICY)
    assert proof["components"][0]["collinear_half_turns"] == [1]
    assert [p["sign"] for p in proof["components"][0]["spans"]] == [1,-1]
    q = _profile([3,str((PI_LO+PI_HI)/2)],units="radians",yaw=None)
    proof = project_elbow(q,"positive",POLICY)
    assert verify_projection(q,proof,"positive",POLICY)
    assert proof["status"] == "UNCOMPUTED"


def test_half_turn_inventory_abstains_without_truncating():
    q = _profile([-10,180*600])
    proof = project_elbow(q,"positive",POLICY)
    assert verify_projection(q,proof,"positive",POLICY)
    assert proof["status"] == "UNCOMPUTED"
    assert proof["components"] is None


@pytest.mark.parametrize("mutation", ("component","calibration","seam","turn","admission"))
def test_resealed_view_mutations_are_rejected(mutation):
    q = _profile([[-20,140],[460,500]])
    proof = deepcopy(project_elbow(q,"positive",POLICY))
    if mutation == "component":
        proof["components"].pop()
    elif mutation == "calibration":
        proof["calibration"]["sign"] = -1
    elif mutation == "seam":
        proof["components"][0]["collinear_half_turns"].clear()
    elif mutation == "turn":
        proof["components"][1]["spans"][0]["turn"] = 0
    else:
        proof["components"][0]["spans"][0]["admitted"] = True
    assert not verify_projection(q,_reseal(proof),"positive",POLICY)


def test_view_cannot_transfer_to_another_policy_or_parent():
    q = _profile([[150,160],[460,500]])
    proof = project_elbow(q,"positive",POLICY)
    assert verify_projection(q,proof,"positive",POLICY)
    assert not verify_projection(q,proof,"positive",{**POLICY,"depth":6})
    assert not verify_projection(q,proof,"negative",POLICY)
    changed = _profile([[150,161],[460,500]])
    assert not verify_projection(changed,proof,"positive",POLICY)


def test_enclosing_cover_keeps_the_projected_scope_even_after_resealing():
    q = _profile([[-20,140],[460,500]])
    policy = CoverPolicy(6,0,"map")
    positive = project_elbow(q,"positive",asdict(policy))
    negative = project_elbow(q,"negative",asdict(policy))
    proof = cover(q,policy,projection=positive)
    assert verify_cover(q,proof,projection=positive)
    assert not verify_cover(q,proof,projection=negative)
    assert not verify_cover(q,proof,projection=None)
    changed = deepcopy(proof)
    changed["projection"]["components"].pop()
    _reseal(changed["projection"])
    assert not verify_cover(q,_reseal(changed))
