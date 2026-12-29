"""Physical sample classification and scope controls for the voxel baseline."""
from fractions import Fraction as Q
from itertools import product

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g5 import patches
from grashof_workspace.pointing_families.uru_02h import voxel


def physical(scale=Q(1)):
    return make_profile(tuple(scale * q for q in (Q(8, 5), Q(6, 5), Q(1, 5))), CLASSES["typical90"])


def test_rational_ticks_include_exact_unshifted_extent_and_padding():
    grid = voxel.cartesian(Q(11, 7), 48)
    ticks = [Q(int(n), grid.denominator) for n in grid.ticks[0]]
    assert len(ticks) == 53
    assert ticks[2] == -Q(11, 7) and ticks[-3] == Q(11, 7)
    assert ticks[1] - ticks[0] == Q(11, 168)
    shifted = voxel.cartesian(Q(11, 7), 48, half_shift=True)
    assert Q(int(shifted.ticks[0][0]), shifted.denominator) - ticks[0] == Q(11, 336)
    assert grid.wire()["order"] == "xyz"


def test_independent_reader_and_mirror_branches_at_every_control_tick():
    profile = patches.bind(physical())
    grid = voxel.cartesian(Q(3), 12)
    field, known, _ = voxel.classify_grid(profile, grid)
    reader, read_known, _ = voxel.classify_grid(profile, grid, reader=True)
    assert field.shape == known.shape == (17, 17, 17)
    assert np.array_equal(field, reader) and np.array_equal(known, read_known)
    for i, j, k in product(range(17), repeat=3):
        tip = tuple(Q(int(axis[index]), grid.denominator) for axis, index in zip(grid.ticks, (i, j, k)))
        expected = patches.classify(profile, tip, reader=True)
        assert known[i, j, k] == (expected != "OPEN")
        assert bool(field[i, j, k]) == (expected == "YES")
    for dim in (1, 2):
        assert np.array_equal(field, np.flip(field, axis=dim))
        assert np.array_equal(known, np.flip(known, axis=dim))


def test_signed_exact_contacts_and_rescaling():
    expected = [("YES", (Q(13, 5), 0, 0)), ("NO", (Q(260001, 100000), 0, 0)),
                ("NO", (-Q(13, 5), 0, 0)), ("YES", (-1, 0, Q(8, 5)))]
    for factor in (Q(1, 1000), Q(1), Q(1000)):
        profile = patches.bind(physical(factor))
        for grade, p in expected:
            tip = tuple(factor * q for q in p)
            grid = voxel.Cartesian(tuple(np.asarray([int(q * 10**10)]) for q in tip), 10**10)
            field, known, stats = voxel.classify_grid(profile, grid)
            assert bool(known.item()) == (grade != "OPEN")
            assert bool(field.item()) == (grade == "YES")
            assert stats["exact_fallback"] in (0, 1)


def test_unknown_cells_are_omitted_and_budget_never_trims_faces():
    grid = voxel.cartesian(Q(1), 8)
    field = np.zeros((13, 13, 13), dtype=bool)
    field[5:8, 5:8, 5:8] = True
    known = np.ones_like(field)
    known[5, 5, 5] = False
    known_mesh, full = voxel.extract(grid, field, np.ones_like(known))
    mesh, partial = voxel.extract(grid, field, known, mirror_axis=0)
    assert partial["unknown_cells_omitted"] == 8
    assert partial["status"] == "PARTIAL"
    assert full["safe_closed_border"]
    assert 0 < len(mesh.faces)
    rejected, predicted = voxel.extract(grid, field, known, triangle_budget=3)
    assert rejected is None and predicted["status"] == "PARTIAL"
    assert predicted["triangles_predicted"] > 3
    assert len(known_mesh.faces) == full["triangles_predicted"]
    open_mesh, open_result = voxel.extract(grid, field, np.zeros_like(field))
    assert len(open_mesh.faces) == 0 and open_result["status"] == "PARTIAL"
    assert open_result["unknown_cells_omitted"] == 12**3


def test_calibration_preserves_lost_thin_shell_and_point_stratum():
    checks = voxel.calibration(16)
    assert checks["sphere"]["primary"]["topology"]["triangles"] > 0
    assert checks["shell"]["primary"]["topology"]["triangles"] > 0
    assert checks["empty"]["primary"]["topology"]["triangles"] == 0
    assert checks["thin"]["primary"]["topology"]["triangles"] == 0
    assert checks["thin"]["analytical_strata"][0]["dimension"] == 2
    assert checks["tangent"]["analytical_strata"][0]["dimension"] == 0
    assert checks["tangent"]["primary"]["topology"]["triangles"] > 0


@pytest.mark.parametrize("mirror_axis", [None, 0, 1, 2])
def test_sphere_subdivision_is_conforming(mirror_axis):
    grid = voxel.cartesian(Q(1), 8)
    x, y, z = grid.matrices()
    field = x*x + y*y + z*z <= 0.5**2
    _, result = voxel.extract(grid, field, np.ones_like(field), mirror_axis=mirror_axis)
    components = result["topology"]["components"]
    assert len(components) == 1
    assert components[0]["boundary_edges"] == components[0]["nonmanifold_edges"] == 0
    assert components[0]["inconsistent_edges"] == 0 and components[0]["euler"] == 2
