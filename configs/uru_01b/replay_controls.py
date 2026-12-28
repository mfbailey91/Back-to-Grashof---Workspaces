"""Independent fixture replay for the Work 01B plan. No atlas or limit solver.

Run from the intended Git worktree with PYTHONPATH=src and numpy installed.
Only the five explicit paths and named witness checks below are exercised.
The expectations in controls.json are a contract for the future implementation.
"""

from __future__ import annotations

import cmath
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families import source

HERE = Path(__file__).resolve().parent
TAU = math.tau
PI = math.pi
N = 720
ATOL = 2e-12
phase = cmath.phase


def unit(t):
    return complex(math.cos(t), math.sin(t))


def triangle(x, y, distance):
    # All calls are interior in these five controls. A clamp could hide a mistake.
    value = (distance**2 - x**2 - y**2) / (2 * x * y)
    if not -1 < value < 1:
        raise ValueError("Fixture lost strict triangle closure")
    return math.acos(value)


def path(row, w):
    a, b, c = row["abc"]
    r = row["p"][0]
    tag = row["id"]
    if tag == "T1":
        # W=(0,0,1), target-W=(.2,0,1). Rotate the latter to the forearm.
        s = -PI / 2 - math.atan2(b, a)
        x = 0.8 + 0.12 * math.cos(w)
        y = -0.2 * math.sin(w)
        z = 0.6 - 0.16 * math.cos(w)
        return w, s, PI / 2, math.atan2(y, x), math.atan2(-z, math.hypot(x, y))
    if tag == "T2":
        d = r - a * unit(w)
        k = triangle(b, c, abs(d))
        return 0, w, phase(d) - phase(b + c * unit(k)) - w, 0, k
    if tag == "T3":
        k = a + b * unit(w)
        R = abs(k)
        eta = math.acos((r**2 + R**2 - c**2) / (2 * r * R))
        s = eta - phase(k)
        return 0, s, w, 0, phase(r - R * unit(eta)) - s - w
    if tag == "T4":
        u = -math.asin(c * math.sin(w) / r)
        k = b + c * math.cos(w)
        g = triangle(a, k, r * math.cos(u))
        return u, -phase(a + k * unit(g)), g, w, 0
    if tag == "T5":
        h = b + c * unit(w)
        g = triangle(a, abs(h), r)
        return 0, -phase(a + abs(h) * unit(g)), g - phase(h), 0, w
    raise KeyError(tag)


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def check_path(row):
    abc, p, idx = tuple(row["abc"]), np.array(row["p"]), row["joint"] - 1
    scale = sum(abc)
    w = np.linspace(0, TAU, N + 1)
    angles = np.array([path(row, angle) for angle in w])
    poses = [source.fk("A", abc, q) for q in angles]
    error = max(float(np.linalg.norm(pose.position - p)) / scale for pose in poses)
    closure = float(np.max(np.abs(np.angle(np.exp(1j * (angles[-1] - angles[0]))))))
    unwrapped = np.unwrap(angles, axis=0)
    delta = np.diff(unwrapped, axis=0)
    turns = (unwrapped[-1] - unwrapped[0]) / TAU
    require(np.isfinite(angles).all() and error < ATOL and closure < ATOL, row["id"])
    require(np.max(abs(delta)) < 0.1 and (delta[:, idx] > 0).all(), "step")
    require(abs(turns[idx] - 1) < ATOL, "winding")
    return dict(id=row["id"], samples=N + 1, max_scaled_position_error=error,
                max_joint_closure_rad=closure, max_increment_rad=float(np.max(abs(delta))),
                sampled_winding=np.rint(turns).astype(int).tolist())


def checks(cases):
    # A05 admits an aligned planar lift for each pitch on one of two yaw strips.
    row = cases["A05"]
    a, b, c = row["abc"]
    peak = 0.0
    for s in np.linspace(0, TAU, N + 1):
        u = 0 if math.cos(s) >= 0 else PI
        d = (2 if u == 0 else -2) - a * unit(s)
        k = triangle(b, c, abs(d))
        g = phase(d) - phase(b + c * unit(k)) - s
        pose = source.fk("A", tuple(row["abc"]), (u, s, g, 0, k))
        peak = max(peak, float(np.linalg.norm(pose.position - row["p"])))
    require(peak < ATOL and 5 + 2 * math.sqrt(4 - c*c) > (b+c)**2, "A05")
    # A04 has no aligned yaw solution at q2=0. Here q3=pi and W=.75 e_r.
    row = cases["A04"]
    u = math.acos(-0.25)
    d = complex(0.75 - 0.5 * math.cos(u), -0.5 * math.sin(u))
    pose = source.fk("A", tuple(row["abc"]), (u, 0, PI, phase(d), 0))
    err = float(np.linalg.norm(pose.position - row["p"]))
    require(err < ATOL and abs(abs(d)-1) < ATOL, "A04")
    return dict(A05_pointwise_samples=N + 1, A05_max_error=peak, A04_witness_error=err)


def main():
    kernel = Path(source.__file__).resolve()
    expected = Path("src/grashof_workspace/pointing_families/source.py").resolve()
    require(kernel == expected, "Use the selected repository root and PYTHONPATH=src")
    controls = HERE / "controls.json"
    data = json.loads(controls.read_text())
    cases = {row["id"]: row for row in data["cases"]}
    require(len(cases) == 16 and len(data["turns"]) == 5, "case inventory")
    result = dict(scope="Sampled FK replay of T1-T5, A04 witness, A05 pointwise sweep only",
                  source_sha256=hashlib.sha256(kernel.read_bytes()).hexdigest(),
                  controls_sha256=hashlib.sha256(controls.read_bytes()).hexdigest(),
                  paths=[check_path(row) for row in data["turns"]], **checks(cases))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
