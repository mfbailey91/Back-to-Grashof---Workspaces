"""Nominal obstruction includes equality, lift, and independent FK countercontrols."""

from copy import deepcopy
from math import atan2, dist, pi

import pytest

from grashof_workspace.pointing_families.uru_02f.request import FIVE_STOP_DEGREES, digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.verify import rotation_product
from grashof_workspace.pointing_families.uru_02f3.nominal import (
    display_ray,
    nominal_exclusion,
    nominal_profile,
    verify_nominal,
    verify_nominal_profile,
)

NOMINAL = FIVE_STOP_DEGREES


def request(p=(1,0,0), abc=(1,1,"1/4"), stops=NOMINAL, angles=None):
    payload = {"abc": list(abc), "p": list(p), "stops": stops}
    return physical_input(payload if angles is None else {**payload, "angles": angles})


def replaced(i, domain):
    edited = list(NOMINAL)
    edited[i] = domain
    return edited


@pytest.mark.parametrize(
    "p,abc,case",
    [
        ((0,0,0), (1,1,"1/4"), "yaw-disk-interior"),
        (("1/4",0,0), (1,1,"1/4"), "yaw-disk-tangent"),
        (("1/2",0,0), (1,"3/4","1/4"), "near-collinearity-or-gap"),
        ((1,0,0), (1,"1/4","1/4"), "near-collinearity-or-gap"),
        (("9/8",0,0), (1,"1/4","1/4"), "far-collinearity-or-gap"),
        (("7/4",0,0), (1,1,"1/4"), "far-collinearity-or-gap"),
        ((0,1,0), (1,1,"1/4"), "radial-yaw-exclusion"),
        ((1,0,0), (1,1,"1/4"), "unique-signed-wrist-reversal"),
        ((-1,0,0), (1,1,"1/4"), "unique-signed-wrist-reversal"),
        ((1,"1/4","1/3"), (1,"3/4","1/4"), "unique-signed-wrist-reversal"),
    ],
)
def test_exact_nominal_cases(p, abc, case):
    q = request(p, abc)
    proof = nominal_exclusion(q)
    assert proof["case"] == case and proof["full_status"] == "NO"
    assert verify_nominal(q, proof)
    assert display_ray(proof["missing_ray"]) is not None


@pytest.mark.parametrize("q", [
    request(stops=replaced(0, [-90,90])),
    request(stops=replaced(2, [0,145])),
    request(stops=replaced(2, [15,180])),
    request(stops=replaced(2, [[-140,-100],[100,140]])),
    request(stops=replaced(3, [15,180])),
    request(stops=replaced(4, [-180,-15])),
    request(stops=replaced(3, [530,550])),
    request(abc=(1,1,0)),
])
def test_missing_hypotheses_disable_theorem(q):
    assert nominal_profile(q) is nominal_exclusion(q) is None


def test_closed_sector_with_lifted_disjoint_parts_calibration_and_radians():
    q = request(stops=[[[345,410],[700,725]], None, [[-135,-100],[200,230]],
                       [200,520], [-165,165]], angles={"signs":[-1,1,-1,1,1]})
    profile = nominal_profile(q)
    assert profile["elbow_sign"] == 1
    assert not profile["inherited_shipped_subset"]
    assert verify_nominal_profile(q, profile)
    assert verify_nominal(q, nominal_exclusion(q))
    rad = request(stops=[[-1,1],None,[1,2],[-2,2],[-2,2]], angles={"units":"radians"})
    assert verify_nominal(rad, nominal_exclusion(rad))


def test_scale_rescaling_and_reflection_of_witness_ray():
    original = nominal_exclusion(request())
    scale = nominal_exclusion(request(("100/3",0,0), ("100/3","100/3","25/3")))
    reflected = nominal_exclusion(request(stops=replaced(2,[-145,-15])))
    d = display_ray(original["missing_ray"])
    assert d == pytest.approx([-3/8, 0, 55**.5/8])
    assert display_ray(scale["missing_ray"]) == pytest.approx(d)
    assert display_ray(reflected["missing_ray"]) == pytest.approx([d[0],0,-d[2]])


def test_if_either_half_turn_is_allowed_specific_reversal_obstruction_is_reachable():
    q = request()
    d = display_ray(nominal_exclusion(q)["missing_ray"])
    v = tuple(-x for x in d)
    # Independent construction for p=au+(b-c)v. The yaw sheet is +X.
    u = tuple(p - .75*w for p, w in zip((1,0,0), v, strict=True))
    shoulder = atan2(-u[2], u[0])
    elbow = atan2(-v[2], v[0]) - shoulder
    assert 0 < elbow < pi
    for wrist in ((pi,0), (0,pi)):
        reached, direction = rotation_product((1,1,.25), (0,shoulder,elbow,*wrist))
        assert dist(reached, (1,0,0)) < 1e-12
        assert dist(direction, d) < 1e-12


def test_checker_rejects_semantic_mutations_after_resealing():
    q = request()
    original = nominal_exclusion(q)

    def changed(fn):
        mutation = deepcopy(original)
        fn(mutation)
        mutation["sha256"] = digest({key:value for key,value in mutation.items() if key != "sha256"})
        return mutation

    mutations = [
        changed(lambda p: p.update(request_id="changed")),
        changed(lambda p: p["profile"].update(elbow_sign=-1)),
        changed(lambda p: p["profile"]["yaw_sector"].update(turns=[])),
        changed(lambda p: p["profile"]["wrist_periods"][0].pop()),
        changed(lambda p: p["missing_ray"].update(radicand="1")),
        changed(lambda p: p.update(case="yaw-disk-tangent")),
        changed(lambda p: p.update(detail=[False,True])),
    ]
    assert all(not verify_nominal(q, value) for value in mutations)
    assert not verify_nominal(request(stops=replaced(2,[20,145])), original)
