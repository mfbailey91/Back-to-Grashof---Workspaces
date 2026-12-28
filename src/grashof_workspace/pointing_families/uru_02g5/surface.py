"""Controlled refinements on signed, trimmed Typical90 surface charts."""
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction as Q
from math import cos, radians, sin

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02g2.sections import typical
from ..uru_02g2.typical_stage import DENSE_LEVELS
from ..uru_02g3 import endpoint_mesh
from ..uru_02g3.rear_seam import edge_keys, pieces
from ..uru_02g4.surface import DIVISORS, MAX_ROUNDS, MAX_TRIANGLES, marked_edges

TREATMENTS = ("R", "RL", "RP", "RLP")
MIDDLE_DIVISORS = (8000, 16000, 32000)
SUPPORT_DIVISORS = (125000, 500000, 2000000)
SUPPORT_NORMAL_COSINE = .999
RADIAL_DIVISORS = (8192, 16384, 32768)
POLE_DIVISORS = (16, 32, 64)
C10, S10 = cos(radians(10)), sin(radians(10))


class Kind(str, Enum):
    REAR = "rear-cap"
    MIDDLE = "middle-lateral"
    LOW = "low-lateral"
    INNER = "inner-shell"
    OUTER = "outer-shell"


def region_kind(label):
    first = label.split("-", 1)[0]
    if first in ("side", "lateral"):
        return {"middle": Kind.MIDDLE, "low": Kind.LOW}[label.rsplit("-", 1)[-1]]
    return {"rear": Kind.REAR, "inner": Kind.INNER, "outer": Kind.OUTER}[first]


@dataclass
class Layer:
    vertices: np.ndarray
    faces: np.ndarray
    labels: np.ndarray
    ids: np.ndarray
    parents: np.ndarray
    seed: np.ndarray
    next_id: int
    lineage: tuple
    points: np.ndarray

    def mesh(self):
        return Mesh(self.vertices, self.faces, self.points)


def initial(chart, segments):
    resolution = typical.LEVELS[-1] if chart.lengths == (Q(6, 5), Q(6, 5), Q(3, 5)) else DENSE_LEVELS[-1]
    mesh, labels = typical.boundary(chart, resolution)
    count = len(mesh.faces)
    ids = np.arange(count, dtype=np.int32)
    layer = Layer(mesh.vertices, mesh.faces, np.asarray(labels, dtype=str), ids,
                  np.full(count, -1, dtype=np.int32), ids, count, (), mesh.points)
    segments = np.asarray(segments, dtype=float)
    if (segments.ndim != 3 or segments.shape[1:] != (2, 3) or not len(segments)
            or not np.isfinite(segments).all() or np.any(np.all(segments[:, 0] == segments[:, 1], axis=1))):
        raise ValueError("baseline requires nondegenerate registered segment geometry")
    for _ in range(max(endpoint_mesh.ROUNDS)):
        layer = refine(chart, layer, endpoint_mesh._marks(layer.vertices, layer.faces, segments), False)
    return layer


def as_middle(chart, points):
    """Project to the clipped torus. NaN marks a projection outside its chart."""
    a, b, c = map(float, chart.lengths)
    x, y, z = np.moveaxis(points, -1, 0)
    h = -C10*x+S10*abs(y)
    d = S10*x+C10*abs(y)
    v = abs(z)-a
    rho = np.hypot(h, v)
    angle = np.arctan2(v, h)
    psi = np.clip(np.arctan2(d, b-rho), 0, np.pi/2)
    rho = b-c*np.cos(psi)
    d = c*np.sin(psi)
    h = rho*np.cos(angle)
    v = a+rho*np.sin(angle)
    result = np.stack((-C10*h+S10*d, np.copysign(S10*h+C10*d, y), np.copysign(v, z)), axis=-1)
    radial = np.linalg.norm(result, axis=-1)
    lower = float((chart.lower.lo+chart.lower.hi)/2)
    slack = 2e-13*(a+b+c)/3
    outside = ((h < -slack) | (v < -slack) | (radial < lower-slack) | (radial > float(chart.outer)+slack))
    return np.where(outside[..., None], np.nan, result)


