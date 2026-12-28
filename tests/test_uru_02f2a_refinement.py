"""A4 position rescue and semantic readback of genuinely replayed child proofs."""
import json
from copy import deepcopy
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.solver import decide
from grashof_workspace.pointing_families.uru_02f1.verify import reopen, verify_pose
from grashof_workspace.pointing_families.uru_02f2.engine import Grid
from grashof_workspace.pointing_families.uru_02f2.fallback import POLICY, reopen_fallback, search

ROOT = Path(__file__).resolve().parents[1]
INPUTS = json.loads((ROOT / "configs/uru_02f2a/position_regressions.json").read_text())
REGISTRATIONS = json.loads((ROOT / "configs/uru_02f2/grids.json").read_text())
PREVIOUS_IDS = {
    "12672": "0c218d82d32d130465aa20ebfeaf4a7e9518e63c07ca42049378ddb7d2ebd34b",
    "12834": "8db698579d17af6da4728e95855a2fd7be86b06db152dcc5b2a03a84e32dca47",
    "disconnected": "95e5e57e2520c8beea2620b8ed498527728b20f63075f45d1ba5e8691d5afcaa",
}


def raw(row):
    return decide(physical_input(row), policy=POLICY, authored=row)


@pytest.fixture(scope="module", params=["12672", "12834"])
def shoulder(request):
    name = request.param
    authored = Grid.create(REGISTRATIONS["09-edited-27"]).point(int(name))
    assert authored == INPUTS[name]
    query = physical_input(authored)
    assert query.identity == PREVIOUS_IDS[name]
    prior = raw(authored)
    assert reopen(prior)["status"] == "OPEN"
    return query, prior, search(query, prior, raw)


def reseal(proof):
    proof["sha256"] = digest({k: v for k, v in proof.items() if k != "sha256"})


def test_fine_covers_all_closed_q1_children(shoulder):
    query, prior, proof = shoulder
    children = proof["subdivisions"][0]["children"]
    assert [entry["request"]["authored"]["stops"][0] for entry in children] == [
        ("-60", "-30"), ("-30", "0"), ("0", "30"), ("30", "60"),
    ]
    assert all(reopen(entry)["strict_status"] == "NO" for entry in children)
    assert reopen_fallback(query, prior, proof)["strict_status"] == "NO"
    assert (proof["calls"], proof["nodes"], proof["max_depth"], proof["clipped"]) == (4, 5, 1, False)


def test_coarse_and_budget_both_remain_open(shoulder):
    query, prior, _ = shoulder
    coarse = search(query, prior, raw, pieces=2)
    assert len(coarse["subdivisions"][0]["children"]) == 2
    assert sorted(reopen(c)["strict_status"] for c in coarse["subdivisions"][0]["children"]) == ["NO", "OPEN"]
    assert reopen_fallback(query, prior, coarse)["status"] == "OPEN"
    clipped = search(query, prior, raw, max_calls=1)
    assert clipped["clipped"] and clipped["calls"] == 1 and clipped["nodes"] == 2
    assert reopen_fallback(query, prior, clipped)["status"] == "OPEN"


@pytest.mark.parametrize("change", ["seam", "other-joint", "duplicate", "other-parent"])
def test_resealed_corruption_cannot_certify_cover(shoulder, change):
    query, prior, proof = shoulder
    altered = deepcopy(proof)
    children = altered["subdivisions"][0]["children"]
    if change == "duplicate":
        children[1] = deepcopy(children[0])
    elif change == "other-parent":
        altered["parent_id"] = "f" * 64
    else:
        input_row = deepcopy(children[0]["request"]["authored"])
        if change == "seam":
            input_row["stops"][0] = ["-60", "-31"]
        else:
            input_row["stops"][1] = ["-135", "121"]
        children[0] = raw(input_row)
    reseal(altered)
    with pytest.raises(ValueError):
        reopen_fallback(query, prior, altered)


def test_detached_calibrated_components_recover_parent_pose():
    authored = INPUTS["disconnected"]
    query = physical_input(authored)
    assert query.identity == PREVIOUS_IDS["disconnected"]
    assert query.physical_profile.record["signs"] == [-1, 1, 1, -1, 1]
    prior = raw(authored)
    assert reopen(prior)["status"] == "OPEN"
    proof = search(query, prior, raw)
    assert proof["calls"] == 27
    assert all(reopen(r)["strict_status"] == "NO" for r in proof["products"][:-1])
    restored = reopen_fallback(query, prior, proof)
    assert (restored["status"], restored["strict_status"]) == ("YES", "OPEN")
    pose = restored["witness"]
    verify_pose(query, pose)
    assert pose["components"] == [1, 1, 0, 1, 0]
    assert pose["witness_id"] != reopen(proof["products"][-1])["witness"]["witness_id"]


def test_witnessed_open_grade_never_dispatches_refinement():
    authored = {"abc": [1, 1, .25], "p": [0, .5, 1],
                "stops": [[-60, 60], [-135, 120], [15, 145], [-90, 90], [-165, 165]]}
    prior = raw(authored)
    grade = reopen(prior)
    assert grade["status"] == "YES" and grade["witness"]
    assert search(physical_input(authored), prior, lambda _: pytest.fail("unexpected child call")) is None
