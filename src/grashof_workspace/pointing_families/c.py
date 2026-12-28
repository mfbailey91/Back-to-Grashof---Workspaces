"""Family C (U-U-R) source inverse and certified pointing bounds."""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from math import atan2, cos, hypot, isqrt, pi, sin, sqrt, ulp
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .source import fk

Lengths = tuple[float, float, float]
Vector = NDArray[np.float64]
WorkspaceClass = Literal["FULL", "PARTIAL", "NONE", "UNKNOWN"]
_POLY_TOL = 64 * ulp(1.0)
_GEOMETRY_TOL = 2e-12
_FK_TOL = 2e-10
_Z = np.array([0.0, 0.0, 1.0])
_X = np.array([1.0, 0.0, 0.0])


@dataclass(frozen=True)
class Direction:
    feasible: bool | None
    q: Vector | None = None
    singular: bool = False


@dataclass(frozen=True)
class Workspace:
    kind: WorkspaceClass
    method: str
    margin: float | None = None


def _geometry(lengths: Lengths, p: ArrayLike) -> tuple[Lengths, Vector]:
    a, b, c = lengths
    target = np.asarray(p, dtype=np.float64)
    if target.shape != (3,) or not np.isfinite(target).all():
        raise ValueError("Expected a finite Cartesian target")
    if a <= 0 or b <= 0 or c < 0 or not np.isfinite(lengths).all():
        raise ValueError("Expected finite a,b > 0 and c >= 0")
    scale = max(a, b, c, float(np.max(np.abs(target))))
    return (a / scale, b / scale, c / scale), target / scale


def _rz(q: float) -> Vector:
    return np.array([[cos(q), -sin(q), 0.0], [sin(q), cos(q), 0.0], [0.0, 0.0, 1.0]])


def _ry(q: float) -> Vector:
    return np.array([[cos(q), 0.0, sin(q)], [0.0, 1.0, 0.0], [-sin(q), 0.0, cos(q)]])


def _norm(v: Vector) -> float:
    return hypot(*v)


def _angles(a: float, b: float, wrist: Vector, d: Vector, u: Vector) -> tuple[Vector, bool]:
    f = (wrist - a * u) / b
    normal = np.cross(f, d)
    horizontal = hypot(u[0], u[1])
    vertical = horizontal < _GEOMETRY_TOL
    if vertical:
        # At the pole, yaw places the elbow's first axis in the horizontal
        # plane, perpendicular to the required distal plane normal.
        n = np.cross(_Z, normal)
        q2 = -pi / 2 if u[2] > 0 else pi / 2
        q1 = atan2(float(n[1]), float(n[0])) if _norm(n) > _GEOMETRY_TOL else 0.0
        if q2 < 0:
            q1 += pi
    else:
        q1, q2 = atan2(u[1], u[0]), atan2(-u[2], horizontal)
    shoulder = _rz(q1) @ _ry(q2)
    if _norm(normal) <= _POLY_TOL:
        normal = np.cross(shoulder[:, 2], f)
        if _norm(normal) <= _POLY_TOL:
            normal = shoulder[:, 1]
    local = shoulder.T @ normal
    q3 = atan2(-local[0], local[1])
    forearm_frame = shoulder @ _rz(q3)
    relative_f, relative_d = forearm_frame.T @ f, forearm_frame.T @ d
    q4 = atan2(-relative_f[2], relative_f[0])
    q5 = atan2(-relative_d[2], relative_d[0]) - q4
    return np.array([q1, q2, q3, q4, q5]), vertical


def _trig_coefficients(
    a: float, wrist: Vector, d: Vector, center: Vector, e1: Vector, e2: Vector
) -> tuple[float, float, float, float, float]:
    """Coefficients in the order 1, cos t, sin t, cos 2t, sin 2t."""
    n = np.cross(wrist, d)
    z0, z1, z2 = float(center[2]), float(e1[2]), float(e2[2])
    n1, n2 = float(np.dot(n, e1)), float(np.dot(n, e2))
    return (
        float(n[2] - a * np.cross(center, d)[2] - 0.5 * (z1 * n1 + z2 * n2)),
        float(-a * np.cross(e1, d)[2] - z0 * n1),
        float(-a * np.cross(e2, d)[2] - z0 * n2),
        -0.5 * (z1 * n1 - z2 * n2),
        -0.5 * (z1 * n2 + z2 * n1),
    )


