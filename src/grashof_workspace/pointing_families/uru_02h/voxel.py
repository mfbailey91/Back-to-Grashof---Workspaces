"""Cartesian, node-sampled Typical90 full-pointing comparison geometry."""
from fractions import Fraction as Q

import numpy as np

from ..uru_02f5d.reconstruct.isosurface import CORNERS, TETS, contour
from ..uru_02f5d.reconstruct.sampling import Cartesian, exterior_guards
from ..uru_02g5 import geometry, patches

BUDGET = 2_000_000


def cartesian(scale, intervals, *, half_shift=False):
    """Use exactly n cells in [-L,L] before padding, with rational ticks."""
    scale = Q(scale)
    if scale <= 0 or type(intervals) is not int or intervals < 1:
        raise ValueError("positive scale and an integer interval count are required")
    numerator = scale.numerator
    denominator = intervals * scale.denominator
    start = -intervals - 4 + int(half_shift)
    stop = intervals + 4 + int(half_shift)
    if max(abs(start) * numerator, abs(stop) * numerator, denominator) > 2**53:
        raise ValueError("rational ticks exceed the exact binary64 input conversion budget")
    ticks = np.arange(start, stop + 1, 2, dtype=np.int64) * numerator
    return Cartesian((ticks, ticks.copy(), ticks.copy()), denominator)


def _down(x):
    return np.nextafter(x, -np.inf)


def _up(x):
    return np.nextafter(x, np.inf)


def _constant(q):
    number = float(q)
    actual = Q(number)
    return (_down(number) if actual > q else number, _up(number) if actual < q else number)


def _plus(a, b):
    return _down(a[0] + b[0]), _up(a[1] + b[1])


def _minus(a, b):
    return _down(a[0] - b[1]), _up(a[1] - b[0])


def _times(a, b):
    ll, lh, hl, hh = a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]
    low = np.minimum(np.minimum(ll, lh), np.minimum(hl, hh))
    high = np.maximum(np.maximum(ll, lh), np.maximum(hl, hh))
    return _down(low), _up(high)


def _abs(a):
    return np.maximum(0, np.maximum(a[0], -a[1])), np.maximum(-a[0], a[1])


def _square(a):
    low, high = _abs(a)
    return np.maximum(0, _down(low * low)), _up(high * high)


def _bounds(values):
    return _down(values), _up(values)


def _ratio_guard(grid):
    if (grid.denominator <= 0 or grid.denominator > 2**53
            or any(not np.issubdtype(axis.dtype, np.integer)
                   or np.any(axis > 2**53) or np.any(axis < -2**53) for axis in grid.ticks)):
        raise ValueError("rational grid cannot certify the initial binary64 division")


def _constants(profile, reader):
    a, b, c = profile.lengths
    cosine, sine = geometry.independent_angles() if reader else patches.rear_angles()
    inner2 = profile.inner.square()
    return {
        "a": _constant(a), "outer2": _constant(profile.outer**2),
        "inner2": (_constant(inner2.lo)[0], _constant(inner2.hi)[1]),
        "rise": _constant(b*b+c*c), "rim": _constant(2*b*c),
        "b": _constant(b), "c": _constant(c), "c2": _constant(c*c),
        "lateral_scale": _constant(4*b*b), "lateral_level": _constant(4*b*b*c*c),
        "cosine": (_constant(cosine.lo)[0], _constant(cosine.hi)[1]),
        "sine": (_constant(sine.lo)[0], _constant(sine.hi)[1]),
    }


def _sqrt(a):
    return np.maximum(0, _down(np.sqrt(np.maximum(0, a[0])))), _up(np.sqrt(np.maximum(0, a[1])))


