"""Closed disk topology, calibrated scope and simultaneous shoulder/wrist tests."""
from copy import deepcopy
from fractions import Fraction as F
from math import isclose, radians, sqrt

import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5c.disk import disk_coordinates, disk_margins, produce
from grashof_workspace.pointing_families.uru_02f5c.verify_disk import verify


STOPS = [[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]


def request(x=F(-89,100), y=0, z=F(1,25), *, reverse=False, scale=1, stops=None, **calibration):
    a, b = (F(4,3),F(2,3)) if reverse else (F(2,3),F(4,3))
    return Request.create((a*scale,b*scale,F(1,5)*scale),(x*scale,y*scale,z*scale),
                          stops=STOPS if stops is None else stops,**calibration)


def reseal(packet):
    clean = {name:value for name,value in packet.items() if name != "sha256"}
    return {**clean,"sha256":digest(clean)}


@pytest.mark.parametrize("x", (F(-89,100), F(89,100)))
@pytest.mark.parametrize("z", (F(-1,25), F(1,25)))
def test_proves_both_original_sheets(x, z):
    q=request(x=x,z=z)
    packet=produce(q)
    assert packet["strict_status"]=="YES"
    assert packet["geometry"]["sheet"]==(1 if x > 0 else -1)
    assert verify(q,packet)
    assert packet["visited"]==len(packet["tree"])


@pytest.mark.parametrize("reflection", (F(-89,100),F(89,100)))
def test_reversed_links_keep_the_sheet_distinction(reflection):
    q = request(x=reflection,reverse=True)
    packet = produce(q)
    assert packet["strict_status"] == ("YES" if reflection > 0 else "OPEN")
    assert verify(q,packet)
    if reflection < 0:
        assert packet["outcome"]=="INCOMPLETE"
        assert any(u["margins"] and both_branches(u) for u in packet["unresolved"])


def both_branches(rectangle):
    return set(rectangle["margins"]) == {"1","-1"}


@pytest.mark.parametrize("scale", (F(1,10),F(11,7),F(300)))
def test_rescaling_changes_physical_identity_only(scale):
    q = request(scale=scale)
    ordinary = produce(request())
    packet = produce(q)
    assert packet["tree"]==ordinary["tree"]
    assert packet["physical_id"]!=ordinary["physical_id"]
    assert packet["geometry"]["scale"]==str(2*scale)
    assert verify(q,packet)


@pytest.mark.parametrize("xyz", ((F(1,4),0,0),(F(-1,4),0,0),
                                 (F(3,8),0,0),(F(-3,8),0,0)))
def test_closed_yaw_and_shell_contacts_on_both_sheets(xyz):
    # The exact yaw contact follows sin(30°)=1/2. The shell upper
    # radius follows a=b=1/2 and cos(120°)=-1/2.
    stops = [[-30,30],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]
    q = Request.create((F(1,2),F(1,2),F(1,8)),xyz,stops=stops)
    packet = produce(q)
    assert packet["guards"] == {"wedge":True,"nonzero_horizontal":True,"inner_elbow":True,"outer_elbow":True}
    assert verify(q,packet)
    direction = (1 if xyz[0] < 0 else -1,0,0)
    selected = heading(q,direction)
    assert verify_heading(q,direction,selected)
    if abs(xyz[0]) == F(1,4):
        assert selected["strict_status"] == "YES"
    else:
        # The inherited bounded inverse remains OPEN on this 120° contact.
        # The signed exact pose follows from cos(60°)=1/2 and opposite
        # upper/forearm sine terms. Reopen it numerically through the real FK.
        assert selected["strict_status"] == "OPEN"
        q2 = -60 if xyz[0] > 0 else 120
        q_degrees = (0,q2,120,0,120)
        pose = fk("A",(0.5,0.5,0.125),tuple(map(radians,q_degrees)))
        assert pose.position == pytest.approx(tuple(map(float,xyz)), abs=5e-15)
        assert pose.direction == pytest.approx(direction, abs=5e-15)
        assert packet["strict_status"] == "YES"


@pytest.mark.parametrize("coordinate", ((-1,0), (1,0), (0,-1), (0,1), (F(1,5),F(-1,3))))
@pytest.mark.parametrize("sign", (-1, 1))
def test_disk_inverse_map_and_lateral_symmetry(coordinate, sign):
    q = request(x=sign*F(9,10))
    A,B = map(float,coordinate)
    reference = disk_margins(q,A,B)
    assert reference is not None
    for side in (-1,1):
        d = disk_coordinates(q,A,B,side)
        assert d and isclose(sqrt(sum(v*v for v in d)),1,abs_tol=2e-15)
        primitive = tuple(round(v*10**10) for v in d)
        selected = heading(q,primitive)
        assert selected["strict_status"] == "YES" and verify_heading(q,primitive,selected)


@pytest.mark.parametrize("key,vary", (("offsets",(0,1,0,0,0)),("signs",(1,-1,1,1,1))))
def test_nondefault_calibration_abstains(key,vary):
    q = request(**{key:vary})
    packet = produce(q)
    assert packet["outcome"]=="UNSUPPORTED"
    assert verify(q,packet)


@pytest.mark.parametrize("index,modified", (
    (0,[347,373]), (2,[[-175,-160],[-155,-120],[120,175]]),
    (3,[-164,165]), (4,[-164,164]),
))
def test_lifts_asymmetry_and_extra_elbow_components_abstain(index,modified):
    stops = deepcopy(STOPS)
    stops[index] = modified
    q = request(stops=stops)
    packet = produce(q)
    assert packet["strict_status"]=="OPEN" and packet["outcome"]=="UNSUPPORTED"
    assert verify(q,packet)


def test_budget_and_incomplete_receipt_never_decide():
    q = request(reverse=True,x=F(89,100))
    packet = produce(q,budget=4,depth=3)
    assert packet["strict_status"]=="OPEN" and packet["unresolved"]
    assert verify(q,packet)
    for status in ("YES","NO"):
        assert not verify(q,reseal({**packet,"strict_status":status}))


@pytest.mark.parametrize("key,value", (
    ("physical_id","0"*64), ("precision_bits",59),("question","reachable"),
    ("guards",{"wedge":False}), ("root",[[0,1],[-1,1]]),
))
def test_reject_calibration_scale_precision_and_guard_mutation(key,value):
    q = request()
    packet = produce(q)
    assert verify(q,packet)
    assert not verify(q,reseal({**packet,key:value}))
    wrong_geometry = {**packet["geometry"],"scale":"7/2"}
    assert not verify(q,reseal({**packet,"geometry":wrong_geometry}))
    assert not verify(request(reverse=True), packet)


@pytest.mark.parametrize("tree", ("/...", "/....", "/.....", "/.a.a/", "a.", ""))
def test_complete_closed_quadrants_and_no_false_exterior(tree):
    q = request()
    packet = produce(q)
    assert verify(q,packet)
    altered = reseal({**packet,"tree":tree,"visited":len(tree),"maximum_depth":1})
    assert not verify(q,altered)


def test_independent_reader_rejects_disjoint_shoulder_wrist_choice():
    q = request(x=F(89,100),reverse=True)
    packet = produce(q)
    assert verify(q,packet)
    tree = packet["tree"]
    possible = []
    for index, token in enumerate(tree):
        if token in "abcdefghijkl":
            switched = chr(ord(token)+6) if token < "g" else chr(ord(token)-6)
            altered = reseal({**packet,"tree":tree[:index]+switched+tree[index+1:]})
            possible.append(not verify(q,altered))
    assert any(possible), "test needs a leaf specific to one common elbow choice"


def test_selected_heading_cannot_produce_full_packet():
    q = request(heading=(1,0,0))
    packet = produce(q)
    assert packet["outcome"]=="UNSUPPORTED"
    assert verify(q,packet)


def test_antipode_requires_an_alternate_wrist():
    q = request(x=F(93,100),z=0)
    ray = (-1,0,0)
    selected = heading(q,ray)
    assert verify_heading(q,ray,selected)
    assert selected["strict_status"]=="YES"
    branches=selected["certificate"]["branches"]
    principal=[branch for branch in branches if branch.get("wrist_form")==1]
    alternate=[branch for branch in branches if branch.get("wrist_form")==-1]
    assert principal and all(branch["excluded"]==[4] for branch in principal)
    assert alternate and all(not branch["excluded"] for branch in alternate)
    packet=produce(q)
    assert packet["strict_status"]=="YES" and verify(q,packet)


@pytest.mark.parametrize(("x","sign"), ((F(7,20),1),(F(1,4),-1)))
def test_both_exact_wrist_poles_retain_free_yaw(x,sign):
    q=Request.create((F(1,2),F(1,2),F(1,20)),(x,0,F(-1,10)),stops=STOPS)
    ray=(sign,0,0)
    selected=heading(q,ray)
    assert verify_heading(q,ray,selected)
    pole=next(row for row in selected["certificate"]["branches"] if row.get("wrist_form")==0)
    assert pole["source_bearings"][-2] is None
    assert pole["source_bearings"][-1]==[["0","0"],[str(-sign),str(-sign)]]
    assert all(pole["checks"])
    forged=deepcopy(selected)
    forged["certificate"]["branches"]=[row for row in selected["certificate"]["branches"]
                                       if row.get("wrist_form")!=0]
    assert not verify_heading(q,ray,forged)
    packet=produce(q)
    assert packet["strict_status"]=="YES" and verify(q,packet)
