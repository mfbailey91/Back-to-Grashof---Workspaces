from __future__ import annotations

import math
from collections import Counter
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.arm import yaw
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_connectivity import (
    classify_pitch_connectivity,
)


@pytest.mark.parametrize(
    "lengths,target,category,separator",
    [
        ((".25", 2, 1), (2, 0, 0), "closed", None),
        ((1, "1.5", ".8"), (2, 0, 0), "separated", "yaw-sign"),
        ((1, "1.5", ".8"), (2, 0, ".1"), "separated", "yaw-sign"),
        ((1, 1, "1.5"), ("1.2", 0, 1), "sweep-only", None),
        ((2, 1, 4), (3, 0, 2), "separated", "pitch-sheet"),
        ((1, 1, 0), (0, 0, 0), "closed", None),
        ((1, 2, 0), (1, 0, 0), "incomplete", None),
        ((1, 1, 0), (3, 0, 0), "empty", None),
    ],
)
def test_pitch_claims_are_distinct(lengths, target, category, separator):
    query = Query(lengths, target)
    result = classify_pitch_connectivity(query)
    assert result.category == category
    assert result.separator == separator
    assert result.yaw_full == (yaw(query).kind == "FULL")


def test_interior_contacts_cannot_be_found_by_endpoints_alone():
    result = classify_pitch_connectivity(Query((4, 3, 5), (5, 0, 2)))
    assert result.category == "sweep-only"
    assert result.q_endpoint_signs == (-1, -1)
    assert result.q_max_sign == 1
    assert result.contact_roots == (Fraction(5, 2), Fraction(53, 14))
    assert result.contact_squared == Fraction(25, 4)
    for lengths, target in (((5, 4, 6), (6, 0, 3)), ((9, 8, 10), (9, 0, 6))):
        decision = classify_pitch_connectivity(Query(lengths, target))
        assert decision.category == "sweep-only"
        assert decision.q_max_sign == 0
        assert decision.contact_roots == (Fraction(lengths[0]),)
        assert decision.contact_squared == lengths[0] ** 2


def test_closed_contact_and_height_perturbation_with_scale_and_rotation():
    for scale in (Fraction("1e-6"), Fraction(1), Fraction("1e6")):
        for sign in (-1, 1):
            for dz in (Fraction("-1e-8"), Fraction(0), Fraction("1e-8")):
                lengths = (2 * scale, scale, 5 * scale)
                query = Query(lengths, (0, 4 * scale, sign * (2 + dz) * scale))
                result = classify_pitch_connectivity(query)
                expected = "sweep-only" if dz <= 0 else "separated"
                assert result.category == expected
                if not dz:
                    assert result.contact_squared == (2 * scale) ** 2
                    assert result.q_endpoint_signs[0] == 0


def test_every_lattice_row_gets_a_geometry_decision():
    counts = Counter()
    for elevation in (-90, -45, 0, 45, 90):
        for a in range(1, 9):
            for b in range(1, 9):
                for c in range(9):
                    radius = 16 - a - b - c
                    if 0 <= radius <= 8:
                        query = Query.from_elevation((a, b, c), radius, elevation, azimuth=math.pi / 4)
                        result = classify_pitch_connectivity(query)
                        counts[result.category] += 1
    assert counts == {"incomplete": 1241, "closed": 714, "sweep-only": 6, "separated": 39}
