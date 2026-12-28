import copy
import json
import math
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f1.atlas import search_atlas
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import verify_site
from grashof_workspace.pointing_families.uru_02f1.endpoints import (
    LiftedRay,
    indexed_components,
    prepare_atlas,
    tangent_bracket,
)


def test_half_angle_bounds_and_turns():
    assert tangent_bracket(Q(-180), "degrees") == (-2, 0, 0)
    assert tangent_bracket(Q(180), "degrees") == (2, 0, 0)
    left = LiftedRay(-2, Q(0))
    right = LiftedRay(2, Q(0))
    assert left.unit == right.unit == (-1, 0)
    assert left.compare(right) == -1
    assert right.full_above(left) == 0
    under = LiftedRay(4, Q(-1, 10**12))
    over = LiftedRay(4, Q(1, 10**12))
    assert under.full_above(LiftedRay(0, Q(0))) == -1
    assert over.full_above(LiftedRay(0, Q(0))) == 1
    assert tangent_bracket(Q(math.pi), "radians")[1] < 0


def test_indexed_calibrated_components_retain_sides():
    p = Request.create((1, 1, 1), (0, 1, 0), stops=([(-30, 45), (120, 130)], None, 0, None, None),
                       signs=(-1, 1, 1, 1, 1), offsets=(15, 0, 0, 0, 0))
    pairs = indexed_components(p.physical_profile.record)[0]
    first, second = pairs
    assert first[0].component == 1 and first[0].authored_side == "upper"
    assert [r.scalar for r in first] == [-115, -105]
    assert [r.scalar for r in second] == [-30, 45]


def test_signed_pose_readback_without_search(monkeypatch):
    p = Request.create((1.5, .75, .75), (0., 0., 4/3))
    q = search_atlas(p)
    assert q["status"] == "YES"
    assert q["coverage"] == "OPEN" and q["strict_status"] == "OPEN"

    def fail(*args, **kwargs):
        raise AssertionError("search used during compact proof readback")

    monkeypatch.setattr("grashof_workspace.pointing_families.uru_02f1.atlas.search_atlas", fail)
    reopened = json.loads(json.dumps(q))
    assert verify_site(p, reopened)["witness_id"] == q["witness"]["witness_id"]
    for name, value in (("turns", [99]*5), ("heading", [0, 1, 0]), ("incident_assemblies", [2])):
        changed = copy.deepcopy(reopened)
        changed["witness"][name] = value
        with pytest.raises(ValueError, match="witness"):
            verify_site(p, changed)


def test_endpoint_cache_is_consumed_and_binds_inputs(monkeypatch):
    a = Request.create((1, 1, .25), (0., 0., 1.))
    b = Request.create((1, 1, .25), (0., 0., 1.2))
    cache = prepare_atlas(a)
    original = search_atlas(b)

    def fail(*args, **kwargs):
        raise AssertionError("endpoint builder used on warm route")

    monkeypatch.setattr("grashof_workspace.pointing_families.uru_02f1.atlas.prepare_atlas", fail)
    assert search_atlas(b, prepared=cache) == original
    with pytest.raises(ValueError, match="stale"):
        search_atlas(Request.create((1, 1, .3), (0, 0, 1.2)), prepared=cache)
