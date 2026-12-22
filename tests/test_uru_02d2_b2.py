from __future__ import annotations

import math

import pytest

from grashof_workspace.pointing_families.limits import LimitProfile
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02d.b2 import B2Options, build_b2, lateral_support
from grashof_workspace.pointing_families.uru_02d.cylindrical import (
    CylindricalCell,
    CylindricalSweep,
)

FIVE = ((-60, 60), (-135, 120), (15, 145), (-165, 165), (-165, 165))


def sweep(lengths=(1.55, 1.4, .05), stops=FIVE):
    return CylindricalSweep(lengths, LimitProfile.from_degrees(
        name="B2", family="A", intervals=stops,
    ))


def test_guarded_support_keeps_arm10_points_beyond_base_yaw_stop():
    model = sweep()
    # Test the known physical point after constructing the complete angular
    # support for an entire positive-width cell.
    r0 = 2.766
    z0 = 1.0875
    d = CylindricalCell((r0 - 1e-4, r0 + 1e-4), (z0 - 1e-4, z0 + 1e-4),
                        (-math.pi, math.pi))
    support = lateral_support(model, d)
    assert support.status == "BOUNDED"
    assert support.source_halfwidth is not None
    assert math.radians(.16046) < support.source_halfwidth < math.pi / 2
    assert support.minimum_wrist > model.lengths[-1]


def test_support_shortcuts_decline_unsupported_and_do_not_divide_at_axis():
    axis = CylindricalCell((0, 1), (0, .5), (-math.pi, math.pi))
    assert lateral_support(sweep(), axis).source_halfwidth == math.pi / 2
    wrist_edit = (*FIVE[:4], (-165, 152))
    assert lateral_support(sweep(stops=wrist_edit), axis).status == "UNSUPPORTED"
    distant = CylindricalCell((3.1, 3.2), (0, .1), (-math.pi, math.pi))
    assert lateral_support(sweep(), distant).status == "OUT"


def test_paired_refinement_retains_complete_partition_under_budget():
    model = sweep()
    root = build_b2(model, evaluations=100)
    assert len(root.cover.leaves) == 1
    candidate = build_b2(model, evaluations=4096, seam=-math.pi + math.pi / 52)
    assert candidate.cover.method.startswith("02d2")
    assert candidate.cover.evaluations <= 4096
    assert candidate.paired_splits >= 1
    assert candidate.quick_rejections + candidate.local_calls == candidate.cover.evaluations
    domain = candidate.cover.formal_outer
    assert sum(leaf.base_measure for leaf in candidate.cover.leaves) == pytest.approx(
        (model.scale**2 / 2) * (domain.height[1] - domain.height[0])
    )
    assert all(leaf.evaluations > 0 for leaf in candidate.cover.leaves)
    assert all(leaf.formal_status == "OPEN" for leaf in candidate.cover.leaves)


def test_no_anchors_cannot_be_used_to_exclude_angular_support():
    model = sweep()
    options = B2Options(anchors=False, caps=(16, 32, 64), paired=False)
    cover = build_b2(model, evaluations=128, options=options).cover
    allowed = (1.4, 0.0, .3)
    assert model.point(allowed).witness is not None
    assert cover.lookup(allowed) in {"OPEN", "IN"}


def test_nonzero_height_phase_keeps_physical_axis_and_full_domain():
    model = sweep()
    phase = B2Options(radial_shift=.5, height_shift=.5, resolution=52)
    report = build_b2(model, evaluations=8192, options=phase)
    assert report.cover.formal_outer.radius == (0.0, sum(model.lengths))
    assert report.cover.formal_outer.height == (-sum(model.lengths), sum(model.lengths))
    assert math.fsum(leaf.base_measure for leaf in report.cover.leaves) == pytest.approx(
        sum(model.lengths) ** 3
    )


def test_square_base_prelude_has_declared_phase_and_reserves_the_pair():
    model = sweep()
    settings = B2Options(balance_root=True, radial_shift=.5, height_shift=.5, resolution=52)
    candidate = build_b2(model, evaluations=8192, options=settings).cover
    root = candidate.nodes[0]
    left, right = (candidate.nodes[index] for index in root.children)
    shift = 1.035 * model.scale / settings.resolution
    assert left.radius == right.radius == root.radius
    assert left.height[1] == right.height[0] == pytest.approx(shift)
    assert all(child.evaluations > 0 for child in (left, right))
    assert any("PAIRED_LINEAGE" in node.reasons for node in candidate.nodes)


@pytest.mark.parametrize("yaw_seam", [-math.pi, -math.pi + math.pi / 52])
def test_periodic_lifts_replay_with_source_limits_and_independent_fk(yaw_seam):
    model = sweep((1, 1, .25), ((170, 190), *FIVE[1:]))
    cover = build_b2(model, evaluations=8192, seam=yaw_seam).cover
    for y in (-1e-14, -0.0, 0.0, 1e-14):
        point = (-1.2, y, .01)
        assert cover.lookup(point) == "IN"
        witness = cover.replay(model, point)
        assert witness is not None
        assert model.profile.admits_literal(witness.source_angles)
        assert witness.independent_position_error < 1e-12


@pytest.mark.parametrize("factor", [1e-6, 1, 1e6])
def test_support_is_unit_equivariant_at_exact_stop_contacts(factor):
    lengths = tuple(v * factor for v in (1.55, 1.4, .05))
    model = sweep(lengths)
    for q in ((0, -135, 15, 165, -165), (0, 120, 145, -165, 165),
              (0, 8, 15, 23, -21), (0, 8, 15, -23, -21)):
        p = fk("A", lengths, tuple(math.radians(v) for v in q)).position
        r, z = math.hypot(*p[:2]), float(p[2])
        domain = CylindricalCell((r, r), (z, z), (-math.pi, math.pi))
        support = lateral_support(model, domain)
        assert support.status == "BOUNDED"
        assert support.source_halfwidth is not None
        assert abs(math.remainder(math.atan2(p[1], p[0]), math.pi)) <= support.source_halfwidth


def test_interior_tangency_shortcut_requires_positive_minimum_wrist_margin():
    model = sweep((.9, .9, 1.2))
    axis_band = CylindricalCell((0., .15), (-.15, .15), (-math.pi, math.pi))
    support = lateral_support(model, axis_band)
    assert support.minimum_wrist < model.lengths[-1]
    assert support.interior_distance == 0
    assert support.source_halfwidth == math.pi / 2
    assert build_b2(model, evaluations=0).cover.lookup((0., 0., 0.)) == "OPEN"
