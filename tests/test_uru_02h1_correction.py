"""Local source regressions for the one constrained Typical90 split policy."""

from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2.sections import typical
from grashof_workspace.pointing_families.uru_02g5.surface import Layer
from grashof_workspace.pointing_families.uru_02h.validation import inspect_pair

# The two untouched Arm 01 seed triangles precede the first RL treatment fold.
MIDDLE_PARENT = [
    [-0.5873015344136117, -0.3691256254761123, -1.3510734268238018],
    [-0.600657737234444, -0.4008669420304262, -1.336073426823802],
    [-0.6007349390298548, -0.4008805547899164, -1.3356919814142507],
    [-0.5870357566600665, -0.3690787616872903, -1.3522165827822954],
]
# The two Arm 06 parents immediately before the first strict piercing.
LOW_PARENT = [
    [-1.1942908326655055, -0.41367101898885583, -1.0050699277612432],
    [-1.1942718592600237, -0.4136676734655535, -1.005090299258538],
    [-1.1967583550168222, -0.41410610975489415, -1.001950814257483],
    [-1.1967845967757698, -0.4141107368850179, -1.001970690744304],
]


def physical(lengths):
    return make_profile(lengths, CLASSES["typical90"])


def layer_for(points, label):
    return Layer(np.asarray(points), np.asarray([[0, 1, 2], [0, 3, 1]], dtype=np.int32),
                 np.asarray([label] * 2), np.arange(2, dtype=np.int32),
                 np.full(2, -1, dtype=np.int32), np.arange(2, dtype=np.int32),
                 2, (), np.empty((0, 3)))


@pytest.mark.parametrize("factor", [Q(1, 1000), Q(1), Q(1000)])
def test_middle_split_preserves_an_outward_fan(factor):
    from grashof_workspace.pointing_families.uru_02h import chart_correction as cc

    chart = typical.bind(physical([factor * Q(v) for v in ("6/5", "6/5", "3/5")]))
    layer = layer_for(np.asarray(MIDDLE_PARENT) * float(factor), "side--1--1-middle")
    # A single shared diagonal affects both face owners.
    edge = (0, 1)
    changed, log = cc.refine(chart, layer, {edge: [0, 1]})
    assert log["accepted_edges"] == 1
    assert set(changed.parents) == {0, 1}
    assert min(cc.child_quality(chart, changed.vertices[changed.faces], changed.labels)) > 0
    for first, second in ((0, 2), (0, 3), (1, 2), (1, 3)):
        assert inspect_pair(changed.vertices, changed.faces, first, second) is None


def test_inward_low_parent_has_an_off_trim_shared_edge():
    from grashof_workspace.pointing_families.uru_02h import chart_correction as cc

    chart = typical.bind(physical(("19/10", "9/10", "1/5")))
    layer = layer_for(LOW_PARENT, "lateral--1--1-low")
    assert cc.child_quality(chart, layer.vertices[layer.faces], layer.labels)[0] < 0
    layer.faces[1] = [1, 3, 2]
    changed, log = cc.refine(chart, layer, {(1, 2): [0, 1]})
    assert changed is layer
    assert log["accepted_edges"] == 0
    assert log["off_trim_edges"] == 1
    assert log["first_off_trim"]["parent_ids"] == [0, 1]


def test_split_cannot_leave_a_fold_even_in_the_interior_of_the_chart():
    from grashof_workspace.pointing_families.uru_02h import chart_correction as cc

    chart = typical.bind(physical(("19/10", "9/10", "1/5")))
    side = cc.owner("lateral--1--1-low")
    # A deliberately inward source triangle on an otherwise legal planar span.
    each = np.asarray((1.70, 1.80, 1.71, 1.74))
    z = np.asarray((0.30, 0.31, 0.34, 0.28))
    points = cc._lateral(each, np.full(4, .2), z, side)
    layer = layer_for(points, "lateral--1--1-low")
    if cc.child_quality(chart, layer.vertices[layer.faces], layer.labels)[0] >= 0:
        layer.faces = layer.faces[:, ::-1]
    edge = tuple(sorted(layer.faces[0][np.isin(layer.faces[0], layer.faces[1])]))
    changed, log = cc.refine(chart, layer, {edge: [0, 1]})
    assert changed is layer
    assert log["accepted_edges"] == 0
    assert log["off_trim_edges"] == 0
    assert log["fold_veto_edges"] == 1
    assert 0 in log["rejected_parent_seeds"]


def test_low_middle_shared_edge_uses_the_physical_trim():
    from grashof_workspace.pointing_families.uru_02h import chart_correction as cc

    chart = typical.bind(physical(("8/5", "6/5", "1/5")))
    a, b, c = map(float, chart.lengths)
    points = []
    for r in (1.6, 1.8):
        height = typical.split(chart, r)[0]
        heading = typical.half_angle(chart, r, height, lateral=True)
        rho = np.sqrt((r - height) * (r + height))
        points.append((rho * np.cos(heading), rho * np.sin(heading), -height))
    pair = np.asarray([points])
    labels = np.asarray([["lateral--1-1-low", "lateral--1-1-middle"]])
    vertex, admitted = cc.midpoints(chart, pair, labels)
    assert admitted.tolist() == [True]
    x, y, z = vertex[0]
    assert z < 0
    assert y > 0
    assert abs(cc.S10 * x + cc.C10 * y - c) < 2e-14
    assert abs(abs(z) - (x*x + y*y + z*z + a*a - b*b - c*c)/(2*a)) < 2e-14


def test_rear_midpoint_wraps_across_the_periodic_yaw_seam():
    from grashof_workspace.pointing_families.uru_02h import chart_correction as cc

    chart = typical.bind(physical(("8/5", "6/5", "1/5")))
    theta = np.deg2rad((179, -179))
    heights = np.full_like(theta, 1.6)
    pair = np.asarray([[np.cos(theta), np.sin(theta), heights]]).transpose(0, 2, 1)
    point, valid = cc.midpoints(chart, pair, np.asarray([["rear-1", "rear-1"]]))
    assert valid.tolist() == [True]
    assert np.allclose(point[0], [-1, 0, 1.6], atol=2e-14)


def test_packed_edge_lookup_retains_large_seed_vertex_ids():
    from grashof_workspace.pointing_families.uru_02h import chart_correction as cc

    chart = typical.bind(physical(("6/5", "6/5", "3/5")))
    layer = layer_for(MIDDLE_PARENT, "side--1--1-middle")
    pad = 70_000
    layer.vertices = np.vstack((np.zeros((pad, 3)), layer.vertices))
    layer.faces += pad
    result, receipt = cc.refine(chart, layer, {(pad, pad+1): [0, 1]})
    assert receipt["accepted_edges"] == 1
    assert len(result.faces) == 4
    assert np.min(result.faces) == pad
