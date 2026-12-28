"""Closed physical cuts and independently reopened readback regressions."""

from fractions import Fraction as Q
from itertools import product

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g4.fresh import clipped_controls
from grashof_workspace.pointing_families.uru_02g5 import boundary, boundary_reader, fidelity, geometry

LENGTHS = tuple(map(Q, ("8/5","6/5","1/5")))
ARM02 = make_profile(LENGTHS, CLASSES["typical90"])
TANGENCY_CASES = (
    ("0.98176930361464", 1),
    ("0.98176930361466", 2),
    ("0.98175", 1),
    ("0.99", 2),
)


@pytest.mark.parametrize("radius,count", TANGENCY_CASES)
@pytest.mark.parametrize("sy,sz", tuple(product((-1,1), repeat=2)))
def test_clipped_equatorial_roots_preserve_both_signed_reversed_sections(radius,count,sy,sz):
    x, z = -Q(radius), sz*Q(8,5)
    a,b = (x,0,z),(x,sy*Q(3,10),z)
    forward = fidelity.typed_cut(ARM02,a,b)
    reverse = fidelity.typed_cut(ARM02,b,a)
    assert forward["status"] == reverse["status"] == "ACCEPT"
    assert len(forward["intervals"]) == len(reverse["intervals"]) == count
    assert forward["contacts"] == reverse["contacts"] == []
    for (lo,hi),(rlo,rhi) in zip(fidelity.roots(forward), reversed(fidelity.roots(reverse)), strict=True):
        assert max(lo,1-rhi) <= min(hi,1-rlo)


@pytest.mark.parametrize("scale", (Q(1,1000),Q(1),Q(1000)))
def test_short_closed_chords_and_exact_contacts_survive_unit_scaling(scale):
    physical = make_profile(tuple(scale*p for p in LENGTHS), CLASSES["typical90"])
    for shift,positive in ((-Q(1,10**24), False), (Q(0), False), (Q(1,10**24), True)):
        x = (-1+shift)*scale
        p,q = (x,0,scale*Q(7,5)),(x,0,scale*Q(9,5))
        packet = fidelity.typed_cut(physical,p,q)
        assert packet["status"] == "ACCEPT"
        assert bool(packet["intervals"]) is positive
        if shift==0:
            assert packet["contacts"] == [{"parameter":["1/2","1/2"],"closed":True,
                                           "dimension":0,"features":["rear-cap"]}]
        else:
            assert not packet["contacts"]


def test_both_segment_orientations_clip_without_leaving_unit_parameter():
    p,q = (-1,Q(1,10**10),Q(8,5)),(-Q(4,5),Q(1,10**10),Q(19,10))
    f,r = (fidelity.typed_cut(ARM02,*segment) for segment in ((p,q),(q,p)))
    assert f["status"] == r["status"] == "ACCEPT"
    assert f["intervals"][0]["finish"] == ["1","1"]
    assert r["intervals"][0]["start"] == ["0","0"]
    assert 0 < Q(f["intervals"][0]["start"][0]) < Q(1,10**10)
    assert 1-Q(1,10**10) < Q(r["intervals"][0]["finish"][1]) < 1


def test_original_seam_problem_reopens_with_typed_probes():
    for sign in (-1,1):
        for p,q,probes,_ in clipped_controls(ARM02,sign):
            result = fidelity.typed_cut(ARM02,p,q)
            assert result["status"]=="ACCEPT"
            assert {t:fidelity.grade_at(ARM02,result,t) for t in probes}==probes


@pytest.mark.parametrize("mutation", ("outside", "same-brackets", "wide", "missing", "wrong-feature", "wrong-order",
                                     "point-instead-of-bracket", "negative-cell", "boolean-closure"))
def test_resealed_cut_mutations_rejected(mutation):
    x = -1+Q(1,10**24)
    p,q = (x,0,Q(7,5)),(x,0,Q(9,5))
    valid = fidelity.typed_cut(ARM02,p,q)
    changed = records.unseal(valid)
    row = changed["intervals"][0]
    if mutation=="outside":
        row["start"]=["-1/100","-1/100"]
    elif mutation=="same-brackets":
        row["finish"]=row["start"]
    elif mutation=="wide":
        row["start"]=["0",row["start"][1]]
    elif mutation=="missing":
        changed["intervals"]=[]
    elif mutation=="wrong-feature":
        row["start_features"]=["low-lateral"]
    elif mutation=="wrong-order":
        changed["finish"]=changed["start"]
    elif mutation=="point-instead-of-bracket":
        row["start"]=[row["start"][0]]*2
    elif mutation=="negative-cell":
        row["start"]=["1/5","1/5"]
    else:
        row["closed"]=1
    with pytest.raises(ValueError):
        boundary_reader.reopen(ARM02,records.sealed(changed))


def test_detached_physical_scope_cannot_reopen_a_serialized_cut():
    p,q = (-1,0,Q(7,5)),(-1,0,Q(9,5))
    packet = boundary.cut(ARM02,p,q)
    rescaled = make_profile(tuple(x*10 for x in LENGTHS), CLASSES["typical90"])
    with pytest.raises(ValueError, match="identity"):
        boundary_reader.reopen(rescaled,packet)
    with pytest.raises(ValueError, match="scope|calibrated"):
        boundary.cut(make_profile(LENGTHS, CLASSES["wide"]),p,q)


def test_symbolic_touch_and_off_plane_witnesses_have_separate_scopes():
    ev = geometry.controls(ARM02)
    touch = ev["equatorial_contact"]
    assert Q("0.9817693036146496712") < Q(touch["X"][0]) < Q(touch["X"][1]) < Q("0.9817693036146496713")
    assert not touch["isolated_contact"]
    assert touch["contact_dimension"]==0 and touch["legal_interval_dimension"]==1
    assert len(ev["signed_parameter_controls"])==12
    assert all(len(packet["intervals"])==2 for packet in ev["off_plane"])
    assert [r["claim"] for r in ev["direction_challenges"]]==["YES","NO","YES","NO"]
    assert geometry.controls(ARM02,saved=ev)==ev
