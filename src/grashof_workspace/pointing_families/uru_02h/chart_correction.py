"""C1 shared-edge placement in physical charts with a local fold veto."""

import re
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from math import cos, radians, sin

import numpy as np

from ..uru_02g2.sections import typical
from ..uru_02g2.typical_stage import DENSE_LEVELS
from ..uru_02g3 import endpoint_mesh
from ..uru_02g3.rear_seam import pieces
from ..uru_02g5 import surface

C10, S10 = cos(radians(10)), sin(radians(10))
ROUND_LIMIT = 16
LEGACY_POLICY = "typical90-shared-chart-midpoints-and-fold-veto.v1"
POLICY = "typical90-shared-chart-midpoints-and-fold-veto.v2"
SIDES = re.compile(r"(?:side|lateral)-(-?1)-(-?1)-(low|middle)")
OTHER = re.compile(r"(rear|inner|outer)-(-?1)(?:-(.*))?")


@dataclass(frozen=True)
class Owner:
    support: str
    height_sign: int
    lateral_sign: int = 0
    region: str = ""


@lru_cache(maxsize=32)
def owner(label):
    side = SIDES.fullmatch(label)
    if side:
        z, y, mode = side.groups()
        return Owner(mode, int(z), int(y), mode)
    other = OTHER.fullmatch(label)
    if other:
        support, z, region = other.groups()
        return Owner(support, int(z), region=region or "")
    raise ValueError(f"unrecognized chart label {label}")


def _polar(points, side, a):
    """Signed meridian and azimuth coordinates of the torus chart."""
    x, y, z = np.moveaxis(points, -1, 0)
    h = -C10*x + S10*side.lateral_sign*y
    d = S10*x + C10*side.lateral_sign*y
    v = side.height_sign*z - a
    return h, d, v, np.hypot(h, v)


def _lateral(h, d, z, side):
    return np.column_stack((-C10*h+S10*d, side.lateral_sign*(S10*h+C10*d), side.height_sign*z))


def _arc(radius, height, angle, height_sign):
    radius, height, angle = np.broadcast_arrays(radius, height, angle)
    with np.errstate(invalid="ignore"):
        rho = np.sqrt((radius-height)*(radius+height))
    return np.column_stack((rho*np.cos(angle), rho*np.sin(angle), height_sign*height))


def _lengths(chart):
    a, b, c = map(float, chart.lengths)
    return a, b, c, float((chart.lower.lo+chart.lower.hi)/2), float(chart.outer)


def _torus_parameter(points, side, a, b):
    h, d, v, rho = _polar(points, side, a)
    return np.arctan2(v, h), np.arctan2(np.maximum(d, 0), np.maximum(b-rho, 0))


def _belongs(chart, xyz, label):
    a, b, c, ri, ro = _lengths(chart)
    x, y, z = xyz.T
    radial = np.linalg.norm(xyz, axis=1)
    tol = 512*np.finfo(float).eps*(a+b+c)
    z_signed = label.height_sign*z
    h = -C10*x + S10*np.abs(y)
    d = S10*x + C10*np.abs(y)
    u = (b*b+c*c-x*x-y*y-(z_signed-a)**2)/(2*b)
    guard = ((z_signed >= -tol) & (ri-tol <= radial) & (radial <= ro+tol)
             & (label.lateral_sign*y >= -tol))
    if label.support == "low":
        return guard & (h >= -tol) & (u <= tol) & (np.abs(d-c) <= tol)
    if label.support == "middle":
        rho = np.hypot(h, z_signed-a)
        torus = np.hypot(rho-b, d)
        return (guard & (h >= -tol) & (d >= -tol) & (rho <= b+tol)
                & (u >= -tol) & (u <= c+tol) & (np.abs(torus-c) <= tol))
    if label.support == "rear":
        return (guard & (d <= tol) & (np.abs(np.hypot(np.hypot(x, y), z_signed-a)-(b-c)) <= tol))
    radius = ri if label.support == "inner" else ro
    allowed = (h <= tol) | (u >= c-tol) | (
        (d >= -tol) & (np.hypot(d, np.maximum(0, u)) >= c-tol)
    )
    return guard & (np.abs(radial-radius) <= tol) & allowed


