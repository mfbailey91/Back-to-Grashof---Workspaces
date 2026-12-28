"""Conforming refinement of the Typical90 rear cap and independent wire checks."""
from collections import defaultdict
from fractions import Fraction as Q

import numpy as np

from ..uru_02f._predicate_math import Interval as Bound
from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02f5e import typical_verify
from ..uru_02f5e.registry import physical_id
from ..uru_02g2 import triangles
from ..uru_02g2.sections import typical
from ..uru_02g2.typical_stage import DENSE_LEVELS


# Local tolerances are dimensionless fractions of the physical cap radius.
LEVEL_DIVISORS = (128, 256, 512)
BELT_DIVISOR = 16
MAX_ROUNDS = 12


def edge_keys(face):
    return tuple(tuple(sorted((int(face[i]), int(face[(i + 1) % 3])))) for i in range(3))


def pieces(face, mids):
    """Subdivide the marked sides in the original oriented cyclic order."""
    count = sum(mid is not None for mid in mids)
    if count == 1:
        start = next(i for i, mid in enumerate(mids) if mid is not None)
        a, b, c = np.roll(face, -start)
        u = mids[start]
        return [(a, u, c), (u, b, c)]
    if count == 2:
        start = (mids.index(None) + 1) % 3
        a, b, c = np.roll(face, -start)
        u, v = mids[start], mids[(start + 1) % 3]
        return [(u, b, v), (a, u, v), (a, v, c)]
    a, b, c = face
    u, v, w = mids
    return [(a, u, w), (u, b, v), (w, v, c), (u, v, w)]


def marks(vertices, faces, regions, shoulder, radius, chord):
    rear = np.flatnonzero(regions)
    owners = defaultdict(list)
    for index in rear:
        for edge in edge_keys(faces[index]):
            owners[edge].append(index)
    xyz = vertices[faces[rear]]
    height = np.abs(xyz[:, :, 2]) - shoulder
    lateral = xyz[:, :, 1]
    belt = radius / BELT_DIVISOR
    active = ((height.min(axis=1) < belt) & (height.max(axis=1) > -belt)
              & (xyz[:, :, 0].max(axis=1) < 0)
              & (lateral.min(axis=1) < belt) & (lateral.max(axis=1) > -belt))
    result = {}
    for index in rear[active]:
        for edge in edge_keys(faces[index]):
            pair = owners[edge]
            # The original boundary of the rear patch is untouched.
            if len(pair) == 2 and regions[pair[0]] == regions[pair[1]] and edge not in result:
                if np.linalg.norm(vertices[edge[0]] - vertices[edge[1]]) > chord:
                    result[edge] = pair
    return result


def subdivide(vertices, faces, regions, edges, shoulder, radius):
    pairs = np.asarray(sorted(edges))
    midpoints = vertices[pairs].mean(axis=1)
    centers = np.zeros_like(midpoints)
    centers[:, 2] = np.sign(midpoints[:, 2]) * shoulder
    radial = midpoints - centers
    projected = centers + radius * radial / np.linalg.norm(radial, axis=1)[:, None]
    midpoint_ids = {tuple(pair): len(vertices) + i for i, pair in enumerate(pairs)}

    retained = np.ones(len(faces), dtype=bool)
    children = []
    child_regions = []
    for index in sorted({i for pair in edges.values() for i in pair}):
        mids = tuple(midpoint_ids.get(edge) for edge in edge_keys(faces[index]))
        split = pieces(faces[index], mids)
        children.extend(split)
        child_regions.extend([regions[index]] * len(split))
        retained[index] = False
    return (np.vstack((vertices, projected)),
            np.vstack((faces[retained], np.asarray(children, dtype=faces.dtype))),
            np.concatenate((regions[retained], np.asarray(child_regions, dtype=regions.dtype))))


def build(profile, level):
    """Return a diagnostic mesh using only physical inputs and the fixed level policy."""
    if not 1 <= level <= len(LEVEL_DIVISORS):
        raise ValueError("rear cap level is out of range")
    chart = typical.bind(profile)
    if chart.shell != "NONEMPTY":
        raise ValueError("rear cap refinement requires a nonempty shell")
    shoulder, forearm, tool = map(float, chart.lengths)
    radius = forearm - tool
    background, labels = typical.boundary(chart, DENSE_LEVELS[-1])
    region_map = {"rear--1": -1, "rear-1": 1}
    regions = np.asarray([region_map.get(item, 0) for item in labels], dtype=np.int8)
    vertices, faces = background.vertices, background.faces
    chord = radius / LEVEL_DIVISORS[level - 1]
    for _ in range(MAX_ROUNDS):
        edges = marks(vertices, faces, regions, shoulder, radius, chord)
        if not edges:
            return Mesh(vertices, faces, background.points)
        vertices, faces, regions = subdivide(vertices, faces, regions, edges, shoulder, radius)
    raise ValueError("rear cap refinement exhausted its conforming split budget")


