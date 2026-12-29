from math import radians, sin

import numpy as np
import pytest

from grashof_workspace.pointing_families.lwr06k import screws


def test_home_uses_the_lines_drawn_in_figure_b2():
    result = screws.forward(np.zeros(7))
    np.testing.assert_array_equal(result.tip, [0, 0, 908])
    np.testing.assert_array_equal(result.rotation, np.eye(3))
    np.testing.assert_array_equal(result.direction, [0, 0, 1])
    np.testing.assert_array_equal(result.joint_axes, [
        [0, 0, 1], [0, -1, 0], [0, 0, 1], [0, 1, 0], [0, 0, 1], [0, -1, 0], [0, 0, 1]])
    np.testing.assert_array_equal(result.joint_origins, [
        [0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 400], [0, 0, 400], [0, 0, 790], [0, 0, 790]])


@pytest.mark.parametrize(
    ("q", "tip", "axis"),
    [
        ([0, 90, 0, 0, 0, 0, 0], [-908, 0, 0], [-1, 0, 0]),
        ([0, 0, 0, 90, 0, 0, 0], [508, 0, 400], [1, 0, 0]),
        ([0, 0, 0, 0, 0, 90, 0], [-118, 0, 790], [-1, 0, 0]),
        ([90, 90, 0, 90, 0, 90, 0], [0, -518, 390], [0, -1, 0]),
    ],
)
def test_physical_quarter_turn_controls(q, tip, axis):
    result = screws.forward(q)
    np.testing.assert_allclose(result.tip, tip, atol=1e-12, rtol=0)
    np.testing.assert_allclose(result.direction, axis, atol=1e-13, rtol=0)


def test_marked_axis_negative_controls_separate_tip_and_direction():
    low = [-38, 64, 19, -84, 33, 46, -170]
    high = [*low[:-1], 170]
    inline, rolled = screws.forward(low), screws.forward(high)
    np.testing.assert_allclose(inline.tip, rolled.tip, atol=1e-12, rtol=0)
    np.testing.assert_allclose(inline.direction, rolled.direction, atol=1e-13, rtol=0)
    assert np.linalg.norm(inline.rotation - rolled.rotation) > .4
    np.testing.assert_allclose(inline.jacobian()[:, -1], 0, atol=1e-12, rtol=0)
    lateral, lateral_rolled = [screws.forward(q, lateral_mm=4) for q in (low, high)]
    tilt, tilt_rolled = [screws.forward(q, tilt_deg=17) for q in (low, high)]
    assert np.linalg.norm(lateral.tip - lateral_rolled.tip) > 1
    assert np.linalg.norm(tilt.direction - tilt_rolled.direction) > .07
    np.testing.assert_allclose(lateral.direction, lateral_rolled.direction, atol=1e-13, rtol=0)
    np.testing.assert_allclose(tilt.tip, tilt_rolled.tip, atol=1e-12, rtol=0)
    assert np.linalg.norm(lateral.position_jacobian[:, -1]) == pytest.approx(4)
    assert np.linalg.norm(tilt.direction_jacobian[:, -1]) == pytest.approx(sin(radians(17)))


def test_moved_base_and_analytical_jacobian_replay():
    q = np.array([93, -37, 45, 118, -102, 84, -140], dtype=float)
    base = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], dtype=float)
    shift = np.array([135, -25, 600], dtype=float)
    parameters = {"lateral_mm": 3, "tool_mm": 61, "tilt_deg": -11}
    original = screws.forward(q, **parameters)
    moved = screws.forward(q, base_rotation=base, base_translation=shift, **parameters)
    np.testing.assert_allclose(moved.tip, base @ original.tip + shift, atol=1e-12, rtol=0)
    np.testing.assert_allclose(moved.direction, base @ original.direction, atol=1e-13, rtol=0)
    np.testing.assert_allclose(moved.rotation, base @ original.rotation, atol=1e-13, rtol=0)
    np.testing.assert_allclose(moved.joint_axes, original.joint_axes @ base.T, atol=1e-13, rtol=0)
    np.testing.assert_allclose(moved.joint_origins, original.joint_origins @ base.T + shift, atol=1e-12, rtol=0)
    eps = 1e-5
    for i in range(7):
        perturbation = np.rad2deg(eps) * np.eye(7)[i]
        plus = screws.forward(q+perturbation, base_rotation=base, base_translation=shift, **parameters)
        minus = screws.forward(q-perturbation, base_rotation=base, base_translation=shift, **parameters)
        np.testing.assert_allclose((plus.tip-minus.tip)/(2*eps), moved.position_jacobian[:, i], atol=5e-8, rtol=0)
        np.testing.assert_allclose((plus.direction-minus.direction)/(2*eps), moved.direction_jacobian[:, i],
                                   atol=5e-10, rtol=0)


def test_axial_joint_lines_admit_both_representative_centers():
    result = screws.forward([77, -60, 93, -110, 28, -99, 51])
    shoulder, elbow, wrist = result.joint_origins[[0, 3, 5]]
    np.testing.assert_allclose(elbow-shoulder, 400*result.joint_axes[2], atol=1e-12, rtol=0)
    np.testing.assert_allclose(wrist-elbow, 390*result.joint_axes[4], atol=1e-12, rtol=0)
    np.testing.assert_allclose(result.tip-wrist, 118*result.joint_axes[6], atol=1e-12, rtol=0)
    assert abs(result.joint_axes[2] @ result.joint_axes[3]) < 1e-12
    assert abs(result.joint_axes[3] @ result.joint_axes[4]) < 1e-12


@pytest.mark.parametrize(
    ("q", "base", "message"),
    [
        ([0] * 6, np.eye(3), "seven finite joint angles"),
        ([0, 0, 0, 0, 0, 0, np.nan], np.eye(3), "seven finite joint angles"),
        ([0] * 7, np.diag([1, -1, 1]), "proper orthonormal rotation"),
        ([0] * 7, np.diag([1, 2, 1]), "proper orthonormal rotation"),
    ],
)
def test_invalid_physical_frames_do_not_silently_change_axes(q, base, message):
    with pytest.raises(ValueError, match=message):
        screws.forward(q, base_rotation=base)
