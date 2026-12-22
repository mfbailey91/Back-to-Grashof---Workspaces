"""Numerical contouring of bounded grids with missing data retained."""
from itertools import combinations

import numpy as np

from .sampling import exterior_guards
from .topology import Mesh, audit, clean


# Freudenthal subdivision uses identical diagonals on common cube faces.
CORNERS = np.asarray([(i & 1, (i >> 1) & 1, (i >> 2) & 1) for i in range(8)])
TETS = ((0,1,3,7), (0,1,5,7), (0,2,3,7), (0,2,6,7), (0,4,5,7), (0,4,6,7))


def _cell_values(data):
    return np.stack([data[a:data.shape[0]-1+a, b:data.shape[1]-1+b, c:data.shape[2]-1+c]
                     for a,b,c in CORNERS], axis=-1)


def _triangles(on, off, point):
    if len(on) == 1:
        return [[point(on[0], j) for j in off]]
    if len(off) == 1:
        return [[point(j, off[0]) for j in on]]
    a, b = (point(on[0], j) for j in off)
    c, d = (point(on[1], j) for j in off)
    return [[a,b,d], [a,d,c]]


def contour(grid, field, known=None, binary=False, mirror_axis=None):
    """Contour a signed field, excluding any cell incident to an unknown sample.

    Binary input is a 0/1 field with an isovalue of 0.5. Scalar input uses 0,
    includes equality in membership, and interpolates edges linearly.
    """
    if mirror_axis is not None and mirror_axis not in (0,1,2):
        raise ValueError("mirror axis must be X, Y or Z")
    tets = TETS if mirror_axis is None else tuple(tuple(n ^ (1 << mirror_axis) for n in tet) for tet in TETS)
    field = np.asarray(field, dtype=float) - (0.5 if binary else 0)
    want = tuple(len(a) for a in grid.axes)
    if known is None:
        known = np.isfinite(field)
    else:
        known = np.asarray(known, dtype=bool) & np.isfinite(field)
    if field.shape != want or known.shape != want:
        raise ValueError("field and known mask must match the XYZ axis inventory")
    signs = _cell_values(field >= 0)
    complete = _cell_values(known).all(axis=-1)
    crossing = (signs.any(axis=-1) & ~signs.all(axis=-1)) & complete
    seen = {}
    vertices = []
    faces = []
    axes = grid.axes

    for i, j, k in np.argwhere(crossing):
        nodes = CORNERS + (i,j,k)
        values = field[tuple(nodes.T)]
        locations = np.asarray([axes[dim][nodes[:,dim]] for dim in range(3)]).T
        identifiers = (nodes[:,0]*want[1] + nodes[:,1])*want[2] + nodes[:,2]

        def point(a,b):
            if values[a] == 0:
                key, v = (identifiers[a],), locations[a]
            elif values[b] == 0:
                key, v = (identifiers[b],), locations[b]
            else:
                a,b = sorted((a,b),key=lambda n: identifiers[n])
                key = (identifiers[a],identifiers[b])
                if key in seen:
                    return seen[key]
                t = values[a] / (values[a]-values[b])
                v = locations[a] + t*(locations[b]-locations[a])
            if key not in seen:
                seen[key] = len(vertices)
                vertices.append(v)
            return seen[key]

        for tet in tets:
            on = [a for a in tet if values[a] >= 0]
            off = [a for a in tet if values[a] < 0]
            if not on or not off:
                continue
            outward = locations[off].mean(axis=0) - locations[on].mean(axis=0)
            for fan in _triangles(on, off, point):
                a,b,c = (vertices[a] for a in fan)
                facing = np.dot(np.cross(b-a,c-a), outward)
                faces.append(fan if facing >= 0 else fan[::-1])

    mesh = clean(Mesh(np.asarray(vertices).reshape(-1,3),
                      np.asarray(faces,dtype=np.int32).reshape(-1,3), np.empty((0,3))))
    diagnostics = {"grid": grid.wire(), "known_vertices": int(known.sum()), "unknown_vertices": int((~known).sum()),
                   "unknown_cells_omitted": int((~complete).sum()), "isovalue": 0.5 if binary else 0,
                   "convention": "Linear edge interpolation and closed scalar equality",
                   **exterior_guards(field, known), "topology": audit(mesh)}
    return mesh, diagnostics


def section(mesh, axis, offset):
    """Intersect source triangles with one axis-aligned plane using original units."""
    if axis not in (0, 1, 2):
        raise ValueError("section plane must be XY, XZ or YZ")
    seg = []
    triangle = mesh.vertices[mesh.faces]
    values = triangle[...,axis]-float(offset)
    active = (values.min(axis=1) <= 0) & (values.max(axis=1) >= 0)
    for v,d in zip(triangle[active],values[active]):
        hits = [tuple(v[i]) for i in range(3) if d[i] == 0]
        for a,b in combinations(range(3),2):
            if d[a]*d[b] < 0:
                hits.append(tuple(v[a] + d[a]/(d[a]-d[b])*(v[b]-v[a])))
        unique = sorted(set(hits))
        if len(unique) == 2:
            seg.append(tuple(unique))
        elif len(unique) == 3:
            seg.extend(combinations(unique,2))
    return sorted(set(seg))
