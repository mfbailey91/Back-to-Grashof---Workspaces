"""Independent physical POE checks of the offline B/D analytical modules."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.serial_chain import SerialRevoluteChain

LAB = Path(__file__).resolve().parents[1] / "docs" / "paper" / "interactive" / "pointing_lab"
X = [1.0, 0.0, 0.0]
Y = [0.0, 1.0, 0.0]
Z = [0.0, 0.0, 1.0]
B = [0.5, 1.0, 0.2]
D = [1.0, 0.8, 0.3]
EPS = 3e-11


def _query(queries):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute the offline analytical module")
    runner = """
const {PointingFamiliesB:B,PointingFamiliesD:D}=require(process.argv[1]);
const A=require(process.argv[2]);
const queries=JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const methods={B,D};
console.log(JSON.stringify(queries.map(([family,method,...args]) =>
    family==='A' ? A[method](...args) : methods[family][method](...args))));
"""
    output = subprocess.run(
        [node, "-e", runner, str(LAB / "families_bd.js"), str(LAB / "pointing_math.js")],
        input=json.dumps(queries),
        capture_output=True,
        check=True,
        text=True,
    )
    return json.loads(output.stdout)


def _chain(family, lengths):
    a, b, c = lengths
    origin = (0.0, 0.0, 0.0)
    elbow = (a, 0.0, 0.0)
    wrist = (a + b, 0.0, 0.0)
    y, z = tuple(Y), tuple(Z)
    if family == "B":
        axes = [(origin, z), (elbow, z), (elbow, y), (wrist, z), (wrist, y)]
    else:
        axes = [(origin, z), (origin, y), (origin, z), (elbow, y), (wrist, y)]
    return SerialRevoluteChain(
        home_axes=tuple(AxisLine(anchor, axis) for anchor, axis in axes),
        p0=(a + b + c, 0.0, 0.0),
        d0=tuple(X),
        R0=(tuple(X), tuple(Y), tuple(Z)),
    )


def _assert_pose(family, lengths, p, d, result):
    assert result["feasible"] is True
    assert len(result["q"]) == 5
    assert np.isfinite(result["q"]).all()
    state = _chain(family, lengths).evaluate(tuple(result["q"]))
    np.testing.assert_allclose(state.p, p, atol=EPS * max(lengths), rtol=0)
    np.testing.assert_allclose(state.d, d, atol=EPS, rtol=0)
    return state


def test_b_analytic_meridional_controls():
    # Same radii in rows zero and two, different height and different class.
    controls = [
        ([0.8, 0.0, 0.0], "FULL", 0.1, False),
        ([1.4, 0.0, 0.0], "PARTIAL", -0.1, False),
        ([0.0, 0.0, 0.8], "PARTIAL", None, False),
        ([0.7, 0.0, 0.0], "FULL", 0.0, True),  # far-circle contact
        ([1.3, 0.0, 0.0], "FULL", 0.0, True),  # near-circle contact
        ([1.7, 0.0, 0.0], "PARTIAL", -0.4, True),  # reachable by a singleton heading
        ([1.71, 0.0, 0.0], "NONE", -0.41, False),
        ([0.0, 0.0, 0.0], "NONE", None, False),  # interior of toroidal hole
    ]
    answers = _query([["B", "classify", B, p] for p, *_ in controls])
    for result, (_, kind, margin, contact) in zip(answers, controls, strict=True):
        assert result["kind"] == kind
        assert result["method"] == "EXACT_IMPLICIT"
        assert result["contact"] is contact
        if margin is not None:
            assert result["margin"] == pytest.approx(margin, abs=2e-15)

    p = [1.4, 0.0, 0.0]
    available, blocked, witness, missing = _query(
        [
            ["B", "direction", B, p, X],
            ["B", "direction", B, p, [-1.0, 0.0, 0.0]],
            ["B", "witness", B, p],
            ["B", "missingHeading", B, p],
        ]
    )
    _assert_pose("B", B, p, X, available)
    _assert_pose("B", B, p, witness["d"], witness)
    assert blocked["feasible"] is False and blocked["q"] is None
    # Independent nearest-shoulder calculation on the returned direction.
    wx, wy, wz = np.asarray(p) - B[2] * np.asarray(missing)
    assert np.hypot(np.hypot(wx, wy) - B[0], wz) > B[1]


def test_b_degeneracies_and_units():
    zero_tool = [0.5, 1.0, 0.0]
    axial = [0.0, 0.0, np.sqrt(3) / 2]
    offset = [0.78, 0.0, 0.35]
    rotations = [offset, [0.0, 0.78, 0.35], [0.0, 0.78, -0.35]]
    answers = _query(
        [
            ["B", "classify", zero_tool, axial],
            ["B", "direction", zero_tool, axial, Y],
            *[["B", "classify", B, p] for p in rotations],
            ["B", "classify", [100 * x for x in B], [100 * x for x in offset]],
            # Objective center at (a,0) equals a boundary circle center, so
            # that circle contributes a constant-distance arc to the cap.
            ["B", "classify", [0.5, 0.4, 0.2], [0.5, 0.0, 0.0]],
        ]
    )
    axial_result, axial_pose, along_x, along_y, flipped, shifted_scale, coincident = answers
    assert axial_result["kind"] == "FULL" and axial_result["contact"]
    assert axial_pose["singular"] and axial_pose["contact"]
    _assert_pose("B", zero_tool, axial, Y, axial_pose)
    assert along_x == along_y == flipped
    assert shifted_scale["kind"] == along_x["kind"]
    assert shifted_scale["margin"] == pytest.approx(100 * along_x["margin"])
    assert coincident["kind"] == "FULL"


def test_d_radial_cases_and_family_a_cross_check():
    intervals, empty, equality, shell, inner_none = _query(
        [
            ["D", "intervals", D],
            ["D", "intervals", [1.0, 0.8, 2.0]],
            ["D", "intervals", [1.5, 0.75, 0.75]],
            ["D", "intervals", [1.0, 0.8, 0.0]],
            ["D", "classify", [1.0, 0.8, 0.0], [0, 0, 0]],
        ]
    )
    np.testing.assert_allclose(intervals["full"], [[0.0, 0.1], [0.5, 1.5]], rtol=0, atol=1e-15)
    np.testing.assert_allclose(intervals["reachable"], [[0.0, 2.1]], rtol=0, atol=1e-15)
    assert empty["full"] == []
    assert equality["full"] == [[0.0, 0.0], [1.5, 1.5]]
    np.testing.assert_allclose(shell["full"], [[0.2, 1.8]], rtol=0, atol=1e-15)
    assert inner_none["kind"] == "NONE"
    scaled = [3 * x for x in D]
    queries = [
        (lengths, [0, 0.6 * r, 0.8 * r])
        for lengths in [D, [0.9, 0.9, 0.4], [1.5, 0.75, 0.75], scaled, [1.0, 0.8, 0.0]]
        for r in [0.0, 0.1, 0.3, 0.5, 0.83, 1.5, 1.8, 2.1, 3.2]
    ]
    pairs = _query(
        [
            command
            for lengths, p in queries
            for command in [["D", "classify", lengths, p], ["A", "radialCoverage", *lengths, p]]
        ]
    )
    for d, a in zip(pairs[::2], pairs[1::2], strict=True):
        assert d["kind"] == a.upper()
    witness, missing, folded, pole_plus, pole_minus = _query(
        [
            ["D", "witness", D, [0.3, 0.0, 0.0]],
            ["D", "missingHeading", D, [0.3, 0.0, 0.0]],
            ["D", "direction", [1.0, 1.0, 0.5], [0.5, 0.0, 0.0], X],
            ["D", "direction", [1.0, 1.0, 0.0], [1.0, 0.0, 1.0], [0.0, 0.0, -1.0]],
            ["D", "direction", [1.0, 1.0, 0.0], [1.0, 0.0, -1.0], Z],
        ]
    )
    _assert_pose("D", D, [0.3, 0.0, 0.0], witness["d"], witness)
    assert missing == X  # wrist at the origin violates the strict inner radius
    _assert_pose("D", [1.0, 1.0, 0.5], [0.5, 0.0, 0.0], X, folded)
    assert folded["contact"] and folded["singular"]
    for pole, p, d, pitch in [
        (pole_plus, [1.0, 0.0, 1.0], [0.0, 0.0, -1.0], 0.0),
        (pole_minus, [1.0, 0.0, -1.0], Z, np.pi),
    ]:
        _assert_pose("D", [1.0, 1.0, 0.0], p, d, pole)
        assert pole["q"][1] == pytest.approx(pitch)
        assert pole["singular"] and not pole["contact"]


@pytest.mark.parametrize(("family", "lengths"), [("B", B), ("D", D)])
def test_ik_reproduces_independently_realized_source_poses(family, lengths):
    rng = np.random.default_rng(20261212)
    chain = _chain(family, lengths)
    forward = [chain.evaluate(q) for q in rng.uniform(-np.pi, np.pi, (40, 5))]
    answers = _query(
        [[family, "direction", lengths, state.p.tolist(), state.d.tolist()] for state in forward]
    )
    for pose, source in zip(answers, forward, strict=True):
        reconstructed = _assert_pose(family, lengths, source.p, source.d, pose)
        if family == "B":
            base, shoulder, shoulder_b, wrist, wrist_b = reconstructed.axes
            np.testing.assert_allclose(base.w, shoulder.w, atol=EPS, rtol=0)
            assert np.linalg.norm(np.asarray(shoulder.r) - base.r) == pytest.approx(lengths[0])
            np.testing.assert_allclose(shoulder.r, shoulder_b.r, atol=EPS, rtol=0)
            np.testing.assert_allclose(wrist.r, wrist_b.r, atol=EPS, rtol=0)
        else:
            joints = reconstructed.axes
            assert all(joint.r == (0.0, 0.0, 0.0) for joint in joints[:3])
            np.testing.assert_allclose(joints[3].w, joints[4].w, atol=EPS, rtol=0)
            assert np.linalg.norm(np.asarray(joints[3].r) - joints[4].r) == pytest.approx(lengths[1])
