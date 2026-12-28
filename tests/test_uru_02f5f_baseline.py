from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5f import baseline, shoulders, verify_shoulders


def test_outward_ray_preserves_arbitrary_exact_ratios():
    tip=(Q(1,7),Q(-2,13),Q(7,11))
    ray=baseline.outward(tip)
    assert all(Q(n)/part==Q(ray[0])/tip[0] for n,part in zip(ray,tip,strict=True))
    assert ray[0]>0 and ray[1]<0


def test_old_illegal_policy_is_rejected_before_a_disk_call(monkeypatch):
    calls=[]
    monkeypatch.setattr(baseline.disk,"produce",lambda *a,**kw:calls.append((a,kw)))
    with pytest.raises(ValueError,match="policy"):
        baseline.disk_fallback(object(),((12000,24),(120000,30)))
    assert not calls


def test_open_first_attempt_reaches_corrected_retry(monkeypatch):
    calls=[]
    def run(q,*,budget,depth):
        calls.append((budget,depth))
        return {"strict_status":"OPEN" if len(calls)==1 else "YES"}
    monkeypatch.setattr(baseline.disk,"produce",run)
    monkeypatch.setattr(baseline.verify_disk,"verify",lambda q,p:True)
    assert baseline.disk_fallback(object())[-1]["packet"]["strict_status"]=="YES"
    assert calls==[(12000,24),(120000,28)]


@pytest.mark.parametrize(("r","mode"),[("1.216334","stationary"),("1.221","stationary"),("1.22206","stationary"),
                                          ("1.22208","upper"),("1.23","upper"),("1.233791","past-transition")])
def test_original_objective_covers_the_closed_form(r,mode):
    proof=shoulders.propose_query(shoulders.ARM_06,Q(r)**2)
    independent,value=verify_shoulders.shoulder_bound(shoulders.ARM_06,Q(r)**2)
    assert proof["case"]==independent==mode
    lo,hi=map(Q,proof["height"])
    assert value.lo<=hi and value.hi>=lo
    if mode!="past-transition":
        cover=verify_shoulders.audit_original_interval(Q(r)**2,6)
        assert cover.lo<=value.hi and cover.hi>=value.lo
