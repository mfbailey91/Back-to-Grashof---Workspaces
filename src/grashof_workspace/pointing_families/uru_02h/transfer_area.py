"""Finite, resolution-tagged symmetric difference for axial and oblique cap slices."""

from itertools import pairwise
from math import cos, isfinite, pi, sin, sqrt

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


def validate_estimates(analytical_area, wire_area, estimates, sample_counts, *,
                       analytical_error=0., wire_error=0.):
    """Check a raw numerical difference against separate component area readings."""
    estimates, sample_counts = list(map(float, estimates)), list(sample_counts)
    components = tuple(map(float, (analytical_area, wire_area, analytical_error, wire_error)))
    analytical_area, wire_area, analytical_error, wire_error = components
    if not all(isfinite(x) and x >= 0 for x in components) or not all(map(isfinite, estimates)):
        raise ValueError("area inputs and estimates must be finite, with nonnegative components and errors")
    if (len(estimates) < 2 or len(estimates) != len(sample_counts)
            or any(type(n) is not int or n <= 0 for n in sample_counts)):
        raise ValueError("area diagnostics require at least two recorded quadrature resolutions")

    raw = estimates[-1]
    lower, upper = abs(analytical_area-wire_area), analytical_area+wire_area
    component_error = analytical_error + wire_error
    resolution_difference = max(abs(b-a) for a, b in pairwise(estimates))
    # This is a numerical sensitivity indicator. Resolution agreement alone
    # does not provide a rigorous integration error bound.
    estimated_error = resolution_difference + component_error
    possible_lower, possible_upper = max(0., lower-component_error), upper+component_error
    raw_lower, raw_upper = raw-estimated_error, raw+estimated_error
    central_consistent = lower <= raw <= upper
    compatible = raw_lower <= possible_upper and raw_upper >= possible_lower
    result = {
        "status": "ESTIMATE" if central_consistent else "AREA_UNRESOLVED",
        "model2_estimate": raw if central_consistent else None,
        "raw_model2_estimates": estimates,
        "resolution_difference": resolution_difference,
        "quadrature_sample_counts": sample_counts,
        "nominal_bounds_model2": [lower, upper],
        "component_uncertainty_model2": [analytical_error, wire_error],
        "bounds_with_component_uncertainty_model2": [possible_lower, possible_upper],
        "estimate_with_reported_uncertainty_model2": [raw_lower, raw_upper],
        "consistent_within_reported_uncertainty": compatible,
        "scope": "Numerical chord overlap at recorded resolutions. No loop or integration error proof.",
    }
    if not central_consistent:
        result["reason"] = ("Raw quadrature falls outside the bounds set by the two reported areas."
                            if compatible else
                            "Raw quadrature and the bounds from the two areas disagree beyond reported sensitivity.")
    return result


def symmetric_difference(segments, grids, analytical_area, wire_area, *, open_chains,
                         analytical_error=0., wire_error=0.):
    """Numerical chord-overlap estimate at the supplied quadrature resolutions."""
    if open_chains:
        return {"status": "WIRE_OPEN", "model2_estimate": None, "resolution_difference": None}
    if analytical_area is None:
        return {"status": "REFERENCE_OPEN", "model2_estimate": None, "resolution_difference": None}
    totals, sample_counts = [], []
    for grid in grids:
        overlap = 0.
        for x, weight, physical in grid:
            actual = wire_intervals(segments, x)
            if actual is None:
                return {"status": "WIRE_OPEN", "model2_estimate": None, "resolution_difference": None}
            overlap += weight*intersection_width(physical, actual)
        totals.append(analytical_area + wire_area - 2*overlap)
        sample_counts.append(len(grid))
    return validate_estimates(analytical_area, wire_area, totals, sample_counts,
                              analytical_error=analytical_error, wire_error=wire_error)