def _point_for(chart, points, other, side):
    """Evaluate the owning common curve or the interior chart, without snapping."""
    a, b, c, ri, ro = _lengths(chart)
    xyz = points.mean(axis=1)
    supports = {other.support, side.support}
    if len(supports) == 1:
        code = side.support
        if code == "low" and other == side:
            return xyz
        if code == "middle" and other == side:
            phi, psi = _torus_parameter(points, side, a, b)
            phi, psi = phi.mean(axis=1), psi.mean(axis=1)
            rho = b-c*np.cos(psi)
            return _lateral(rho*np.cos(phi), c*np.sin(psi), a+rho*np.sin(phi), side)
        if code == "rear" and other == side:
            center = np.asarray((0, 0, side.height_sign*a))
            ray = xyz-center
            with np.errstate(invalid="ignore", divide="ignore"):
                return center+ray*((b-c)/np.linalg.norm(ray, axis=1))[:, None]
        if code in {"inner", "outer"}:
            radius = ri if code == "inner" else ro
            regions = {other.region, side.region}
            t0, t1 = typical.split(chart, radius)
            # These internal radial-chart cuts still have two owners.
            if other.height_sign == side.height_sign and regions == {"low", "middle"}:
                height = t0
            elif (other.height_sign == side.height_sign and "middle" in regions
                  and any("pole" in r or "polar" in r for r in regions)):
                height = t1
            else:
                with np.errstate(invalid="ignore", divide="ignore"):
                    return xyz*(radius/np.linalg.norm(xyz, axis=1))[:, None]
            return _arc(radius, height, np.arctan2(xyz[:, 1], xyz[:, 0]), side.height_sign)

    if side.height_sign != other.height_sign:
        return np.full_like(xyz, np.nan)
    if "inner" in supports or "outer" in supports:
        radius = ri if "inner" in supports else ro
    else:
        radius = np.linalg.norm(points, axis=2).mean(axis=1)
    t0, t1 = typical.split(chart, radius)
    lateral = side if side.lateral_sign else other
    if supports == {"rear", "middle"}:
        return _arc(radius, t1, lateral.lateral_sign*radians(170), side.height_sign)
    if "rear" in supports and supports & {"inner", "outer"}:
        return _arc(radius, t1, np.arctan2(xyz[:, 1], xyz[:, 0]), side.height_sign)
    if supports == {"low", "middle"}:
        height, d = t0, c
    elif "low" in supports and supports & {"inner", "outer"}:
        height, d = np.abs(xyz[:, 2]), c
    elif "middle" in supports and supports & {"inner", "outer"}:
        _, psi = _torus_parameter(points, lateral, a, b)
        psi = psi.mean(axis=1)
        height, d = t0+(b*c/a)*np.cos(psi), c*np.sin(psi)
    else:
        return np.full_like(xyz, np.nan)
    with np.errstate(invalid="ignore"):
        h = np.sqrt((radius-height)*(radius+height)-d*d)
    return _lateral(h, np.broadcast_to(d, h.shape), np.broadcast_to(height, h.shape), lateral)


def _groups(labels):
    if not len(labels):
        return
    names, inverse = np.unique(labels, return_inverse=True)
    order = np.argsort(inverse, kind="stable")
    cut = np.flatnonzero(inverse[order][1:] != inverse[order][:-1])+1
    yield from zip(names, np.split(order, cut), strict=True)


def midpoints(chart, points, labels):
    """Return one shared candidate vertex and both trim admission checks per edge."""
    points = np.asarray(points)
    labels = np.sort(np.asarray(labels), axis=1)
    output = np.full((len(points), 3), np.nan)
    admitted = np.zeros(len(points), dtype=bool)
    for combined, indices in _groups(np.char.add(np.char.add(labels[:, 0], "|"), labels[:, 1])):
        first, second = map(owner, combined.split("|"))
        value = _point_for(chart, points[indices], first, second)
        output[indices] = value
        admitted[indices] = (_belongs(chart, value, first) & _belongs(chart, value, second)
                             & np.isfinite(value).all(axis=1))
    return output, admitted