def _poly(coefficients: tuple[float, ...], x: float) -> float:
    value = 0.0
    for coefficient in reversed(coefficients):
        value = value * x + coefficient
    return value


def _partitions(coefficients: tuple[float, ...]) -> list[float]:
    derivative = tuple(i * coefficients[i] for i in range(1, len(coefficients)))
    return sorted({-1.0, *_roots(derivative), 1.0})


def _roots(coefficients: tuple[float, ...]) -> list[float]:
    """Isolate sign-changing roots and retain stationary zero candidates."""
    while coefficients and coefficients[-1] == 0:
        coefficients = coefficients[:-1]
    if len(coefficients) < 2:
        return []
    scale = max(map(abs, coefficients))
    scaled = tuple(x / scale for x in coefficients)
    endpoints = _partitions(scaled)
    roots = [x for x in endpoints if abs(_poly(scaled, x)) <= _POLY_TOL]
    for left, right in pairwise(endpoints):
        fl, fr = _poly(scaled, left), _poly(scaled, right)
        if (fl < 0 < fr) or (fr < 0 < fl):
            for _ in range(55):
                middle = (left + right) / 2
                fm = _poly(scaled, middle)
                if fm == 0:
                    left = right = middle
                    break
                if (fm < 0) == (fl < 0):
                    left = middle
                else:
                    right = middle
            roots.append((left + right) / 2)
    return roots


def _quartic(coefficients: tuple[float, float, float, float, float]) -> tuple[float, ...]:
    c0, c1, s1, c2, s2 = coefficients
    return (c0 + c1 + c2, 2 * s1 + 4 * s2, 2 * c0 - 6 * c2,
            2 * s1 - 4 * s2, c0 - c1 + c2)


def _charts(coefficients: tuple[float, float, float, float, float]) -> tuple[
    tuple[float, tuple[float, ...]], tuple[float, tuple[float, ...]]
]:
    c0, c1, s1, c2, s2 = coefficients
    return (0.0, _quartic(coefficients)), (pi, _quartic((c0, -c1, -s1, c2, s2)))


def _root_angles(coefficients: tuple[float, float, float, float, float]) -> list[float]:
    if max(map(abs, coefficients)) <= _POLY_TOL:
        # Nearly identically zero. Each candidate still needs source FK verification.
        return [0.0, pi / 2, pi, -pi / 2]
    return [phase + 2 * atan2(x, 1) for phase, terms in _charts(coefficients)
            for x in _roots(terms)]


