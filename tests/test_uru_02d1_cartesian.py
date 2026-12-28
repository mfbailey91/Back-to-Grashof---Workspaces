"""Blind Cartesian pilot partition and replay controls."""

from math import isclose

from grashof_workspace.pointing_families.uru_02d import cartesian
from grashof_workspace.pointing_families.uru_02d.cartesian import Box, make_profile
from grashof_workspace.pointing_families.uru_02d.cartesian_pilot import scout

FIVE = ((-60, 60), (-135, 120), (15, 145), (-165, 165), (-165, 165))


def test_blind_cartesian_is_deterministic_and_keeps_unvisited_partition():
    domain = Box((-3, -3, -3), (3, 3, 3))
    settings = {"cells": 17, "joint_boxes": 16, "fits": 1, "seed_count": 16}
    profile = make_profile(FIVE)
    first = scout((1, 1, .25), profile, domain, **settings)
    assert first == scout((1, 1, .25), profile, domain, **settings)
    assert first.evaluated == 17
    assert first.seeds > 0
    assert any(leaf.result.reason == "unvisited target cell" for leaf in first.leaves)
    assert isclose(sum(leaf.cell.volume for leaf in first.leaves), domain.volume)
    assert all(leaf.result.formal_status == "OPEN" for leaf in first.leaves)


def test_empty_budget_and_zero_seed_ablation_leave_the_domain_open():
    root = Box((-2, -2, -2), (2, 2, 2))
    result = scout((1, 1, .25), make_profile(FIVE), root,
                   cells=0, joint_boxes=0, fits=0, seed_count=0)
    assert result.evaluated == result.seeds == 0
    assert result.leaves[0].cell == root
    assert result.leaves[0].result.status == "OPEN"


def test_nonfinite_inverse_trial_keeps_the_cell_open(monkeypatch):
    def nonfinite_step(fun, start, **kwargs):
        return fun(start * float("nan"))

    monkeypatch.setattr(cartesian, "least_squares", nonfinite_step)
    result = cartesian.evaluate_cell((1, 1, .25), make_profile(FIVE),
                                     Box.around((1, 0, 0), .01),
                                     joint_budget=1, inverse_attempt_budget=1)
    assert result.status == "OPEN"
    assert result.inverse_failures == 1
    assert result.pending_joint_boxes > 0