def resolved_midpoints(chart, layer, ordered, owners, middle):
    if not middle:
        return [endpoint_mesh._midpoint(chart, layer.vertices[list(pair)], layer.labels[owners[pair]])
                for pair in ordered]
    pairs = np.asarray(ordered)
    old = layer.vertices[pairs]
    incident = layer.labels[np.asarray([owners[pair] for pair in ordered])]
    identical = (incident[:, 0] == incident[:, 1]) & np.char.endswith(incident[:, 0], "-middle")
    identical &= np.char.startswith(incident[:, 0], "lateral-") | np.char.startswith(incident[:, 0], "side-")
    output = np.empty((len(pairs), 3))
    exact = as_middle(chart, old[identical].mean(axis=1))
    output[identical] = exact
    indices = np.flatnonzero(identical)
    identical[indices[~np.isfinite(exact).all(axis=1)]] = False
    for i in np.flatnonzero(~identical):
        output[i] = endpoint_mesh._midpoint(chart, old[i], incident[i])
    return output


def refine(chart, layer, owners, middle):
    if not owners:
        return layer
    if len(layer.faces)+2*len(owners) > MAX_TRIANGLES:
        raise ValueError("triangle budget exhausted")
    ordered = sorted(owners)
    ids = {edge: len(layer.vertices)+i for i, edge in enumerate(ordered)}
    new_points = resolved_midpoints(chart, layer, ordered, owners, middle)
    retained = np.ones(len(layer.faces), dtype=bool)
    children, source = [], []
    for i in sorted({i for pair in owners.values() for i in pair}):
        new = pieces(layer.faces[i], tuple(ids.get(edge) for edge in edge_keys(layer.faces[i])))
        children.extend(new)
        source.extend([i]*len(new))
        retained[i] = False
    count = len(children)
    child_ids = np.arange(layer.next_id, layer.next_id+count, dtype=np.int32)
    parent = layer.ids[source]
    return Layer(
        np.vstack((layer.vertices, new_points)),
        np.vstack((layer.faces[retained], np.asarray(children, dtype=layer.faces.dtype))),
        np.concatenate((layer.labels[retained], layer.labels[source])),
        np.concatenate((layer.ids[retained], child_ids)),
        np.concatenate((layer.parents[retained], parent)),
        np.concatenate((layer.seed[retained], layer.seed[source])),
        layer.next_id+count,
        (*layer.lineage, np.column_stack((child_ids, parent))),
        layer.points,
    )


