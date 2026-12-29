"""Independent intersections on the values stored in an exported mesh."""
from base64 import b64decode
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from gzip import decompress
import json
from math import fsum

import numpy as np


def vector(values):
    return tuple(Q(value) for value in values)


def add(a, b):
    return tuple(x+y for x, y in zip(a, b, strict=True))


def subtract(a, b):
    return tuple(x-y for x, y in zip(a, b, strict=True))


def scale(a, s):
    return tuple(x*s for x in a)


def dot(a, b):
    return sum(x*y for x, y in zip(a, b, strict=True))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def segment_point(a, b, t):
    return add(a, scale(subtract(b, a), t))


@dataclass(eq=False)
class TriangleMesh:
    xyz: np.ndarray
    faces: np.ndarray
    points: np.ndarray
    exact_tokens: list | None = None
    exact_point_tokens: list | None = None

    def __post_init__(self):
        if (self.xyz.shape[1:] != (3,) or self.points.shape[1:] != (3,) or
            self.faces.shape[1:] != (3,) or not np.isfinite(self.xyz).all() or
            not np.isfinite(self.points).all() or
            (self.faces.size and (self.faces.min() < 0 or self.faces.max() >= len(self.xyz)))):
            raise ValueError("invalid finite geometry")
        tri = self.xyz[self.faces]
        self.lower = tri.min(axis=1)
        self.upper = tri.max(axis=1)

    @lru_cache(maxsize=32768)
    def vertex(self, index):
        if self.exact_tokens is not None:
            return vector(self.exact_tokens[index])
        return vector(map(float, self.xyz[index]))

    def point_coordinates(self):
        """Coordinates as emitted, including literal OBJ decimals."""
        rows = self.exact_point_tokens
        if rows is None:
            rows = (map(float, point) for point in self.points)
        return map(vector, rows)

    def line_candidates(self, p, q):
        start, finish = np.asarray(p, dtype=float), np.asarray(q, dtype=float)
        direction = finish-start
        bound = max(1.0, float(np.max(np.abs((start, finish)))),
                    float(np.max(np.abs(self.xyz))) if self.xyz.size else 0)
        slack = 128*np.finfo(float).eps*bound
        stay = np.ones(len(self.faces), dtype=bool)
        near = np.zeros(len(self.faces))
        far = np.ones(len(self.faces))
        for axis in range(3):
            lower = self.lower[:, axis]-slack
            upper = self.upper[:, axis]+slack
            d = direction[axis]
            if abs(d) <= slack:
                stay &= (lower <= max(start[axis], finish[axis])) & (upper >= min(start[axis], finish[axis]))
            else:
                left, right = (lower-start[axis])/d, (upper-start[axis])/d
                near = np.maximum(near, np.minimum(left, right))
                far = np.minimum(far, np.maximum(left, right))
        return np.flatnonzero(stay & (near <= far+128*np.finfo(float).eps))

    def intersections(self, p, q):
        d = subtract(q, p)
        if not any(d):
            raise ValueError("zero-length observed segment")
        hits = {}
        coplanar = 0
        for i in self.line_candidates(p, q):
            a, b, c = (self.vertex(int(v)) for v in self.faces[i])
            ab, ac = subtract(b, a), subtract(c, a)
            n = cross(ab, ac)
            if not any(n):
                continue
            denom = dot(n, d)
            offset = dot(n, subtract(a, p))
            if not denom:
                if not offset:
                    coplanar += 1
                continue
            t = offset/denom
            if t < 0 or t > 1:
                continue
            x = add(p, scale(d, t))
            sides = (
                dot(n, cross(ab, subtract(x, a))),
                dot(n, cross(subtract(c, b), subtract(x, b))),
                dot(n, cross(subtract(a, c), subtract(x, c))),
            )
            if min(sides) >= 0:
                hits.setdefault(t, []).append({"face": int(i), "boundary": not all(sides),
                                                "orientation": 1 if denom > 0 else -1})
        return hits, coplanar

    def membership(self, p):
        if not len(self.faces):
            return "OPEN"
        span = 2+Q.from_float(float(max(np.max(np.abs(self.xyz)), np.max(np.abs(np.asarray(p, dtype=float))))))
        for direction in ((1, Q(1, 97), Q(1, 193)), (1, Q(-3, 67), Q(2, 109)),
                          (-1, Q(3, 83), Q(-2, 101))):
            hits, overlap = self.intersections(p, add(p, scale(direction, 3*span)))
            if 0 in hits:
                return "OPEN"
            if overlap or any(len(rows) != 1 or rows[0]["boundary"] for rows in hits.values()):
                continue
            oriented = sum(rows[0]["orientation"] for rows in hits.values())
            return {1: "YES", 0: "NO"}.get(oriented, "OPEN")
        return "OPEN"

    def edge(self, p, q, probes, *, contact_kinds=False):
        hits, coplanar = self.intersections(p, q)
        roots = sorted(t for t in hits if 0 < t < 1)
        cuts = [Q(0), *roots, Q(1)]
        cells = [self.membership(segment_point(p, q, (a+b)/2)) for a, b in zip(cuts[:-1], cuts[1:], strict=True)]
        flips, contacts, touches = [], [], []
        unresolved = bool(coplanar or "OPEN" in cells)
        for t, left, right in zip(roots, cells[:-1], cells[1:], strict=True):
            if "OPEN" in (left, right):
                unresolved = True
            elif left != right:
                flips.append(str(t))
            elif contact_kinds and left == "YES":
                touches.append(str(t))
            else:
                contacts.append(str(t))
        boundary_status = "OPEN" if unresolved else "OK"
        samples = []
        for t in probes:
            sample = "OPEN" if t in hits else self.membership(segment_point(p, q, t))
            samples.append([str(t), sample])
            unresolved |= sample == "OPEN"
        result = {"samples": samples, "crossings": flips, "contacts": contacts, "coplanar_candidates": coplanar,
                  "status": "OPEN" if unresolved else "OK", "endpoint_hits": [str(t) for t in hits if t in (0, 1)]}
        if contact_kinds:
            result.update(two_yes_tangencies=touches, boundary_status=boundary_status)
        return result


