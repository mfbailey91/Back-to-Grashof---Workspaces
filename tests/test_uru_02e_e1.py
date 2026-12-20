"""Controls for exact selected poses and two-sided shoulder sweep joins."""

import math
from itertools import pairwise

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.arm import primary_lifts
from grashof_workspace.pointing_families.uru_ideal_atlas.atlas import trace_from_pose
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Lift, Query, validate_lift
from grashof_workspace.pointing_families.uru_ideal_atlas.motion import replay
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_connectivity import (
    classify_pitch_connectivity,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.pitch_sweep import _Sweep, pitch_sweep
from grashof_workspace.pointing_families.uru_ideal_atlas.wrist import (
    wrist_lifts,
    wrist_lifts_from_contact,
)


@pytest.mark.parametrize(("lengths", "target", "angles", "joint"), [
    ((1, 1, 1), (0, 0, "3.00000000001"), (0, -math.pi/2, 0, 0, 0), 1),
    ((1, 1, 1), ("2.41421356238", 0, 0), (0, 0, -math.pi/4, 0, math.pi/2), 4),
    ((1, 1, 0), ("2.00000000001", 0, 0), (0, 0, 0, 0, 0), 5),
])
def test_exact_exclusion_precedes_selected_start_shortcut(lengths, target, angles, joint):
    query = Query(lengths, target)
    seed = Lift(angles, "test", "near-boundary")
    assert validate_lift(query, seed) is not None
    assert trace_from_pose(query, joint, seed) is None


def test_excluded_wrist_pole_cannot_be_a_primary_source_event():
    query = Query((1, 1, 1), ("2.41421356238", 0, 0))
    choices = primary_lifts(query, 0., -math.pi/4, wrist_yaw=math.pi/2, wrist_pitch=math.pi/2)
    assert all(4 not in p.free for p in choices)


def test_exact_zero_offset_contact_retains_both_wrist_angles():
    query = Query((1, 1, 0), (0, 0, 0))
    w, v = 1.4 + math.tau, -2.7
    seed = wrist_lifts(query, w, v)[0]
    assert seed.wrist_contact is not None
    restored = wrist_lifts_from_contact(query, w, v, seed.wrist_contact)
    assert restored and restored[0].angles[3:] == (w, v)
    assert {4, 5}.issubset(restored[0].free)
    assert validate_lift(query, restored[0]) is not None


def test_independent_formulas_match_at_transverse_join():
    query = Query((5, 5, 6), (4, 0, 5))
    sweep = _Sweep(query, classify_pitch_connectivity(query))
    for previous, following in pairwise(sweep.legs):
        before = sweep._pose(previous.t1, previous.w1, previous, 1.)
        after = sweep._pose(following.t0, following.w0, following, 0.)
        assert max(abs(math.remainder(a-b, math.tau)) for a, b in zip(before, after, strict=True)) <= 1e-10


def test_extreme_near_zero_projection_reports_verified_or_scoped_open():
    for height in ("1.0000000000001", "1.00000000000000000001"):
        query = Query((1, 2, 1), (1, 0, height))
        assert classify_pitch_connectivity(query).category == "sweep-only"
        try:
            path = pitch_sweep(query)
        except ArithmeticError as problem:
            assert not isinstance(problem, ZeroDivisionError)
            assert "precision" in str(problem)
            continue
        assert path is not None
        joints = [path.at(t)[1] for t in (math.nextafter(4., 0.), 4., math.nextafter(4., math.inf))]
        assert min(b-a for a, b in pairwise(joints)) >= -1e-10
        receipt = replay(query, path, 360, check_rank=False)
        assert receipt["status"] == "VERIFIED"
        assert receipt["joins"]



def test_transverse_zero_ground_contact_keeps_generating_wrist_family():
    query = Query((1, ".25", 1), (".5", 0, 0))
    q3 = next(row.angles[2] for row in wrist_lifts(query,-math.atan2(4,3),math.atan2(math.sqrt(39),5))
              if 2 in row.free)
    source = next(row for row in primary_lifts(query,math.pi/2,q3,shoulder=0.)
                  if row.wrist_contact is not None and row.angles[3]<0)
    assert source.wrist_contact is not None
    assert source.wrist_contact.rule == "zero projected ground"
    assert source.wrist_contact.x == ("1/6","0","0")
    recovered = wrist_lifts_from_contact(query,*source.angles[3:],source.wrist_contact)
    assert recovered and 2 in recovered[0].free
    assert abs(math.remainder(recovered[0].angles[2]-source.angles[2],math.tau))<=1e-12