def _filter(profile, k, x, y, z, reader):
    """Use outward inequalities, accepting a sign only after interval separation."""
    planar = _plus(_square(x), _square(y))
    r2 = _plus(planar, _square(z))
    radial_yes = (k["inner2"][1] <= r2[0]) & (r2[1] <= k["outer2"][0])
    radial_no = (r2[1] < k["inner2"][0]) | (r2[0] > k["outer2"][1])
    if profile.shell == "OPEN":
        return np.zeros_like(radial_no), radial_no
    y_abs, z_abs = _abs(y), _abs(z)
    h = _minus(_times(k["sine"], y_abs), _times(k["cosine"], x))
    d = _plus(_times(k["sine"], x), _times(k["cosine"], y_abs))
    # U=2bu keeps the final angular residual polynomial in all enclosures.
    vertical = _minus(z_abs, k["a"])
    u_scaled = _minus(k["rise"], _plus(planar, _square(vertical)))
    if reader:
        # Independent unsquared meridian and independently isolated trig.
        d_clip = np.maximum(d[0], 0), np.minimum(d[1], k["c"][1])
        rho = _sqrt(_plus(_square(h), _square(vertical)))
        rounded_c = _sqrt(_minus(k["c2"], _square(d_clip)))
        lateral = _minus(_minus(k["b"], rho), rounded_c)
        side_yes = (d[0] >= 0) & ((lateral[0] >= 0) | (d[0] >= k["c"][1]))
        side_no = (d[1] < k["c"][0]) & (lateral[1] < 0)
    else:
        u_positive = tuple(np.maximum(v, 0) for v in u_scaled)
        lateral = _minus(_plus(_times(k["lateral_scale"], _square(d)), _square(u_positive)),
                         k["lateral_level"])
        side_yes = (d[0] >= 0) & (lateral[0] >= 0)
        side_no = lateral[1] < 0
    angular_yes = (h[1] <= 0) | (u_scaled[0] >= k["rim"][1]) | side_yes
    angular_no = (h[0] > 0) & (u_scaled[1] < k["rim"][0]) & ((d[1] <= 0) | side_no)
    return radial_yes & angular_yes, radial_no | angular_no


def classify_grid(profile, grid, *, slab=8, reader=False):
    """Generate binary node samples and a separate known mask in XYZ slabs."""
    _ratio_guard(grid)
    if type(slab) is not int or slab < 1:
        raise ValueError("slab size must be positive")
    x, y, z = grid.matrices()
    shape = tuple(len(axis) for axis in grid.ticks)
    field = np.zeros(shape, dtype=bool)
    known = np.zeros(shape, dtype=bool)
    if profile.shell == "EMPTY":
        known.fill(True)
        return field, known, {"filtered": field.size, "exact_fallback": 0}
    bounds_y, bounds_z = _bounds(y), _bounds(z)
    constants = _constants(profile, reader)
    fallback = 0
    for start in range(0, len(x), slab):
        stop = min(len(x), start + slab)
        inside, outside = _filter(profile, constants, _bounds(x[start:stop]), bounds_y, bounds_z, reader)
        if np.any(inside & outside):
            raise AssertionError("contradictory outward voxel signs")
        field[start:stop] = inside
        known[start:stop] = inside | outside
        for i, j, k in np.argwhere(~known[start:stop]):
            index = (start + i, j, k)
            tip = tuple(Q(int(axis[t]), grid.denominator) for axis, t in zip(grid.ticks, index, strict=True))
            grade = patches.classify(profile, tip, reader=reader)
            field[index] = grade == "YES"
            known[index] = grade != "OPEN"
            fallback += 1
    return field, known, {"filtered": field.size - fallback, "exact_fallback": fallback}


def _planned_triangles(field, known, mirror_axis):
    """Count all tetrahedral cuts, without preallocating triangle geometry."""
    tets = TETS if mirror_axis is None else tuple(
        tuple(i ^ (1 << mirror_axis) for i in tet) for tet in TETS
    )
    nx, ny, nz = field.shape
    triangles, omitted = 0, 0
    for x in range(0, nx-1, 8):
        d = min(8, nx-1-x)
        corner = [(slice(x+i, x+i+d), slice(j, ny-1+j), slice(k, nz-1+k)) for i, j, k in CORNERS]
        complete = np.logical_and.reduce([known[idx] for idx in corner])
        omitted += int(complete.size - complete.sum())
        for tet in tets:
            signs = [field[corner[code]].astype(np.uint8, copy=False) for code in tet]
            count = sum(signs)
            triangles += int(((count == 1) | (count == 3))[complete].sum())
            triangles += 2 * int((count == 2)[complete].sum())
    return triangles, omitted