def wire_mesh(path, key):
    raw = path.read_bytes().strip()
    prefix = b"UruMesh("
    if not raw.startswith(prefix) or not raw.endswith(b");"):
        raise ValueError("wrong display mesh wrapper")
    identity, data = json.loads(b"["+raw[len(prefix):-2]+b"]")
    if identity != key:
        raise ValueError("JS mesh key differs from physical layer inventory")
    v, f, p = (np.frombuffer(decompress(b64decode(data[k], validate=True)), dtype=dtype).reshape(-1, 3)
               for k, dtype in (("vertices", "<f4"), ("faces", "<u4"), ("points", "<f4")))
    return TriangleMesh(v.astype(float), f.astype(np.int64), p.astype(float))


def obj_mesh(path, tag):
    vertices, faces, points = [], [], []
    active = None
    seen = set()
    with path.open() as lines:
        for line in lines:
            fields = line.split()
            if not fields:
                continue
            key, *tail = fields
            if key == "v":
                if len(tail) != 3:
                    raise ValueError("OBJ vertex is not XYZ")
                vertices.append(tuple(tail))
            elif key == "g":
                if len(tail) != 1 or tail[0] in seen:
                    raise ValueError("invalid OBJ group inventory")
                active = tail[0]
                seen.add(active)
            elif key in {"f", "p"} and active == tag:
                if len(tail) != (3 if key == "f" else 1):
                    raise ValueError("nontriangular OBJ or invalid point")
                nums = tuple(int(v)-1 for v in tail)
                if min(nums) < 0 or max(nums) >= len(vertices):
                    raise ValueError("noncanonical OBJ index")
                (faces if key == "f" else points).append(nums)
    if tag not in seen:
        return None
    used = sorted(set(i for triangle in faces for i in triangle))
    local = {old: i for i, old in enumerate(used)}
    tokens = [vertices[i] for i in used]
    xyz = np.asarray(tokens, dtype=float).reshape(-1, 3)
    incidence = np.asarray([[local[v] for v in f] for f in faces], dtype=np.int64).reshape(-1, 3)
    point_tokens = [vertices[i] for (i,) in points]
    pts = np.asarray(point_tokens, dtype=float).reshape(-1, 3)
    return TriangleMesh(xyz, incidence, pts, tokens, point_tokens)


def material_volume(mesh):
    """Float64 coordinates, per-face arithmetic and compensated shell totals."""
    tri = mesh.xyz[mesh.faces].astype(float)
    values = np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2]))
    return fsum(values)/6
