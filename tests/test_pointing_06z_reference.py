"""Physical witness, stop and finite-budget controls for the 06Z pose reference."""

from fractions import Fraction as Q
from math import atan2, degrees, radians

import numpy as np
from pointing_06z_reference import reference_candidates

from grashof_workspace.pointing_families.lwr06k import model, screws


def test_independent_flange_phases_admit_all_twelve_registered_rolls():
    tip, heading, tool = (-172, -593, 439), (-1, 2, Q(23, 6)), 61
    result = reference_candidates(tip, heading, tool_mm=tool)
    assert result["grade"] == "YES"
    assert result["attempts"] <= 8
    assert result["termination"] == "two separated checked flange phases"
    assert all(q[-1] == 0 for q in result["candidates"])
    d = np.asarray(heading, dtype=float)
    d /= np.linalg.norm(d)
    x = np.cross(d, (1, 0, 0))
    x /= np.linalg.norm(x)
    y = np.cross(d, x)
    covered = 0
    for angle in range(0, 360, 30):
        desired_x = np.cos(radians(angle)) * x + np.sin(radians(angle)) * y
        expected = np.column_stack((desired_x, np.cross(d, desired_x), d))
        for q in result["candidates"]:
            f = screws.forward(q, tool_mm=tool)
            final_q = [
                *q[:6],
                degrees(atan2(desired_x @ f.rotation[:, 1], desired_x @ f.rotation[:, 0])),
            ]
            if any(not lo <= v <= hi for v, (lo, hi) in zip(final_q, model.STOPS_DEG, strict=True)):
                continue
            real = screws.forward(final_q, tool_mm=tool)
            np.testing.assert_allclose(real.tip, tip, atol=1e-8, rtol=0)
            np.testing.assert_allclose(real.rotation, expected, atol=1e-10, rtol=0)
            covered += 1
            break
    assert covered == 12


def test_radial_contact_and_near_radius_differ_before_numerical_pose_readback():
    direction = (0, 0, 1)
    outer = reference_candidates((0, 0, 908), direction, tool_mm=118)
    assert outer["grade"] == "YES" and outer["attempts"] == 1
    just_outside = reference_candidates((0, 0, Q("908.000000000001")), direction, tool_mm=118)
    assert just_outside == {
        "grade": "NO",
        "candidates": [],
        "attempts": 0,
        "termination": "outer-wrist-radius",
    }
    unresolved = reference_candidates(
        (0, 0, Q(4232517352395720607, 8192000000000000)), (0, 0, -1), tool_mm=0
    )
    assert unresolved["grade"] == "OPEN" and unresolved["candidates"] == []


def test_exhaustion_does_not_assert_physical_exclusion():
    zero = reference_candidates((0, 0, 908), (0, 0, 1), tool_mm=118, candidate_budget=0)
    assert zero == {
        "grade": "OPEN",
        "candidates": [],
        "attempts": 0,
        "termination": "site-budget-zero",
    }
    no_proof = reference_candidates(
        (0, 0, 118), (0, 0, 1), tool_mm=118, exact_circle_exclusion=False
    )
    assert no_proof["grade"] == "OPEN"
    exclusion = reference_candidates((0, 0, 118), (0, 0, 1), tool_mm=118)
    assert exclusion == {
        "grade": "NO",
        "candidates": [],
        "attempts": 0,
        "termination": "elbow-floor",
    }


def test_rounded_shoulder_contact_cannot_create_a_false_pose_witness():
    # At z=-590 mm the elbow must have z=-200 mm and the forearm must point
    # vertically down. At y=0 this forces |x|=200 sqrt(3), an irrational value.
    tip, direction = (Q("346.4101615138"), 0, -590), (0, 0, -1)
    result = reference_candidates(tip, direction, tool_mm=0)
    assert result["grade"] == "NO"
    assert result["termination"] == "shoulder-cap"
    assert result["candidates"] == []
    unproved = reference_candidates(tip, direction, tool_mm=0, exact_circle_exclusion=False)
    assert unproved["grade"] == "OPEN" and unproved["candidates"] == []

    inside = (*tip[:2], Q("-589.999999999"))
    admitted = reference_candidates(inside, direction, tool_mm=0)
    assert admitted["grade"] == "YES"
    for q in admitted["candidates"]:
        assert all(lo <= joint <= hi for joint, (lo, hi) in zip(q, model.STOPS_DEG, strict=True))
        verified = screws.forward(q, tool_mm=0)
        np.testing.assert_allclose(verified.tip, np.asarray(inside, dtype=float), atol=1e-8, rtol=0)
        np.testing.assert_allclose(verified.direction, direction, atol=1e-10, rtol=0)
