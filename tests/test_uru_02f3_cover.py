"""Closed sphere covers, resumable budgets and semantic tamper rejection."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import json

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f3.cover import CoverPolicy, cover, verify_cover
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full

CONFIG = Path(__file__).resolve().parents[1]/"configs/uru_02f3"


def physical(data, **override):
    return Request.create(tuple(data["abc"]),tuple(data["p"]),stops=override.pop("stops",data["stops"]),**override)


def reseal(proof):
    proof["sha256"] = digest({k:v for k,v in proof.items() if k != "sha256"})
    return proof


@pytest.fixture(scope="module")
def cases():
    positive = json.loads((CONFIG/"heldout-positive.json").read_bytes())
    rest = json.loads((CONFIG/"heldout.json").read_bytes())
    return positive,rest


@pytest.fixture(scope="module")
def positive_result(cases):
    q = physical(cases[0])
    proof = full_pointing(q,FullPolicy(192,5,use_family=False,use_obstructions=False))
    assert proof["method"] == "cube-cover"
    assert proof["status"] == "YES" and verify_full(q,proof)
    return q,proof["certificate"]


def test_general_rule_disabled_positive_unequal(positive_result):
    _, proof = positive_result
    assert proof["area"]["parameter_area"] == {"COVERED":"24","EXCLUDED":"0","OPEN":"0","UNVISITED":"0"}
    assert len(proof["faces"]) == 6
    assert any(row["branch"]["wrist_form"] == 2 for row in proof["leaves"])


def test_general_rule_disabled_incomplete(cases):
    q = physical(cases[1]["unequal-tight-bearing"])
    result = full_pointing(q,FullPolicy(192,5,use_family=False,use_obstructions=False))
    assert result["method"] == "cube-exclusion"
    assert result["status"] == "NO" and verify_full(q,result)
    blocked = heading(q,result["missing_ray"])
    legal = heading(q,(1,0,0))
    assert blocked["strict_status"] == "NO" and verify_heading(q,result["missing_ray"],blocked)
    assert legal["status"] == "YES" and legal["witness"] and verify_heading(q,(1,0,0),legal)
    assert any(row["state"] == "UNVISITED" for row in result["certificate"]["leaves"])


def test_budgets_resume_interrupt_and_closed_partition(cases):
    q = physical(cases[0])
    small = cover(q,CoverPolicy(24,2))
    medium = cover(q,CoverPolicy(64,4),previous=small)
    closed = cover(q,CoverPolicy(192,5),previous=medium)
    assert [r["status"] for r in (small,medium,closed)] == ["OPEN","OPEN","YES"]
    assert [r["reused"] for r in (small,medium,closed)] == [0,24,64]
    for proof in (small,medium,closed):
        assert verify_cover(q,proof)
        assert sum(Fraction(count) for count in proof["area"]["parameter_area"].values()) == 24
    clock = iter([False]*11+[True])
    interrupted = cover(q,CoverPolicy(192,5,mode="map"),interrupted=lambda:next(clock))
    assert interrupted["cutoff"]=="interrupted" and interrupted["visited"]==11
    assert interrupted["status"]=="OPEN" and verify_cover(q,interrupted)
    assert any(r["state"]=="UNVISITED" for r in interrupted["leaves"])


def test_closed_seam_omission_or_swapped_branch_rejected_even_resealed(positive_result):
    q, proof = positive_result
    removed = deepcopy(proof)
    index = next(i for i,r in enumerate(removed["leaves"]) if r["face"]==0 and set(r["path"]) <= {"0","1"})
    lost = removed["leaves"].pop(index)
    removed["checked"].remove(lost)
    removed["visited"] -= 1
    assert not verify_cover(q,reseal(removed))

    swapped = deepcopy(proof)
    tile = next(r for r in swapped["leaves"] if abs(r["branch"]["elbow_sign"])==1)
    tile["branch"]["elbow_sign"] *= -1
    next(r for r in swapped["checked"] if (r["face"],r["path"])==(tile["face"],tile["path"]))["branch"] = tile["branch"]
    assert not verify_cover(q,reseal(swapped))

    incomplete = deepcopy(proof)
    tile = next(r for r in incomplete["leaves"] if r["branch"]["wrist_form"]==2)
    tile["branch"].pop("wrist_form")
    next(r for r in incomplete["checked"] if (r["face"],r["path"])==(tile["face"],tile["path"]))["branch"] = tile["branch"]
    assert not verify_cover(q,reseal(incomplete))


def test_wrong_parent_calibration_or_stop_cannot_relabel_proof(cases,positive_result):
    _, proof = positive_result
    data = cases[0]
    wrong_target = {**data,"p":("9/2",0,0)}
    wrong_stops = ((142,146),*data["stops"][1:])
    edited = (physical(wrong_target),physical(data,stops=wrong_stops),
              physical(data,signs=(-1,1,1,1,1),offsets=(130,0,0,0,0)))
    for query in edited:
        assert not verify_cover(query,proof)
        forged = {**deepcopy(proof),"physical_id":query.identity}
        assert not verify_cover(query,reseal(forged))


def test_moved_excluded_ray_and_out_of_bounds_map_rejected(cases):
    q = physical(cases[1]["unequal-tight-bearing"])
    proof = cover(q,CoverPolicy(192,5,mode="map"))
    assert proof["status"]=="NO" and verify_cover(q,proof)
    assert len({r["state"] for r in proof["leaves"]}) > 1
    changed = {**deepcopy(proof),"missing_ray":["1","0","0"]}
    assert not verify_cover(q,reseal(changed))
    limit = deepcopy(proof)
    limit["policy"]["depth"] = 0
    assert not verify_cover(q,reseal(limit))
