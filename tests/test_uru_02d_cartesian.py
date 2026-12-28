"""Independent Cartesian cell controls for the Work 02D pilot."""

from __future__ import annotations

from dataclasses import replace
from math import cos, radians, sin
from random import Random

import pytest

from grashof_workspace.pointing_families.limited_a_position import _independent_position
from grashof_workspace.pointing_families.limits import LiftedInterval, LiftedIntervalSet
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02d.cartesian import (
    Box,
    _position_enclosure,
    bisect_transition,
    evaluate_cell,
    explore,
    forward_seeds,
    free_wrist_cell,
    make_profile,
)

FIVE = ((-60, 60), (-135, 120), (15, 145), (-165, 165), (-165, 165))
POCKET = (1.3764856629687632, -2.399637607348719, 1.0875148128250753)
LENGTHS = (1.55, 1.4, 0.05)


def test_blind_reconstruction_of_a_positive_volume_cartesian_cell() -> None:
    profile = make_profile(FIVE)
    seeds = forward_seeds(LENGTHS, profile, 224)
    named_q = tuple(map(radians, (-59.9, -28.5, 15.1, 164.9, -164.9)))
    assert all(seed.q != named_q for seed in seeds)
    result = evaluate_cell(LENGTHS, profile, Box.around(POCKET, 0.000001), seeds=seeds)
    assert result.status == "IN" and result.formal_status == "OPEN"
    assert result.witness is not None
    assert result.inclusion is not None
    assert min(result.inclusion.slack) > 0
    assert profile.admits_literal(result.witness.q)
    assert _independent_position(LENGTHS, result.witness.q) == pytest.approx(POCKET, abs=2e-10)


def test_positive_narrow_free_wrist_interior_at_every_resolution() -> None:
    profile = make_profile(((44.5, 45.5), (9.5, 10.5), (89.5, 90.5), None, None))
    target = forward_seeds(LENGTHS, profile, 1)[0].position
    for n in (32, 40, 52, 72, 76, 100):
        cell = Box.around(target, 1.035 * sum(LENGTHS) / (16 * n))
        result = free_wrist_cell(LENGTHS, profile, cell)
        assert result.status == "IN" and result.formal_status == "OPEN"
        assert result.free_wrist is not None
        assert result.free_wrist.margin > cell.half_diagonal
    limited = make_profile(((44.5, 45.5), (9.5, 10.5), (89.5, 90.5), None, (-80, 80)))
    assert free_wrist_cell(LENGTHS, limited, cell).status == "UNSUPPORTED"


def test_no_seed_is_not_an_exclusion_and_all_branches_are_covered() -> None:
    lengths = (1.0, 1.0, 0.25)
    profile = make_profile(FIVE)
    unknown = evaluate_cell(lengths, profile, Box.around((0, 0, 0), 0.04),
                            joint_budget=1, seed_count=0)
    assert unknown.status == "OPEN"
    assert unknown.pending_joint_boxes > 0
    outside = evaluate_cell(lengths, profile, Box.around((3, 3, 3), 0.02),
                            joint_budget=1, seed_count=0)
    assert outside.status == "OUT" and outside.pending_joint_boxes == 0
    assert outside.formal_status == "OPEN"


def test_budget_exit_keeps_partition_and_unresolved_neighbors() -> None:
    profile = make_profile(FIVE)
    root = Box((-3, -3, -3), (3, 3, 3))
    leaves = explore(LENGTHS, profile, root, max_depth=8, cell_budget=3, joint_budget=0,
                     seed_count=0)
    assert sum(leaf.cell.volume for leaf in leaves) == pytest.approx(root.volume)
    assert all(leaf.result.formal_status == "OPEN" for leaf in leaves)
    assert any(leaf.result.reason == "target-cell-budget" for leaf in leaves)


def test_turn_shift_and_length_units_preserve_free_wrist_status() -> None:
    stops = ((44.5, 45.5), (9.5, 10.5), (89.5, 90.5), None, None)
    turned = ((404.5, 405.5), (9.5, 10.5), (89.5, 90.5), None, None)
    q = tuple(map(radians, (45, 10, 90, 40, 30)))
    p = tuple(float(x) for x in fk("A", LENGTHS, q).position)
    lengths = tuple(x * 1000 for x in LENGTHS)
    a = free_wrist_cell(LENGTHS, make_profile(stops), Box.around((p[0], p[1], p[2]), 1e-5))
    scaled_p = (p[0] * 1000, p[1] * 1000, p[2] * 1000)
    b = free_wrist_cell((lengths[0], lengths[1], lengths[2]), make_profile(turned),
                        Box.around(scaled_p, 1e-2))
    assert a.status == b.status == "IN"
    assert a.free_wrist is not None and b.free_wrist is not None
    assert b.free_wrist.margin == pytest.approx(a.free_wrist.margin * 1000)


