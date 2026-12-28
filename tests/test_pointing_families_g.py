"""Independent POE, rank, and exact fixture checks of the offline axial RRS arm."""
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
ORIGIN = (0., 0., 0.)
X, Y, Z = (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)
REGULAR = (1., .6, .3)
REGULAR_P, REGULAR_D = (1.7, .2, .2), (1/3, 2/3, 2/3)
TOL = 2e-12


def evaluate(commands):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to exercise the production offline oracle")
    runner = """
const lab=process.argv[1];
require(lab+"/families_source.js");
require(lab+"/families_g.js");
const input=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
console.log(JSON.stringify(input.map(([method,...args])=>PointingFamiliesG[method](...args))));
"""
    output = subprocess.run(
        [node, "-e", runner, str(LAB)],
        input=json.dumps(commands), capture_output=True, check=True, text=True,
    )
    return json.loads(output.stdout)


def independent_chain(lengths):
    a, b, c = lengths
    elbow, wrist = (a, 0., 0.), (a+b, 0., 0.)
    return SerialRevoluteChain(
        home_axes=(AxisLine(ORIGIN, Z), AxisLine(elbow, Y), AxisLine(wrist, Z),
                   AxisLine(wrist, Y), AxisLine(wrist, Z)),
        p0=(a+b+c, 0., 0.), d0=X, R0=(X, Y, Z),
    )


def verify_pose(lengths, position, direction, angles):
    assert len(angles) == 5 and np.isfinite(angles).all()
    pose = independent_chain(lengths).evaluate(tuple(angles))
    np.testing.assert_allclose(pose.p, position, atol=TOL*max(lengths), rtol=0)
    np.testing.assert_allclose(pose.d, direction, atol=TOL, rtol=0)
    return pose


@pytest.mark.parametrize(
    ("lengths", "p", "class_name", "workspace_kind"),
    [
        pytest.param(REGULAR, REGULAR_P, "PARTIAL", "empty", id="G-REGULAR"),
        pytest.param(REGULAR, (3., 0., 0.), "NONE", "empty", id="G-EMPTY"),
        pytest.param(REGULAR, (1.9, 0., 0.), "PARTIAL", "empty", id="outer-tangency"),
        pytest.param(REGULAR, (1.901, 0., 0.), "NONE", "empty", id="exterior"),
        pytest.param((0., 1., 1.), ORIGIN, "FULL", "singleton", id="G-SINGLETON"),
        pytest.param((0., 1., 1.), X, "PARTIAL", "singleton", id="G-SINGLETON-off-center"),
        pytest.param((0., 1., .9), ORIGIN, "NONE", "empty", id="coincident-different-radii"),
        pytest.param((1., .6, 0.), (1.6, 0., 0.), "FULL", "surface", id="G-ZERO-TOOL"),
        pytest.param((1., .6, 0.), (1.5, 0., 0.), "NONE", "surface", id="G-ZERO-TOOL-interior"),
        pytest.param((1., 1., 0.), ORIGIN, "FULL", "surface", id="horn-return"),
        pytest.param((.4, 1., 0.), (0., 0., .9165), "NONE", "surface", id="off-spindle"),
        pytest.param((.75, 1.25, 0.), (0., 0., 1.), "FULL", "surface", id="spindle-axis"),
        pytest.param((.4, 1., .2), (.8, 0., 0.), "PARTIAL", "empty", id="spindle-tangent"),
    ],
)
def test_workspace_and_verified_representatives(lengths, p, class_name, workspace_kind):
    result, workspace, pose, missing = evaluate(
        [["classify", lengths, p], ["fullWorkspace", lengths],
         ["witness", lengths, p], ["missingHeading", lengths, p]]
    )
    assert result["kind"] == class_name
    assert result["strictMargin"] is None
    assert workspace["kind"] == workspace_kind
    assert workspace["dimension"] == {"empty": None, "singleton": 0, "surface": 2}[workspace_kind]
    if class_name == "NONE":
        assert pose is None and result["reachMargin"] <= 0
    else:
        verify_pose(lengths, p, pose["d"], pose["q"])
        assert result["reachMargin"] >= 0
        if class_name == "FULL":
            assert missing is None and pose["positionRank"] <= 2
        else:
            assert missing is not None


