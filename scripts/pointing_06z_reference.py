"""Finite roll-pose search directly from sampled elbows and signed screw geometry."""

from math import atan2, cos, degrees, isfinite, radians, remainder, sin, tau

import numpy as np

from grashof_workspace.pointing_families.lwr06k import model, screws

LENGTH_A, LENGTH_B = model.LENGTHS_MM
TRAVEL = model.STOPS_DEG
CIRCLE_PHASE = (np.sqrt(5.0) - 1) / 2
WRIST_STOP_COSINE = cos(radians(TRAVEL[5][1]))
ROLL_GAP_DEG = 360 - (TRAVEL[6][1] - TRAVEL[6][0])
ROLL_DISJOINT_COSINE = cos(radians(ROLL_GAP_DEG + 1e-8))
RADIAL_FLOOR2 = LENGTH_A**2 + LENGTH_B**2 - LENGTH_A * LENGTH_B
RADIAL_CEILING2 = (LENGTH_A + LENGTH_B) ** 2
ZERO = 4e-15


def _cross(a, b):
    """Cross of two spatial vectors without the array-axis rearrangement."""
    ax, ay, az = a
    bx, by, bz = b
    return np.asarray((ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx))


def _frame(e, f, normal, sign):
    y = _cross(e, normal)
    bearing = degrees(atan2(float(f @ y), float(f @ normal)))
    return remainder(bearing if sign > 0 else bearing + 180, 360)


def _signed_poses(elbow, wrist, direction):
    """Resolve the motor angles from consecutive physical vectors."""
    e, f = elbow / LENGTH_A, (wrist - elbow) / LENGTH_B
    ef = float(e @ f)
    fd = float(f @ direction)
    bend4 = f - ef * e
    bend6 = direction - fd * f
    sine4 = np.linalg.norm(bend4)
    sine6 = np.linalg.norm(bend6)
    beta = degrees(atan2(sine4, ef))
    gamma = degrees(atan2(sine6, fd))
    azimuth = degrees(atan2(elbow[1], elbow[0]))
    bearings = (
        (azimuth, remainder(azimuth + 180, 360)) if np.hypot(*elbow[:2]) > 1e-11 else (0, 90, -90)
    )
    for q1 in bearings:
        if not TRAVEL[0][0] <= q1 <= TRAVEL[0][1]:
            continue
        angle = radians(q1)
        n = np.asarray((-sin(angle), cos(angle), 0.0))
        x = np.asarray((cos(angle), sin(angle), 0.0))
        q2 = degrees(atan2(float(-elbow @ x), elbow[2]))
        if not TRAVEL[1][0] <= q2 <= TRAVEL[1][1]:
            continue
        x3 = _cross(n, e)
        if sine4 < ZERO:
            if sine6 < ZERO:
                for q5 in (0, -90, 90):
                    yield (q1, q2, 0, 0, q5, 0, 0)
                continue
            for ws in (-1, 1):
                combined = _frame(f, bend6, x3, -ws)
                if abs(combined) / 2 <= TRAVEL[2][1] and abs(combined) / 2 <= TRAVEL[4][1]:
                    yield (q1, q2, combined / 2, 0, combined / 2, ws * gamma, 0)
            continue

        step = bend4 / sine4
        for es in (-1, 1):
            q3 = _frame(e, bend4, x3, es)
            if not TRAVEL[2][0] <= q3 <= TRAVEL[2][1]:
                continue
            x5 = es * (ef * step - sine4 * e)
            if sine6 < ZERO:
                for q5 in (0, -90, 90):
                    yield (q1, q2, q3, es * beta, q5, 0, 0)
                continue
            for ws in (-1, 1):
                q5 = _frame(f, bend6, x5, -ws)
                yield (q1, q2, q3, es * beta, q5, ws * gamma, 0)


def _elbow_sites(wrist, direction, budget):
    """Generate Cartesian contacts plus a finite deterministic circle sample."""
    s2 = float(wrist @ wrist)
    if not s2:
        return []
    a, b = LENGTH_A, LENGTH_B
    h = (s2 + a * a - b * b) / 2
    center = h / s2 * wrist
    radius2 = a * a - float(center @ center)
    if radius2 < -1e-8:
        return []
    if abs(radius2) <= 1e-9 and abs(float(np.linalg.norm(wrist)) - (a + b)) < 1e-12:
        return [center]
    radius = np.sqrt(max(0, radius2))
    n = wrist / np.sqrt(s2)
    axis = np.eye(3)[int(np.argmin(np.abs(n)))]
    u = _cross(n, axis)
    u /= np.linalg.norm(u)
    v = _cross(n, u)
    t = tau * (np.arange(budget) + CIRCLE_PHASE) / budget
    sites = list(center + radius * (np.cos(t)[:, None] * u + np.sin(t)[:, None] * v))
    # Numerical projections propose witnesses near narrow or singleton arcs.
    z_axis = np.array((0, 0, 1))
    for vec in (-direction, z_axis):
        side = vec - (vec @ n) * n
        norm = np.linalg.norm(side)
        if norm > ZERO:
            sites.append(center + radius * side / norm)
    # Intersect E_z = -a/2 with the physical circle in Cartesian coordinates.
    floor = -a / 2
    x, y, z = wrist
    horizontal2 = x * x + y * y
    if horizontal2:
        split = h - floor * z
        disc = (a * a - floor * floor) * horizontal2 - split * split
        if disc >= 0:
            xc, yc = split / horizontal2 * np.array((x, y))
            dx, dy = np.sqrt(disc) / horizontal2 * np.array((-y, x))
            sites.extend(
                (np.asarray((xc + dx, yc + dy, floor)), np.asarray((xc - dx, yc - dy, floor)))
            )
    values = np.asarray(sites)
    shoulder = values[:, 2] - floor
    wrist_margin = (wrist - values) @ direction - b * WRIST_STOP_COSINE
    margins = np.minimum(shoulder, wrist_margin)
    # Only proximal and distal physical margins set the interrogation order.
    order = np.argsort(-margins, kind="stable")
    return [values[index] for index in order if margins[index] >= -1e-8][:budget]


