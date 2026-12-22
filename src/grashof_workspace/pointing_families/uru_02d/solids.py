"""Extract numerical inner cells and audit their serialized boundary."""

from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice, pairwise
from math import cos, floor, isfinite, pi, sin, tau
from pathlib import Path

import numpy as np

XYZ = tuple[float, float, float]
Face = tuple[int, int, int]
Dims = ((2, 1), (0, 2), (0, 1))


@dataclass(frozen=True)
class Block:
    lower: XYZ
    upper: XYZ
    source: str


@dataclass(frozen=True)
class Rectangle:
    axis: int
    fixed: float
    u: tuple[float, float]
    v: tuple[float, float]
    sign: int
    source: str

    def point(self, u: float, v: float) -> XYZ:
        a, b = Dims[self.axis]
        xyz = [0.0, 0.0, 0.0]
        xyz[self.axis], xyz[a], xyz[b] = self.fixed, u, v
        return xyz[0], xyz[1], xyz[2]

    def corners(self) -> tuple[XYZ, ...]:
        return tuple(self.point(u, v) for u, v in (
            (self.u[0], self.v[0]), (self.u[1], self.v[0]),
            (self.u[1], self.v[1]), (self.u[0], self.v[1]),
        ))


def exposed(rectangles: list[Rectangle]) -> Iterable[Rectangle]:
    """Cancel only oppositely oriented faces that cover the same area."""
    events: dict[float, list[tuple[int, Rectangle]]] = defaultdict(list)
    for rect in rectangles:
        events[rect.u[0]].append((1, rect))
        events[rect.u[1]].append((-1, rect))
    active: set[Rectangle] = set()
    for left, right in pairwise(sorted(events)):
        for change, rect in events[left]:
            if change == 1:
                active.add(rect)
            else:
                active.remove(rect)
        v_events: dict[float, list[tuple[int, Rectangle]]] = defaultdict(list)
        for rect in active:
            v_events[rect.v[0]].append((1, rect))
            v_events[rect.v[1]].append((-1, rect))
        sides: dict[int, set[Rectangle]] = {-1: set(), 1: set()}
        for low, high in pairwise(sorted(v_events)):
            for change, rect in v_events[low]:
                if change == 1:
                    sides[rect.sign].add(rect)
                else:
                    sides[rect.sign].remove(rect)
            if max(map(len, sides.values())) > 1:
                raise ValueError("inner cells overlap")
            if bool(sides[-1]) != bool(sides[1]):
                rect = next(iter(sides[-1] or sides[1]))
                yield Rectangle(rect.axis, rect.fixed, (left, right), (low, high),
                                rect.sign, rect.source)


def face_rectangles(
    blocks: Iterable[Block], seam: float | None, facets: int,
) -> Iterable[Rectangle]:
    planes: dict[tuple[int, float], list[Rectangle]] = defaultdict(list)
    seen: set[tuple[XYZ, XYZ]] = set()
    for block in blocks:
        if (any(not isfinite(x) for x in (*block.lower, *block.upper))
                or any(a >= b for a, b in zip(block.lower, block.upper, strict=True))):
            raise ValueError("block must have positive finite extent")
        if (block.lower, block.upper) in seen:
            raise ValueError("duplicate inner cell")
        seen.add((block.lower, block.upper))
        if seam is not None and (block.lower[0] < 0 or block.lower[1] < seam
                                 or block.upper[1] > seam + tau):
            raise ValueError("inner cell outside the cylindrical domain")
        for axis, (u, v) in enumerate(Dims):
            for bounds, sign in ((block.lower, -1), (block.upper, 1)):
                fixed = bounds[axis]
                if seam is not None and axis == 0 and fixed == 0:
                    continue
                if seam is not None and axis == 1 and fixed == seam + tau:
                    fixed = seam
                planes[axis, fixed].append(Rectangle(
                    axis, fixed, (block.lower[u], block.upper[u]),
                    (block.lower[v], block.upper[v]), sign, block.source,
                ))
    angular_ticks = [] if seam is None else [seam + tau*i/facets for i in range(1, facets)]
    for key in sorted(planes):
        for rect in exposed(planes[key]):
            if seam is None or rect.axis == 1:
                yield rect
                continue
            # Dims places theta second for both curved/cap face families.
            cuts = angular_ticks[bisect_right(angular_ticks, rect.v[0]):
                                 bisect_left(angular_ticks, rect.v[1])]
            for angle in pairwise((rect.v[0], *cuts, rect.v[1])):
                yield Rectangle(rect.axis, rect.fixed, rect.u, angle, rect.sign, rect.source)