def child_quality(chart, triangles, labels):
    """The signed triangle altitude against an independently prescribed chart normal."""
    a, b, _, _, _ = _lengths(chart)
    corners = np.asarray(triangles, dtype=float)
    center = corners.mean(axis=1)
    normal = np.empty_like(center)
    for label, ids in _groups(labels):
        physical = owner(label)
        support = physical.support
        xyz = center[ids]
        if support == "inner":
            n = -xyz
        elif support == "outer":
            n = xyz
        elif support == "rear":
            n = xyz-(0, 0, physical.height_sign*a)
        elif support == "low":
            n = np.broadcast_to((-S10, -physical.lateral_sign*C10, 0), xyz.shape)
        else:
            h, d, v, rho = _polar(xyz, physical, a)
            gr = np.column_stack((-C10*h, physical.lateral_sign*S10*h, physical.height_sign*v))
            gd = np.asarray((S10, physical.lateral_sign*C10, 0))
            with np.errstate(invalid="ignore", divide="ignore"):
                n = ((b-rho)/rho)[:, None]*gr-d[:, None]*gd
        normal[ids] = n
    diff = corners[:, (1,2,0)]-corners
    longest = np.linalg.norm(diff, axis=2).max(axis=1)
    dot = np.einsum("ij,ij->i", np.cross(diff[:, 0], -diff[:, 2]), normal)
    with np.errstate(invalid="ignore", divide="ignore"):
        return dot/(longest*np.linalg.norm(normal, axis=1))


def _quality(chart, vertices, faces, labels):
    points = vertices[faces]
    source = child_quality(chart, points, labels)
    binary32 = child_quality(chart, points.astype("<f4"), labels)
    return np.minimum(source, binary32)


def _face_edges(faces):
    return np.sort(np.stack((faces, faces[:, (1,2,0)]), axis=2), axis=2)


def _child_layout(mask):
    face = np.arange(3)
    mids = tuple(i+3 if mask & (1 << i) else None for i in range(3))
    normal = np.asarray(pieces(face, mids))
    if mask.bit_count() != 2:
        return normal, None
    start = (mids.index(None)+1) % 3
    a, b, c = np.roll(face, -start)
    u, v = mids[start], mids[(start+1) % 3]
    alternate = np.asarray(((u,b,v),(a,u,c),(u,v,c)))
    return normal, alternate


def _select_children(chart, verts, parents, sides, labels):
    mask = (sides >= 0) @ np.asarray((1,2,4))
    corners = np.column_stack((parents, sides))
    assembled = []
    folds = np.zeros(len(parents), dtype=bool)
    threshold = 4*np.spacing(np.float32(sum(chart.lengths)))
    diagonal_changes = 0
    for pattern in range(1, 8):
        ids = np.flatnonzero(mask == pattern)
        if not len(ids):
            continue
        default, substitute = _child_layout(pattern)
        children = corners[ids][:, default]
        count = children.shape[1]
        labels_per_child = np.repeat(labels[ids], count)
        quality = _quality(chart, verts, children.reshape(-1, 3), labels_per_child).reshape(-1, count).min(axis=1)
        if substitute is not None:
            alternate = corners[ids][:, substitute]
            other = _quality(chart, verts, alternate.reshape(-1, 3), labels_per_child).reshape(-1, count).min(axis=1)
            # Retriangulate only when the original diagonal fails the fold guard.
            change = (~np.isfinite(quality) | (quality <= threshold)) & (other > threshold)
            children[change] = alternate[change]
            quality[change] = other[change]
            diagonal_changes += int(change.sum())
        assembled.append((ids, children))
        folds[ids] = ~np.isfinite(quality) | (quality <= threshold)
    return assembled, folds, diagonal_changes


def _fold_witness(chart, layer, stitched, assembled, affected, parents, labels, dirty, folded):
    local_row = int(np.flatnonzero(folded)[0])
    index = int(dirty[local_row])
    local = next(children[np.flatnonzero(ids == local_row)[0]]
                 for ids, children in assembled if local_row in ids)
    triangles = stitched[local]

    def altitudes(points):
        values = child_quality(chart, points, np.repeat(labels[index], len(local)))
        return [float(value) if np.isfinite(value) else None for value in values]

    index_global = affected[index]
    return {"parent_id": int(layer.ids[index_global]), "seed_id": int(layer.seed[index_global]),
            "chart": str(labels[index]), "parent": stitched[parents[index]].tolist(),
            "proposed_children": triangles.tolist(), "source_signed_altitudes": altitudes(triangles),
            "binary32_signed_altitudes": altitudes(triangles.astype("<f4"))}