def test_negative_signed_radius_retained_and_regular_negative_control():
    lengths, p = (.4, 1., .2), (.8, 0., 0.)
    hit, good, bad = evaluate([["direction", lengths, p, X],
                               ["direction", REGULAR, REGULAR_P, REGULAR_D],
                               ["direction", REGULAR, REGULAR_P, [-1., 0., 0.]]])
    assert hit["feasible"] and hit["signedRadius"] == pytest.approx(-.6)
    assert np.cos(hit["q"][0]) == pytest.approx(-1.)
    verify_pose(lengths, p, X, hit["q"])
    pose = verify_pose(REGULAR, REGULAR_P, REGULAR_D, good["q"])
    np.testing.assert_allclose(pose.axes[1].r, X, atol=TOL, rtol=0)
    for axis in pose.axes[2:]:
        np.testing.assert_allclose(axis.r, (1.6, 0., 0.), atol=TOL, rtol=0)
    assert good["positionRank"] == 3 and good["taskRank"] == 4
    assert bad["feasible"] is False and bad["q"] is None


def test_every_point_on_the_exceptional_sphere_and_off_surface_uncertainty():
    lengths = (0., 1., 1.)
    directions = [X, Y, Z, (-1., 0., 0.), (.6, 0., -.8)]
    answers = evaluate([["direction", lengths, ORIGIN, d] for d in directions])
    for d, answer in zip(directions, answers, strict=True):
        verify_pose(lengths, ORIGIN, d, answer["q"])
        assert answer["positionRank"] == 2
    strict_near = (np.nextafter(1.6, 2.), 0., 0.)
    [out] = evaluate([["classify", (1., .6, 0.), strict_near]])
    assert out["kind"] == "UNKNOWN" and not out["reachable"]


def test_section_has_exact_points_and_exceptional_circles_not_ribbons():
    lam = np.arctan2(2., 1.)
    regular, full_circle, polar, missing, tangent, offset = evaluate(
        [["section", REGULAR, REGULAR_P, lam],
         ["section", (1., .6, .6), X, 0.],
         ["section", (1., .6, .6), X, np.pi/2],
         ["direction", (1., .6, .6), X, Y],
         ["section", REGULAR, (1.9, 0., 0.), 0.],
         ["section", (0., 1.25, .75), X, np.pi/2]]
    )
    expected = np.arccos(2/3)
    assert regular["intervals"] == [] and regular["measure"] == 0
    assert any(abs(beta-expected) < TOL for beta in regular["singletons"])
    assert full_circle["intervals"] == [[0., 2*np.pi]]
    assert polar["singletons"] == [0., np.pi] and polar["measure"] == 0
    assert missing["feasible"] is False
    assert tangent["intervals"] == [] and tangent["measure"] == 0
    assert any(abs(theta-np.pi/2) < 1e-7 for theta in tangent["singletons"])
    assert offset["status"] == "full"


def test_constrained_direction_loci_contain_only_verified_heading_vertices():
    [regular, axial, singleton, spindle, unreachable] = evaluate([
        ["locus", REGULAR, REGULAR_P, 64],
        ["locus", (1., 1., .5), (0., 0., .25), 64],
        ["locus", (0., 1., 1.), ORIGIN, 64],
        ["locus", (.4, 1., .2), (.8, 0., 0.), 64],
        ["locus", REGULAR, (3., 0., 0.), 64],
    ])
    assert [r["kind"] for r in (regular, axial, singleton, spindle, unreachable)] == [
        "curves", "curves", "sphere", "points", "empty"
    ]
    for result, lengths, target in (
        (regular, REGULAR, REGULAR_P), (axial, (1., 1., .5), (0., 0., .25)),
    ):
        assert result["complete"] is False
        headings = np.asarray([d for branch in result["lines"] for d in branch])
        np.testing.assert_allclose(np.linalg.norm(headings, axis=1), 1., atol=TOL, rtol=0)
        wrist = np.asarray(target)-lengths[2]*headings
        radial = np.linalg.norm(wrist[:, :2], axis=1)
        near = np.hypot(radial-lengths[0], wrist[:, 2])
        far = np.hypot(radial+lengths[0], wrist[:, 2])
        assert np.max(np.minimum(abs(near-lengths[1]), abs(far-lengths[1]))) < TOL


