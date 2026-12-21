from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I
from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile
from grashof_workspace.pointing_families.uru_02f5f import point,scope,verify_point


def query(lengths,tip):
    catalog=scope.Catalog(scope.LOCKED_IDS,"test-physical-catalog")
    return scope.request(make_profile(lengths,CLASSES["narrow"]),tip,registry=catalog)


def seal(value):
    body={key:item for key,item in value.items() if key!="sha256"}
    return {**body,"sha256":digest(body)}


def test_exact_open_contacts_stay_legal_when_the_other_bands_miss():
    shoulder=I.point(Q(1,2))
    mixed={"L":["1","1"],"U":["3","3"]}
    for z in map(Q,("-3","-1","-1/2","1/2","1","3")):
        grade,_,relations=verify_point.reopened_union(z,mixed,shoulder)
        assert grade=="YES" and all(v=="OUTSIDE" for v in relations.values())


def test_one_contact_does_not_remove_strict_membership_in_another():
    shoulder=I.point(Q(1,2))
    mixed={"L":["-1","-1"],"U":["3","3"]}
    grade,reason,relations=verify_point.reopened_union(Q(-1),mixed,shoulder)
    assert grade=="NO" and reason=="reflected-mixed"
    assert relations["mixed"]=="OUTSIDE" and relations["reflected-mixed"]=="INSIDE"


def test_ambiguous_band_contact_stays_open():
    mixed={"L":["1","11/10"],"U":["2","21/10"]}
    assert verify_point.reopened_union(Q(21,20),mixed,I.point(0))[0]=="OPEN"
    assert verify_point.reopened_union(Q(-41,20),mixed,I.point(0))[0]=="OPEN"
    assert verify_point.reopened_union(Q(3,2),None,I.point(0))[0]=="OPEN"


@pytest.mark.parametrize("mutation",[
    "omit-mixed","omit-reflected","omit-shoulders","foreign-radius","forged-budget",
    "optimistic-domain-margin","unbound-height","copied-tip","invented-grade",
])
def test_full_point_independent_reader_rejects_resealed_terms(mutation):
    q=query(scope.CORRECTED,("-0.9948356",0,"0.8325621"))
    packet=point.classify(q)
    assert packet["grade"]=="YES" and verify_point.verify(q,packet)
    altered=deepcopy(packet)
    terms=altered["proof"]
    if mutation=="omit-mixed":
        terms["edges"]=None
    elif mutation=="omit-reflected":
        del terms["failure_bands"]["reflected-mixed"]
    elif mutation=="omit-shoulders":
        terms["shoulders"]=None
    elif mutation=="foreign-radius":
        shifted=sum(v*v for v in q.tip)+Q(1,10**4)
        terms["edges"]["radius_squared"]=[str(shifted),str(shifted)]
        terms["edges"]=seal(terms["edges"])
    elif mutation=="forged-budget":
        terms["edges"]["leaf_budget"]=packet["policy"]["edge_budget"]+1
        terms["edges"]=seal(terms["edges"])
    elif mutation=="optimistic-domain-margin":
        key=next(iter(terms["domain"]["proof"]["margins"]))
        terms["domain"]["proof"]["margins"][key]=["10","11"]
        terms["domain"]=seal(terms["domain"])
    elif mutation=="unbound-height":
        terms["edges"]["height_priority"]="0"
        terms["edges"]=seal(terms["edges"])
    elif mutation=="copied-tip":
        other=query(scope.CORRECTED,("-0.9948356",0,"-0.8325621"))
        assert not verify_point.verify(other,altered)
        return
    else:
        altered["grade"]="NO"
    assert not verify_point.verify(q,seal(altered))


@pytest.mark.parametrize("lengths", [scope.LENGTHS[0],scope.LENGTHS[2]])
def test_exact_zero_width_shoulder_union_on_both_signed_sheets(lengths):
    for sign in (-1,1):
        q=query(lengths,(sign,0,0))
        packet=point.classify(q)
        assert packet["grade"]=="YES" and verify_point.verify(q,packet)
        if sign<0:
            assert packet["proof"]["shoulders"]["height"]==["0","0"]
            assert packet["proof"]["failure_bands"]["double-shoulder"]=="OUTSIDE"


def test_spatial_reader_preserves_low_budget_open_without_fake_coverage():
    q=query(scope.CORRECTED,("-0.9948356",0,"0.8325621"))
    policy={**verify_point.POLICY,"edge_budget":4}
    packet=point.classify(q,policy=policy)
    assert packet["grade"]=="OPEN" and verify_point.verify(q,packet,policy=policy)
    forged=seal({**packet,"grade":"YES"})
    assert not verify_point.verify(q,forged,policy=policy)