def refine(chart, layer, requested):
    """Commit conforming, admissible splits and leave rejected parents intact."""
    edges = sorted(requested)
    log = {"requested_edges": len(edges), "accepted_edges": 0, "off_trim_edges": 0,
           "fold_veto_edges": 0, "rejected_parent_seeds": [], "rejected_parent_ids": [],
           "vetoed_edges": [], "veto_passes": 0, "first_veto": None,
           "first_off_trim": None, "changed_diagonals": 0}
    if not edges:
        return layer, log
    pairs = np.asarray(edges, dtype=int)
    incident = np.asarray([requested[e] for e in edges], dtype=int)
    if (incident.shape != (len(edges), 2) or np.any(incident[:, 0] == incident[:, 1])
            or np.any(incident < 0) or np.any(incident >= len(layer.faces))):
        raise ValueError("each split needs two distinct physical owners")
    current = len(layer.vertices)
    if np.any(pairs[:, 0] < 0) or np.any(pairs[:, 0] >= pairs[:, 1]) or np.any(pairs[:, 1] >= current):
        raise ValueError("marked split does not name a canonical edge")
    vertices, keep = midpoints(chart, layer.vertices[pairs], layer.labels[incident])
    log["off_trim_edges"] = int((~keep).sum())
    reasons = np.full(len(edges), "", dtype=object)
    reasons[~keep] = "off-trim"
    if not np.all(keep):
        i = int(np.flatnonzero(~keep)[0])
        log["first_off_trim"] = {
            "edge": edges[i],
            "parent_ids": layer.ids[incident[i]].tolist(),
            "seed_ids": layer.seed[incident[i]].tolist(),
            "owners": layer.labels[incident[i]].tolist(),
            "endpoints": layer.vertices[pairs[i]].tolist(),
            "proposed": vertices[i].tolist() if np.isfinite(vertices[i]).all() else None,
        }
    affected = np.unique(incident)
    face_edge = _face_edges(layer.faces[affected].astype(np.int64, copy=False))
    edge_code = pairs[:, 0]*current+pairs[:, 1]
    face_code = face_edge[:, :, 0]*current+face_edge[:, :, 1]
    lookup = np.searchsorted(edge_code, face_code).clip(max=len(edges)-1)
    belongs = (edge_code[lookup] == face_code)
    local_incident = np.searchsorted(affected, incident)
    if (np.count_nonzero(belongs) != 2*len(pairs)
            or not np.all(np.any(face_code[local_incident] == edge_code[:, None, None], axis=2))):
        raise ValueError("marked split detached from its two faces")
    parents = layer.faces[affected]
    labels = layer.labels[affected]
    stitched = np.vstack((layer.vertices, vertices))
    rejected = set()
    dirty = np.arange(len(affected))
    while len(dirty):
        active = np.where(belongs[dirty] & keep[lookup[dirty]], lookup[dirty]+current, -1)
        assembled, folds, _ = _select_children(chart, stitched, parents[dirty], active, labels[dirty])
        if not np.any(folds):
            break
        bad = np.unique(active[folds][active[folds] >= 0]-current)
        if not len(bad):
            raise ValueError("a fold veto must name at least one currently active split")
        if log["first_veto"] is None:
            log["first_veto"] = _fold_witness(
                chart, layer, stitched, assembled, affected, parents, labels, dirty, folds
            )
        # An edge is one transaction for both incident parents. Only those parents can
        # change after its veto. Every pass removes an active edge, so local
        # propagation terminates independently of the construction round limit.
        rejected.update(incident[bad].ravel().tolist())
        log["veto_passes"] += 1
        keep[bad] = False
        reasons[bad] = "fold-veto"
        dirty = np.unique(local_incident[bad])

    rejected_ids = sorted(rejected)
    log["rejected_parent_ids"] = layer.ids[rejected_ids].tolist()
    log["rejected_parent_seeds"] = np.unique(layer.seed[rejected_ids]).tolist()
    log["fold_veto_edges"] = int(np.count_nonzero(reasons == "fold-veto"))
    if len(layer.faces)+2*keep.sum() > surface.MAX_TRIANGLES:
        reasons[keep] = "triangle-budget"
        keep[:] = False
        log["guard_termination"] = "triangle budget exhausted"
    log["vetoed_edges"] = [
        {"edge": list(edges[i]), "reason": reasons[i], "parent_ids": layer.ids[incident[i]].tolist(),
         "seed_ids": layer.seed[incident[i]].tolist()} for i in np.flatnonzero(~keep)
    ]
    log["accepted_edges"] = int(keep.sum())
    if not np.any(keep):
        return layer, log
    active = np.where(belongs & keep[lookup], lookup+current, -1)
    assembled, folds, log["changed_diagonals"] = _select_children(chart, stitched, parents, active, labels)
    if np.any(folds):
        raise ValueError("a shared split still folds after local veto propagation")

    new = np.concatenate([children.reshape(-1, 3) for _, children in assembled])
    source = np.concatenate([np.repeat(affected[ids], children.shape[1]) for ids, children in assembled])
    order = np.argsort(source, kind="stable")
    source, new = source[order], new[order]
    new[new >= current] = current+np.cumsum(keep)[new[new >= current]-current]-1
    retained = np.ones(len(layer.faces), dtype=bool)
    retained[source] = False
    child = np.arange(layer.next_id, layer.next_id+len(new), dtype=layer.ids.dtype)
    parent_ids = layer.ids[source]
    output = surface.Layer(
        np.vstack((layer.vertices, vertices[keep])),
        np.vstack((layer.faces[retained], new.astype(layer.faces.dtype))),
        np.concatenate((layer.labels[retained], layer.labels[source])),
        np.concatenate((layer.ids[retained], child)),
        np.concatenate((layer.parents[retained], parent_ids)),
        np.concatenate((layer.seed[retained], layer.seed[source])),
        layer.next_id+len(new), (*layer.lineage, np.column_stack((child, parent_ids))), layer.points,
    )
    return output, log