def marks_from_pairs(layer, pairs):
    """Attach marked shared edges to their exact two incident face indices."""
    if not len(pairs):
        return {}
    bound = len(layer.vertices)
    key = np.unique(pairs.min(axis=1).astype(np.int64)*bound+pairs.max(axis=1))
    all_keys = np.empty(layer.faces.shape, dtype=np.int64)
    for col in range(3):
        a, b = layer.faces[:, col], layer.faces[:, (col+1)%3]
        all_keys[:, col] = np.minimum(a,b).astype(np.int64)*bound+np.maximum(a,b)
    lookup = np.searchsorted(key, all_keys)
    match = (lookup<len(key)) & (key[np.minimum(lookup, len(key)-1)] == all_keys)
    faces, columns = np.nonzero(match)
    ids = lookup[faces, columns]
    order = np.argsort(ids, kind="stable")
    if not np.array_equal(ids[order], np.repeat(np.arange(len(key)), 2)):
        raise ValueError("unpaired treatment edge")
    return {(int(value//bound), int(value%bound)): pair
            for value, pair in zip(key, faces[order].reshape(-1,2), strict=True)}


def sagitta(length2, radius):
    """Stable circle chord deviation used as a local construction selector."""
    quarter = length2/4
    return quarter/(radius+np.sqrt(np.maximum(0, radius*radius-quarter)))


def treatment_edges(chart, layer, treatment, level):
    a, b, c = map(float, chart.lengths)
    kinds = np.fromiter((region_kind(label).value for label in layer.labels), dtype="<U16", count=len(layer.labels))
    first, second = (0, 1, 2), (1, 2, 0)
    selections = []
    if "L" in treatment:
        faces = layer.faces[kinds == Kind.MIDDLE.value]
        tri = layer.vertices[faces]
        edge = (tri[:, first]+tri[:, second])/2
        center = tri.mean(axis=1)
        edge_error = np.linalg.norm(edge-as_middle(chart, edge), axis=2)
        center_error = np.linalg.norm(center-as_middle(chart, center), axis=1)
        chord2 = np.sum((tri[:, first]-tri[:, second])**2, axis=2)
        # If the projection leaves the trimmed patch, use a conservative
        # local circle scale to select, then project with both incident labels.
        edge_error = np.where(np.isfinite(edge_error), edge_error, sagitta(chord2, c))
        limit = c/MIDDLE_DIVISORS[level-1]
        # The x-support of the trimmed torus is sensitive to small chord error.
        # Detect it by the physical surface normal, independent of test chords.
        x, y, z = center.T
        h = -C10*x+S10*abs(y)
        d = S10*x+C10*abs(y)
        rho = np.hypot(h, abs(z)-a)
        psi = np.arctan2(d, b-rho)
        at_support = C10*np.cos(psi)*h/np.maximum(rho, np.finfo(float).tiny)+S10*np.sin(psi)
        face_limit = np.where(at_support > SUPPORT_NORMAL_COSINE, c/SUPPORT_DIVISORS[level-1], limit)
        marked = edge_error > face_limit[:, None]
        marked[np.arange(len(faces)), np.argmax(edge_error, axis=1)] |= center_error > face_limit
        selections.append(np.column_stack((faces[:, first][marked], faces[:, second][marked])))
    if "P" in treatment:
        outer = kinds == Kind.OUTER.value
        inner = (kinds == Kind.INNER.value) & (np.char.find(layer.labels, "-pole")>=0)
        faces = layer.faces[outer|inner]
        tri = layer.vertices[faces]
        radius = np.where(outer[outer|inner], float(chart.outer), float(chart.lower.lo))[:, None]
        midpoint = (tri[:, first]+tri[:, second])/2
        chord2 = np.sum((tri[:, first]-tri[:, second])**2, axis=2)
        errors = sagitta(chord2, radius)
        # A cap at fixed height magnifies otherwise small chord errors.
        # This floor limits refinement near a pole. It does not waive any cut.
        headroom = np.maximum(radius-np.abs(midpoint[:, :, 2]), radius/65536)
        limit = np.minimum(radius/RADIAL_DIVISORS[level-1], headroom/POLE_DIVISORS[level-1])
        marked = errors>limit
        selections.append(np.column_stack((faces[:, first][marked], faces[:, second][marked])))
    return marks_from_pairs(layer, np.concatenate(selections)) if selections else {}


def levels(physical, registered_segments):
    """Yield the control layers with exact inherited face ordering."""
    chart = typical.bind(physical)
    layer = initial(chart, registered_segments)
    _, b, c = chart.lengths
    for i, divisor in enumerate(DIVISORS, 1):
        threshold = float(b-c)/divisor
        for _ in range(MAX_ROUNDS):
            rear = np.flatnonzero(np.char.startswith(layer.labels, "rear-"))
            marks = marked_edges(layer.vertices, layer.faces, rear, threshold)
            if not marks:
                break
            layer = refine(chart, layer, marks, False)
        else:
            raise ValueError("control rear refinement exhausted")
        yield chart, i, layer


def treat(chart, baseline, treatment, level):
    if treatment not in TREATMENTS or not 1 <= level <= len(DIVISORS):
        raise ValueError("unknown treatment or level")
    layer = baseline
    if treatment != "R":
        for _ in range(MAX_ROUNDS):
            marks = treatment_edges(chart, layer, treatment, level)
            if not marks:
                break
            try:
                layer = refine(chart, layer, marks, "L" in treatment)
            except ValueError as error:
                return layer, {"status": "PARTIAL", "reason": str(error), "remaining_edges": len(marks)}
        else:
            return layer, {"status": "PARTIAL", "reason": "treatment round budget exhausted"}
    return layer, {"status": "FINISHED"}
