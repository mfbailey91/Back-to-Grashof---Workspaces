"""Independent challenges for reversal, the axial existential and mirrored cuts."""
from fractions import Fraction as Q
from math import cos,dist,pi,radians,sqrt

import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.verify import rotation_product
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5.spatial import profile_theorem
from grashof_workspace.pointing_families.uru_02f5a import axial,boundary,independent,reversal
from grashof_workspace.pointing_families.uru_02f5a.geometry import seal


def stops(*,yaw=13,band=(100,140),wrists=(165,165)):
    l,h=band
    U,V=wrists
    return [[-yaw,yaw],[-170,170],[[-h,-l],[l,h]],[-U,U],[-V,V]]


def query(a,b,c,p,**options):
    return physical_input({"abc":[a,b,c],"p":p,"stops":stops(**options)})


def box(share=None,finger=None,band=(100,140),total="2",yaw=13):
    return {"total":total,"share":share or ["1/3","2/3"],"finger":finger or ["1/25","1/5"],
            "stops":stops(band=band,yaw=yaw)}


def replace(p,**kwargs):
    return seal({k:v for k,v in p.items() if k!="sha256"}|kwargs)


@pytest.mark.parametrize("a,excludes,heading_grade",[
    ("49/100",True,"NO"),("1/2",False,"NO"),("51/100",False,"YES")])
def test_strict_ordered_reversal_and_exact_half_ratio(a,excludes,heading_grade):
    q=query(a,"1","1/20",["4/5",0,0],wrists=(150,150))
    proof=reversal.point(q)
    assert bool(proof)==excludes
    if proof is not None:
        assert independent.verify_reversal(q,proof)
    exact=heading(q,[-1,0,0])
    assert verify_heading(q,[-1,0,0],exact)
    assert exact["strict_status"]==heading_grade


def test_parent_profiles_needed_an_actual_global_theorem():
    q=query("2/9","16/9","1/25",[1,0,0])
    assert profile_theorem(q)["status"]=="OPEN"
    proof=reversal.profile(q)
    assert proof["status"]=="EMPTY" and independent.verify_reversal(q,proof)


def test_origin_uses_a_named_ray_and_scaled_same_bearing_is_not_same_identity():
    q=query("2/9","16/9","1/25",[0,0,0])
    r=reversal.point(q)
    assert r["missing_direction"]==[0,0,1]
    checked=heading(q,r["missing_ray"])
    assert checked["strict_status"]=="NO" and verify_heading(q,r["missing_ray"],checked)
    scaled=query("20/9","160/9","2/5",[0,0,0])
    r_scaled=reversal.point(scaled)
    assert independent.verify_reversal(scaled,r_scaled)
    assert r_scaled["missing_ray"]==r["missing_ray"]
    assert not independent.verify_reversal(scaled,r)
    assert not independent.verify_reversal(q,replace(r,missing_direction=[0,0,-1]))


def test_wrist_calibration_lifts_order_and_unsupported_components():
    abc=["2/9","16/9","1/25"]
    p=["3/5","1/20","1/20"]
    lift=stops()
    lift[3]=[195,525]
    lift[4]=[-525,-195]
    q=physical_input({"abc":abc,"p":p,"stops":lift})
    proof=reversal.point(q)
    assert independent.verify_reversal(q,proof)
    # Explicit ordered-link reversal retains the finger separately.
    swapped=physical_input({"abc":[abc[1],abc[0],abc[2]],"p":p,"stops":lift})
    assert reversal.point(swapped) is None
    assert not independent.verify_reversal(swapped,proof)
    unsupported=lift[:3]+[[196,525],None]
    assert reversal.point(physical_input({"abc":abc,"p":p,"stops":unsupported})) is None


@pytest.mark.parametrize("wrist,expected", [((175,165),"NO"),((165,175),"YES")])
def test_relaxing_only_one_wrist_can_change_full_outcome(wrist,expected):
    q=query("1/8","1","1/50",["19/20",0,0],yaw=15,wrists=wrist)
    assert reversal.point(q) is None
    proof=full_pointing(q)
    assert proof["strict_status"]==expected and verify_full(q,proof)


@pytest.mark.parametrize("q4,q5",[(0,90),(0,-90),(153,16),(-154,-14),(165,165),(3,0)])
def test_uru_forward_product_and_forearm_vector(q4,q5):
    angles=tuple(map(radians,(13,-84,121,q4,q5)))
    abc=(4/3,2/3,1/5)
    measured=fk("A",abc,angles)
    tip,tool=rotation_product(abc,angles)
    _,f=rotation_product(abc,angles[:3]+(0,0))
    _,u=rotation_product(abc,angles[:2]+(0,0,0))
    wrist=tuple(p-abc[2]*d for p,d in zip(tip,tool,strict=True))
    assert dist(measured.position,tip)<2e-14
    assert dist(measured.direction,tool)<2e-14
    assert dist(wrist,[abc[0]*x+abc[1]*y for x,y in zip(u,f,strict=True)])<2e-14
    assert sum(x*y for x,y in zip(f,tool,strict=True))==pytest.approx(cos(angles[3])*cos(angles[4]),abs=2e-14)
    alternative=angles[:3]+(angles[3]+pi,pi-angles[4])
    new_tip,new_tool=rotation_product(abc,alternative)
    assert dist(tip,new_tip)<2e-14 and dist(tool,new_tool)<2e-14


