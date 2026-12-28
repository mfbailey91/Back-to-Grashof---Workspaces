"""Geometry-only checks for the exported triangulations."""
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


@dataclass
class Mesh:
    vertices: np.ndarray
    faces: np.ndarray
    points: np.ndarray

    @classmethod
    def empty(cls):
        return cls(np.empty((0, 3)), np.empty((0, 3), dtype=np.int32), np.empty((0, 3)))


def clean(mesh):
    """Merge exactly coincident vertices and remove duplicate or flat faces."""
    if not len(mesh.faces):
        return Mesh.empty() if not len(mesh.points) else Mesh(
            np.empty((0, 3)), np.empty((0, 3), dtype=np.int32),
            np.unique(mesh.points.reshape(-1, 3), axis=0))
    vertices, reverse = np.unique(mesh.vertices, axis=0, return_inverse=True)
    faces = reverse[mesh.faces]
    edges = vertices[faces[:, 1:]] - vertices[faces[:, :1]]
    solid = np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1) > 0
    faces = faces[solid]
    _, accepted = np.unique(np.sort(faces, axis=1), axis=0, return_index=True)
    faces = faces[np.sort(accepted)]
    retained, ids = np.unique(faces, return_inverse=True)
    return Mesh(vertices[retained], ids.reshape(-1, 3).astype(np.int32), mesh.points)


def combine(meshes):
    vertices, faces, points = [], [], []
    shift = 0
    for mesh in meshes:
        vertices.append(mesh.vertices)
        faces.append(mesh.faces + shift)
        points.append(mesh.points)
        shift += len(mesh.vertices)
    if not meshes:
        return Mesh.empty()
    return clean(Mesh(np.concatenate(vertices), np.concatenate(faces), np.concatenate(points)))


def bounds(mesh):
    vertices = np.concatenate((mesh.vertices, mesh.points))
    return None if not len(vertices) else [vertices.min(axis=0).tolist(), vertices.max(axis=0).tolist()]


def component_faces(mesh):
    """Find components from shared mesh vertices and preserve exact face indexing."""
    f = mesh.faces
    if not len(f):
        return []
    directed = np.concatenate((f[:, (0, 1)], f[:, (1, 2)], f[:, (2, 0)]))
    graph = coo_matrix((np.ones(len(directed), dtype=np.uint8), tuple(directed.T)),
                       shape=(len(mesh.vertices), len(mesh.vertices))).tocsr()
    n, index = connected_components(graph, directed=False)
    return [np.flatnonzero(index[f[:, 0]] == i) for i in range(n)]


def audit(mesh):
    """Report orientation, manifold degree, bounds, components and mesh volume."""
    if (mesh.vertices.ndim != 2 or mesh.vertices.shape[1] != 3 or
            mesh.faces.ndim != 2 or mesh.faces.shape[1] != 3 or
            not np.isfinite(mesh.vertices).all() or not np.isfinite(mesh.points).all() or
            (len(mesh.faces) and (mesh.faces.min() < 0 or mesh.faces.max() >= len(mesh.vertices)))):
        raise ValueError("invalid finite indexed geometry")
    records = []
    for indices in component_faces(mesh):
        f = mesh.faces[indices]
        directed = np.concatenate((f[:, (0, 1)], f[:, (1, 2)], f[:, (2, 0)]))
        pairs, inverse, counts = np.unique(np.sort(directed, axis=1), axis=0, return_inverse=True, return_counts=True)
        imbalance = np.bincount(inverse, weights=np.where(directed[:, 0] < directed[:, 1], 1, -1))
        border = int((counts == 1).sum())
        nonmanifold = int((counts > 2).sum())
        inconsistent = int(((counts == 2) & (imbalance != 0)).sum())
        tri = mesh.vertices[f]
        area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        volume = float(np.einsum("ij,ij->", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6)
        closed = border == nonmanifold == inconsistent == 0
        records.append({
            "faces": len(f), "vertices": int(len(np.unique(f))), "boundary_edges": border,
            "nonmanifold_edges": nonmanifold, "inconsistent_edges": inconsistent,
            "degenerate_faces": int((area == 0).sum()), "euler": int(len(np.unique(f)) - len(pairs) + len(f)),
            "area": float(area.sum()), "signed_volume": volume if closed else None,
            "winding": ("outward" if volume > 0 else "inward") if closed else "undefined on open component",
        })
    valid = all(not (p["nonmanifold_edges"] or p["inconsistent_edges"] or p["degenerate_faces"]) for p in records)
    volume = sum(p["signed_volume"] for p in records) if valid and all(
        p["signed_volume"] is not None for p in records) else None
    return {"vertices": len(mesh.vertices), "triangles": len(mesh.faces), "points": len(mesh.points),
            "bounds": bounds(mesh), "components": records, "valid_winding": valid, "signed_volume_estimate": volume}


def surface_distances(coarse, fine):
    """Bidirectional sampled vertex distance diagnostic in model units."""
    if not (len(coarse.vertices) and len(fine.vertices)):
        return None

    def summary(points, target):
        values, _ = cKDTree(target).query(points)
        return {"max": float(values.max()), "p95": float(np.percentile(values, 95)),
                "rms": float(np.sqrt(np.mean(values * values)))}

    return {"coarse_to_fine": summary(coarse.vertices, fine.vertices),
            "fine_to_coarse": summary(fine.vertices, coarse.vertices),
            "scope": "Nearest sampled vertices. This is a resolution diagnostic."}
