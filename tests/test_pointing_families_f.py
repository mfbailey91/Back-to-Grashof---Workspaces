"""Independent physical and scalar validation for the specified Family F arm."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.source import fk, query, task_jacobian
from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.serial_chain import SerialRevoluteChain

LAB = Path(__file__).resolve().parents[1] / "docs" / "paper" / "interactive" / "pointing_lab"
X = (1.0, 0.0, 0.0)
Y = (0.0, 1.0, 0.0)
Z = (0.0, 0.0, 1.0)
O = (0.0, 0.0, 0.0)
BF = (0.5, 1.0, 0.2)
POSE_TOL = 3e-11


def _evaluate(commands):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute the offline analytical module")
    runner = """
const lab = process.argv[1];
require(lab+"/families_source.js");
require(lab+"/families_bd.js");
require(lab+"/families_f.js");
const input=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const modules={B:PointingFamiliesB,F:PointingFamiliesF,source:PointingFamiliesSource};
console.log(JSON.stringify(input.map(([id,action,...args])=>modules[id][action](...args))));
"""
    result = subprocess.run(
        [node, "-e", runner, str(LAB)],
        input=json.dumps(commands),
        capture_output=True,
        check=True,
        text=True,
    )
    return json.loads(result.stdout)


def _chain(lengths):
    a, b, c = lengths
    shoulder, wrist = (a, 0.0, 0.0), (a + b, 0.0, 0.0)
    return SerialRevoluteChain(
        home_axes=(
            AxisLine(O, Z),
            AxisLine(shoulder, Z),
            AxisLine(shoulder, Y),
            AxisLine(shoulder, X),
            AxisLine(wrist, Y),
        ),
        p0=(a + b + c, 0.0, 0.0),
        d0=X,
        R0=(X, Y, Z),
    )


def _pose(lengths, target, d, q):
    assert len(q) == 5 and np.isfinite(q).all()
    result = _chain(lengths).evaluate(tuple(q))
    np.testing.assert_allclose(result.p, target, atol=POSE_TOL * max(lengths), rtol=0)
    np.testing.assert_allclose(result.d, d, atol=POSE_TOL, rtol=0)
    return result


@pytest.mark.parametrize(
    ("target", "kind", "full_margin", "contact"),
    [
        pytest.param((0.8, 0.0, 0.0), "FULL", 0.1, False, id="BF-full"),
        pytest.param((1.4, 0.0, 0.0), "PARTIAL", -0.1, False, id="BF-partial"),
        pytest.param((0.0, 0.0, 0.8), "PARTIAL", None, False, id="BF-same-radius-axial"),
        pytest.param((0.7, 0.0, 0.0), "FULL", 0.0, True, id="BF-inner-full-contact"),
        pytest.param((1.3, 0.0, 0.0), "FULL", 0.0, True, id="BF-outer-full-contact"),
        pytest.param((1.7, 0.0, 0.0), "PARTIAL", -0.4, True, id="BF-reach-contact"),
        pytest.param((1.71, 0.0, 0.0), "NONE", -0.41, False, id="BF-none"),
        pytest.param(O, "NONE", None, False, id="BF-orbital-hole"),
    ],
)
def test_f_analytic_expected_workspace_controls(target, kind, full_margin, contact):
    # For the equatorial targets in [.7, 1.3], fix the closest and opposite
    # shoulder centers. Triangle bounds give near <= |r-a|+c and
    # far >= r+a-c for all d. The corresponding radial direction attains
    # each bound, so the two FULL contacts and strict margins are analytic.
    # The outer NONE is beyond a+b+c and the origin NONE has a+c < b.
    f, b = _evaluate([[family, "classify", BF, target] for family in ("F", "B")])
    assert f["kind"] == kind
    assert f["contact"] is contact
    assert f["method"] == "EXACT_IMPLICIT"
    if full_margin is not None:
        assert f["margin"] == pytest.approx(full_margin, abs=2e-15)
    assert f == b  # Agreement checks the shared decision path, not an independent oracle.


def test_f_axial_meridional_extrema_against_independent_half_circle_geometry():
    a, b, c = BF
    heights = [-1.1, -0.63, 0.0, 0.22, 0.6, 0.8, 1.1]
    results = _evaluate([["F", "classify", BF, (0.0, 0.0, z)] for z in heights])
    for z, result in zip(heights, results, strict=True):
        # The meridional wrist locus is a half circle centered on (0,z).
        # For the center on its right the nearest point is radial; the
        # farthest is an axial endpoint. Reflection switches the roles
        # for the center on its left.
        separation = np.hypot(a, z)
        distances = (
            abs(separation - c),
            np.hypot(a, abs(z) + c),
            np.hypot(a, abs(abs(z) - c)),
            separation + c,
        )
        min_near, max_near, min_far, max_far = distances
        assert result["margin"] == pytest.approx(min(b - max_near, min_far - b))
        assert result["reachMargin"] == pytest.approx(min(b - min_near, max_far - b))


def test_f_partial_has_actual_f_witness_and_missing_heading():
    target = (1.4, 0.0, 0.0)
    result, blocked, witness, missing, b = _evaluate(
        [
            ["F", "direction", BF, target, X],
            ["F", "direction", BF, target, [-x for x in X]],
            ["F", "witness", BF, target],
            ["F", "missingHeading", BF, target],
            ["B", "direction", BF, target, X],
        ]
    )
    assert result["feasible"] and result["q"] != b["q"]
    assert not blocked["feasible"] and blocked["q"] is None
    _pose(BF, target, X, result["q"])
    _pose(BF, target, witness["d"], witness["q"])
    wx, wy, wz = np.asarray(target) - BF[2] * np.asarray(missing)
    assert np.hypot(np.hypot(wx, wy) - BF[0], wz) > BF[1]


def test_f_base_branches_and_alternate_zyx_representatives():
    a, b, c = BF
    target, d = (0.8, 0.0, 0.0), (0.2, 0.3, np.sqrt(0.87))
    [answer] = _evaluate([["F", "direction", BF, target, d]])
    assert answer["feasible"] and not answer["baseFree"]
    left, right = answer["assemblies"]
    wrist = np.asarray(target) - c * np.asarray(d)
    azimuth = np.arctan2(wrist[1], wrist[0])
    assert left["q"][0] + right["q"][0] == pytest.approx(2 * azimuth)
    assert left["q"][0] - right["q"][0] > 0.1
    for branch in (left, right):
        q = branch["q"]
        shoulder = np.asarray([a * np.cos(q[0]), a * np.sin(q[0]), 0.0])
        assert np.linalg.norm(wrist - shoulder) == pytest.approx(b)
        first = _pose(BF, target, d, q)
        alternate = _pose(BF, target, d, branch["alternateEuler"])
        np.testing.assert_allclose(first.R, alternate.R, atol=POSE_TOL, rtol=0)
        # The three moving axes are a physical spherical cluster.
        np.testing.assert_allclose(first.axes[1].r, shoulder, atol=POSE_TOL, rtol=0)
        np.testing.assert_allclose(first.axes[2].r, shoulder, atol=POSE_TOL, rtol=0)
        np.testing.assert_allclose(first.axes[3].r, shoulder, atol=POSE_TOL, rtol=0)
        np.testing.assert_allclose(first.axes[4].r, wrist, atol=POSE_TOL, rtol=0)
        np.testing.assert_allclose(first.axes[0].w, first.axes[1].w, atol=POSE_TOL, rtol=0)
        assert abs(np.dot(first.axes[4].w, d)) < POSE_TOL


@pytest.mark.parametrize("sign", [-1, 1])
def test_f_base_circle_tangent_with_physical_zyx_gimbal(sign):
    # Wrist directly above/below the only admissible shoulder, with a
    # transverse requested direction. The elbow's x-column is vertical.
    lengths = (0.5, 1.0, 0.125)
    target = (0.5, 0.125, float(sign))
    [answer] = _evaluate([["F", "direction", lengths, target, Y]])
    assert answer["zyxGimbal"] and answer["singular"] and answer["contact"]
    assert len(answer["assemblies"]) == 1
    [branch] = answer["assemblies"]
    initial = _pose(lengths, target, Y, branch["q"])
    assert np.linalg.matrix_rank(np.array([ax.w for ax in initial.axes[1:4]]), tol=1e-10) == 2
    gauge = branch["gauge"]
    assert gauge["pitchSign"] == -sign
    for roll in (0.4, -1.25, 2.4):
        q = branch["q"][:]
        q[1] = gauge["yawMinusSignedRoll"] + gauge["pitchSign"] * roll
        q[3] = roll
        equivalent = _pose(lengths, target, Y, q)
        np.testing.assert_allclose(initial.R, equivalent.R, atol=POSE_TOL, rtol=0)


def test_f_axial_and_collinear_witnesses_on_degenerate_distance_slices():
    lengths = (0.5, 1.0, 0.0)
    axial = (0.0, 0.0, np.sqrt(0.75))
    near_axis = (1e-10, 0.0, axial[2])
    extended = (1.75, 0.0, 0.0)
    opposite_shoulder = (0.75, 0.0, 0.0)
    straight = (0.5, 1.0, 0.25)
    axis, close, near_tangent, far_tangent = _evaluate(
        [
            ["F", "direction", lengths, axial, Y],
            ["F", "direction", lengths, near_axis, Y],
            ["F", "direction", straight, extended, X],
            ["F", "direction", straight, opposite_shoulder, X],
        ]
    )
    assert axis["baseFree"] and axis["contact"]
    _pose(lengths, axial, Y, axis["q"])
    assert not close["baseFree"]
    for branch in close["assemblies"]:
        _pose(lengths, near_axis, Y, branch["q"])
    for tangent, target, base in ((near_tangent, extended, 0), (far_tangent, opposite_shoulder, np.pi)):
        assert tangent["contact"] and len(tangent["assemblies"]) == 1
        assert tangent["assemblies"][0]["collinear"]
        assert tangent["q"][0] == pytest.approx(base, abs=1e-8)
        _pose(straight, target, X, tangent["q"])


@pytest.mark.parametrize(
    ("lengths", "target", "kind"),
    [
        pytest.param((0.0, 1.0, 1.0), O, "FULL", id="F0-full-at-origin"),
        pytest.param((0.0, 1.0, 1.0), X, "PARTIAL", id="F0-partial"),
        pytest.param((0.0, 1.0, 1.0), (2.0, 0.0, 0.0), "PARTIAL", id="F0-tangent"),
        pytest.param((0.0, 1.0, 0.0), X, "FULL", id="F0C0-full-on-sphere"),
        pytest.param((0.0, 1.0, 1.0), (3.0, 0.0, 0.0), "NONE", id="F0-unreachable"),
    ],
)
def test_f_zero_base_offset_is_a_separate_analytic_control(lengths, target, kind):
    result, witness, missing = _evaluate(
        [["F", method, lengths, target] for method in ("classify", "witness", "missingHeading")]
    )
    assert result["kind"] == kind and result["method"] == "ANALYTICAL_CLOSED_FORM"
    if kind == "NONE":
        assert witness is None and missing is not None
        return
    assert witness["baseFree"]
    _pose(lengths, target, witness["d"], witness["q"])
    if kind == "FULL":
        assert missing is None
        for d in (X, Y, Z):
            [answer] = _evaluate([["F", "direction", lengths, target, d]])
            _pose(lengths, target, d, answer["q"])
    else:
        assert missing is not None
        assert np.linalg.norm(np.asarray(target) - lengths[2] * np.asarray(missing)) != lengths[1]


def test_f_units_signed_descriptor_and_azimuth_covariance():
    target, direction = (0.8, 0.0, -0.21), (0.2, 0.3, np.sqrt(0.87))
    beta = 0.51
    rotation = np.array(
        [[np.cos(beta), -np.sin(beta), 0], [np.sin(beta), np.cos(beta), 0], [0, 0, 1]]
    )
    commands, queries = [], []
    for factor, frame in ((1e-6, np.eye(3)), (1, rotation), (1e6, np.eye(3))):
        lengths = tuple(x * factor for x in BF)
        p = (factor * (frame @ target)).tolist()
        d = (frame @ direction).tolist()
        queries.append((lengths, p, d, factor))
        commands.extend(
            [["F", "classify", lengths, p], ["F", "direction", lengths, p, d],
             ["source", "query", "F", lengths, p]]
        )
    answers = _evaluate(commands)
    for i, (lengths, p, d, factor) in enumerate(queries):
        classify, pose, descriptor = answers[3 * i:3 * i + 3]
        assert classify["kind"] == answers[0]["kind"]
        assert classify["margin"] / factor == pytest.approx(answers[0]["margin"] / 1e-6)
        _pose(lengths, p, d, pose["q"])
        native = query("F", lengths, p)
        assert native.meridional and len(native.coordinates) == 5
        assert native.coordinates[-1] < 0 and native.axis_signature == tuple("zzyxy")
        np.testing.assert_allclose(native.coordinates, descriptor["values"], atol=POSE_TOL)
        np.testing.assert_allclose(
            np.asarray(native.coordinates) * native.scale,
            [*lengths, np.hypot(*p[:2]), p[2]],
            atol=POSE_TOL * factor,
        )


def test_f_lifts_independent_poses_and_matches_independent_fk_and_task_jacobian():
    lengths = BF
    chain = _chain(lengths)
    rng = np.random.default_rng(20261212)
    configs = rng.uniform(-np.pi, np.pi, (64, 5))
    states = [chain.evaluate(q) for q in configs]
    results = _evaluate(
        [
            command
            for q, state in zip(configs, states, strict=True)
            for command in (
                ["F", "direction", lengths, state.p.tolist(), state.d.tolist()],
                ["source", "fk", "F", lengths, q.tolist()],
            )
        ]
    )
    for i, (q, state) in enumerate(zip(configs, states, strict=True)):
        answer, browser = results[2 * i:2 * i + 2]
        assert answer["feasible"]
        _pose(lengths, state.p, state.d, answer["q"])
        np.testing.assert_allclose(browser["position"], state.p, atol=POSE_TOL, rtol=0)
        np.testing.assert_allclose(browser["rotation"], state.R, atol=POSE_TOL, rtol=0)
        native = fk("F", lengths, q)
        np.testing.assert_allclose(native.position, state.p, atol=POSE_TOL, rtol=0)
        np.testing.assert_allclose(native.direction, state.d, atol=POSE_TOL, rtol=0)
        if i >= 12:
            continue
        # Difference the independent space-frame POE path, not the native
        # FK whose position-plus-direction Jacobian is tested.
        h = 1e-5
        samples = [(chain.evaluate(q + dq), chain.evaluate(q - dq)) for dq in h * np.eye(5)]
        expected = np.column_stack(
            [np.r_[plus.p - minus.p, plus.d - minus.d] / (2 * h) for plus, minus in samples]
        )
        np.testing.assert_allclose(task_jacobian(native), expected, atol=1e-9, rtol=0)
