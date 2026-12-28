"""Physical elbow sign follows calibrated geometry and supported exact contacts."""
from copy import deepcopy
from math import pi

import pytest
from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.signed_view import project_elbow, verify_projection

PLUS_X = [1, 0, 0]
MAP_POLICY = {"cells": 768, "depth": 7, "mode": "map"}


def examples(receipt):
    return [w for w in [receipt["witness"], *receipt["alternatives"]] if w is not None]


def calibrated_fold():
    return Request.create(
        (2, 1, "1/4"), ("5/4", 0, 0), stops=[None, None, [172, 172], None, None],
        units="degrees", offsets=(0, 0, -8, 0, 0),
    )


@pytest.mark.parametrize("q,expected", [
    (calibrated_fold(), 12),
    (Request.create((2, 1, "1/4"), ("13/4", 0, 0),
                    stops=[None, None, [8, 8], None, None], units="degrees",
                    signs=(1, 1, -1, 1, 1), offsets=(0, 0, 8, 0, 0)), None),
])
def test_shared_pose_has_neutral_elbow(q, expected):
    packet = heading(q, PLUS_X)
    poses = examples(packet)
    assert verify_heading(q, PLUS_X, packet)
    assert poses and {w["elbow_sign"] for w in poses} == {0}
    assert len({w["witness_id"] for w in poses}) == len(poses)
    if expected is not None:
        assert len(poses) == expected


@pytest.mark.parametrize("branch", ["positive", "negative"])
def test_shared_lock_requires_an_empty_spans_array(branch):
    q = calibrated_fold()
    genuine = project_elbow(q, branch, MAP_POLICY)
    assert genuine["components"][0]["spans"] == []
    assert verify_projection(q, genuine, branch, MAP_POLICY)
    altered = deepcopy(genuine)
    altered["components"][0]["spans"] = None
    altered["sha256"] = digest({key: value for key, value in altered.items() if key != "sha256"})
    assert not verify_projection(q, altered, branch, MAP_POLICY)


def test_regular_witness_cannot_claim_inner_alignment():
    q = physical_input(dict(abc=[1, 1, "1/4"], p=[1, 0, 0],
                       stops=[[-15, 15], [-170, 170], [120, 160], [-165, 165], [-165, 165]]))
    packet = heading(q, PLUS_X)
    assert packet["witness"]["elbow_sign"] == 1
    assert verify_heading(q, PLUS_X, packet)
    packet["witness"].update(contact="exact-inner-alignment", elbow_sign=0)
    assert not verify_heading(q, PLUS_X, packet)


def test_regular_near_seam_witnesses_keep_both_signs():
    q = Request.create((2, 1, "1/4"), ("32499999999/10000000000", 0, 0),
                       stops=[None] * 5, units="degrees")
    packet = heading(q, PLUS_X)
    assert verify_heading(q, PLUS_X, packet)
    poses = examples(packet)
    assert {w["elbow_sign"] for w in poses} == {-1, 1}
    assert all(0 < abs(w["principal"][2]) < pi / 100 for w in poses)
