from copy import deepcopy
import math

import pytest

from grashof_workspace.pointing_families.uru_02f.request import (
    FIVE_STOP_DEGREES, FamilyCache, Request, explicit_yaw_fibers,
)


def test_exact_shell_semantics_keep_two_different_computations():
    exact = Request.create(("1.6","1.2","0.2"), ("0","0","0.2"))
    stored = Request.create((1.6,1.2,.2), (0,0,.2))
    assert exact.query.ideal_reachable
    assert not stored.query.ideal_reachable
    assert exact.identity != stored.identity
    assert Request.reopen(exact.as_dict()).identity == exact.identity


def test_disjoint_calibrated_profiles_and_cache_reopen():
    options = {"stops": [None,None,[[10,45],[150,180]],None,None],
               "signs":[1,1,-1,1,1],"offsets":[0,0,360,0,0]}
    q = Request.create((1,1,1),(2,0,0),**options)
    profile = q.profile.joints[2]
    assert profile.admits_literal(math.radians(330))
    assert not profile.admits_literal(math.radians(270))
    cache = FamilyCache.from_request(q)
    assert FamilyCache.reopen(cache.as_dict()).matches(q)
    wider=deepcopy(q.as_dict())
    wider["profile"]["domains"][2][0][1]={"arithmetic":"exact","value":"80"}
    with pytest.raises(ValueError,match="identity"):
        Request.reopen(wider)


def test_joint_endpoint_identity_and_yaw_fiber_inventory():
    l,h = math.radians(-135),math.radians(120)
    yaw, slabs = explicit_yaw_fibers(((l,h),),17)
    assert len(yaw)==17 and len(slabs)==16
    assert yaw[0]==l and yaw[-1]==h
    p=Request.create((1,1,1),(2,0,0),stops=FIVE_STOP_DEGREES)
    r=Request.create((1,1,1),(2,0,1),stops=FIVE_STOP_DEGREES)
    assert FamilyCache.from_request(p).matches(r)
    with pytest.raises(ValueError):
        Request.create((1,1,1),(2,0,0),stops=[None]*4)
