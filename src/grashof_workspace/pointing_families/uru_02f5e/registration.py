"""Independent source-lattice checks for binary marching tetrahedra."""
from itertools import combinations, permutations

import numpy as np


ORDERS = np.asarray(tuple(permutations(range(3))), dtype=np.int64)
PAIR = np.asarray(tuple(combinations(range(4), 2)), dtype=np.int64)


def lattice_surface(mesh, grid, hit, known):
    """Check whole facet inventory and disjoint tetrahedral support exactly.

    Each convex tetrahedron is cut by one affine plane through crossing edge
    midpoints. Two triangular facets may share a diagonal inside a tetrahedron.
    Neighboring tetrahedra have disjoint interiors and their restrictions
    agree on each common triangle, so their interior slices cannot overlap.
    """
    steps = np.asarray([axis[1]-axis[0] for axis in grid.ticks])
    origins = np.asarray([axis[0] for axis in grid.ticks])
    if any(not (np.diff(axis) == step).all() for axis, step in zip(grid.ticks, steps)):
        raise ValueError("binary reach diagnostics require a uniform lattice")
    lifted = mesh.vertices * (2*grid.denominator)
    rounded = np.rint(lifted).astype(np.int64)
    if not np.allclose(lifted, rounded, atol=1e-8, rtol=0):
        raise ValueError("contour vertex changed its exact half-edge registration")
    numerators = rounded - 2*origins
    if np.any(numerators%steps):
        raise ValueError("contour vertex left the registered midpoint lattice")

    xyz2 = (numerators//steps)[mesh.faces]
    center = xyz2.sum(axis=1)
    cells = center//6
    order = np.argsort(center%6, axis=1)
    if np.any(cells < 0) or np.any(cells >= np.asarray(hit.shape)-1):
        raise ValueError("triangles left the registered enclosure")
    corner = np.zeros((len(center), 4, 3), dtype=np.int64)
    corner[:, 1, :] = np.eye(3, dtype=np.int64)[order[:, 2]]
    corner[:, 2, :] = corner[:, 1, :] + np.eye(3, dtype=np.int64)[order[:, 1]]
    corner[:, 3, :] = 1
    samples = tuple((cells[:, None, :]+corner).transpose(2,0,1))
    if not np.all(known[samples]):
        raise ValueError("triangles used a registry omission")
    signs = hit[samples]
    crossing = signs[:,PAIR[:,0]] != signs[:,PAIR[:,1]]
    sums = corner[:,PAIR[:,0],:] + corner[:,PAIR[:,1],:]
    vertices = xyz2-2*cells[:,None,:]
    matches = (vertices[:,:,None,:] == sums[:,None,:,:]).all(axis=3) & crossing[:,None,:]
    if not np.all(matches.sum(axis=2) == 1):
        raise ValueError("triangle is not the section of its registered tetrahedron")

    keys = np.column_stack((cells, order[:,:2]))
    _, grouping, group_count = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    if not np.array_equal(group_count[grouping], (signs.sum(axis=1) == 2).astype(int)+1):
        raise ValueError("tetrahedral section has a missing or duplicate facet")
    quad_faces = np.where(group_count[grouping] == 2)[0]
    quad_faces = quad_faces[np.argsort(grouping[quad_faces])].reshape((-1,2))
    edges = matches.argmax(axis=2)[quad_faces]
    paired = edges[:,0,:,None] == edges[:,1,None,:]
    if not np.all(paired.sum(axis=(1,2)) == 2):
        raise ValueError("two facets do not form a convex tetrahedral section")
    shared = edges[:,0,:][paired.any(axis=2)].reshape((-1,2))
    if np.any((PAIR[shared[:,0],:,None] == PAIR[shared[:,1],None,:])):
        raise ValueError("tetrahedral quadrilateral was joined along a boundary")

    cube_shape = tuple(v-1 for v in hit.shape)
    complete = np.ones(cube_shape, dtype=bool)
    for ix in np.ndindex(2,2,2):
        part = tuple(slice(i, i+s) for i,s in zip(ix,cube_shape))
        complete &= known[part]
    expected = 0
    for direction in ORDERS:
        low = np.eye(3,dtype=int)[direction[2]]
        high = low + np.eye(3,dtype=int)[direction[1]]
        face_count = np.zeros(cube_shape,dtype=np.uint8)
        for corner in (np.zeros(3,dtype=int),low,high,np.ones(3,dtype=int)):
            part = tuple(slice(i,i+s) for i,s in zip(corner,cube_shape))
            face_count += hit[part]
        expected += int((face_count[(face_count>0) & (face_count<4) & complete] != 2).sum())
        expected += int(((face_count==2) & complete).sum())*2
    if expected != len(mesh.faces):
        raise ValueError("contour omitted a section of a complete registered tetrahedron")
    return {"registered_midpoints": len(mesh.vertices), "expected_faces": expected,
            "intersections": "no overlapping interiors by exact conforming tetrahedron inventory",
            "scope": "binary contour geometry at this registered pitch"}
