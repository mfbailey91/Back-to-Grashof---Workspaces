"""Triangle intersections on rational wire coordinates."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from numbers import Integral, Real
from typing import TypeVar

Coordinate = int | float | str | Decimal | Fraction
Exact = tuple[Fraction, Fraction, Fraction]
Point2 = tuple[Fraction, Fraction]
FloatPoint = tuple[float, float, float]
Face = tuple[int, int, int]
Triangle = tuple[Exact, Exact, Exact]
T = TypeVar("T", Fraction, float)


def subtract(p: tuple[T, T, T], q: tuple[T, T, T]) -> tuple[T, T, T]:
    return p[0] - q[0], p[1] - q[1], p[2] - q[2]


def cross(p: tuple[T, T, T], q: tuple[T, T, T]) -> tuple[T, T, T]:
    return p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]


def dot(p: tuple[T, T, T], q: tuple[T, T, T]) -> T:
    return p[0] * q[0] + p[1] * q[1] + p[2] * q[2]


def normal(triangle: Triangle) -> Exact:
    a, b, c = triangle
    return cross(subtract(b, a), subtract(c, a))


def interpolate(a: Exact, b: Exact, t: Fraction) -> Exact:
    return a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2])


def as_point(raw: Sequence[Coordinate]) -> Exact:
    if len(raw) != 3 or any(isinstance(value, bool) for value in raw):
        raise ValueError("expected three finite wire coordinates")

    def fraction(value: Coordinate) -> Fraction:
        if isinstance(value, Integral):
            return Fraction(int(value))
        if isinstance(value, (str, Fraction, Decimal)):
            return Fraction(value)
        if isinstance(value, Real):
            return Fraction(*value.as_integer_ratio())
        raise ValueError("unsupported wire coordinate type")

    try:
        return fraction(raw[0]), fraction(raw[1]), fraction(raw[2])
    except (ValueError, TypeError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("invalid wire coordinate") from exc


def as_face(raw: Sequence[int], n: int) -> Face:
    if len(raw) != 3 or any(isinstance(i, bool) or not isinstance(i, Integral) for i in raw):
        raise ValueError("expected three integer vertex IDs")
    f = int(raw[0]), int(raw[1]), int(raw[2])
    if min(f) < 0 or max(f) >= n:
        raise ValueError("vertex ID outside mesh")
    return f


class Points:
    """Cache literal fractions. Float boxes only prune strictly separated pairs."""

    def __init__(self, vertices: Sequence[Sequence[Coordinate]]) -> None:
        self.exact = [as_point(row) for row in vertices]
        try:
            self.bounds = [(float(x), float(y), float(z)) for x, y, z in self.exact]
        except OverflowError as exc:
            raise ValueError("wire coordinate outside supported binary64 broad phase") from exc
        self.filterable = [
            all(
                f == q and (not f or 1e-50 <= abs(f) <= 1e50)
                for f, q in zip(box, point, strict=True)
            )
            for point, box in zip(self.exact, self.bounds, strict=True)
        ]

    def triangle(self, f: Face) -> Triangle:
        return self.exact[f[0]], self.exact[f[1]], self.exact[f[2]]

    def side(self, f: Face, p: int) -> int:
        if p in f:
            return 0
        a, b, c = self.triangle(f)
        if self.filterable[p] and all(self.filterable[i] for i in f):
            origin = self.bounds[f[0]]
            u = subtract(self.bounds[f[1]], origin)
            v = subtract(self.bounds[f[2]], origin)
            w = subtract(self.bounds[p], origin)
            terms = (u[1] * v[2], u[2] * v[1], u[2] * v[0], u[0] * v[2], u[0] * v[1], u[1] * v[0])
            magnitude = sum(
                (abs(terms[2 * i]) + abs(terms[2 * i + 1])) * abs(w[i]) for i in range(3)
            )
            det = sum((terms[2 * i] - terms[2 * i + 1]) * w[i] for i in range(3))
            # Conservative orient3d roundoff filter. The coordinate guard keeps
            # differences and products in the normal IEEE binary64 range.
            if abs(det) > 8 * math.ulp(1.0) * magnitude:
                return 1 if det > 0 else -1
        d = dot(cross(subtract(b, a), subtract(c, a)), subtract(self.exact[p], a))
        return (d > 0) - (d < 0)


def project(p: Exact, axis: int) -> Point2:
    return p[(axis + 1) % 3], p[(axis + 2) % 3]


def turn(a: Point2, b: Point2, c: Point2) -> Fraction:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def projected_membership(p: Exact, triangle: Triangle, axis: int) -> tuple[bool, bool]:
    a, b, c = (project(x, axis) for x in triangle)
    q = project(p, axis)
    turns = (turn(a, b, q), turn(b, c, q), turn(c, a, q))
    return min(turns) >= 0 or max(turns) <= 0, min(turns) > 0 or max(turns) < 0


def edges() -> tuple[tuple[int, int], ...]:
    return (0, 1), (1, 2), (2, 0)


def coplanar_points(first: Triangle, second: Triangle, axis: int) -> set[Exact]:
    points = {p for p in first if projected_membership(p, second, axis)[0]}
    points.update(p for p in second if projected_membership(p, first, axis)[0])
    for i, j in edges():
        a, b = project(first[i], axis), project(first[j], axis)
        for k, m in edges():
            c, d = project(second[k], axis), project(second[m], axis)
            s0, s1, t0, t1 = turn(c, d, a), turn(c, d, b), turn(a, b, c), turn(a, b, d)
            if s0 * s1 < 0 and t0 * t1 < 0:
                points.add(interpolate(first[i], first[j], s0 / (s0 - s1)))
    # Collinear edge contacts and endpoint intersections are already in the
    # first two membership sets. Only interior edge crossings need solving.
    return points


def segment_contains(p: Exact, a: Exact, b: Exact) -> bool:
    return not any(cross(subtract(p, a), subtract(b, a))) and all(
        min(v, w) <= x <= max(v, w) for x, v, w in zip(p, a, b, strict=True)
    )


def outside_simplex(p: Exact, shared: tuple[Exact, ...]) -> bool:
    if len(shared) == 2:
        return not segment_contains(p, shared[0], shared[1])
    return p not in shared


def transverse_points(first: Triangle, second: Triangle, n: Exact) -> dict[Exact, bool]:
    axis = max(range(3), key=lambda i: abs(n[i]))
    signed = [dot(n, subtract(p, second[0])) for p in first]
    cuts = dict.fromkeys((p for p, d in zip(first, signed, strict=True) if not d), False)
    for i, j in edges():
        s, t = signed[i], signed[j]
        if s * t < 0:
            cuts[interpolate(first[i], first[j], s / (s - t))] = True
    result = {}
    for p, crosses_plane in cuts.items():
        inside, strict = projected_membership(p, second, axis)
        if inside:
            result[p] = crosses_plane and strict
    return result


@dataclass(frozen=True)
class Contact:
    kind: str
    point: Exact


def intersection(points: Points, first: Face, second: Face) -> Contact | None:
    common = set(first) & set(second)
    for a, b in ((first, second), (second, first)):
        signs = [points.side(a, index) for index in b]
        # Intersection with the carrier plane then lies in the shared simplex.
        if (min(signs) >= 0 or max(signs) <= 0) and all(
            sign or index in common for sign, index in zip(signs, b, strict=True)
        ):
            return None
    a_xyz, b_xyz = points.triangle(first), points.triangle(second)
    a_n, b_n = normal(a_xyz), normal(b_xyz)
    shared = tuple(points.exact[i] for i in sorted(common))
    if not any(cross(a_n, b_n)):
        if dot(a_n, subtract(b_xyz[0], a_xyz[0])):
            return None
        axis = max(range(3), key=lambda i: abs(a_n[i]))
        contacts = sorted(coplanar_points(a_xyz, b_xyz, axis))
        for p in contacts:
            if outside_simplex(p, shared):
                has_area = any(
                    turn(project(p, axis), project(q, axis), project(r, axis))
                    for q, r in combinations(contacts, 2)
                )
                if has_area:
                    return Contact("coplanar-overlap", p)
                return Contact("overlap-beyond-simplex" if shared else "nonincident-contact", p)
        return None
    a_cuts, b_cuts = transverse_points(a_xyz, b_xyz, b_n), transverse_points(b_xyz, a_xyz, a_n)
    candidates = sorted(p for p in a_cuts.keys() | b_cuts.keys() if outside_simplex(p, shared))
    for p in candidates:
        if a_cuts.get(p, False) or b_cuts.get(p, False):
            return Contact("strict-piercing", p)
    if candidates:
        return Contact("overlap-beyond-simplex" if shared else "nonincident-contact", candidates[0])
    return None
