"""Independent constructed IK and six-stop checks for the signed reach guard."""

from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g3.reach import YES, Bound, Chart


@pytest.mark.parametrize("abc", [("8/5", "6/5", "1/5"), ("31/20", "7/5", "1/20")])
def test_both_signed_endpoints_by_explicit_ik(abc):
    chart = Chart.bind(make_profile(abc, CLASSES["narrow"]))
    assert chart.shell_exact
    a, b, c = [float(Q(t)) for t in abc]
    rng = np.random.default_rng(319247)
    tips = rng.uniform(-1.56, 1.56, (3, 300000))
    tips[:, :10000] = rng.uniform(-1.56, 1.56, (3, 10000))
    tips[:2, :10000] = 0
    grades = chart.classify([Bound(v, v) for v in tips])
    x, y, z = tips[:, grades == YES]
    rad = np.pi / 180

    # Clamp an unoriented vertical plane to the allowed bearing interval.
    az = np.arctan2(y, x)
    turn = np.where(az > np.pi / 2, az - np.pi, np.where(az < -np.pi / 2, az + np.pi, az))
    yaw = turn.clip(-13 * rad, 13 * rad)
    u = x * np.cos(yaw) + y * np.sin(yaw)
    v = -x * np.sin(yaw) + y * np.cos(yaw)
    D = np.sqrt(c * c - v * v)
    rho = np.hypot(u, z)
    beta = np.arctan2(-z, u)
    M = np.sqrt(a * a + b * b - a * b)
    s = np.where(rho + D <= M, rho + D, rho - D)
    expected = (36217, 26208) if a == 1.6 else (31345, 5168)
    assert (np.count_nonzero(s > rho), np.count_nonzero(s < rho)) == expected
    dx, dy, dz = (u - s * np.cos(beta)) / c, v / c, (z + s * np.sin(beta)) / c
    valid = np.zeros(len(s), dtype=bool)
    for sign in (-1, 1):
        elbow = sign * np.arccos((s * s - a * a - b * b) / (2 * a * b))
        shoulder = beta - np.arctan2(b * np.sin(elbow), a + b * np.cos(elbow))
        shoulder = (shoulder + np.pi) % (2 * np.pi) - np.pi
        phi = shoulder + elbow
        fx = np.cos(phi) * dx - np.sin(phi) * dz
        fz = np.sin(phi) * dx + np.cos(phi) * dz
        assert np.min(fx) > -(np.cos(15 * rad) ** 2)
        if a == 1.6:
            assert np.max(fx) > np.cos(15 * rad) ** 2
        for branch in (-1, 1):
            swivel = np.arctan2(branch * dy, branch * fx)
            bend = np.arctan2(-fz, branch * np.hypot(fx, dy))
            # Coaxial roll zero is legal. Test each remaining stop explicitly.
            ok = (
                (abs(yaw) <= 13 * rad)
                & (abs(shoulder) <= 170 * rad)
                & (abs(elbow) <= 175 * rad)
                & (abs(elbow) >= 120 * rad)
                & (abs(swivel) <= 165 * rad)
                & (abs(bend) <= 165 * rad)
            )
            X = np.cos(swivel) * np.cos(bend)
            Y = np.sin(swivel) * np.cos(bend)
            Z = -np.sin(bend)
            axis_u = np.cos(phi) * X + np.sin(phi) * Z
            axis_z = -np.sin(phi) * X + np.cos(phi) * Z
            U = a * np.cos(shoulder) + b * np.cos(phi) + c * axis_u
            V = c * Y
            zz = -a * np.sin(shoulder) - b * np.sin(phi) + c * axis_z
            xx = np.cos(yaw) * U - np.sin(yaw) * V
            yy = np.sin(yaw) * U + np.cos(yaw) * V
            error = np.sqrt((xx - x) ** 2 + (yy - y) ** 2 + (zz - z) ** 2)
            assert np.max(error) < 3e-14
            valid |= ok
    assert valid.all()
