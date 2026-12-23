from fractions import Fraction as Q

import numpy as np

from grashof_workspace.pointing_families.uru_02g2.triangles import TriangleMesh, material_volume, vector


def tetrahedron():
    return TriangleMesh(np.array([[0,0,0],[1,0,0],[0,1,0],[0,0,1]], dtype=float),
                        np.array([[0,2,1],[0,1,3],[0,3,2],[1,2,3]]), np.empty((0,3)))


def test_exact_crossings_in_thin_off_midpoint_interval():
    cert = tetrahedron().edge(vector((-1,Q(3,8),Q(3,8))), vector((3,Q(3,8),Q(3,8))),
                              [Q(0),Q(1,4),Q(1,2),Q(1)])
    assert cert["samples"] == [["0","NO"],["1/4","OPEN"],["1/2","NO"],["1","NO"]]
    assert cert["crossings"] == ["1/4","5/16"]
    assert cert["status"] == "OPEN"


def test_signed_volume_and_outside_are_separate():
    mesh = tetrahedron()
    assert material_volume(mesh) == 1/6
    assert mesh.membership(vector((Q(1,8),Q(1,8),Q(1,8)))) == "YES"
    assert mesh.membership(vector((2,2,2))) == "NO"
    assert mesh.membership(vector((0,0,1))) == "OPEN"