def test_independent_cartesian_recovers_local_gap_and_reentry_controls() -> None:
    profile = make_profile(FIVE)
    x, y = -0.35826923076923073, -0.47769230769230764
    gap = ((x, y, 0.11942307692307691), (x, y, 0.17913461538461536),
           (x, y, 0.23884615384615382))
    w_ray = (110.0, 65.0)
    az, el = map(radians, w_ray)
    unit = (cos(el) * cos(az), cos(el) * sin(az), sin(el))
    reentry = tuple((r * unit[0], r * unit[1], r * unit[2])
                    for r in (0.2, 0.6, 1.2, 1.9, 2.22))
    for lengths, points, wanted in (
        ((1.5, 0.75, 0.75), gap, ["IN", "OUT", "IN"]),
        ((1.0, 1.0, 0.25), reentry, ["OUT", "IN", "OUT", "IN", "OUT"]),
    ):
        seeds = forward_seeds(lengths, profile, 224)
        results = [evaluate_cell(lengths, profile, Box.around(point, 1e-6),
                                 seeds=seeds, joint_budget=65536) for point in points]
        assert [result.status for result in results] == wanted
        assert all(result.formal_status == "OPEN" for result in results)


def test_exclusion_checks_every_lifted_component_and_remembers_budget_exits() -> None:
    base = make_profile(((0, 0), (0, 0), (0, 0), (0, 0), (0, 0)))
    first = replace(base.joints[0], domain=LiftedIntervalSet((
        LiftedInterval(-0.02, 0.02), LiftedInterval(1.55, 1.59),
    )))
    profile = replace(base, joints=(first, *base.joints[1:]))
    box = Box.around((0, 3.0, 0), 0.001)
    result = evaluate_cell(LENGTHS, profile, box, seed_count=0, joint_budget=16,
                           record_joint_boxes=True)
    assert result.status == "OPEN"
    assert result.pending_joint_boxes > 0
    assert result.joint_box_exits[0].box_id == "0"
    assert result.joint_box_exits[0].reason == "coordinate enclosure misses cell"
    assert any(record.box_id.startswith("1.") and record.reason == "joint-box budget"
               for record in result.joint_box_exits)
    assert len(result.joint_box_exits) == result.excluded_joint_boxes + result.pending_joint_boxes


def test_coordinate_enclosure_covers_fk_on_both_yaw_sides_and_multiple_turns() -> None:
    rng = Random(12025)
    for lengths in (LENGTHS, (1.0, 1.0, 0.0)):
        for _ in range(12):
            lowers = tuple(rng.uniform(-8, 8) for _ in range(5))
            bounds = tuple((lo, lo + rng.random()) for lo in lowers)
            enclosing = _position_enclosure(lengths, bounds)
            for _ in range(8):
                q = tuple(rng.uniform(lo, hi) for lo, hi in bounds)
                for coord, (lo, hi) in zip(fk("A", lengths, q).position, enclosing, strict=True):
                    assert lo - 1e-13 <= coord <= hi + 1e-13


def test_transition_keeps_bracket_when_a_middle_probe_remains_open() -> None:
    trace = bisect_transition((0, 0, 0), (1, 0, 0), "IN", "OUT",
                              lambda p: "IN" if p[0] <= 0.5 else "OPEN",
                              max_probes=8, tolerance=0.001)
    assert trace.left.point == (0.5, 0, 0)
    assert trace.right.point == (1, 0, 0)
    assert trace.probes[-1].point == (0.75, 0, 0)
    assert trace.probes[-1].status == "OPEN"
    assert trace.exit_reason == "undecided midpoint"
    assert trace.physical_width == 0.5


@pytest.mark.stress
def test_tight_w_reentry_retains_budget_open_endpoints() -> None:
    profile = make_profile(FIVE)
    lengths = (1.0, 1.0, 0.25)
    unit = (-0.144543958452599, 0.39713126196710286, 0.9063077870366499)
    seeds = forward_seeds(lengths, profile, 224)
    radii = (
        0.444062042236328, 0.4440628051757811,
        0.7109739303588868, 0.7109745025634766,
        1.6414693832397456, 1.6414700508117672,
        2.1808270263671874, 2.18082763671875,
    )
    for t, status in zip(radii, ("OPEN", "OPEN", "IN", "OPEN", "OPEN", "IN", "IN", "OPEN"),
                         strict=True):
        point = (t * unit[0], t * unit[1], t * unit[2])
        result = evaluate_cell(lengths, profile, Box.around(point, 1e-8),
                               seeds=seeds, joint_budget=65536)
        assert result.status == status
        if status == "OPEN":
            assert result.joint_boxes == 65536 and result.pending_joint_boxes > 0
