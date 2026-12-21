from copy import deepcopy
from fractions import Fraction as Q
from itertools import product

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile
from grashof_workspace.pointing_families.uru_02f5h import transfer
from grashof_workspace.pointing_families.uru_02g_atlas import run_state


def profile(abc=(Q("8/5"),Q("6/5"),Q("1/5"))):
    return make_profile(abc,CLASSES["narrow"])


def test_exact_similarity_requires_every_dimension_and_stops():
    original=profile()
    scaled=profile(tuple(v*Q(7,5) for v in transfer.lengths(original)))
    assert transfer.law(scaled,original)==("exact-similarity",Q(7,5))
    scaled["stops_deg"][5]=[-180,360]
    assert transfer.law(scaled,original)==("ordered-geometry-or-stop-guard",None)


def test_link_reversal_and_fixed_sum_do_not_transfer():
    original=profile()
    a,b,c=transfer.lengths(original)
    for x,y in ((b,a),(a+Q(1,1000),b-Q(1,1000))):
        assert transfer.law(profile((x,y,c)),original)[1] is None


def test_asymmetric_transfer_requires_positive_sheet_shoulder_containment():
    original=profile()
    shifted=deepcopy(original)
    shifted["stops_deg"][1]=[-172,168]
    assert transfer.law(shifted,original)[0]=="positive-sheet-shoulder-containment"
    shifted["stops_deg"][1]=[-155,168]
    assert transfer.law(shifted,original)[1] is None


def test_challenge_bracket_sides_cross_all_three_coordinate_signs():
    drawn=transfer.draw({"02":profile()})["02"]
    rows={(tuple(r["signs"]),r["side"],r["kind"]) for r in drawn}
    assert rows==set(product(product((-1,1),repeat=3),(-1,1),("yaw","outer","inner","interior")))
    assert len({tuple(r["tip"]) for r in drawn})==len(rows)==64


def test_ledger_cannot_reuse_a_stage_after_a_member_is_changed(tmp_path):
    path=tmp_path/"00"
    path.mkdir()
    (path/"proof.json").write_text("{}")
    record=run_state.seal({"stage":"00","files":run_state.inventory(path)})
    run_state.write(path/"stage.json",record)
    assert run_state.stage_record(path)==record
    (path/"proof.json").write_text('{"promoted":true}')
    with pytest.raises(ValueError,match="inventory differs"):
        run_state.stage_record(path)
