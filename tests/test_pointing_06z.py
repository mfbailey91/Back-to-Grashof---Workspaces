"""Protect the benchmark's physical identities and separate sampled scores from proof."""

from fractions import Fraction as Q

import numpy as np
import pointing_06z as pilot
import pytest

from grashof_workspace.pointing_families.lwr06k import benchmark06z as bench
from grashof_workspace.pointing_families.lwr06k import screws


def test_spiral_poles_roll_frames_and_seam():
    dirs = tuple(bench.spiral(200))
    assert dirs[0] == (0,0,1)
    assert dirs[-1] == (0,0,-1)
    assert len(set(dirs)) == len(dirs) == 200
    for d in dirs:
        assert sum(v*v for v in d) == 1
        f = bench.pose_frames(d)
        np.testing.assert_allclose(f.transpose(0,2,1)@f,np.tile(np.eye(3),(12,1,1)),atol=1e-12)
        np.testing.assert_allclose(np.linalg.det(f),1,atol=1e-12)
        np.testing.assert_allclose(f[:,:,2],np.tile(d,(12,1)).astype(float),atol=1e-12)
        np.testing.assert_allclose(bench.pose_frames(d,(0,360))[0],bench.pose_frames(d,(0,360))[1],atol=1e-12)


def test_surface_displacement_increases_axial_wrist_offset():
    d = (Q(3,5),Q(0),Q(4,5))
    g = (Q(200),Q(100),Q(-400))
    for c in bench.OFFSETS_MM:
        p = bench.surface_tip(g,d,"surface")
        assert tuple(x-c*y for x,y in zip(p,d,strict=True)) == tuple(
            x-(c+25)*y for x,y in zip(g,d,strict=True)
        )
    q = [-170,-30,100,50,52,-46,170]
    s = screws.forward(q,tool_mm=118)
    b = screws.forward(q,tool_mm=143)
    np.testing.assert_allclose(b.tip,s.tip+25*s.direction,atol=1e-11)
    np.testing.assert_allclose(s.rotation,b.rotation,atol=1e-12)


def test_strata_and_binary_model_binding():
    first = bench.roster()
    assert bench.roster() == first
    assert len(list(pilot.cases(first))) == 200
    rows = [case["case_id"] for case in pilot.cases(first)]
    assert len(set(rows)) == len(rows)
    for tool in bench.OFFSETS_MM:
        centers,population = bench.centers(tool)
        assert len(centers) == 48
        for stratum in bench.STRATA:
            assert len([row for row in centers if row["stratum"]==stratum]) == 12
            assert population[stratum] >= 12
        assert centers != bench.centers(tool,bench.SEEDS[-1])[0]


def test_screw_and_mdh_batch_readback():
    q = np.array([[0,0,0,0,0,0,0],[-170,-120,170,-120,10,-130,-170],
                  [170,85,-28,75,-3,130,170]])
    for c in bench.OFFSETS_MM:
        a,b = pilot._screw_batch(q,c),pilot._mdh_batch(q,c)
        np.testing.assert_allclose(a[0],b[0],atol=1e-11)
        np.testing.assert_allclose(a[1],b[1],atol=1e-12)


def test_roll_bins_require_each_pose_and_missing_roll_stays_open():
    q = [0]*7
    held = bench.pose_frames((0,0,1),tuple(range(0,360,30)))
    status,witness,attempts = pilot._roll_candidates([q],held,tool=118,tip=np.array([0,0,908]))
    assert np.count_nonzero(status==pilot.YES) == 11
    assert status[6] == pilot.OPEN
    assert all(witness[6]==0)
    assert attempts == 12


def test_continuous_area_only_uses_exact_scope():
    item = {"voxel":{"center_mm":[0,0,"1805/4"]},"tool":40,"task":"center"}
    assert pilot.prove_area(item)["lower_sr"] == "4*pi"
    item["task"] = "surface"
    assert pilot.prove_area(item)["lower_sr"] == "0"
    assert pilot.prove_area(item)["upper_sr"] == "4*pi"
    item["voxel"] = {"center_mm":[0,0,0]}
    assert pilot.prove_area(item)["upper_sr"] == "0"

def test_witness_readback_rejects_exact_outside_shoulder_cap():
    item = {"voxel":{"center_mm":["346.4101615138",0,-590]},"tool":0,"task":"center"}
    rays = ((Q(0),Q(0),Q(-1)),)
    with pytest.raises(ValueError,match="contradicts a numerical witness"):
        pilot._verify_heading_grades((item,rays,[False],[True]))
