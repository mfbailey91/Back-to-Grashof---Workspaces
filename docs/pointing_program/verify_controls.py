"""Research fixtures for 05 and 06. No solver campaign or file writes.

Run python verify_controls.py for geometry-only checks, or use
PYTHONPATH=src python docs/pointing_program/verify_controls.py --source
in the reviewed six-family project. NumPy required. Do not run with -O.
"""

import argparse
import json
from itertools import product
from math import cos, hypot, isfinite, pi, sin, sqrt

import numpy as np


def planar_full(a, b, c, g):
    return abs(c - g) >= abs(a - b) and c + g <= a + b


def marked_grashof(a, b, c, g):
    s, m, n, longest = sorted((a, b, c, g))
    return min(c, g) == s and s + longest <= m + n


def circle_margins(lengths, h, p):
    """7R full iff both signed margins are nonnegative, up to roundoff.

    h is the radius of the prefix circle. Ordinary model scales only.
    Returns upper-reach and inner-hole clearances, respectively.
    """
    a, b, c = lengths
    x, y, z = p
    if not all(map(isfinite, (*p, h, *lengths))) or min(a, b) <= 0 or min(h, c) < 0:
        raise ValueError("Expected finite geometry, a,b>0, c,h>=0")
    r = hypot(x, y)
    if r >= c:
        return a + b - hypot(r - h, z) - c, hypot(r + h, z) - c - abs(a - b)
    gap = sqrt((c - r) * (c + r))
    candidates = [(0, z + gap), (0, z - gap)]
    for center in (r, -r):
        for obj in (h, -h):
            radius = hypot(center - obj, z)
            if radius:
                for t in (c / radius, -c / radius):
                    R = center + (center - obj) * t
                    if R >= 0:
                        candidates.append((R, z + z * t))
            # For a constant objective the arc endpoints are enough.
    outer = max(hypot(R - h, Z) for R, Z in candidates)
    inner = min(hypot(R + h, Z) for R, Z in candidates)
    return a + b - outer, inner - abs(a - b)


def sphere(n):
    y = np.arange(n) + 0.5
    angle = y * pi * (3 - sqrt(5))
    z = 1 - 2 * y / n
    r = np.sqrt(1 - z**2)
    return np.vstack((np.c_[r * np.cos(angle), r * np.sin(angle), z], np.eye(3), -np.eye(3)))


def check_circle():
    lengths = (1, 0.4, 0.4)
    h = 0.5
    limit = 0.4 - sqrt(0.11)
    assert min(circle_margins(lengths, h, (0, 0, 0))) > 0.04
    assert abs(min(circle_margins(lengths, h, (0, 0, limit)))) < 1e-14
    assert min(circle_margins(lengths, h, (0, 0, limit + 0.001))) < 0
    assert not planar_full(*lengths, h)
    assert min(circle_margins((0.75, 0.75, 1), 1, (0, 0, 0))) > 0
    # Parts 6 and 7. Independent yaw fills the gap between signed radii.
    assert min(circle_margins((1, 0.25, 0.5), 1, (0, 0, 0))) > 0
    assert all(not (0.75 <= distance <= 1.25) for distance in (abs(1 - 0.5), 1 + 0.5))
    grid = sphere(4096)
    both = np.stack([np.linalg.norm(-0.4 * grid - [s, 0, 0], axis=1) for s in (h, -h)])
    assert np.all((both.max(axis=0) >= 0.6) & (both.max(axis=0) <= 1.4))
    assert np.all(both.min(axis=1) < 0.6)
    rng = np.random.default_rng(1215)
    worst = 0.0
    for i in range(320):
        a, b, c, h = rng.uniform(0.05, 2, size=4)
        r, z = rng.uniform(0, 2, size=2)
        if i % 8 == 0:
            r = 0.0
        if i % 8 == 1:
            r = c
        if i % 8 == 2:
            c = 0.0
        if i % 8 == 3:
            h = 0.0
        if i % 8 == 4:
            z = 0.0
        p = (r, 0, z)
        exact = np.array(circle_margins((a, b, c), h, p))
        w = np.array(p) - c * grid
        R = np.hypot(w[:, 0], w[:, 1])
        sampled = np.array(
            [a + b - np.hypot(R - h, w[:, 2]).max(), np.hypot(R + h, w[:, 2]).min() - abs(a - b)]
        )
        err = sampled - exact
        assert err.min() > -1e-12 and err.max() < 0.12
        worst = max(worst, float(err.max()))
        if h == 0:
            assert np.allclose(exact, [a + b - hypot(*p) - c, abs(hypot(*p) - c) - abs(a - b)])
    return {
        "pairs": 320,
        "samples_per_pair": len(grid),
        "largest_grid_overestimate": worst,
        "inner_ball": limit,
        "opposite_prefix_union": "full",
    }


def rz(t):
    return np.array([[cos(t), -sin(t), 0], [sin(t), cos(t), 0], [0, 0, 1]])


def ry(t):
    return np.array([[cos(t), 0, sin(t)], [0, 1, 0], [-sin(t), 0, cos(t)]])


