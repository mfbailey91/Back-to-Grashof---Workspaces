from fractions import Fraction

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f3.inner_alignment import BoundaryEngine
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.isosurface import contour
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.sampling import Cartesian
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh, component_faces
from grashof_workspace.pointing_families.uru_02f5e.reach_replay import counts, inventory, merge, record_for
from grashof_workspace.pointing_families.uru_02f5e.registration import lattice_surface


def test_exact_sparse_receipts_reopen_and_reject_a_changed_task():
    row = {"abc":["2/3","4/3","1/5"], "units":"model",
           "stops":[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]}
    grid = Cartesian((np.asarray((3,4)),np.asarray((0,1)),np.asarray((0,1))),1)
    hit = np.zeros((2,2,2),dtype=bool)
    known = np.zeros_like(hit)
    engine = BoundaryEngine()
    requests = list(inventory(row,grid,hit,known))
    assert requests[-1][2].query.exact_target == tuple(map(Fraction,(4,1,1)))
    receipts = [record_for(i,raw,request,engine) for i,raw,request in requests]
    record = {"registration":digest(grid.wire()),"before":counts(hit,known),"receipts":receipts}
    wrong = {**record,"receipts":[*receipts[:-1],{**receipts[-1],"task":"full-pointing"}]}
    with pytest.raises(ValueError,match="original physical sample"):
        merge(row,32,grid,hit,known,wrong)
    assert not known.any()
    assert merge(row,32,grid,hit,known,record)["after"] == {"YES":0,"NO":8,"OPEN":0}


def test_binary_registration_rejects_dropped_isolated_feature():
    grid = Cartesian.enclosed(((-2,2),)*3,(8,)*3)
    hit = np.zeros(tuple(map(len,grid.ticks)),dtype=bool)
    hit[4,4,4] = True
    hit[6,6,6] = True
    known = np.ones_like(hit)
    mesh,_ = contour(grid,hit,known,binary=True)
    assert lattice_surface(mesh,grid,hit,known)["expected_faces"] == len(mesh.faces)
    preserved = component_faces(mesh)[0]
    incomplete = Mesh(mesh.vertices,mesh.faces[preserved],mesh.points)
    with pytest.raises(ValueError,match="contour omitted"):
        lattice_surface(incomplete,grid,hit,known)


def test_mirrored_diagonal_keeps_unknown_cube_out():
    grid = Cartesian(tuple(np.asarray((0,1)) for _ in range(3)),1)
    hit = np.zeros((2,2,2),dtype=bool)
    hit[0,0,0] = True
    hit[1,1,1] = True
    yes = np.ones_like(hit)
    left,_ = contour(grid,hit,yes,binary=True)
    right,_ = contour(grid,hit,yes,binary=True,mirror_axis=0)
    assert len(left.faces) != len(right.faces)
    yes[0,1,0] = False
    for mirror in (None,0):
        mesh,info = contour(grid,hit,yes,binary=True,mirror_axis=mirror)
        assert not len(mesh.faces) and info["unknown_cells_omitted"] == 1
