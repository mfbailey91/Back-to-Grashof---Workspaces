"""Independent space-frame product of exponentials for the four nominated controls."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.source import fk, query, task_jacobian

LENGTHS = (1.15, 0.73, 0.41)
# Fixed specification separate from the working evaluator.
PINS = {
    "A": ("zyyzy", (0, 0, 1, 2, 2)),
    "B": ("zzyzy", (0, 1, 1, 2, 2)),
    "C": ("zyzyy", (0, 0, 1, 1, 2)),
    "D": ("zyzyy", (0, 0, 0, 1, 2)),
}


def poe_reference(family, lengths, q):
    axes, origins = PINS[family]
    offsets = np.cumsum([0, *lengths])
    transform = np.eye(4)
    for name, slot, angle in zip(axes, origins, q, strict=True):
        axis = [0, 1, 0] if name == "y" else [0, 0, 1]
        point = np.array([offsets[slot], 0, 0])
        rot = Rotation.from_rotvec(angle * np.array(axis)).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rot
        screw[:3, 3] = point - rot @ point
        transform = transform @ screw
    home = np.array([sum(lengths), 0, 0, 1])
    return (transform @ home)[:3], transform[:3, 0], transform[:3, :3]


@pytest.mark.parametrize("family", PINS)
def test_fk_and_jacobian_from_independent_space_poe(family):
    rng = np.random.default_rng(20261212)
    for q in [np.zeros(5), np.array([1, np.pi, -1, np.pi/2, 2]), *rng.normal(size=(24, 5))]:
        pose = fk(family, LENGTHS, q)
        position, direction, rotation = poe_reference(family, LENGTHS, q)
        np.testing.assert_allclose(pose.position, position, atol=5e-14, rtol=0)
        np.testing.assert_allclose(pose.direction, direction, atol=5e-14, rtol=0)
        np.testing.assert_allclose(pose.rotation, rotation, atol=5e-14, rtol=0)
        np.testing.assert_allclose(np.linalg.norm(np.diff(pose.centers, axis=0), axis=1),
                                   LENGTHS, atol=5e-14, rtol=0)
        h = 1e-6
        plus = [np.concatenate(poe_reference(family, LENGTHS, q+step)[:2])
                for step in h*np.eye(5)]
        minus = [np.concatenate(poe_reference(family, LENGTHS, q-step)[:2])
                 for step in h*np.eye(5)]
        numerical = (np.stack(plus) - np.stack(minus)).T / (2*h)
        np.testing.assert_allclose(task_jacobian(pose), numerical, atol=2e-9, rtol=0)


def test_physical_joint_roles_and_degeneracies():
    q = [.3, -.4, .8, .2, -.95]
    b = fk("B", LENGTHS, q)
    np.testing.assert_allclose(b.axes[0], b.axes[1], atol=1e-14)
    assert np.linalg.norm(np.cross(b.axes[0], b.axis_points[0]-b.axis_points[1])) > 1
    c = fk("C", LENGTHS, q)
    np.testing.assert_allclose(c.axes[3], c.axes[4], atol=1e-14)
    assert np.linalg.norm(np.cross(c.axes[3], c.axis_points[3]-c.axis_points[4])) > .7
    d = fk("D", LENGTHS, q)
    np.testing.assert_array_equal(d.axis_points[:3], np.zeros((3,3)))
    assert abs(np.dot(d.axis_points[3], np.cross(d.axes[2], d.axes[3]))) > 1
    off = fk("D", (1, 1, 0), q)
    np.testing.assert_array_equal(off.centers[2], off.position)
    with pytest.raises(ValueError):
        fk("B", (0, 1, .5), q)
    with pytest.raises(ValueError):
        fk("B", (1, 1, .5), q[:-1])


@pytest.mark.parametrize("family", PINS)
def test_descriptor_scaling_role_and_origin(family):
    p = np.array([1.3, .2, -.35])
    result = query(family, LENGTHS, p)
    np.testing.assert_allclose(query(family, tuple(x*10 for x in LENGTHS), 10*p).coordinates,
                               result.coordinates, atol=2e-16)
    expected = [*LENGTHS, np.hypot(*p[:2]), p[2]] if result.meridional else [
        *LENGTHS, np.linalg.norm(p),
    ]
    np.testing.assert_allclose(np.array(result.coordinates)*result.scale, expected, atol=2e-16)
    assert result.axis_signature == tuple(PINS[family][0])
    assert result.joint_center_slots == PINS[family][1]
    origin = query(family, LENGTHS, (0, 0, 0))
    assert origin.ground_zero and origin.azimuth == 0 and origin.scale == sum(LENGTHS)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for browser source cross-check")
def test_browser_sources_match_independent_poe():
    source = (
        Path(__file__).resolve().parents[1]
        / "docs/paper/interactive/pointing_lab/families_source.js"
    )
    rng = np.random.default_rng(124)
    inputs = [[family, LENGTHS, q.tolist()] for family in PINS for q in rng.normal(size=(10,5))]
    script = """
        require(process.argv[1]);
        const fs = require("node:fs");
        const rows = JSON.parse(fs.readFileSync(0, "utf8"));
        console.log(JSON.stringify(rows.map(args => PointingFamiliesSource.fk(...args))));
    """
    poses = json.loads(subprocess.run(
        ["node", "-e", script, str(source)], input=json.dumps(inputs), check=True, text=True,
        capture_output=True, timeout=15,
    ).stdout)
    for (family, lengths, q), pose in zip(inputs, poses, strict=True):
        p, d, rotation = poe_reference(family, lengths, q)
        np.testing.assert_allclose(pose["position"], p, atol=3e-14, rtol=0)
        np.testing.assert_allclose(pose["direction"], d, atol=3e-14, rtol=0)
        np.testing.assert_allclose(pose["rotation"], rotation, atol=3e-14, rtol=0)