def direction(lengths: Lengths, p: ArrayLike, d: ArrayLike) -> Direction:
    """Analytical direction decision with independently FK-checked source witness."""
    scaled, target = _geometry(lengths, p)
    a, b, c = scaled
    pointing = np.asarray(d, dtype=np.float64)
    if pointing.shape != (3,) or not np.isfinite(pointing).all():
        raise ValueError("Expected a finite unit pointing vector")
    dn = _norm(pointing)
    if abs(dn - 1) > _GEOMETRY_TOL:
        raise ValueError("Expected a unit pointing vector")
    pointing = pointing / dn
    wrist = target - c * pointing
    rho = _norm(wrist)
    delta = abs(a - b)
    if rho < delta - _GEOMETRY_TOL or rho > a + b + _GEOMETRY_TOL:
        return Direction(False)

    singular = rho <= _GEOMETRY_TOL or abs(rho - delta) <= _GEOMETRY_TOL or (
        abs(rho - a - b) <= _GEOMETRY_TOL
    )
    if rho < delta or rho > a + b:
        return Direction(None, singular=True)
    if rho == 0:
        candidates = [pointing] if a == b else []
    else:
        axis = wrist / rho
        h = max(-1.0, min(1.0, (rho + (a - b) * (a + b) / rho) / (2 * a)))
        center = h * axis
        # Condition the orthonormal basis with a well-separated reference.
        e1 = np.cross(axis, _Z if abs(axis[2]) < 0.8 else _X)
        e1 *= sqrt(max(0.0, 1 - h * h)) / _norm(e1)
        e2 = np.cross(axis, e1)
        coefficients = _trig_coefficients(a, wrist, pointing, center, e1, e2)
        angles = _root_angles(coefficients)
        if not angles and any(
            abs(_poly(poly, x)) <= 4 * _GEOMETRY_TOL
            for _, poly in _charts(coefficients) for x in _partitions(poly)
        ):
            return Direction(None, singular=singular)
        candidates = [center + cos(t) * e1 + sin(t) * e2 for t in angles]

    for u in candidates:
        q, vertical = _angles(a, b, wrist, pointing, u)
        pose = fk("C", scaled, q)
        if _norm(pose.position - target) <= _FK_TOL and (
            _norm(pose.direction - pointing) <= _FK_TOL
        ):
            return Direction(True, q, singular or vertical)
    if candidates or singular:
        # A numerical candidate that cannot be lifted is missing evidence.
        return Direction(None, singular=singular)
    return Direction(False)


def solve(lengths: Lengths, p: ArrayLike, d: ArrayLike) -> Vector | None:
    """Return an FK-verified source pose for use as a closure seed."""
    return direction(lengths, p, d).q


def _inner(a: float, b: float, c: float, radius: float) -> float | None:
    low, high = c - radius, c + radius
    if low < abs(a - b) or high > a + b:
        return None
    if a == b:
        return 2 * a * c - radius**2 - c**2 - 2 * abs(a - c) * radius
    if low > 0:
        projections = [abs(w + (b - a) * (b + a) / w) / (2 * b) for w in (low, high)]
        return low / high - max(projections)
    return None


def _missing(a: float, c: float, r: float, z: float) -> float:
    """Lower bound for g in d=(-4/5,3/5,0) in the target meridian, a=b."""
    wrist2 = r**2 + c**2 + 1.6 * r * c + z**2
    if wrist2 > (2 * a) ** 2:
        return sqrt(wrist2) - 2 * a
    circle = sqrt(max(0.0, 1 - wrist2 / (2 * a) ** 2))
    height = abs(z)
    return 0.3 * r - a * circle - (height / (2 * a) + circle) * circle * (0.6 * r + height)


def classify(lengths: Lengths, p: ArrayLike) -> Workspace:
    """Ideal all-assembly workspace class, retaining uncertified targets as UNKNOWN."""
    (a, b, c), target = _geometry(lengths, p)
    r, z = hypot(*target[:2]), float(target[2])
    rho = hypot(r, z)
    total = a + b + c
    reach = min(total - rho, rho - max(0.0, 2 * max(a, b, c) - total))
    full = min(a + b - c - rho, abs(rho - c) - abs(a - b))
    if reach < -_GEOMETRY_TOL:
        return Workspace("NONE", "ANALYTICAL_CLOSED_FORM", -reach)
    if reach < 0:
        return Workspace("UNKNOWN", "UNKNOWN")
    if full < -_GEOMETRY_TOL:
        return Workspace("PARTIAL", "ANALYTICAL_CLOSED_FORM", -full)
    if r == 0 and full >= 0:
        return Workspace("FULL", "ANALYTICAL_CLOSED_FORM", full)
    margin = _inner(a, b, c, rho)
    if margin is not None and margin >= 0:
        return Workspace("FULL", "CERTIFIED_BOUND", min(margin, max(0.0, full)))
    if a == b and c > 0 and (missing := _missing(a, c, r, z)) > _GEOMETRY_TOL:
        return Workspace("PARTIAL", "CERTIFIED_BOUND", missing)
    return Workspace("UNKNOWN", "UNKNOWN")