def check_seven_r(fk):
    """Construct full poses using exactly two base settings at the cooperative ball."""
    from scipy.spatial.transform import Rotation

    rng = np.random.default_rng(41)
    a, b, c, h = 1.0, 0.4, 0.4, 0.5
    radius = c - sqrt(0.11)
    largest = 0.0
    for i, R in enumerate(Rotation.random(1024, random_state=rng).as_matrix()):
        d = R[:, 0]
        p = radius * R[:, 2] * (i % 3) / 2
        w = p - c * d
        u = pi if w[0] >= 0 else 0.0
        base = rz(u)
        t = base @ [h, 0, 0]
        x, y, z = base.T @ (w - t)
        yaw = np.arctan2(y, x)
        elbow = np.arccos((x * x + y * y + z * z - a * a - b * b) / (2 * a * b))
        shoulder = np.arctan2(-z, hypot(x, y)) - np.arctan2(b * sin(elbow), a + b * cos(elbow))
        dx, dy, dz = ry(-shoulder - elbow) @ rz(-yaw) @ base.T @ d
        wrist = np.arctan2(dy, dx), np.arctan2(-dz, hypot(dx, dy))
        arm = fk("A", (a, b, c), [yaw, shoulder, elbow, *wrist])
        rel = arm.rotation.T @ base.T @ R
        roll = np.arctan2(rel[2, 1], rel[1, 1])
        frame = base @ arm.rotation @ Rotation.from_rotvec([roll, 0, 0]).as_matrix()
        largest = max(
            largest, np.linalg.norm(frame - R), np.linalg.norm(t + base @ arm.position - p)
        )
    assert largest < 1e-12
    return {"full_poses": 1024, "max_error": float(largest)}


def check_source():
    from grashof_workspace.pointing_families.c import direction
    from grashof_workspace.pointing_families.source import fk, task_jacobian

    H = np.eye(3)[:, [1, 2, 0]]
    assert np.linalg.det(H) == 1
    lam = 0.72
    worst = 0.0
    count = 0
    # Close each planar triangle at the same target across an entire turn.
    for a, b, c, g in ((1, 0.8, 0.3, 0.7), (1, 1, 0.5, 0.25)):
        for theta, sign in product(np.linspace(-pi, pi, 361), (-1, 1)):
            x, y = g - c * cos(theta), -c * sin(theta)
            q = sign * np.arccos((x * x + y * y - a * a - b * b) / (2 * a * b))
            t = np.arctan2(y, x) - np.arctan2(b * sin(q), a + b * cos(q))
            f = theta - t - q
            for fam, angles in (
                ("A", [lam, t, q, 0, f]),
                ("B", [t, q, 0, f, 0]),
                ("C", [lam, t, 0, q, f]),
            ):
                pose = fk(fam, (a, b, c), angles)
                target = np.array([g, 0, 0]) if fam == "B" else rz(lam) @ [g, 0, 0]
                V = H @ ry(theta) @ rz(-pi / 2) if fam == "B" else rz(lam) @ ry(theta + pi / 2)
                worst = max(
                    worst,
                    np.linalg.norm(pose.position - target),
                    np.linalg.norm(pose.rotation @ ry(pi / 2) - V),
                )
                count += 1
    assert worst < 1e-12
    # Missing B and C directions and A rank-loss fixture.
    assert abs(1 + (sqrt(3) / 4) ** 2 - 19 / 16) < 1e-14
    p = np.array([1.99 - 56 / 113, 7.5 / 113, 0])
    assert planar_full(1, 1, 0.5, np.linalg.norm(p))
    assert direction((1, 1, 0.5), p, [-112 / 113, 15 / 113, 0]).feasible is False
    q3 = np.arccos((3 / 16 - 2) / 2)
    q2 = -pi / 2 - q3 / 2
    pose = fk("A", (1, 1, 0.5), [0, q2, q3, 0, pi / 3 - q2 - q3])
    assert np.linalg.norm(pose.position - [0.25, 0, 0]) < 1e-12
    assert np.linalg.norm(pose.direction - [0.5, 0, -sqrt(3) / 2]) < 1e-12
    J = task_jacobian(pose)[[0, 1, 2, 4]]
    rank = int(np.linalg.matrix_rank(J, tol=1e-10))
    assert rank == 3
    return {
        "poses": count,
        "max_position_or_frame_error": float(worst),
        "A_slice_rank": rank,
        "C_exclusion": True,
        "seven_R_fk": check_seven_r(fk),
    }


def main():
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="store_true")
    args = parser.parse_args()
    if args.source:
        from grashof_workspace.parameter_atlas.planar import classify_planar
    n = 0
    marked = 0
    for lengths in product(range(1, 13), repeat=4):
        ok = planar_full(*lengths)
        assert ok == marked_grashof(*lengths)
        if args.source:
            ref = classify_planar(*lengths)
            assert ok == (ref.terminal_coverage != "incomplete")
        n += 1
        marked += int(ok)
    result = {"integer_quads": n, "marked_full": marked, "seven_R": check_circle()}
    if args.source:
        result["source"] = check_source()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
