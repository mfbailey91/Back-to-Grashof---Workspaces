"""Independent long-elbow scope and proof rejection regressions."""
from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5a.geometry import seal
from grashof_workspace.pointing_families.uru_02f5b import long_band, long_band_verify
from uru_02f5b_long_band import audit_outside, endpoint_checks, near_symbolic_tip


STOPS = [[-15,15],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]
CELL = {"id":"mirrored","share":["1/3","2/3"],"finger":["1/5","1/4"],"total":"2","stops":STOPS}


def raw(finger="1187/5000", scale=Q(1), reverse=False):
    a,b = (Q(4,3),Q(2,3)) if reverse else (Q(2,3),Q(4,3))
    return {"abc":[str(a*scale),str(b*scale),str(Q(finger)*scale)],"p":[0,0,0],"stops":deepcopy(STOPS)}


@pytest.mark.parametrize("scale",[Q(7,10),Q(1),Q(5,3)])
@pytest.mark.parametrize("reverse",[False,True])
def test_implication_preserves_exact_scale_and_order(scale,reverse):
    for finger,wanted in (("1187/5000","NONEMPTY"),("19/80","EMPTY")):
        q = physical_input(raw(finger,scale,reverse))
        proof = long_band.profile(q)
        assert proof["status"]==wanted
        assert long_band_verify.verify_profile(q,proof)
        assert not long_band_verify.verify_profile(physical_input(raw(finger,scale,not reverse)),proof)


def test_witness_checks_high_elbow_and_the_earlier_absolute_cosine_guard():
    view = raw(reverse=True)
    tip = near_symbolic_tip(view)
    check = endpoint_checks(view,tip)
    assert Q(check["elbow_beyond_171_degrees_squared_margin"][0]) > 0
    assert check["older_absolute_cosine_test_inconclusive"]
    view["p"] = list(tip)
    q = physical_input(view)
    proof = heading(q,(1,0,0))
    assert proof["strict_status"] == "YES" and verify_heading(q,(1,0,0),proof)


@pytest.mark.parametrize("change",["tilt","sign","pole","both-elbows","both-wrists"])
def test_resealing_does_not_restore_removed_hypotheses(change):
    q = physical_input(raw())
    proof = deepcopy(long_band.profile(q))
    proof.pop("sha256")
    if change in ("tilt","sign"):
        del proof["guard_margins"][{"tilt":"tilt_bound_above_170","sign":"positive_projection_above_150"}[change]]
    else:
        del proof["construction"][{"pole":"wrist_pole","both-elbows":"elbows","both-wrists":"wrist_forms"}[change]]
    assert not long_band_verify.verify_profile(q,seal(proof))


def test_calibrated_turn_allowed_but_easy_stop_substitution_rejected():
    row = raw()
    row["stops"][4] = [195,525]
    q = physical_input(row)
    proof = long_band.profile(q)
    assert long_band_verify.verify_profile(q,proof)
    assert not long_band_verify.verify_profile(physical_input(raw()),proof)
    row["stops"][4] = [196,525]
    assert long_band.profile(physical_input(row)) is None


def test_outside_yaw_band_does_not_gain_yaw_only_sufficiency():
    view = raw("49/200")
    view["stops"][0] = [-16,16]
    q = physical_input(view)
    assert long_band.profile(q) is None
    directed = audit_outside(view)
    assert Q(directed["yaw_unsquared"][0]) > 0 > Q(directed["shell_unsquared"][1])
    assert not long_band_verify.verify_profile(q,long_band.profile(physical_input(raw())))


def test_cut_has_disjoint_mirror_branches_and_unresolved_strips():
    proof = long_band.cut(CELL,"9/40")
    assert long_band_verify.verify_cut(CELL,proof)
    left,right = proof["included_closed_share"]
    assert Q(left[0])==Q(1,3) and Q(right[1])==Q(2,3)
    assert Q(left[1])<Q(1,2)<Q(right[0])
    assert Q(left[1])+Q(right[0])==1
    for (a,b),(lo,hi) in zip(proof["included_closed_share"],proof["possible_closed_share"],strict=True):
        assert 0 <= Q(a)-Q(lo) < Q(1,10**6)
        assert 0 <= Q(hi)-Q(b) < Q(1,10**6)
    forged=deepcopy(proof)
    forged.pop("sha256")
    forged["included_closed_share"].pop()
    assert not long_band_verify.verify_cut(CELL,seal(forged))


def test_invalid_cut_declines_asymmetric_or_single_elbow_domains():
    cell = deepcopy(CELL)
    for joint,v in [(2,[[120,175]]),(3,[0,180]),(4,[0,180])]:
        cell["stops"] = deepcopy(STOPS)
        cell["stops"][joint] = v
        assert long_band.cut(cell,"9/40") is None


def test_historical_narrow_cut_rejects_endpoint_only_rule_and_preserves_mirror():
    from grashof_workspace.pointing_families.uru_02f5a import boundary, independent
    stops = [[-13,13],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]
    intervals = []
    for shares in (["1/3","4/9"],["5/9","2/3"]):
        cell={"id":"historical","total":"2","share":shares,"finger":["1/5","1/4"],"stops":stops}
        proof=boundary.cut(cell,"31/125")
        assert independent.verify_cut(cell,proof)
        ((a,b),)=proof["included_closed_share"]
        ((lo,hi),)=proof["possible_closed_share"]
        assert Q(shares[0]) < Q(lo) <= Q(a) < Q(b) <= Q(hi) < Q(shares[1])
        assert max(Q(a)-Q(lo),Q(hi)-Q(b)) < Q(1,10**6)
        absent=boundary.cut(cell,"249/1000")
        assert absent["status"]=="EMPTY" and independent.verify_cut(cell,absent)
        intervals.append((Q(a),Q(b)))
    assert intervals[0][0]+intervals[1][1]==intervals[0][1]+intervals[1][0]==1
