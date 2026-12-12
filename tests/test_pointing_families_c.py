"""Independent polynomial and analytical controls for the U-U-R source."""

from fractions import Fraction
from math import atan2, cos, pi

import numpy as np
import pytest

from grashof_workspace.pointing_families.c import (
    _root_angles,
    certified_map,
    classify,
    direction,
    solve,
)
from grashof_workspace.pointing_families.source import fk

LENGTHS = (1., 1., .5)


def _negative_fixture():
    d = np.array([-112., 15., 0.]) / 113
    return np.array([1.99, 0., 0.]) + .5 * d, d


def _assert_witness(lengths, target, pointing):
    result = direction(lengths, target, pointing)
    assert result.feasible is True
    assert result.q is not None
    pose = fk("C", lengths, result.q)
    assert np.linalg.norm(pose.position - target) < 2e-10 * max(lengths)
    assert np.linalg.norm(pose.direction - pointing) < 2e-10
    return result


def _polynomial_source(cosines, sines, lengths):
    """Expanded source in ten sin/cos variables, constrained to five circles."""
    c1, c2, c3, c4, c5 = cosines
    s1, s2, s3, s4, s5 = sines
    qs = ((c1 * c2, s1 * c2, -s2), (c1 * s2, s1 * s2, c2), (-s1, c1, 0))
    x, n, y = qs
    v = tuple(c3 * i + s3 * j for i, j in zip(x, y, strict=True))
    f = tuple(c4 * i - s4 * j for i, j in zip(v, n, strict=True))
    d = tuple(
        (c4 * c5 - s4 * s5) * i - (s4 * c5 + c4 * s5) * j
        for i, j in zip(v, n, strict=True)
    )
    a, b, c = lengths
    p = tuple(a * i + b * j + c * k for i, j, k in zip(x, f, d, strict=True))
    return p, d


def test_source_polynomial_and_axis_geometry():
    c = tuple(Fraction(x) for x in ("3/5", "-5/13", "4/5", "7/25", "15/17"))
    s = tuple(Fraction(x) for x in ("4/5", "12/13", "-3/5", "24/25", "8/17"))
    assert all(ci**2 + si**2 == 1 for ci, si in zip(c, s, strict=True))
    p_exact, d_exact = _polynomial_source(c, s, (Fraction(1), Fraction(1), Fraction(1, 2)))
    p, d = np.array(p_exact, dtype=float), np.array(d_exact, dtype=float)
    q = np.array([atan2(float(si), float(ci)) for si, ci in zip(s, c, strict=True)])
    pose = fk("C", LENGTHS, q)
    np.testing.assert_allclose(pose.position, p, atol=2e-15)
    np.testing.assert_allclose(pose.direction, d, atol=2e-15)
    np.testing.assert_allclose(pose.axes[3], pose.axes[4], atol=2e-15)
    assert np.linalg.norm(np.cross(pose.axes[3], pose.axis_points[4] - pose.axis_points[3])) == (
        pytest.approx(1., abs=2e-15)
    )
    skew_normal = np.cross(pose.axes[1], pose.axes[2])
    axis_offset = pose.axis_points[2] - pose.axis_points[1]
    assert abs(np.dot(axis_offset, skew_normal)) / np.linalg.norm(skew_normal) == (
        pytest.approx(1., abs=2e-15)
    )
    _assert_witness(LENGTHS, p, d)


def test_discriminating_control_is_partial_with_exact_negative_bound():
    t, d = _negative_fixture()
    h, dx, dy = Fraction(199, 200), Fraction(-112, 113), Fraction(15, 113)
    s2 = 1 - h**2
    remaining = h * dy * (1 - 2 * s2) - Fraction("0.03045")
    assert remaining > 0 and remaining**2 > s2 * dx**2
    assert np.dot(t, t) < 1.5**2
    assert direction(LENGTHS, t, d).feasible is False
    assert classify(LENGTHS, t).kind == "PARTIAL"
    _assert_witness(LENGTHS, t, t / np.linalg.norm(t))


