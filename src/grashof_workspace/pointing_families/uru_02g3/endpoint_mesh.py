"""Local, conforming refinements of the physical Typical90 surface along requested cuts."""

from fractions import Fraction as Q
from math import atan2, cos, hypot, sin, sqrt

import numpy as np
from scipy.spatial import cKDTree

from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02g2.sections import typical
from ..uru_02g2.typical_stage import DENSE_LEVELS
from .rear_seam import edge_keys, pieces

# Nested bisection counts. Selection uses segment geometry only, never a
# desired grade, a physical transition, a tested midpoint or a prior score.
ROUNDS = (2, 3, 4)


def _marks(vertices, faces, segments):
    """Mark all three sides in an axis-aligned enclosure of every cut."""
    lo, hi = segments.min(axis=1), segments.max(axis=1)
    tree = cKDTree((hi + lo) / 2)
    tri = vertices[faces]
    low, high = tri.min(axis=1), tri.max(axis=1)
    # Every touching AABB passes this conservative L-infinity broad phase.
    d = ((high - low).max(axis=1) + (hi - lo).max()) / 2
    groups = tree.query_ball_point((low + high) / 2, d + 1e-12, p=np.inf)
    # Clip segment parameters against face bounds to avoid refining a
    # whole box of distant surfaces around diagonal lines.
    fi, si = (
        np.asarray([(i, j) for i, group in enumerate(groups) for j in group], dtype=int)
        .reshape(-1, 2)
        .T
    )
    start = segments[si, 0]
    diff = segments[si, 1] - start
    mn, mx = low[fi] - 1e-12, high[fi] + 1e-12
    off = diff == 0
    keep = ~np.any(off & ((start < mn) | (start > mx)), axis=1)
    delta = np.where(off, 1.0, diff)
    a, b = (mn - start) / delta, (mx - start) / delta
    enter = np.where(off, 0.0, np.minimum(a, b)).max(axis=1)
    leave = np.where(off, 1.0, np.maximum(a, b)).min(axis=1)
    selected = np.unique(fi[keep & (np.maximum(enter, 0.0) <= np.minimum(leave, 1.0))])
    if not len(selected):
        raise ValueError("empty cut neighborhood")
    # Include the one-ring along all selected cuts to reduce long thin joins.
    chosen = np.zeros(len(vertices), dtype=bool)
    chosen[faces[selected]] = True
    ring = np.flatnonzero(chosen[faces].any(axis=1))
    edges = {edge: [] for face in faces[ring] for edge in edge_keys(face)}
    chosen[faces[ring]] = True
    for i in np.flatnonzero(chosen[faces].sum(axis=1) >= 2):
        for edge in edge_keys(faces[i]):
            if edge in edges:
                edges[edge].append(i)
    if not all(len(v) == 2 for v in edges.values()):
        raise ValueError("nonmanifold marked edge")
    return edges


def _midpoint(chart, xyz, labels):
    """Preserve shared seam constraints when replacing a chord by a patch vertex."""
    a, b, c = map(float, chart.lengths)
    p, q = xyz
    x, y, z = (p + q) / 2
    sign = -1 if z < 0 else 1
    kinds = {label.split("-", 1)[0] for label in labels}
    r_left, r_right = hypot(*p), hypot(*q)
    radius = (r_left + r_right) / 2
    if "inner" in kinds or "outer" in kinds:
        radius = float(chart.outer) if "outer" in kinds else float(chart.lower.lo)
        if len(kinds) == 1:
            return np.asarray([x, y, z]) * (radius / hypot(x, y, z))
    if "rear" in kinds:
        if len(kinds) == 1:
            center = np.array([0.0, 0.0, sign * a])
            ray = np.array([x, y, z]) - center
            return center + ray * ((b - c) / hypot(*ray))
        h = typical.split(chart, radius)[1]
        angle = (
            atan2(y, x)
            if not kinds.intersection(("side", "lateral"))
            else typical.ANGLE * (-1 if y < 0 else 1)
        )
    else:
        modes = {
            label.rsplit("-", 1)[-1] for label in labels if label.startswith(("side-", "lateral-"))
        }
        # On a smooth lateral strip use the sines of angular parameters,
        # retaining the exact break point at the join of low and middle.
        t0, t1 = typical.split(chart, radius)
        if len(modes) == 2:
            h = t0
        elif modes == {"low"}:
            if len(kinds) == 1:
                return (p + q) / 2  # the low strip is a plane on each signed side
            h = abs(z)
        elif modes == {"middle"}:

            def param(point, r):
                t = typical.split(chart, r)[0]
                u = min(1.0, max(0.0, (abs(point[2]) - t) * a / (b * c)))
                return atan2(u, sqrt((1 - u) * (1 + u)))

            alpha = (param(p, r_left) + param(q, r_right)) / 2
            h = t0 + (t1 - t0) * sin(alpha)
        else:
            raise ValueError(f"unexpected adjacent regions {labels}")
        angle = typical.half_angle(chart, radius, h, lateral=True) * (-1 if y < 0 else 1)
    rho = sqrt((radius - h) * (radius + h))
    return (rho * cos(angle), rho * sin(angle), sign * h)


def bisect(chart, vertices, faces, labels, segments):
    edges = _marks(vertices, faces, segments)
    ordered = sorted(edges)
    ids = {edge: len(vertices) + k for k, edge in enumerate(ordered)}
    additional = [_midpoint(chart, vertices[list(edge)], labels[edges[edge]]) for edge in ordered]
    retained = np.ones(len(faces), dtype=bool)
    children = []
    sources = []
    for i in sorted({i for pair in edges.values() for i in pair}):
        mids = tuple(ids.get(edge) for edge in edge_keys(faces[i]))
        split = pieces(faces[i], mids)
        children.extend(split)
        sources.extend([i] * len(split))
        retained[i] = False
    return (
        np.vstack((vertices, additional)),
        np.vstack((faces[retained], np.asarray(children, dtype=faces.dtype))),
        np.concatenate((labels[retained], labels[sources])),
    )


def levels(profile, segments):
    chart = typical.bind(profile)
    segments = np.asarray(segments, float)
    if (
        segments.ndim != 3
        or segments.shape[1:] != (2, 3)
        or len(segments) == 0
        or not np.isfinite(segments).all()
        or np.any(np.all(segments[:, 0] == segments[:, 1], axis=1))
    ):
        raise ValueError("expected nondegenerate XYZ segments")
    background, regions = typical.boundary(
        chart,
        typical.LEVELS[-1] if chart.lengths == (Q(6, 5), Q(6, 5), Q(3, 5)) else DENSE_LEVELS[-1],
    )
    vertices, faces, labels = (
        background.vertices,
        background.faces,
        np.asarray(regions, dtype=object),
    )
    for n in range(1, max(ROUNDS) + 1):
        vertices, faces, labels = bisect(chart, vertices, faces, labels, segments)
        if n in ROUNDS:
            yield Mesh(vertices, faces, background.points)
