from copy import deepcopy
from fractions import Fraction as Q

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5d.balanced import AXES,COAXIAL,SLOTS,TASK
from grashof_workspace.pointing_families.uru_02f5e import narrow,typical,typical_verify,typical_verify_grid


def physical(abc,stops):
    return {"family":"A","axes":list(AXES),"slots":list(SLOTS),"flange":COAXIAL,"task":TASK,
            "abc":list(map(str,abc)),"stops_deg":deepcopy(stops)}


def short_typical():
    return physical(("8/5","6/5","1/5"),[list(row) for row in typical.STOPS]+[[-360,360]])


def short_narrow():
    return physical(("8/5","6/5","1/5"),
                    [[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165],[-360,360]])


@pytest.mark.parametrize(("tip","grade"), [
    (("3","0","0"),("YES","NO")),
    (("300001/100000","0","0"),("NO","NO")),
    (("13/5","0","0"),("YES","YES")),
    (("0","0","13/5"),("YES","YES")),
    (("0","0","-13/5"),("YES","YES")),
    (("-10807165/10000000","0","0"),("NO","NO")),
    (("-10807167/10000000","0","0"),("YES","NO")),
    (("-11517540/10000000","0","0"),("YES","NO")),
    (("-11517542/10000000","0","0"),("NO","NO")),
])
def test_typical_closed_contacts_and_signed_rear(tip,grade):
    profile=short_typical()
    x,y,z=map(Q,tip)
    seen=typical_verify.read_point(profile,tip)
    assert seen==grade
    scaled=short_typical()
    scaled["abc"]=[str(Q(v)*Q(7,4)) for v in scaled["abc"]]
    assert typical_verify.read_point(scaled,(x*Q(7,4),y*Q(7,4),z*Q(7,4)))==grade


@pytest.mark.parametrize("mutation",["yaw","axis","length_order","roll","offset"])
def test_typical_does_not_inherit_unproved_scope(mutation):
    profile=short_typical()
    if mutation=="yaw":
        profile["stops_deg"][0][1]=171
    elif mutation=="axis":
        profile["axes"][5]="Y"
    elif mutation=="length_order":
        profile["abc"][:2]=reversed(profile["abc"][:2])
    elif mutation=="roll":
        profile["stops_deg"][5]=[20,60]
    else:
        profile["offset"]=[0,0,Q(1,10)]
    assert typical.describe(profile) is None
    assert typical_verify.read_point(profile,(2,0,0))==("OPEN","OPEN")


def test_resealed_typical_proof_cannot_move_between_tips_or_methods():
    profile=short_typical()
    tip=(-1,0,0)
    packet=typical_verify.receipt(profile,tip)
    forged={k:v for k,v in packet.items() if k!="sha256"}
    forged["full"]="YES"
    forged["sha256"]=digest(forged)
    assert not typical_verify.verify(profile,tip,forged)
    assert not typical_verify.verify(profile,(1,0,0),packet)


def test_typical_grid_keeps_signed_contact_receipts_aligned():
    profile=short_typical()
    d=10**7
    tips=np.array([[-10807165,0,0],[-10807167,0,0],[-11517540,0,0],[-11517542,0,0],
                   [26000000,0,0],[0,0,-26000000],[30000000,0,0]],dtype=np.int64)
    r,f=typical_verify_grid.read_grid(profile,tips,d)
    keys={"Y":"YES","N":"NO","O":"OPEN"}
    assert [(keys[chr(x)],keys[chr(y)]) for x,y in zip(r,f)]==[
        typical_verify.read_point(profile,tuple(Q(int(a),d) for a in tip)) for tip in tips]


def test_narrow_scope_disjoint_bands_and_verified_signed_disks():
    profile=short_narrow()
    support=narrow.search_axis(profile)
    assert support["necessary"]["existence"]=="UNRESOLVED"
    assert all(s["witness"]["full"]["grade"]=="YES" for s in support["sheets"])
    assert {s["witness"]["full"]["proof"]["geometry"]["sheet"] for s in support["sheets"]}=={-1,1}
    continuous=deepcopy(profile)
    continuous["stops_deg"][2]=[-175,175]
    assert narrow.necessary(continuous) is None


def test_narrow_empty_bound_binds_ordered_lengths_and_does_not_decide_reach():
    profile=short_narrow()
    profile["abc"]=["6/5","6/5","3/5"]
    receipt=narrow.necessary(profile)
    assert narrow.read_necessary(profile,None,receipt)
    assert receipt["existence"]=="EMPTY"
    assert "reach" not in receipt
    profile["abc"][1]="13/10"
    assert not narrow.read_necessary(profile,None,receipt)
