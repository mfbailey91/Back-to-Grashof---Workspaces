"""Finite, resolution-tagged symmetric difference for axial and oblique cap slices."""

from itertools import pairwise
from math import cos, pi, sin, sqrt

import numpy as np

from ..uru_02g2.surface_checks import typical_reference
from ..uru_02g5.section_areas import slice_intervals

COUNTS = (64, 128)


def merged(intervals):
    union = []
    for low, high in intervals:
        if union and union[-1][1] >= low:
            union[-1] = (union[-1][0], max(union[-1][1], high))
        else:
            union.append((low, high))
    return union


def samples(physical, plane):
    """Sample the independent physical plane chords only once per request."""
    a, b, c, inner, outer = typical_reference(physical)
    model = tuple(map(float, (a, b, c, (inner.lo+inner.hi)/2, outer)))
    nx, ny, nz = map(float, plane.normal)
    if nz == 0:
        raise ValueError("vertical section excluded from projected cap comparison")
    offset = float(plane.offset)
    normal2 = nx*nx+ny*ny+nz*nz
    center = nx*offset/normal2
    squared_span = max(0., model[-1]**2-offset*offset/normal2)*(1-nx*nx/normal2)
    span = sqrt(squared_span)
    intercept = (offset/nz, -nx/nz)
    jacobian = sqrt(normal2)/abs(nz)
    grids = []
    for count in COUNTS:
        grid = []
        for i in range(count):
            theta = pi*(i+0.5)/count
            x = center-span*cos(theta)
            weight = pi/count*span*sin(theta)*jacobian
            grid.append((x, weight, merged(slice_intervals(x, model, intercept, -ny/nz))))
        grids.append(grid)
    return grids


def wire_intervals(segments, x):
    p, q = segments[:, 0], segments[:, 1]
    keep = ((p[:, 0] <= x) & (x < q[:, 0])) | ((q[:, 0] <= x) & (x < p[:, 0]))
    a, b = p[keep], q[keep]
    roots = np.sort(a[:, 1]+(b[:, 1]-a[:, 1])*(x-a[:, 0])/(b[:, 0]-a[:, 0]))
    if len(roots) % 2:
        return None
    return list(zip(roots[::2], roots[1::2], strict=True))


def intersection_width(left, right):
    nodes = [max(0., min(b, d)-max(a, c)) for a, b in left for c, d in right]
    return sum(nodes)


def symmetric_difference(segments, grids, analytical_area, wire_area, *, open_chains):
    """Numerical estimate from two projected chord resolutions."""
    if open_chains:
        return {"status": "WIRE_OPEN", "model2_estimate": None, "resolution_difference": None}
    if analytical_area is None:
        return {"status": "REFERENCE_OPEN", "model2_estimate": None, "resolution_difference": None}
    totals = []
    for grid in grids:
        overlap = 0.
        for x, weight, physical in grid:
            actual = wire_intervals(segments, x)
            if actual is None:
                return {"status": "WIRE_OPEN", "model2_estimate": None, "resolution_difference": None}
            overlap += weight*intersection_width(physical, actual)
        totals.append(analytical_area + wire_area - 2*overlap)
    raw = totals[-1]
    return {"status": "ESTIMATE", "model2_estimate": max(0., raw),
            "raw_model2_estimates": totals, "resolution_difference": max(abs(b-a) for a, b in pairwise(totals)),
            "quadrature_sample_counts": list(COUNTS),
            "scope": "Independent meridian and decoded wire chord overlap at two fixed cosine resolutions."}
