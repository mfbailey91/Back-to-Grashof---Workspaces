"""Track B geometry controls for the Work 02D cylindrical prototype."""

from math import atan2, cos, hypot, pi, radians, sin, tau
from random import Random

import numpy as np
import pytest

from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02d.cylindrical import (
    CylindricalCell,
    CylindricalSweep,
    periodic_sum,
)

FIVE = ((-60.0, 60.0), (-135.0, 120.0), (15.0, 145.0), (-165.0, 165.0), (-165.0, 165.0))


def profile(yaw: tuple[float, float] | None = FIVE[0], wrist: float = 165.0) -> LimitProfile:
    return LimitProfile.from_degrees(
        name="02d-control", family="A", intervals=(yaw, *FIVE[1:4], (-165.0, wrist)),
    )


def contains(arcs: tuple[tuple[float, float], ...], angle: float) -> bool:
    return any(lower <= angle <= upper for lower, upper in arcs)


def test_periodic_sum_seam_full_circle_and_singleton():
    narrow = ((radians(170), radians(170)),)
    yaw = radians(0), radians(20)
    arcs = periodic_sum(narrow, yaw)
    assert arcs == pytest.approx(np.array(((-pi, radians(-170)), (radians(170), pi))))
    assert periodic_sum(narrow, (-pi, pi)) == ((-pi, pi),)
    assert periodic_sum((), (-pi, pi)) == ()
    assert periodic_sum(((0.0, 0.0),), (0.0, 0.0)) == ((0.0, 0.0),)
    assert periodic_sum(((0.0, pi), (pi, tau)), (0.0, 0.0)) == ((-pi, pi),)
    seam = radians(-137)
    assert periodic_sum(narrow, yaw, seam=seam)[0] == pytest.approx((radians(170), radians(190)))


def test_w_two_arcs_then_one_and_separate_yaw_union():
    model = CylindricalSweep((1, 1, 0.25), profile())
    tile = model.tile((1.2, 1.2), (0.0, 0.0), seam=-pi / 2)
    assert len(tile.local_inner) == 2
    expected = ((-72.02, 72.02), (108.99, 251.01))
    for arc, bounds in zip(tile.limited_inner, expected, strict=True):
        assert arc == pytest.approx(tuple(radians(value) for value in bounds), abs=radians(0.025))
    assert all(b[1] - b[0] > a[1] - a[0] for a, b in zip(tile.local_inner, tile.limited_inner, strict=True))
    raised = model.tile((1.2, 1.2), (0.8, 0.8), seam=-pi / 2)
    assert len(raised.local_inner) == 1
    assert raised.formal_upper == ((-pi / 2, 3 * pi / 2),)
    assert raised.certified is False


def test_finite_budget_keeps_unresolved_local_cells():
    model = CylindricalSweep((1, 1, 0.25), profile())
    tile = model.tile((1.2, 1.2), (0, 0), budget=1)
    assert tile.evaluations == 1
    assert any(leaf.result.decision == "OPEN" for leaf in tile.leaves)
    assert tile.local_outer == ((-pi, pi),)
    assert tile.limited_outer == ((-pi, pi),)


def test_profile_and_axis_boundaries():
    cell = CylindricalCell((0, 0), (0.5, 0.5), (-pi, pi))
    model = CylindricalSweep((1, 1, 0.25), profile(wrist=164))
    assert model.local_cell(cell).decision == "UNSUPPORTED"
    assert CylindricalSweep((1, 1, 0), profile()).local_cell(cell).decision == "UNSUPPORTED"
    free = CylindricalSweep((1, 1, 0.25), profile(None))
    locked = CylindricalSweep((1, 1, 0.25), profile((180, 180)))
    assert locked.tile(cell.radius, cell.height).local_inner == free.tile(cell.radius, cell.height).local_inner
    assert locked.tile(cell.radius, cell.height).evaluations == 1
    z = 2 * cos(radians(7.5)) + 0.25
    assert locked.point((0.0, 0.0, z)).decision == "OPEN"


def test_primary_cuts_and_forward_kinematics_replay():
    pocket = (1.3764856629687632, -2.399637607348719, 1.0875148128250753)
    model = CylindricalSweep((1.55, 1.4, 0.05), profile())
    query = model.point(pocket)
    assert query.decision == "IN"
    assert query.witness is not None
    assert profile().admits_literal(query.witness.source_angles)
    assert fk("A", model.lengths, query.witness.source_angles).position == pytest.approx(pocket)
    assert query.witness.independent_position_error < 1e-12
    radius = hypot(*pocket[:2])
    angle = atan2(pocket[1], pocket[0])
    cell = CylindricalCell(
        (radius - 1e-6, radius + 1e-6),
        (pocket[2] - 1e-6, pocket[2] + 1e-6),
        (angle - 1e-6, angle + 1e-6),
    )
    assert model.world_cell(cell).decision == "IN"

    model = CylindricalSweep((1.5, 0.75, 0.75), profile())
    z_values = (0.11942307692307691, 0.17913461538461536, 0.23884615384615382)
    prefix = (-0.35826923076923073, -0.47769230769230764)
    assert [model.point((*prefix, z)).decision for z in z_values] == ["IN", "OUT", "IN"]

    model = CylindricalSweep((1, 1, 0.25), profile())
    unit = (-0.144543958452599, 0.39713126196710286, 0.9063077870366499)
    values = [model.point(tuple(distance * value for value in unit)).decision
              for distance in (0.2, 0.6, 1.2, 1.9, 2.22)]
    assert values == ["OUT", "IN", "OUT", "IN", "OUT"]