def test_deterministic_source_positions_have_inverse_in_their_actual_meridians():
    rng = np.random.default_rng(20161212)
    rows, commands = [], []
    for i in range(90):
        lengths = ((1., .6, .3), (.4, 1., .2), (1., 1., .33))[i % 3]
        q = tuple(rng.uniform(-np.pi, np.pi, 5))
        independent = independent_chain(lengths).evaluate(q)
        source = fk("G", lengths, q)
        np.testing.assert_allclose(source.position, independent.p, atol=TOL, rtol=0)
        np.testing.assert_allclose(source.direction, independent.d, atol=TOL, rtol=0)
        d = np.asarray(independent.d)
        p, lam, beta = independent.p.tolist(), np.arctan2(d[1], d[0]), np.arccos(d[2])
        rows.append((lengths, p, d, beta))
        commands.extend([["direction", lengths, p, d.tolist()], ["section", lengths, p, lam]])
    output = evaluate(commands)
    for (lengths, p, d, beta), result, section in zip(rows, output[::2], output[1::2], strict=True):
        verify_pose(lengths, p, d, result["q"])
        assert section["measure"] == 0
        assert any(abs(root-beta)<1e-8 for root in section["singletons"])


def test_regular_roll_circuit_and_augmented_position_rank():
    [initial, *frames] = evaluate([["analyticRoll", t] for t in np.linspace(0, 2*np.pi, 65)])
    q0 = np.asarray(initial["q"])
    # Rank of the physical world constraint and augmented virtual azimuth.
    pose = fk("G", REGULAR, q0)
    jac = task_jacobian(pose)
    lam_grad = np.array([-pose.direction[1], pose.direction[0], 0.])/(
        pose.direction[0]**2+pose.direction[1]**2
    )
    assert np.linalg.matrix_rank(jac[:3], tol=1e-10) == 3
    assert np.linalg.matrix_rank(jac, tol=1e-10) == 4
    assert np.linalg.matrix_rank(np.vstack((jac[:3], lam_grad @ jac[3:])), tol=1e-10) == 4
    start = verify_pose(REGULAR, REGULAR_P, REGULAR_D, q0)
    rotations = [verify_pose(REGULAR, REGULAR_P, REGULAR_D, r["q"]).R for r in frames]
    np.testing.assert_allclose(start.R, rotations[-1], atol=TOL, rtol=0)
    np.testing.assert_allclose(np.sin(np.asarray(frames[-1]["q"])-q0), 0., atol=TOL, rtol=0)
    assert min(frame["physicalMiddleSine"] for frame in frames) >= 2/3-TOL
    assert all(frame["pointingSpan"]==0 and frame["betaWinding"]==0 for frame in frames)
    assert np.max(abs(np.asarray(start.R)-np.asarray(rotations[len(rotations)//2]))) > .5


def test_signed_meridian_azimuth_and_unit_covariance():
    angle = .79
    rotation = np.array([[np.cos(angle), -np.sin(angle), 0.],
                         [np.sin(angle), np.cos(angle), 0.], [0., 0., 1.]])
    lengths = tuple(v*1e-6 for v in REGULAR)
    p = (rotation @ np.asarray(REGULAR_P))*1e-6
    d = rotation @ np.asarray(REGULAR_D)
    [state, hit] = evaluate([["classify", lengths, p.tolist()],
                             ["direction", lengths, p.tolist(), d.tolist()]])
    assert state["kind"] == "PARTIAL"
    verify_pose(lengths, p, d, hit["q"])
    negative_z = query("G", REGULAR, (REGULAR_P[0], REGULAR_P[1], -REGULAR_P[2]))
    transformed = query("G", lengths, (p[0], p[1], -p[2]))
    assert negative_z.meridional and negative_z.coordinates[-1] < 0
    np.testing.assert_allclose(negative_z.coordinates, transformed.coordinates, atol=TOL, rtol=0)
