"""The XZ and YZ traces use one exact plane each, including the closed contacts."""

import math
from copy import deepcopy
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import full_pointing

Q = Fraction


def wfree(yaw, factor=1):
    return physical_input({"abc": [factor, factor, str(Q(factor,4))], "p": [factor,0,0],
                           "stops": [[-yaw,yaw],None,[80,140],None,None]})


@pytest.mark.parametrize("yaw,azimuth,expected", [
    (14,0,"YES"), (14,90,"NO"), (15,0,"YES"), (15,90,"YES"),
    (14,180,"YES"), (14,270,"NO"),
])
def test_two_meridians_are_independently_proved(yaw, azimuth, expected):
    q = wfree(yaw)
    r = circle(q, azimuth)
    assert r["status"] == expected and verify_circle(q, azimuth, r)
    if expected == "YES":
        assert r["intervals"] == [[0,math.tau]] and not r["excluded_intervals"] and not r["contacts"]
    else:
        assert r["trace_status"] == "PARTIAL"
        assert len(r["excluded_intervals"]) == 2
        assert len(r["intervals"]) == len(r["contacts"]) == 4
        assert all(row["status"] == "YES" for row in r["contacts"])
        contact = r["contacts"][0]
        exact = contact["exact"]
        assert contact["beta"] == pytest.approx(math.asin(4*math.tan(math.radians(yaw))))
        assert exact["sin_magnitude"] == "numerator/coefficient"
        assert float(Q(exact["sin_enclosure"][0])) == pytest.approx(4*math.tan(math.radians(yaw)))


@pytest.mark.parametrize("sign", [-1,1])
def test_strict_selected_heading_on_both_sides_of_each_yz_arc(sign):
    q = wfree(14)
    for sine_squared, want in ((Q(99,100), "YES"), (Q(999,1000), "NO")):
        ray = {"schema":"uru.02f3.signed-squares.v1","squares":["0", str(sign*sine_squared), str(1-sine_squared)]}
        selected = heading(q, ray)
        assert selected["strict_status"] == want
        assert verify_heading(q, ray, selected)


def test_circle_version_binds_authored_plane_and_exact_cover():
    q = wfree(14)
    record = circle(q, 90)
    scaled = circle(wfree(14,7), 90)
    assert record["physical_id"] != scaled["physical_id"]
    assert record["intervals"] == scaled["intervals"]
    assert not verify_circle(q, 0, record)
    assert not verify_circle(wfree(15), 90, record)
    for mutate in (lambda p: p["certificate"]["halves"][0].update(ratio=["0","0"]),
                   lambda p: p["excluded_intervals"].pop(),
                   lambda p: p["contacts"].pop(),
                   lambda p: p.update(seam_owner="changed")):
        altered = deepcopy(record)
        mutate(altered)
        altered["sha256"] = digest({key: value for key, value in altered.items() if key != "sha256"})
        assert not verify_circle(q, 90, altered)


def test_a_certified_missing_heading_draws_a_point_without_coloring_unchecked_arcs():
    q = physical_input({"abc":[1,1,"1/4"], "p":[1,0,0]})
    full = full_pointing(q)
    cut = circle(q, 0, full)
    assert cut["status"] == "NO" and cut["trace_status"] == "OPEN"
    assert not cut["intervals"] and not cut["excluded_intervals"]
    assert cut["open_intervals"] == [[0,math.tau]] and len(cut["contacts"]) == 1
    assert cut["contacts"][0]["status"] == "NO" and verify_circle(q, 0, cut, full)
    perpendicular = circle(q,90,full)
    assert perpendicular["status"] == "OPEN" and not perpendicular["contacts"]
    assert verify_circle(q, 90, perpendicular, full)


def test_verified_full_union_projects_to_closed_circle():
    q = physical_input({"abc":[1,1,"1/4"], "p":[1,0,0],
        "stops":[[-15,15],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]})
    full = full_pointing(q)
    r = circle(q,"133/7",full)
    assert r["status"] == "YES" and r["intervals"] == [[0,math.tau]]
    assert verify_circle(q,"133/7",r,full)
