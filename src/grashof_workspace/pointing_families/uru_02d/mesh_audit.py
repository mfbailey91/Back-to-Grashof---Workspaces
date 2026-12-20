"""Read-only diagnostics of serialized triangle surfaces."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class Defects:
    duplicates: int
    zero_area: int
    open_edges: int
    nonmanifold_edges: int
    orientation_edges: int
    components: int


class Surface:
    def __init__(self, vertices: list[list[float]], faces: list[tuple[int, int, int]]):
        if not vertices or not faces:
            raise ValueError("expected a nonempty triangular OBJ")
        points = np.asarray(vertices)
        if not np.isfinite(points).all() or any(
            min(face) < 0 or max(face) >= len(points) for face in faces
        ):
            raise ValueError("invalid OBJ coordinates or face indices")
        self.triangles = points[np.asarray(faces)]
        self.scale = max(float(np.max(np.ptp(points, axis=0))), np.finfo(float).tiny)
        self.areas = np.linalg.norm(np.cross(self.triangles[:, 1] - self.triangles[:, 0],
                                             self.triangles[:, 2] - self.triangles[:, 0]),
                                    axis=1) / 2
        self.defects = self._structure(faces)

    @staticmethod
    def load(path: Path) -> Surface:
        vertices: list[list[float]] = []
        faces: list[tuple[int, int, int]] = []
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                fields = line.split()
                if not fields or fields[0] not in {"v", "f"}:
                    continue
                if len(fields) != 4:
                    raise ValueError("expected triangular OBJ with XYZ vertices")
                _, a, b, c = fields
                if fields[0] == "v":
                    vertices.append([float(a), float(b), float(c)])
                else:
                    faces.append((int(a.split("/")[0]) - 1, int(b.split("/")[0]) - 1,
                                  int(c.split("/")[0]) - 1))
        return Surface(vertices, faces)

    def _structure(self, faces: list[tuple[int, int, int]]) -> Defects:
        edges: dict[tuple[int, int], list[tuple[int, bool]]] = {}
        parent = list(range(len(faces)))

        def root(index: int) -> int:
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        for index, (a, b, c) in enumerate(faces):
            for u, v in ((a, b), (b, c), (c, a)):
                neighbours = edges.setdefault((min(u, v), max(u, v)), [])
                if neighbours:
                    parent[root(index)] = root(neighbours[0][0])
                neighbours.append((index, u < v))
        return Defects(
            len(faces) - len({tuple(sorted(face)) for face in faces}),
            int(np.count_nonzero(self.areas == 0.0)),
            sum(len(edge) == 1 for edge in edges.values()),
            sum(len(edge) > 2 for edge in edges.values()),
            sum(len(edge) == 2 and edge[0][1] == edge[1][1] for edge in edges.values()),
            len({root(index) for index in range(len(faces))}),
        )

    def parity(self, point: tuple[float, float, float]) -> str:
        d = self.defects
        if any((d.open_edges, d.nonmanifold_edges, d.orientation_edges, d.duplicates, d.zero_area)):
            return "AMBIGUOUS"
        a, b, c = np.moveaxis((self.triangles - point) / self.scale, 1, 0)
        ab, ac = b - a, c - a
        eps = 2e-10
        votes = []
        for direction in ((0.173, 0.259, 1), (-0.346, -0.277, 1), (0.4, -0.32, 1)):
            h = np.cross(direction, ac)
            det = np.einsum("ij,ij->i", ab, h)
            valid = np.abs(det) > 1e-16
            inv = np.divide(1.0, det, where=valid, out=np.zeros_like(det))
            u = np.einsum("ij,ij->i", -a, h) * inv
            q = np.cross(-a, ab)
            v = np.einsum("ij,j->i", q, direction) * inv
            t = np.einsum("ij,ij->i", ac, q) * inv
            edge = np.minimum(np.minimum(u, v), 1 - u - v)
            hits = valid & (edge >= -eps) & (t >= -eps)
            if np.any(hits & ((edge <= eps) | (t <= eps))):
                return "AMBIGUOUS"
            votes.append(int(np.count_nonzero(hits)) % 2)
        # Solid-angle winding provides a calculation independent of ray parity.
        la, lb, lc = (np.linalg.norm(v, axis=1) for v in (a, b, c))
        numerator = np.einsum("ij,ij->i", a, np.cross(b, c))
        denominator = (la * lb * lc + np.einsum("ij,ij->i", a, b) * lc
                       + np.einsum("ij,ij->i", a, c) * lb
                       + np.einsum("ij,ij->i", b, c) * la)
        winding = abs(float(np.sum(np.arctan2(numerator, denominator)))) / (2 * np.pi)
        if not all(v == votes[0] for v in votes) or abs(winding - votes[0]) > 1e-7:
            return "AMBIGUOUS"
        return "IN" if votes[0] else "OUT"

    def area_samples(self, count: int, seed: int) -> NDArray[np.float64]:
        rng = np.random.default_rng(seed)
        triangles = self.triangles[rng.choice(len(self.areas), size=count,
                                              p=self.areas / self.areas.sum())]
        first, second = rng.random((2, count))
        root = np.sqrt(first)
        weights = np.stack((1 - root, root * (1 - second), root * second), axis=1)
        result: NDArray[np.float64] = np.sum(triangles * weights[:, :, None], axis=1)
        return result

    def horizontal_cut(self, z: float) -> list[list[list[float]]]:
        """Intersect serialized faces with a plane, retaining unordered line segments."""
        triangles = self.triangles[
            (self.triangles[:, :, 2].min(axis=1) <= z)
            & (self.triangles[:, :, 2].max(axis=1) >= z)
        ]
        segments = []
        for triangle in triangles:
            hits: list[list[float]] = []
            for a, b in zip(triangle, np.roll(triangle, -1, axis=0), strict=True):
                da, db = a[2] - z, b[2] - z
                if da == 0:
                    hits.append(a[:2].tolist())
                if (da < 0 < db) or (db < 0 < da):
                    hits.append((a[:2] + (b[:2] - a[:2]) * (da / (da - db))).tolist())
            if len(hits) == 2 and hits[0] != hits[1]:
                segments.append(hits)
        return segments


def score(probes: Iterable[tuple[str, str]]) -> dict[str, int]:
    totals: Counter[str] = Counter(queries=0, false_inclusion=0, missed_reach=0,
                                   reference_unknown=0, method_open=0,
                                   membership_ambiguous=0, conservative_errors=0)
    for reference, method in probes:
        totals["queries"] += 1
        if reference not in {"YES", "NO"}:
            totals["reference_unknown"] += 1
        if method in {"OPEN", "UNSUPPORTED"}:
            totals["method_open"] += 1
        if method == "AMBIGUOUS":
            totals["membership_ambiguous"] += 1
        if reference not in {"YES", "NO"}:
            continue
        if method == "IN" and reference == "NO":
            totals["false_inclusion"] += 1
        elif method == "OUT" and reference == "YES":
            totals["missed_reach"] += 1
        elif method in {"IN", "OUT"}:
            continue
        totals["conservative_errors"] += 1
    return dict(totals)
