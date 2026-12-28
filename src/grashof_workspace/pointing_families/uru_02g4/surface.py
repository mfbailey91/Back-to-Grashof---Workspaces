"""Curvature-based rear cap refinement with shared conforming seam vertices."""

from collections import defaultdict
from fractions import Fraction as Q

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02g2.sections import typical
from ..uru_02g2.typical_stage import DENSE_LEVELS
from ..uru_02g3 import endpoint_mesh
from ..uru_02g3.rear_seam import edge_keys, pieces


# Chord budgets are normalized by the physical rear-cap radius. The levels
# depend on the patch curvature and do not receive later test cuts.
DIVISORS = (64, 128, 256)
MAX_TRIANGLES = 2_000_000
MAX_ROUNDS = 16


def marked_edges(vertices, faces, rear, max_chord):
    owners = defaultdict(list)
    affected = np.zeros(len(vertices), dtype=bool)
    cap = faces[rear]
    a = cap[:, (0,1,2)]
    b = cap[:, (1,2,0)]
    lengths = np.sum((vertices[a]-vertices[b])**2, axis=2)
    mask = lengths > max_chord**2
    ends = np.column_stack((a[mask], b[mask]))
    selected = set(map(tuple, np.unique(np.sort(ends, axis=1), axis=0)))
    if not selected:
        return {}
    affected[ends.ravel()] = True
    # Keep both incident faces even at a shared boundary. The midpoint
    # projection uses both chart labels, so both faces get the same vertex.
    for index in np.flatnonzero(affected[faces].sum(axis=1) >= 2):
        for edge in edge_keys(faces[index]):
            if edge in selected:
                owners[edge].append(index)
    if owners.keys() != selected or any(len(rows) != 2 for rows in owners.values()):
        raise ValueError("unpaired rear patch edge")
    return dict(owners)


def refine(chart, vertices, faces, labels, edges):
    ordered = sorted(edges)
    ids = {edge:len(vertices)+index for index,edge in enumerate(ordered)}
    inserted = [endpoint_mesh._midpoint(chart,vertices[list(edge)],labels[edges[edge]]) for edge in ordered]
    retained = np.ones(len(faces),dtype=bool)
    children, source = [], []
    for index in sorted({face for owners in edges.values() for face in owners}):
        refined = pieces(faces[index],tuple(ids.get(edge) for edge in edge_keys(faces[index])))
        children.extend(refined)
        source.extend([index]*len(refined))
        retained[index] = False
    return (np.vstack((vertices,inserted)),np.vstack((faces[retained],np.asarray(children,dtype=faces.dtype))),
            np.concatenate((labels[retained],labels[source])))


def levels(physical, registered_segments):
    """Refine analytic rear patch chords while preserving the 02G.3 seed.

    Only the original registered segment geometry is used to replay the
    baseline other patches. The new selector cannot see a test line, point
    grade or measured endpoint. The meshes are diagnostic at every level.
    """
    chart = typical.bind(physical)
    segments = np.asarray(registered_segments,dtype=float)
    if (segments.ndim != 3 or segments.shape[1:] != (2,3) or not len(segments)
            or not np.isfinite(segments).all() or np.any(np.all(segments[:,0] == segments[:,1],axis=1))):
        raise ValueError("expected the baseline registered nondegenerate XYZ segments")
    if chart.lengths == (Q(6,5), Q(6,5), Q(3,5)):
        resolution = typical.LEVELS[-1]
    else:
        resolution = DENSE_LEVELS[-1]
    mesh, regions = typical.boundary(chart,resolution)
    vertices, faces, labels = mesh.vertices, mesh.faces, np.asarray(regions,dtype=str)
    for _ in range(max(endpoint_mesh.ROUNDS)):
        vertices, faces, labels = endpoint_mesh.bisect(chart,vertices,faces,labels,segments)
    _, b, c = chart.lengths
    for divisor in DIVISORS:
        threshold = float(b-c)/divisor
        for _ in range(MAX_ROUNDS):
            rear = np.flatnonzero(np.char.startswith(labels,"rear-"))
            marks = marked_edges(vertices,faces,rear,threshold)
            if not marks:
                break
            if len(faces)+2*len(marks) > MAX_TRIANGLES:
                raise ValueError("rear curvature refinement exhausted the triangle budget")
            vertices, faces, labels = refine(chart,vertices,faces,labels,marks)
        else:
            raise ValueError("rear curvature refinement exhausted the round budget")
        yield Mesh(vertices,faces,mesh.points)