def test_world_witness_survives_units_and_lift_changes():
    lifted = tuple((lo + 360, hi + 360) for lo, hi in FIVE)
    turned = LimitProfile.from_degrees(name="turned", family="A", intervals=lifted)
    model = CylindricalSweep((1, 1, 0.25), profile())
    target = (1.2 * cos(0.23), 1.2 * sin(0.23), 0.8)
    original = model.point(target)
    assert original.decision == "IN"
    scaled = CylindricalSweep((1e-4, 1e-4, 0.25e-4), turned).point(tuple(1e-4 * x for x in target))
    assert scaled.decision == "IN"
    assert scaled.witness is not None and turned.admits_literal(scaled.witness.source_angles)
    assert scaled.witness.independent_position_error < 1e-14


def test_automatic_section_keeps_both_reentries_and_finds_narrow_pocket():
    model = CylindricalSweep((1, 1, 0.25), profile())
    trace = model.trace(
        (0, 2.25), radius_at_zero=0, height_at_zero=0, radial_slope=cos(radians(65)),
        vertical_slope=sin(radians(65)), azimuth=radians(110), tolerance=1e-5,
    )
    changes = [
        (event.before, event.after) for event in trace.transitions
        if event.before != event.after
    ]
    assert changes == [("OUT", "IN"), ("IN", "OUT"), ("OUT", "IN"), ("IN", "OUT")]
    for event, fixture in zip(trace.transitions, (0.4440624, 0.7109742, 1.6414697, 2.1808273), strict=True):
        assert event.parameter[0] <= fixture <= event.parameter[1]
        assert event.parameter[1] - event.parameter[0] < 0.00012

    model = CylindricalSweep((1.55, 1.4, 0.05), profile())
    target = (1.3764856629687632, -2.399637607348719, 1.0875148128250753)
    ray = model.trace(
        (2.65, 2.85), radius_at_zero=0, height_at_zero=target[2], radial_slope=1,
        vertical_slope=0, azimuth=atan2(target[1], target[0]), tolerance=1e-5,
    )
    wanted = hypot(*target[:2])
    assert any(lo <= wanted <= hi for lo, hi in ray.inner)

    model = CylindricalSweep((1.5, 0.75, 0.75), profile())
    x, y = -0.35826923076923073, -0.47769230769230764
    edge = model.trace(
        (0.10, 0.30), radius_at_zero=hypot(x, y), height_at_zero=0,
        radial_slope=0, vertical_slope=1, azimuth=atan2(y, x), tolerance=1e-5,
    )
    mid = 0.17913461538461536
    assert [(event.before, event.after) for event in edge.transitions] == [("IN", "OUT"), ("OUT", "IN")]
    assert not contains(edge.outer, mid)
    assert contains(edge.inner, 0.11942307692307691)
    assert contains(edge.inner, 0.23884615384615382)


def test_budget_retains_all_children_in_cylindrical_cover():
    model = CylindricalSweep((1, 1, 0.25), profile())
    root = CylindricalCell((0.0, 2.25), (-2.25, 2.25), (-pi, pi))
    cover = model.cover(root, budget=2, angular_budget=4, max_depth=4)
    assert len(cover.leaves) >= 2
    assert sum(leaf.result.evaluations for leaf in cover.leaves) <= 8
    assert cover.formal_outer == root
    assert any(leaf.result.reason == "tile budget exhausted" for leaf in cover.leaves)


@pytest.mark.parametrize("yaw", [(170.0, 190.0), (180.0, 180.0), None])
def test_reconstruction_with_seam_locked_and_free_base_yaw(yaw):
    limits = profile(yaw)
    model = CylindricalSweep((1, 1, 0.25), limits)
    target = fk("A", model.lengths, tuple(map(radians, (180, -18, 60, -40, 25)))).position
    result = model.point(target)
    assert result.decision == "IN"
    assert result.witness is not None and limits.admits_literal(result.witness.source_angles)
    assert result.witness.independent_position_error < 1e-12


def test_seeded_forward_witnesses_never_receive_a_guarded_outside_label():
    rng = Random(402301)
    limits = profile()
    model = CylindricalSweep((1.55, 1.4, 0.05), limits)
    accepted = 0
    for _ in range(100):
        original = tuple(radians(rng.uniform(lo, hi)) for lo, hi in FIVE)
        target = fk("A", model.lengths, original).position
        result = model.point(target, budget=128)
        assert result.decision in ("IN", "OPEN")
        if result.witness is not None:
            assert limits.admits_literal(result.witness.source_angles)
            assert result.witness.independent_position_error < 1e-12
            accepted += 1
    assert accepted >= 95