def rear_interval(profile, start, finish):
    """Enclose the physical interval of an omitted-yaw vertical line, when applicable.

    On the admitted radial shell strictly in the omitted yaw sector, the
    independent reader uses zero lateral clearance. Full pointing therefore
    reduces to x² + y² + (|z| - a)² <= (b - c)². This calculation uses the
    independent profile guard and root enclosure, separate from mesh construction.
    """
    model = typical_verify.good_scope(profile)
    if model is None:
        return None
    (a, b, c), _ = model
    x, y, low = triangles.vector(start)
    end_x, end_y, high = triangles.vector(finish)
    if (x, y) != (end_x, end_y) or low == high or low * high < 0 or b <= c:
        return None
    sign = -1 if min(low, high) < 0 else 1
    z0, z1 = sign * low, sign * high
    h2 = x*x + y*y
    folded, _, _, _, yaw_sin, yaw_cos = typical_verify.constants(a, b, c)
    omitted = yaw_sin.scale(-x) - yaw_cos.scale(abs(y))
    inner2 = (folded + Bound.point(c)).square()
    if (omitted.lo <= 0 or h2 + min(z0, z1)**2 < inner2.hi
            or h2 + max(z0, z1)**2 > (a + b - c)**2):
        return None

    discriminant = (b-c)**2 - h2
    common = {"discriminant": str(discriminant), "sign": sign}
    if discriminant < 0:
        return {**common, "kind": "EMPTY", "roots": [], "dimension": None}
    radius = typical_verify.i_sqrt(Bound.point(discriminant))
    roots = [(Bound.point(a - z0) + radius.scale(side)).scale(1 / (z1 - z0)) for side in (-1, 1)]
    lower, upper = sorted(roots, key=lambda r: r.lo)
    if upper.hi < 0 or lower.lo > 1:
        return {**common, "kind": "EMPTY", "roots": [], "dimension": None}

    exact = discriminant == 0
    interior = 0 < lower.lo <= upper.hi < 1
    kind = ("CONTACT" if exact else "TWO_CROSSINGS") if interior else "CLIPPED"
    return {**common, "kind": kind,
            "roots": [lower.json()] if exact else [lower.json(), upper.json()],
            "dimension": 0 if exact else 1}


def open_wires(js_path, obj_path, key):
    js = triangles.wire_mesh(js_path, key)
    obj = triangles.obj_mesh(obj_path, "FL")
    if obj is None or not all(np.array_equal(getattr(js, name), getattr(obj, name))
                             for name in ("xyz", "faces", "points")):
        raise ValueError("diagnostic JS and OBJ disagree on geometric identity")
    return {"JS": js, "OBJ": obj}


def endpoint_check(model, reference, result, length):
    if not reference or reference["kind"] != "TWO_CROSSINGS":
        return None
    roots = [tuple(map(Q, pair)) for pair in reference["roots"]]
    width = (roots[1][0] - roots[0][1]) * length
    tolerance = min(sum(map(Q, model["abc"])) / 4000, width / 10)
    actual = tuple(map(Q, result["crossings"]))
    if len(actual) != 2:
        return {"width_lower": str(width), "tolerance": str(tolerance), "maximum_error_upper": None,
                "pass": False}
    errors = [max(abs(t - lo), abs(t - hi)) * length for t, (lo, hi) in zip(actual, roots, strict=True)]
    return {"width_lower": str(width), "tolerance": str(tolerance),
            "endpoint_errors_upper": list(map(str, errors)), "maximum_error_upper": str(max(errors)),
            "pass": 0 < width and max(errors) <= tolerance}


def check_edge(profile, start, end, probes, wires):
    """Evaluate exact physical grades and measured intersections on each actual wire."""
    start, end = map(triangles.vector, (start, end))
    params = tuple(map(Q, probes))
    if not params or tuple(sorted(set(params))) != params or params[0] < 0 or params[-1] > 1:
        raise ValueError("edge probes must be distinct and ordered in the unit interval")
    reference = rear_interval(profile, start, end)
    physical = []
    for t in params:
        tip = triangles.segment_point(start, end, t)
        reach, full = typical_verify.read_point(profile, tip)
        physical.append({"t": str(t), "tip": list(map(str, tip)), "reach": reach, "full": full})
    grades = [[p["t"], p["full"]] for p in physical]
    observed = {}
    for kind, mesh in wires.items():
        observation = mesh.edge(start, end, params)
        observation["probe_match"] = all(grade != "OPEN" for _, grade in grades) and grades == observation["samples"]
        observation["endpoint_check"] = endpoint_check(profile, reference, observation, abs(end[2] - start[2]))
        observed[kind] = observation
    return {"physical_id": physical_id(profile), "purpose": "full-pointing", "units": "model",
            "start": list(map(str, start)), "end": list(map(str, end)),
            "physical_probes": physical, "physical_rear_interval": reference, "wire": observed}


def readback(profile, start, end, probes, js_path, obj_path, key):
    return check_edge(profile, start, end, probes, open_wires(js_path, obj_path, key))
