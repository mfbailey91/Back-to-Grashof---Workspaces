"""Independent decimal-contact controls for the ten-arm URU workspace atlas."""

import json
import math
from pathlib import Path

import pytest

from grashof_workspace.pointing_families import limited_a, limited_a_inverse
from grashof_workspace.pointing_families.limits import (
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from grashof_workspace.pointing_families.source import fk

FREE = (-math.pi, math.pi)
HALF = (0.0, math.pi)
X = (1.0, 0.0, 0.0)
NEG_X = (-1.0, 0.0, 0.0)
ATLAS = (
    Path(__file__).resolve().parents[1] / "docs/paper/interactive/pointing_lab/workspace_cases.json"
)


@pytest.mark.parametrize("elbow", [FREE, HALF, (-math.pi, 0.0)])
def test_exact_full_and_reachable_boundaries(elbow):
    """A full-radius elbow image must preserve both endpoints of every shell."""
    cases = json.loads(ATLAS.read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 10
    for arm in cases:
        lengths = tuple(map(float, arm["lengths_decimal"]))
        for lo, hi in arm["full_pointing_intervals"]:
            for radius in {lo, hi}:
                p = (radius, 0.0, 0.0)
                assert limited_a.classify(lengths, p, FREE, elbow).kind == "FULL", arm["id"]
                for d in (X, NEG_X):
                    result = limited_a.direction(lengths, p, d, FREE, elbow)
                    assert result.decision == "YES", (arm["id"], p, d)
                    assert elbow[0] <= result.q[2] <= elbow[1]
        for lo, hi in arm["reachable_intervals"]:
            for radius in {lo, hi}:
                p = (radius, 0.0, 0.0)
                assert limited_a.classify(lengths, p, FREE, elbow).kind in {"FULL", "PARTIAL"}


@pytest.mark.parametrize("elbow", [FREE, HALF])
@pytest.mark.parametrize(
    ("lengths", "p", "omitted"),
    [((1.0, 0.5, 2.0**-56), (0.5, 0, 0), X), ((1.0, 1.0, 2.0**-54), (2, 0, 0), NEG_X)],
)
def test_tiny_tool_perturbation_is_not_whole_sphere(lengths, p, omitted, elbow):
    assert limited_a.classify(lengths, p, FREE, elbow).kind == "PARTIAL"
    assert limited_a.direction(lengths, p, omitted, FREE, elbow).decision == "NO"


@pytest.mark.parametrize(
    ("x", "lock", "contact", "inside", "outside"),
    [(3.0, 0.0, "outer", 0.0, 4.0), (0.6, math.pi, "inner", 1.0, 0.0)],
)
def test_locked_elbow_contact_and_both_neighbors(x, lock, contact, inside, outside):
    lengths = (1.6, 1.2, 0.2)
    joints = tuple(
        PhysicalJointLimit(f"q{i}", i, LockedAngle(lock) if i == 3 else Unrestricted())
        for i in range(1, 6)
    )
    profile = LimitProfile("locked-at-contact", "A", joints)
    target = (x, 0.0, 0.0)
    locked = (lock, lock)
    assert limited_a.classify(lengths, target, FREE, locked).kind == "PARTIAL"
    assert limited_a.direction(lengths, target, X, FREE, locked).decision == "YES"
    result = limited_a_inverse.direction(lengths, target, X, profile)
    assert result.decision == "YES"
    assert len(result.branches) == 4
    assert {b.contact for b in result.branches} == {contact}
    q = result.witness.source_angles
    assert profile.admits_literal(q) and q[2] == lock
    pose = fk("A", lengths, q)
    assert math.dist(target, pose.position) < 1e-14
    assert math.dist(X, pose.direction) < 1e-14

    for adjacent, expected in [(inside, "YES"), (outside, "NO")]:
        p = (math.nextafter(x, adjacent), 0.0, 0.0)
        assert limited_a.direction(lengths, p, X, FREE, locked).decision == "NO"
        result = limited_a_inverse.direction(lengths, p, X, profile)
        assert result.ideal_decision == expected
        assert result.decision == "NO"
        if expected == "YES":
            assert len(result.branches) == 8
            assert all(b.contact is None for b in result.branches)


def test_near_fold_nonzero_distinct_elbows():
    profile = LimitProfile.unrestricted_family_a()
    result = limited_a_inverse.direction((1, 1, 0.25), (1e-12, 0, 0.25), (0, 0, 1), profile)
    assert result.decision == "YES"
    assert len(result.branches) == 8
    assert all(b.contact is None for b in result.branches)


@pytest.mark.parametrize(
    ("radius", "elbow"),
    [(0.6, (math.pi / 2, math.pi)), (2.6, (0.0, math.pi / 2))],
)
def test_partial_elbow_range_preserves_its_single_shell_contact(radius, elbow):
    lengths = (1.6, 1.2, 0.2)
    p = (radius, 0.0, 0.0)
    assert limited_a.classify(lengths, p, FREE, elbow).kind == "FULL"
    for d in (X, NEG_X):
        assert limited_a.direction(lengths, p, d, FREE, elbow).decision == "YES"


@pytest.mark.parametrize(
    ("links", "radius", "d", "elbow"),
    [
        ((1, 1, 0.25), 1.75, NEG_X, (1e-9, math.pi)),
        ((1, 0.5, 0.25), 0.75, X, (0.0, math.pi - 1e-9)),
    ],
)
def test_numerical_radius_padding_cannot_admit_forbidden_extremum(links, radius, d, elbow):
    p = (radius, 0, 0)
    assert limited_a.direction(links, p, d, FREE, elbow).decision == "NO"
    assert limited_a.classify(links, p, FREE, elbow).kind == "PARTIAL"