@pytest.mark.parametrize("band",[(90,130),(100,140),(120,175)])
def test_uniform_positive_axial_lifts_subboxes_and_scale(band):
    cell=box(["2/5","1/2"],["1/25","1/5"],band,yaw=15)
    receipt=axial.cell(cell)
    assert independent.verify_axial_cell(cell,receipt)
    assert not receipt["complete_domain"]
    assert not independent.verify_axial_cell(cell,replace(receipt,complete_domain=True))
    assert not independent.verify_axial_cell(cell,replace(receipt,symbolic_tip=["c-D(elbow_lower)","0","0"]))
    scale=cell|{"total":"20","finger":["2/5","2"]}
    scaled=axial.cell(scale)
    assert independent.verify_axial_cell(scale,scaled)
    assert not independent.verify_axial_cell(scale,receipt)
    sub=cell|{"share":["21/50","12/25"],"finger":["1/20","19/100"]}
    assert independent.verify_axial_cell(sub,axial.cell(sub))
    lost_elbow=cell|{"stops":cell["stops"][:2]+[[cell["stops"][2][1]]]+cell["stops"][3:]}
    assert axial.cell(lost_elbow) is None
    assert not independent.verify_axial_cell(lost_elbow,receipt)
    if band==(120,175):
        reduced={k:v for k,v in receipt["proof"].items() if k!="long_elbow_clearance"}
        assert not independent.verify_axial_cell(cell,replace(receipt,proof=reduced))


def test_j01_opposite_finite_corners_even_when_free_box_is_uniformly_feasible():
    cell=box(["1/9","1/3"],["1/25","1/20"])
    assert axial.cell(cell) is None
    left=query("2/9","16/9","1/25",[0,0,0])
    right=query("2/3","4/3","1/25",[0,0,0])
    assert independent.verify_reversal(left,reversal.profile(left))
    assert independent.verify_axial(right,axial.profile(right))
    assert reversal.profile(left)["status"]=="EMPTY" and axial.profile(right)["status"]=="NONEMPTY"


def test_two_narrow_mirrored_spans_and_no_span_when_finger_expands():
    cell=box(finger=["1/5","1/4"])
    receipt=boundary.cut(cell,"31/125")
    assert independent.verify_cut(cell,receipt)
    a,b=[[Q(x) for x in part] for part in receipt["included_closed_share"]]
    assert len(receipt["possible_closed_share"])==2
    assert Q("0.362866")<a[0]<Q("0.362867") and Q("0.365029")<a[1]<Q("0.365030")
    assert b==[1-a[1],1-a[0]]
    assert not independent.verify_cut(cell,replace(receipt,included_closed_share=receipt["included_closed_share"][:1]))
    assert not independent.verify_cut(cell,replace(receipt,radial_min_product=["0","0"]))
    assert not independent.verify_cut(cell,replace(receipt,yaw_max_product=["1","2"]))
    assert not independent.verify_cut(cell,replace(receipt,contacts="strict"))
    empty=boundary.cut(cell,"249/1000")
    assert independent.verify_cut(cell,empty) and empty["status"]=="EMPTY"


@pytest.mark.parametrize("share,status", [("9/25","EMPTY"),("91/250","NONEMPTY"),("37/100","EMPTY")])
def test_three_physical_sides_of_the_narrow_cut(share,status):
    a=2*Q(share)
    q=query(str(a),str(2-a),"31/125",[0,0,0])
    result=axial.profile(q)
    assert independent.verify_axial(q,result) and result["status"]==status

def test_high_elbow_axial_pose_reopens_through_both_forward_products():
    q=query("2/3","4/3","1/5",[sqrt(4/3)-.2,0,0],yaw=15,band=(120,175))
    proof=axial.profile(q)
    assert independent.verify_axial(q,proof) and proof["status"]=="NONEMPTY"
    for ray in ([1,0,0],[10,1,1],[10,-1,-1]):
        selected=heading(q,ray)
        assert selected["strict_status"]=="YES" and verify_heading(q,ray,selected)
        witness=selected["witness"]
        assert radians(150)<abs(witness["source"][2])<radians(160)


def test_closed_singleton_mapping_preserves_each_ordered_share_branch():
    share=axial.limits(axial.axial_family(query("1","1","1/5",[0,0,0])),
                       axial.I(Q(1,4),Q(3,4)))[0]
    assert share.lo==Q(3,4)
    window=axial.I(Q(1,4),Q(3,4))
    expected=[["1/4","1/4"],["3/4","3/4"]]
    assert boundary._shares(Q(3,4),Q(3,4),window,True)==expected
    assert independent._map_products(Q(3,4),Q(3,4),window,True)==expected
