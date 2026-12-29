"""Free J1 shares both circle inequalities and verifies full-source witnesses."""

from fractions import Fraction as Q
from math import pi, tau

import numpy as np

from grashof_workspace.pointing_families.lwr06k import free, grounded, screws


def test_release_prefix_adds_the_missing_direction_and_replays_both_bearings():
    tip, d = (0,0,450),(0,1,0)
    # Moving the fixed plane changes the highly off-plane wrist at this ray.
    tip = (0,0,450)
    assert grounded.solve(tip,d,tool_mm=390)["grade"] == "NO"
    result = free.solve(tip,d,tool_mm=390)
    assert result["grade"] == "YES"
    assert result["arcs_rad"]
    for row in result["witnesses"]:
        for pose in row["lift"]["lifts"]:
            q = pose["q_deg"]
            assert -170 <= q[0] <= 170
            f = screws.forward(q,tool_mm=390)
            np.testing.assert_allclose(f.tip,tip,atol=1e-8)
            np.testing.assert_allclose(f.direction,d,atol=1e-10)


def test_both_caps_can_be_nonempty_and_the_same_elbow_impossible():
    p,d = (-148,221,-514),(2,-1,4)
    r = free.solve(p,d,tool_mm=40)
    assert r["grade"] == "NO"
    assert r["reason"] == "same-elbow-extrema"
    assert all(row["grade"] == "NO" for row in r["candidates"])
    assert len(r["candidates"]) == 4


def test_tangent_constant_arcs_and_exact_outer_rejection():
    r = free.solve((0,0,908),(0,0,1))
    assert r["grade"] == "YES"
    assert r["candidates"][0]["name"] == "outer-tangent"
    assert r["arcs_rad"] == [[0,tau]]
    assert free.solve((0,0,Q("908.000000000001")),(0,0,1))["grade"] == "NO"
    assert free.solve((0,0,118),(0,0,1))["reason"] == "elbow-floor"


def test_closed_circle_boundaries_and_periodic_seam():
    assert free._arc(0,0,0) == [(0,tau)]
    assert free._arc(0,0,1) == []
    assert free._arc(1,0,1) == [(0,0),(tau,tau)]
    assert free._arc(-1,0,1) == [(pi,pi)]
    assert free.clip_arcs(free._arc(1,0,1), free._arc(1,0,0)) == [(0,0),(tau,tau)]
    assert free.clip_arcs(free._arc(-1,0,1), free._arc(1,0,0)) == []


def test_unit_heading_rescaling_and_exact_wrist_contact_uncertainty():
    p,r = (21,15,460),(3,4,12)
    a = free.solve(p,r,tool_mm=40)
    b = free.solve(p,tuple(Q(v,13) for v in r),tool_mm=40)
    assert a == b
    z = Q("4232517352395720607/8192000000000000")
    assert free.solve((0,0,z),(0,0,-1),tool_mm=0)["grade"] == "OPEN"