def export_solid(
    path: Path, blocks: Iterable[Block], method: str, *, seam: float | None = None,
    facets: int = 240, max_faces: int | None = None,
) -> dict[str, object]:
    """Conform faces at shared edges, then map angular faces onto common chords."""
    if not method or not all(c.isalnum() or c in "-_" for c in method):
        raise ValueError("invalid method name")
    if seam is not None and (not isfinite(seam) or facets < 8):
        raise ValueError("invalid angular tessellation")
    if path.exists():
        raise FileExistsError(path)
    rectangles = face_rectangles(blocks, seam, facets)
    rects = tuple(rectangles if max_faces is None else islice(rectangles, max_faces//3+1))
    if max_faces is not None and len(rects) > max_faces//3:
        return {"status": "WITHHELD", "reason": "conforming boundary exceeds the extraction budget",
                "face_limit": max_faces, "rectangles_examined": len(rects)}
    lines: dict[tuple[int, float, float], set[float]] = defaultdict(set)

    def line(a: XYZ, b: XYZ) -> tuple[int, float, float]:
        axis = next(i for i in range(3) if a[i] != b[i])
        fixed = [seam if i == 1 and seam is not None and value == seam + tau else value
                 for i, value in enumerate(a) if i != axis]
        return axis, fixed[0], fixed[1]

    for rect in rects:
        corners = rect.corners()
        for a, b in pairwise((*corners, corners[0])):
            key = line(a, b)
            lines[key].update((a[key[0]], b[key[0]]))
    line_ticks = {key: sorted(values) for key, values in lines.items()}
    vertices: dict[XYZ, int] = {}
    faces: list[tuple[Face, str]] = []

    def xyz(p: XYZ) -> XYZ:
        if seam is None:
            return p
        radius, theta, height = p
        if radius == 0:
            return 0.0, 0.0, height
        theta = seam if theta == seam + tau else theta
        step = tau / facets
        j = max(0, min(facets-1, floor((theta-seam)/step)))
        low, high = seam + tau*j/facets, seam + tau*(j+1)/facets
        fraction = (theta-low)/(high-low)
        end = seam if j+1 == facets else high
        return (radius*((1-fraction)*cos(low)+fraction*cos(end)),
                radius*((1-fraction)*sin(low)+fraction*sin(end)), height)

    def vertex(point: XYZ) -> int:
        return vertices.setdefault(xyz(point), len(vertices) + 1)

    for rect in rects:
        corners = rect.corners()
        polygon = []
        for a, b in pairwise((*corners, corners[0])):
            key = line(a, b)
            axis = key[0]
            ascending = a[axis] < b[axis]
            ordered = line_ticks[key]
            low, high = sorted((a[axis], b[axis]))
            ticks = ordered[bisect_left(ordered, low):bisect_right(ordered, high)]
            if not ascending:
                ticks.reverse()
            for t in ticks:
                if (a[axis] <= t < b[axis] if ascending else b[axis] < t <= a[axis]):
                    coords = list(a)
                    coords[axis] = t
                    index = vertex((coords[0], coords[1], coords[2]))
                    if not polygon or index != polygon[-1]:
                        polygon.append(index)
        if len(polygon) > 1 and polygon[0] == polygon[-1]:
            polygon.pop()
        if len(polygon) < 3:
            continue
        u, v = Dims[rect.axis]
        if (1 if (u+1) % 3 == v else -1) != rect.sign:
            polygon.reverse()
        center = vertex(rect.point(sum(rect.u)/2, sum(rect.v)/2))
        for i, j in pairwise((*polygon, polygon[0])):
            if center != i and center != j and i != j:
                faces.append(((center, i, j), rect.source))
                if max_faces is not None and len(faces) > max_faces:
                    return {"status": "WITHHELD", "reason": "conforming boundary exceeds the face budget",
                            "face_limit": max_faces}
    if not faces:
        return {"status": "UNAVAILABLE", "reason": "no positive-volume inner cells"}
    with path.open("x", encoding="ascii") as file:
        file.write(f"o method={method}\n")
        for x, y, z in vertices:
            file.write(f"v {x!r} {y!r} {z!r}\n")
        for (a, b, c), _ in faces:
            file.write(f"f {a} {b} {c}\n")
    return {"status": "EXPERIMENTAL", "vertices": len(vertices), "faces": len(faces),
            "face_sources": [source for _, source in faces],
            "boundary_role": "inner estimate interface",
            "chord_error_per_radius": 0 if seam is None else 1-cos(pi/facets)}


class MeshReader:
    """Independent strict OBJ parser with parity and signed winding votes."""

    def __init__(self, path: Path) -> None:
        method = ""
        vertices = []
        faces: list[Face] = []
        for raw in path.read_text(encoding="ascii").splitlines():
            if raw.startswith("# {"):
                data = json.loads(raw[2:])
                if data.get("method") in {"A-refined", "A-fast"} and not method:
                    method = data["method"]
            words = raw.split()
            if not words or words[0].startswith("#"):
                continue
            kind, *value = words
            if kind == "o" and len(value) == 1 and value[0].startswith("method="):
                if method:
                    raise ValueError("duplicate method declaration")
                method = value[0].removeprefix("method=")
            elif kind == "v" and len(value) == 3:
                p = tuple(map(float, value))
                if not all(map(isfinite, p)):
                    raise ValueError("nonfinite OBJ coordinate")
                vertices.append(p)
            elif kind == "f" and len(value) == 3:
                i, j, k = (int(token) for token in value)
                if min(i, j, k) < 1 or max(i, j, k) > len(vertices):
                    raise ValueError("OBJ face references an unavailable vertex")
                faces.append((i-1, j-1, k-1))
            else:
                raise ValueError("unsupported OBJ row")
        if not method or not vertices or not faces:
            raise ValueError("empty OBJ or missing method")
        self.method = method
        self.vertices = np.asarray(vertices)
        self.triangles = self.vertices[np.asarray(faces, dtype=int)]
        self.normals = np.cross(self.triangles[:, 1]-self.triangles[:, 0],
                                self.triangles[:, 2]-self.triangles[:, 0])
        self.minima, self.maxima = self.triangles.min(axis=1), self.triangles.max(axis=1)
        self.scale = float(np.max(np.ptp(self.vertices, axis=0)))
        self.volume = float(np.einsum("ij,ij->i", self.triangles[:, 0], self.normals).sum()/6)
        self.components, defects = self._topology(faces, len(vertices))
        self.defects = defects | {
            "duplicate_vertices": len(vertices) - len(set(vertices)),
            "degenerate_faces": int(np.count_nonzero(np.linalg.norm(self.normals, axis=1) == 0)),
            "bad_volume": int(not isfinite(self.volume) or self.volume <= 0),
        }
        self.valid = not any(self.defects.values())

    @staticmethod
    def _topology(faces: list[Face], vertex_count: int) -> tuple[int, dict[str, int]]:
        edges: dict[tuple[int, int], list[int]] = defaultdict(list)
        signs: Counter[tuple[int, int]] = Counter()
        fans: list[set[int]] = [set() for _ in range(vertex_count)]
        connections: list[list[tuple[int, int, int]]] = [[] for _ in faces]
        for i, (a, b, c) in enumerate(faces):
            for j, k in ((a,b), (b,c), (c,a)):
                key = (min(j,k), max(j,k))
                edges[key].append(i)
                signs[key] += 1 if j < k else -1
                fans[j].add(i)
        for (j, k), ids in edges.items():
            if len(ids) == 2:
                f, g = ids
                connections[f].append((g,j,k))
                connections[g].append((f,j,k))

        def visit(todo: set[int], vertex: int | None = None) -> None:
            queue = [todo.pop()]
            while queue:
                for other, a, b in connections[queue.pop()]:
                    if other in todo and (vertex is None or vertex == a or vertex == b):
                        todo.remove(other)
                        queue.append(other)

        count, remaining = 0, set(range(len(faces)))
        while remaining:
            visit(remaining)
            count += 1
        broken_fans = 0
        for vertex, members in enumerate(fans):
            if members:
                visit(members, vertex)
                broken_fans += bool(members)
        return count, {
            "open_edges": sum(len(ids) == 1 for ids in edges.values()),
            "nonmanifold_edges": sum(len(ids) > 2 for ids in edges.values()),
            "misoriented_edges": sum(sign != 0 for sign in signs.values()),
            "nonmanifold_vertices": broken_fans,
        }

    def lookup(self, point: XYZ) -> str:
        if not self.valid or not all(map(isfinite, point)):
            return "AMBIGUOUS"
        p = np.asarray(point)
        tol = 128*np.finfo(float).eps*self.scale
        a, b, c = (self.triangles[:, i]-p for i in range(3))
        candidates = np.flatnonzero(np.all((self.minima-tol <= p) & (p <= self.maxima+tol), axis=1))
        for i in candidates:
            normal = self.normals[i]
            norm = np.linalg.norm(normal)
            if (abs(a[i] @ normal) <= tol*norm
                    and all(np.cross(y-x, -x) @ normal >= -tol*norm*np.linalg.norm(y-x)
                            for x, y in ((a[i], b[i]), (b[i], c[i]), (c[i], a[i])))):
                return "AMBIGUOUS"
        winding = float((2*np.arctan2(
            np.einsum("ij,ij->i", a, np.cross(b,c)),
            np.linalg.norm(a, axis=1)*np.linalg.norm(b, axis=1)*np.linalg.norm(c, axis=1)
            + np.einsum("ij,ij->i", a,b)*np.linalg.norm(c, axis=1)
            + np.einsum("ij,ij->i", b,c)*np.linalg.norm(a, axis=1)
            + np.einsum("ij,ij->i", c,a)*np.linalg.norm(b, axis=1),
        )).sum()/(4*pi))
        if not (abs(winding) < 1e-7 or abs(winding-1) < 1e-7):
            return "AMBIGUOUS"
        e1, e2 = b-a, c-a
        votes = []
        for direction in ((1., .371267, .239481), (.25161, 1., -.47739), (-.3131, .27183, 1.)):
            ray = np.asarray(direction)
            h = np.cross(ray, e2)
            denom = np.einsum("ij,ij->i", e1, h)
            usable = np.abs(denom) > tol*np.linalg.norm(self.normals, axis=1)
            factor = np.divide(1, denom, out=np.zeros_like(denom), where=usable)
            cross = np.cross(-a, e1)
            u = -np.einsum("ij,ij->i", a,h)*factor
            v = (cross @ ray)*factor
            dist = np.einsum("ij,ij->i", e2,cross)*factor
            floating = 1e-10
            possible = usable & (dist > tol) & (u >= -floating) & (v >= -floating) & (u+v <= 1+floating)
            if np.any(possible & ((u <= floating) | (v <= floating) | (u+v >= 1-floating))):
                continue
            votes.append(int(np.count_nonzero(possible)) % 2)
        target = int(winding > .5)
        return ("IN" if target else "OUT") if votes and set(votes) == {target} else "AMBIGUOUS"