def _sqrt_upper(value: Fraction) -> Fraction:
    denominator = 10**9
    scaled = value * denominator**2
    lower = isqrt(scaled.numerator // scaled.denominator)
    return Fraction(lower + (lower**2 < scaled), denominator)


def _certified_cell(r0: Fraction, r1: Fraction, z0: Fraction, z1: Fraction) -> str:
    """Certify an entire closed meridional box for a=b=1, c=1/2."""
    z_min = Fraction(0) if z0 <= 0 <= z1 else min(abs(z0), abs(z1))
    z_max = max(abs(z0), abs(z1))
    radius_min2, radius_max2 = r0**2 + z_min**2, r1**2 + z_max**2
    if radius_min2 > Fraction(25, 4):
        return "N"
    if radius_max2 <= Fraction(1, 4):
        return "F"
    if radius_max2 > Fraction(25, 4):
        return "U"
    if radius_min2 > Fraction(9, 4):
        return "P"

    # A fixed rational unit d=(-4/5,3/5,0) in meridional coordinates.
    wrist_min2 = r0**2 + Fraction(1, 4) + Fraction(4, 5) * r0 + z_min**2
    if wrist_min2 > 4:
        return "W"
    s = _sqrt_upper(1 - wrist_min2 / 4)
    lower = (
        Fraction(3, 10) * r0
        - s
        - (z_max / 2 + s) * s * (Fraction(3, 5) * r1 + z_max)
    )
    return "W" if lower > 0 else "U"


def certified_map() -> dict[str, object]:
    step = Fraction(1, 20)
    columns, row_count = 56, 112
    z0 = -(row_count // 2) * step
    rows = [
        "".join(
            _certified_cell(col * step, (col + 1) * step, z0 + row * step, z0 + (row + 1) * step)
            for col in range(columns)
        )
        for row in range(row_count)
    ]
    # Refine all unresolved boxes once, with a hard budget below 20k evaluations.
    refinements: list[tuple[int, int, str]] = []
    display_counts = {code: 0 for code in "FWPNU"}
    unknown_volume = Fraction(0)
    evaluations = columns * row_count
    half = step / 2
    for row_index, row in enumerate(rows):
        for col, code in enumerate(row):
            if code != "U":
                display_counts[code] += 1
                continue
            r, z = col * step, z0 + row_index * step
            children = "".join(
                _certified_cell(r + dr, r + dr + half, z + dz, z + dz + half)
                for dz in (0, half) for dr in (0, half)
            )
            evaluations += 4
            if children == "UUUU":
                unknown_volume += ((r + step)**2 - r**2) * step
                display_counts["U"] += 1
                continue
            refinements.append((row_index, col, children))
            for index, child in enumerate(children):
                display_counts[child] += 1
                if child == "U":
                    low_r = r + index % 2 * half
                    unknown_volume += ((low_r + half)**2 - low_r**2) * half
    codes = {
        "F": "Certified full-pointing inner bound",
        "W": "Partial with certified missing direction",
        "P": "Partial outside the necessary full-pointing envelope",
        "N": "Unreachable",
        "U": "Unknown",
    }
    return {
        "schema": "pl-abcd-c-map-v1",
        "lengths": [1, 1, 0.5],
        "r0": 0,
        "z0": float(z0),
        "step": float(step),
        "columns": columns,
        "rows": rows,
        "codes": codes,
        "counts": {code: sum(row.count(code) for row in rows) for code in codes},
        "refinements": refinements,
        "displayCounts": display_counts,
        "unknownVolumeOverPi": str(unknown_volume),
        "budget": {"cells": evaluations, "limit": 20000, "solves": 0},
        "proof": "Exact rational closed-box bounds in meridional coordinates; no IK solves.",
        "softwareSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", required=True, type=Path)
    target = parser.parse_args().map
    encoded = json.dumps(certified_map(), indent=2)
    if target.suffix == ".js":
        encoded = f"globalThis.PointingFamiliesCMap = {encoded};"
    target.write_text(encoded + "\n", encoding="utf-8")


if __name__ == "__main__":
    _main()