def extract(grid, field, known, *, mirror_axis=None, triangle_budget=BUDGET):
    """Reuse the conforming tetrahedra on complete cells and retain omissions."""
    if (mirror_axis not in (None, 0, 1, 2) or type(triangle_budget) is not int
            or not 0 <= triangle_budget <= BUDGET):
        raise ValueError("invalid tetrahedral or triangle budget setting")
    if (field.dtype != np.bool_ or known.dtype != np.bool_ or
            field.shape != known.shape or field.shape != tuple(map(len, grid.ticks))):
        raise ValueError("expected binary XYZ samples and aligned known mask")
    predicted, omitted = _planned_triangles(field, known, mirror_axis)
    detail = {"triangles_predicted": predicted, "triangle_budget": triangle_budget,
              "unknown_cells_omitted": omitted, "mirror_axis": mirror_axis,
              "evidence": "numerical binary isosurface; membership is at sampled nodes only"}
    if predicted > triangle_budget:
        return None, {
            **detail, "status": "PARTIAL", "reason": "triangle budget exceeded; whole extraction held",
            "grid": grid.wire(), "known_vertices": int(known.sum()), "unknown_vertices": int((~known).sum()),
            **exterior_guards(field.astype(np.float64)-0.5, known),
        }
    mesh, contour_report = contour(grid, field, known, binary=True, mirror_axis=mirror_axis)
    if contour_report["unknown_cells_omitted"] != omitted:
        raise AssertionError("planned and actual omitted-cell counts differ")
    if len(mesh.faces) > triangle_budget:
        raise AssertionError("planned and actual triangle budgets differ")
    status = "PARTIAL" if omitted or not contour_report["safe_closed_border"] else "COMPLETE"
    return mesh, {**contour_report, **detail, "status": status,
                  "triangles_removed_as_duplicates_or_degenerate": predicted - len(mesh.faces)}


def build(physical, intervals, *, half_shift=False, mirror_axis=None, triangle_budget=BUDGET):
    """Build one numerical voxel mesh for the guarded physical model."""
    profile = patches.bind(physical)
    grid = cartesian(sum(profile.lengths), intervals, half_shift=half_shift)
    field, known, filtered = classify_grid(profile, grid)
    mesh, diagnostics = extract(grid, field, known, mirror_axis=mirror_axis,
                                triangle_budget=triangle_budget)
    diagnostics.update(physical_id=profile.identity, intervals=intervals, half_shift=half_shift,
                       sample_method="outward-binary64-filter+exact-rational-fallback.v1",
                       signs=filtered, signed_dimensions=list(map(str, profile.lengths)),
                       frame=patches.FRAME, units=patches.UNITS, task=patches.TASK)
    return mesh, diagnostics, field, known


def _control_fields(name, grid):
    x, y, z = grid.matrices()
    r2 = x*x + y*y + z*z
    if name == "sphere":
        return r2 <= 0.5**2
    if name == "shell":
        return (r2 >= 0.25**2) & (r2 <= 0.75**2)
    if name == "thin":
        return (r2 >= 0.03125**2) & (r2 <= (1/31)**2)
    if name == "tangent":
        return (x == 0) & (y == 0) & (z == 0)
    return np.zeros_like(r2, dtype=bool)


def calibration(intervals=16):
    """Keep synthetic analytical strata separate from the binary surface."""
    configurations = {
        "sphere": [{"dimension": 2, "kind": "sphere", "radius": "1/2"}],
        "shell": [{"dimension": 2, "kind": "sphere", "radius": r} for r in ("1/4", "3/4")],
        "empty": [],
        "thin": [{"dimension": 2, "kind": "sphere", "radius": r} for r in ("1/32", "1/31")],
        "tangent": [{"dimension": 0, "kind": "two unit balls tangent at origin", "xyz": ["0"]*3}],
    }
    attempts = (("primary", False, None), ("half_shift", True, None), ("mirror_x", False, 0))
    results = {}
    for kind, strata in configurations.items():
        result = {"analytical_strata": strata,
                  "scope": "calibration geometry, independent of physical arm classification"}
        for label, half, mirror in attempts:
            grid = cartesian(Q(1), intervals, half_shift=half)
            field = _control_fields(kind, grid)
            _, output = extract(grid, field, np.ones_like(field), mirror_axis=mirror)
            result[label] = {**output, "positive_samples": int(field.sum())}
        results[kind] = result
    return results