def initial_layer(chart):
    """Recover the original C1 seed independently of a stored lineage."""
    resolution = typical.LEVELS[-1] if chart.lengths == (Q(6, 5), Q(6, 5), Q(3, 5)) else DENSE_LEVELS[-1]
    seed, labels = typical.boundary(chart, resolution)
    ids = np.arange(len(seed.faces), dtype=np.int32)
    return surface.Layer(seed.vertices, seed.faces, np.asarray(labels), ids,
                         np.full(len(ids), -1, dtype=np.int32), ids, len(ids), (), seed.points)


def build(physical, registered_segments, level, *, observe_seed=None):
    """Run one C1 treatment at the named level, beginning at the frozen seed."""
    if level not in (1, 2, 3):
        raise ValueError("C1 has three nominal levels")
    chart = typical.bind(physical)
    layer = initial_layer(chart)
    if observe_seed is not None:
        observe_seed(layer)
    segments = np.asarray(registered_segments, dtype=float)
    _, b, c = chart.lengths
    transcript = []

    def apply(name, marks):
        nonlocal layer
        layer, record = refine(chart, layer, marks)
        transcript.append({"phase": name, "triangles": len(layer.faces), **record})
        return record["accepted_edges"] > 0

    for slot in range(max(endpoint_mesh.ROUNDS)):
        marks = endpoint_mesh._marks(layer.vertices, layer.faces, segments)
        if not apply(f"registered endpoint {slot+1}", marks):
            break
    for divisor in surface.DIVISORS[:level]:
        while len(transcript) < ROUND_LIMIT:
            rear = np.flatnonzero(np.char.startswith(layer.labels, "rear-"))
            marks = surface.marked_edges(layer.vertices, layer.faces, rear, float(b-c)/divisor)
            if not marks or not apply(f"rear curvature 1/{divisor}", marks):
                break
    while len(transcript) < ROUND_LIMIT:
        # Keep the existing lateral support and polar height-deficit thresholds.
        marks = surface.treatment_edges(chart, layer, "RLP", level)
        if not marks or not apply(f"lateral and polar L{level}", marks):
            break

    vetoed = any(t["requested_edges"] != t["accepted_edges"] for t in transcript)
    budget = len(transcript) == ROUND_LIMIT
    stage = {"status": "PARTIAL" if vetoed or budget else "FINISHED",
             "policy": POLICY, "max_refinement_rounds": ROUND_LIMIT,
             "max_triangles": surface.MAX_TRIANGLES, "round_limit_reached": budget,
             "rounds": transcript, "registered_training_segments": len(segments)}
    return chart, layer, stage
