from __future__ import annotations

import math

import pytest

from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.uru_02d.cylindrical import CylindricalSweep
from grashof_workspace.pointing_families.uru_02d.strips import (
    _close_circle,
    _meet,
    adaptive_tiles,
    uniform_strips,
)

FIVE = ((-60, 60), (-135, 120), (15, 145), (-165, 165), (-165, 165))
POCKET = (1.3764856629687632, -2.399637607348719, 1.0875148128250753)


def sweep(lengths, stops=FIVE):
    return CylindricalSweep(lengths, LimitProfile.from_degrees(name="B1", family="A", intervals=stops))


@pytest.mark.stress
@pytest.mark.parametrize(
    "divisions,shift,seam,expected,count,area",
    [
        (1024, 0.0, -math.pi, "OPEN", 63769, 0.026123655286529157),
        (2048, 0.0, -math.pi, "IN", 134165, 0.013921678030913043),
        (2048, 0.5, -math.pi, "IN", 134180, 0.013885839155221902),
        (2048, 0.0, -math.pi + math.pi / 52, "IN", 121875, 0.013915199458198302),
    ],
)
def test_arm10_uniform_strip_regression(divisions, shift, seam, expected, count, area):
    model = sweep((1.55, 1.4, 0.05))
    cover = uniform_strips(model, POCKET[2], divisions=divisions, radial_shift=shift, seam=seam)
    assert cover.lookup(POCKET) == expected
    assert cover.evaluations == count
    assert cover.estimated_outer - cover.estimated_inner == pytest.approx(area, abs=2e-14)
    assert cover.formal_outer.radius == (0.0, 3.0)
    if expected == "IN":
        witness = cover.replay(model, POCKET)
        assert witness and model.profile.admits_literal(witness.source_angles)
        assert witness.independent_position_error < 1e-12


def test_interruption_reserves_siblings_and_retains_fully_evaluated_parent():
    model = sweep((1.0, 1.0, 0.25))
    base = adaptive_tiles(model, (0, 2.25), (-2.25, 2.25), max_evaluations=32,
                          angular_budget=16)
    deeper = adaptive_tiles(model, (0, 2.25), (-2.25, 2.25), max_evaluations=800,
                            angular_budget=16, max_depth=8)
    assert len(base.leaves) == 1
    assert base.leaves[0].evaluations > 0
    assert "BASE_BUDGET" in base.leaves[0].reasons
    assert all(leaf.evaluations for leaf in deeper.leaves)
    assert any(node.children for node in deeper.nodes)
    assert deeper.evaluations <= 800
    assert math.fsum(leaf.base_measure for leaf in deeper.leaves) == pytest.approx(
        (2.25**2 / 2) * 4.5
    )
    assert deeper.estimated_inner >= base.estimated_inner
    assert deeper.estimated_outer <= base.estimated_outer
    assert deeper.formal_outer == base.formal_outer
    assert not deeper.certified


def test_real_nonzero_height_cells_and_support_boundaries():
    model = sweep((1.0, 1.0, 0.25), ((170, 190), *FIVE[1:]))
    cover = adaptive_tiles(model, (1.19, 1.21), (-0.015, 0.015), max_evaluations=256,
                           angular_budget=64)
    assert cover.role == "slab"
    assert cover.lookup((-1.2, 0.0, -0.01)) == "IN"
    assert cover.lookup((-1.2, 0.0, 0.01)) == "IN"
    assert cover.lookup((-1.2, 0.0, 0.02)) == "OUTSIDE_DOMAIN"
    assert cover.replay(model, (-1.2, 0.0, 0.01)) is not None
    wrong_model = sweep((1.1, 1.0, 0.25), ((170, 190), *FIVE[1:]))
    assert cover.replay(wrong_model, (-1.2, 0.0, 0.01)) is None

    edited = sweep((1.0, 1.0, 0.25), (*FIVE[:-1], (-165, 164)))
    unknown = adaptive_tiles(edited, (0, 2.25), (-2.25, 2.25), max_evaluations=200)
    assert unknown.lookup((1.2, 0.0, 0.0)) == "UNSUPPORTED"
    assert unknown.estimated_inner == 0.0
    assert "UNSUPPORTED" in unknown.leaves[0].reasons


def test_axis_singleton_keeps_position_independent_of_base_lift():
    locked_yaw = ((180, 180), *FIVE[1:])
    model = sweep((1.0, 1.0, 0.25), locked_yaw)
    cover = adaptive_tiles(model, (0.0, 0.0), (1.2, 1.25), max_evaluations=24,
                           angular_budget=4)
    assert cover.role == "slab"
    assert cover.lookup((0.0, 0.0, 1.225)) == "IN"
    assert cover.replay(model, (0.0, 0.0, 1.225)) is not None


def test_parent_intersection_keeps_contact_at_both_periodic_seam_copies():
    seam = math.pi / 52
    end = seam + math.tau
    parent = _close_circle(((seam, seam + 0.25),), (seam, end))
    child = _close_circle(((end - 0.25, end),), (seam, end))
    assert _meet(parent, child) == ((seam, seam), (end, end))