def _exclusion(point, direction, tool, *, exact_circle):
    """Certify a miss only via an independent field proof."""
    from pointing_06k2_readback import exact_minimum

    return (
        exact_minimum({"tip_mm": point, "direction": direction, "tool_mm": tool})
        if exact_circle
        else {
            "grade": "OPEN",
            "extremum": "exact exclusion disabled",
        }
    )


def reference_candidates(p_mm, d, *, tool_mm, candidate_budget=8, exact_circle_exclusion=True):
    """Return zero-roll physical poses for a bounded independent reference search."""
    if type(candidate_budget) is not int or candidate_budget < 0:
        raise ValueError("candidate budget must be a nonnegative integer")
    if len(p_mm) != 3 or len(d) != 3 or not isfinite(tool_mm) or tool_mm < 0:
        raise ValueError("three-component tip and heading plus an inline tool are required")
    tip = np.asarray(p_mm, dtype=float)
    direction = np.asarray(d, dtype=float)
    norm = np.linalg.norm(direction)
    if not np.isfinite(tip).all() or not isfinite(norm) or not norm:
        raise ValueError("reference requires a finite tip and nonzero finite heading")
    direction /= norm
    tool = float(tool_mm)
    wrist = tip - tool * direction
    attempts = 0
    if not candidate_budget:
        return {
            "grade": "OPEN",
            "candidates": [],
            "attempts": attempts,
            "termination": "site-budget-zero",
        }
    s2 = float(wrist @ wrist)
    boundary = None
    if min(abs(s2 - RADIAL_FLOOR2), abs(s2 - RADIAL_CEILING2)) < 1e-7:
        boundary = _exclusion(p_mm, d, tool_mm, exact_circle=exact_circle_exclusion)
        if boundary["grade"] != "YES":
            return {
                "grade": boundary["grade"],
                "candidates": [],
                "attempts": attempts,
                "termination": boundary["extremum"],
            }
    candidate_q, phases = [], []
    examined = set()
    for elbow in _elbow_sites(wrist, direction, candidate_budget):
        attempts += 1
        shoulder_margin = float(elbow[2]) + LENGTH_A / 2
        wrist_margin = float((wrist - elbow) @ direction) - LENGTH_B * WRIST_STOP_COSINE
        if min(abs(shoulder_margin), abs(wrist_margin)) < 1e-8:
            if boundary is None:
                boundary = _exclusion(p_mm, d, tool_mm, exact_circle=exact_circle_exclusion)
            if boundary["grade"] == "NO":
                return {
                    "grade": "NO",
                    "candidates": [],
                    "attempts": attempts,
                    "termination": boundary["extremum"],
                }
            if boundary["grade"] == "OPEN":
                continue
        for q in _signed_poses(elbow, wrist, direction):
            if q in examined or not all(
                lo <= value <= hi for value, (lo, hi) in zip(q, TRAVEL, strict=True)
            ):
                continue
            examined.add(q)
            f = screws.forward(q, tool_mm=tool)
            if (
                np.max(np.abs(f.tip - tip)) > 1e-8
                or np.max(np.abs(f.direction - direction)) > 1e-10
            ):
                continue
            x = f.rotation[:, 0]
            candidate_q.append(list(q))
            if any(float(x @ old) < ROLL_DISJOINT_COSINE for old in phases):
                return {
                    "grade": "YES",
                    "candidates": candidate_q,
                    "attempts": attempts,
                    "termination": "two separated checked flange phases",
                }
            phases.append(x)
        if len(candidate_q) > 1:
            # Retain a compact ledger while ensuring a nonoverlapping roll gap
            # can still be found during subsequent elbow trials.
            candidate_q = candidate_q[:1]
            phases = phases[:1]
    if candidate_q:
        return {
            "grade": "YES",
            "candidates": candidate_q,
            "attempts": attempts,
            "termination": "bounded check of elbow sites",
        }
    proof = _exclusion(p_mm, d, tool_mm, exact_circle=exact_circle_exclusion)
    return {
        "grade": "NO" if proof["grade"] == "NO" else "OPEN",
        "candidates": [],
        "attempts": attempts,
        "termination": proof["extremum"] if proof["grade"] == "NO" else "unresolved search",
    }
