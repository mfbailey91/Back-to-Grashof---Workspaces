from fractions import Fraction

import numpy as np
import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Profile
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5c.reach import candidate_codes, fallback
from grashof_workspace.pointing_families.uru_02f5c.verify_reach import read_codes, read_fallback, recover_angles
from uru_02f5b_spatial import physical

LONG = [[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]
SHORT = [[-13,13],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]


def solve(lengths, profile, points, denominator):
    prepared = np.array(points,dtype=np.int64)
    codes = candidate_codes(lengths,profile,prepared,denominator)
    readback = read_codes(lengths,profile,prepared,denominator,codes)
    return prepared, codes, readback.tobytes().decode("ascii")


@pytest.mark.parametrize("xyz",[(89,0,4),(-89,0,4),(-89,0,-4)])
@pytest.mark.parametrize("lengths",[("2/3","4/3","1/5"),("4/3","2/3","1/5")])
def test_circle_has_same_tip_original_fk(lengths, xyz):
    lengths = tuple(map(Fraction,lengths))
    profile = Profile.create(LONG)
    targets, codes, grades = solve(lengths,profile,[xyz],100)
    assert grades=="Y"
    angles = recover_angles(lengths,profile,targets,100,int(codes[0]))[0]
    assert np.max(np.abs(fk("A",tuple(map(float,lengths)),angles).position-targets[0]/100))<2e-13
    assert all(any(low-1e-10 <= angle <= high+1e-10 for low,high in axes)
               for angle, axes in zip(np.rad2deg(angles),profile.source_degrees,strict=True))


def test_outer_tangent_is_never_rejected_by_non_strict_distance():
    lengths = (Fraction(1),Fraction(1),Fraction(1,4))
    profile = Profile.create(LONG)
    raw = {"abc":["1","1","1/4"],"p":["5/4","0","0"],"stops":LONG}
    p, codes, grades = solve(lengths,profile,[(12499,0,0),(12500,0,0),(12501,0,0)],10000)
    assert grades[0]=="Y" and grades[1]!="N" and grades[2]=="N"
    with pytest.raises(ValueError,match="position certificate did not reopen"):
        read_codes(lengths,profile,p[1:2],10000,np.asarray([1],dtype=np.uint16))
    q = physical(raw)
    proof = heading(q, [1,0,0])
    assert proof["strict_status"]=="OPEN" and verify_heading(q,[1,0,0],proof)
    # The exact symmetric ±60-degree links each contribute cos(60°)=1/2,
    # cancel their two vertical components, and leave the finger axial.
    angles = np.deg2rad([0,-60,120,0,-60])
    pose = fk("A", (1,1,.25), angles)
    assert list(pose.position)==pytest.approx([1.25,0,0])


def test_nearest_plane_and_shoulder_exclude_independently():
    lengths = tuple(map(Fraction,("16/9","2/9","1/25")))
    profile = Profile.create(SHORT)
    _, codes, grades = solve(lengths,profile,[(-175,0,0),(0,100,0),(0,0,0)],100)
    assert grades=="NNN"
    assert codes[0]==2 and all(codes[1:]==1)


def test_rescale_and_contact_on_yaw_axis():
    lengths = tuple(map(Fraction,("2/3","4/3","1/5")))
    profile = Profile.create(LONG)
    _, _, grades = solve(lengths,profile,[(-89,0,4),(0,0,100),(0,100,0)],100)
    assert grades=="YYN"
    _, _, larger = solve(tuple(a*12 for a in lengths),profile,[(-1068,0,48),(0,0,1200),(0,1200,0)],100)
    assert larger==grades


def test_foreign_or_asymmetric_registration_cannot_reuse_center_pose():
    lengths = tuple(map(Fraction,("4/3","2/3","1/5")))
    profile = Profile.create(LONG)
    _, codes, grades=solve(lengths,profile,[(-89,0,4)],100)
    assert grades=="Y"
    with pytest.raises(ValueError,match="position certificate did not reopen"):
        read_codes(lengths,profile,np.asarray([[0,320,0]],dtype=np.int64),100,codes)
    altered = Profile.create([*LONG[:4],[-164,165]])
    _, abstained, outcome = solve(lengths,altered,[(-89,0,4)],100)
    assert outcome=="O" and abstained[0]==0
    with pytest.raises(ValueError,match="outside its scope"):
        read_codes(lengths,altered,np.asarray([[-89,0,4]],dtype=np.int64),100,codes)


def test_exact_fallback_heading_binding():
    raw = {"abc":["4/3","2/3","1/5"],"p":["-89/100","0","1/25"],"stops":LONG}
    q = physical(raw)
    grade, packet = fallback(q,raw)
    assert grade=="Y" and packet["ray"]==[0,0,1]
    assert read_fallback(q,raw,packet)=="Y"
    changed = {**raw,"p":["-88/100","0","1/25"]}
    with pytest.raises(ValueError,match="fallback does not establish"):
        read_fallback(physical(changed),changed,packet)