@pytest.mark.parametrize("r", [0., .1, .3, .5])
def test_certificate_ball_includes_boundary(r):
    p = np.array([r, 0., 0.])
    assert classify(LENGTHS, p).kind == "FULL"
    for heading in ([1., 0., 0.], [-1., 0., 0.], [0., 1., 0.], [0., 0., 1.],
                    [4 / 5, 0., 3 / 5], [-3 / 5, 0., 4 / 5]):
        _assert_witness(LENGTHS, p, np.array(heading))


def test_axis_height_and_reachability_controls():
    r = np.linalg.norm(_negative_fixture()[0])
    assert classify(LENGTHS, [0., 0., r]).kind == "FULL"
    assert classify(LENGTHS, [0., 0., -r]).kind == "FULL"
    assert classify(LENGTHS, [1., 0., 0.]).kind == "UNKNOWN"
    assert classify(LENGTHS, [1.6, 0., 0.]).kind == "PARTIAL"
    assert classify(LENGTHS, [2.51, 0., 0.]).kind == "NONE"
    assert classify((2., .3, .1), [0., 0., 0.]).kind == "NONE"
    for p in ([0., 0., -1.5], [0., 0., 1.5]):
        _assert_witness(LENGTHS, np.array(p), np.array([0., 0., -1.]))
        _assert_witness(LENGTHS, np.array(p), np.array([1., 0., 0.]))


def test_wrist_zero_tangent_and_zero_terminal():
    result = _assert_witness(LENGTHS, np.array([.5, 0., 0.]), np.array([1., 0., 0.]))
    assert result.singular
    assert _assert_witness(LENGTHS, np.array([2.5, 0., 0.]), np.array([1., 0., 0.])).singular
    assert direction(LENGTHS, [2.500001, 0., 0.], [1., 0., 0.]).feasible is False
    assert direction((1., .8, .5), [.5, 0., 0.], [1., 0., 0.]).feasible is False
    _assert_witness((1., 1., 0.), np.array([0., 0., 0.]), np.array([0., 0., 1.]))


def test_angle_chart_tangency_seam_and_identically_zero():
    assert any(abs(cos(t) + 1) < 1e-15 for t in _root_angles((1., 1., 0., 0., 0.)))
    assert any(abs(t - pi / 2) < 1e-14 for t in _root_angles((1., 0., -1., 0., 0.)))
    assert _root_angles((0., 0., 0., 0., 0.))
    assert not _root_angles((1., 0., 0., 0., 0.))


def test_rotation_scale_and_source_generated_queries():
    rng = np.random.default_rng(20261212)
    for _ in range(150):
        lengths = tuple(rng.uniform(.25, 2., size=3))
        pose = fk("C", lengths, rng.uniform(-pi, pi, size=5))
        assert solve(lengths, pose.position, pose.direction) is not None
    p, d = _negative_fixture()
    rotation = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
    for scale in (1e-5, 1., 300.):
        lengths = tuple(scale * x for x in LENGTHS)
        assert classify(lengths, scale * rotation @ p).kind == "PARTIAL"
        assert direction(lengths, scale * rotation @ p, rotation @ d).feasible is False


def test_closed_cell_map_preserves_unclassified_volume():
    data = certified_map()
    assert data["budget"] == {"cells": 12408, "limit": 20000, "solves": 0}
    rows = data["rows"]
    assert len(rows) == 112 and all(len(row) == 56 for row in rows)
    assert rows == rows[::-1]
    assert set("".join(rows)) == set("FNPWU")
    assert 0 < Fraction(data["unknownVolumeOverPi"]) < Fraction(25013, 4000)
    assert all(rows[row][col] == "U" and len(codes) == 4 and set(codes) - {"U"}
               for row, col, codes in data["refinements"])
    assert rows[56][0] == "F"
    assert rows[0][-1] == "N"
