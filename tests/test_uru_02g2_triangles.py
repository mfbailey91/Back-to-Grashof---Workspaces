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


def shifted(mesh, amount):
    return TriangleMesh(mesh.xyz+np.array(amount),mesh.faces.copy(),mesh.points.copy())


def test_m30_equal_volume_shift_does_not_preserve_membership():
    original=tetrahedron()
    misplaced=shifted(original,(2,0,0))
    assert abs(material_volume(original)-material_volume(misplaced))<1e-14
    p=vector((Q(1,8),Q(1,8),Q(1,8)))
    assert original.membership(p)=="YES" and misplaced.membership(p)=="NO"


def test_m32_watertight_surfaces_do_not_establish_cross_layer_containment():
    reach=tetrahedron()
    pointing=shifted(reach,(1,0,0))
    p=vector((Q(9,8),Q(1,8),Q(1,8)))
    assert material_volume(reach)>0 and material_volume(pointing)>0
    assert reach.membership(p)=="NO" and pointing.membership(p)=="YES"


def test_m23_reversing_an_oriented_shell_changes_material():
    shell=tetrahedron()
    inverted=TriangleMesh(shell.xyz,shell.faces[:,::-1],shell.points)
    assert material_volume(inverted)==-material_volume(shell)
    assert inverted.membership(vector((Q(1,8),Q(1,8),Q(1,8))))=="OPEN"
