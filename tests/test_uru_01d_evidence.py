"""Discriminating controls for 01D evidence and release semantics."""
from fractions import Fraction

from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.study_01d import (
    classify_challenge,
    independent_pitch_tests,
    query_from,
    stress_cases,
)


def test_independent_contact_equality_and_interior_interval():
    q = Query((4, 3, 5), (5, 0, 2))
    result = independent_pitch_tests(q)
    assert result["contact_possible"] is True
    assert result["endpoint_signs"] == [-1, -1]
    assert result["contact_roots"] == ["5/2", "53/14"]
    for z, expected in (("1.99999999", True), ("2", True), ("2.00000001", False)):
        result = independent_pitch_tests(Query((2, 1, 5), (4, 0, z)))
        assert result["contact_possible"] is expected


def test_off_grid_queries_are_exact_unique_and_include_rational_rotation():
    cases = stress_cases(1201801)
    assert len(cases) >= 128
    assert len({row["id"] for row in cases}) == len(cases)
    for row in cases:
        for value in (*row["abc"], *row["target"]):
            assert Fraction(value).denominator >= 1
    left, right = (next(row for row in cases if row["id"] == f"R01-{i}") for i in (0, 3))
    ax, ay, az = map(Fraction, left["target"])
    bx, by, bz = map(Fraction, right["target"])
    assert ax*ax+ay*ay == bx*bx+by*by and az == bz


def test_named_challenge_retains_its_authored_pin():
    row = {"id": "P-SEPARATE", "abc": [2, 1, 4], "p": [3, 0, 2]}
    result = classify_challenge(row)
    assert result["input"]["p"] == row["p"]
    assert query_from(result["input"]).identity == result["query_id"]
    assert result["evidence"]["category"] == "NO_COMPONENT"
