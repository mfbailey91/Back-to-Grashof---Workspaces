"""Check the scoped spatial laws against the inherited pointwise verifier."""
from fractions import Fraction as Q

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f3.nominal import RAY_SCHEMA
from grashof_workspace.pointing_families.uru_02f4 import spatial


def physical(x,alpha=15,*,y=0,z=0,shoulder=170,free=False,scale=1,lift=0,c="1/4"):
    yaw = (lift-alpha,lift+alpha)
    stops = ((yaw,None,(80,140),None,None) if free else
             (yaw,(-shoulder,shoulder),((-140,-100),(100,140)),(-165,165),(-165,165)))
    return Request.create((scale,scale,str(Q(c)*scale)),tuple(str(Q(v)*scale) for v in (x,y,z)),stops=stops)


def check(q,want):
    answer = spatial.evaluate(q)
    assert spatial.verify(q,answer)
    assert answer["status"]==want
    return answer


def check_heading(q,ray,want):
    answer = heading(q,ray)
    assert answer["strict_status"]==want and verify_heading(q,ray,answer)


def test_axial_three_pins_have_position_and_positive_heading():
    first,center,last = [physical(x) for x in ("19/20",1,"21/20")]
    for q in (first,center,last):
        check_heading(q,(1,0,0),"YES")
    assert check(first,"NO")["method"]=="projected-wrist-disk-exclusion"
    check(center,"YES")
    assert check(last,"NO")["method"]=="outer-elbow-shell-exclusion"
    tangent = {"schema":RAY_SCHEMA,"rational":["5/19","0","0"],
               "radical":["0","-4/19","0"],"radicand":"21"}
    check_heading(first,tangent,"NO")
    check_heading(last,(-1,0,0),"NO")


def test_w5_against_general_pointwise_cover_and_narrow_shoulder_falsifier():
    pins = [(physical(x,a),want) for a,x,want in
            ((15,1,"YES"),(15,-1,"YES"),(14,1,"NO"),(14,"517/500","YES"),(13,1,"NO"))]
    general = FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,auto_refine=False)
    for q,want in pins:
        check(q,want)
        if (q.query.exact_target[0] in (-1,1) and spatial.prepare(q).alpha==15):
            result = full_pointing(q,general)
            assert result["status"]==want and verify_full(q,result)
    narrow = physical(-1,shoulder=90)
    assert check(narrow,"OPEN")["method"]=="unsupported-profile"
    check_heading(narrow,(1,0,0),"NO")


def test_off_axis_points_on_both_signed_sheets():
    for side in (-1,1):
        for y,want,cells,depth in [("1/200","YES",384,5),("1/80","NO",768,7)]:
            q = physical(side,y=Q(y)*side,z="1/8")
            check(q,want)
            general = FullPolicy(cells,depth,use_family=False,use_obstructions=False,auto_refine=False)
            result = full_pointing(q,general)
            assert result["status"]==want and verify_full(q,result)


def test_free_axes_and_scoped_fresh_length_with_rescaling():
    check(physical("11/10",14,free=True),"YES")
    check(physical("5/4",14,free=True),"YES")
    check(physical("13/10",14,free=True),"NO")
    for x in (-1,1):
        check(physical(x,scale=1000,lift=360),"YES")
        check(physical(x,c="6/25"),"YES")
    q = physical(1)
    proof = check(q,"YES")
    assert not spatial.verify(physical(1,scale=1000),proof)
    assert not spatial.verify(physical(1,lift=360),proof)


def test_global_loss_exact_onset_and_proved_local_cube():
    narrow = physical(1,13)
    check_heading(narrow,(1,0,0),"YES")
    for x in (0,1,100):
        assert check(physical(x,13),"NO")["method"]=="profile-radial-yaw-exclusion"
    p = physical("517/500",14)
    assert spatial.verify_cube(p,spatial.cube(p,"1/10000"))
    assert spatial.cube(p,"1/100") is None
    assert spatial.cube(physical(1,14),"1/10000") is None
    onset = spatial.transitions(p)
    assert spatial.verify_transitions(p,onset)
    assert onset["onset"]["contacts"]==[["-H",0,0],["H",0,0]]
    for x,want in (("1.034","NO"),("1.035575","NO")):
        check(physical(x,13969876/1000000),want)
    check(physical("1.0355752",13969877/1000000),"YES")
    check(physical(1,14477512/1000000),"NO")
    check(physical(1,14477513/1000000),"YES")
    for alpha,empty in ((13,True),(14,False),(15,False)):
        supported = physical(0,alpha)
        profile_proof = spatial.profile_theorem(supported)
        assert profile_proof["empty"] is empty and spatial.verify_profile_theorem(physical(1,alpha),profile_proof)
        assert not spatial.verify_profile_theorem(physical(1,alpha,shoulder=90),profile_proof)
    # At the fresh length ratio the supported fixed-tip result does not
    # supply a characterization of the entire profile.
    assert spatial.profile_theorem(physical(1,c="6/25")) is None


def test_tamper_rejected_after_reseal():
    q = physical(-1)
    proof = spatial.evaluate(q)
    wrong = {**proof,"proof":{**proof["proof"],"sheet":1}}
    wrong["sha256"] = digest({k:v for k,v in wrong.items() if k!="sha256"})
    assert not spatial.verify(q,wrong)
    contact = spatial.transitions(q)
    contact["onset"]["contacts"] = [["H",0,0]]
    contact["sha256"] = digest({k:v for k,v in contact.items() if k!="sha256"})
    assert not spatial.verify_transitions(q,contact)
    excluded = spatial.evaluate(physical(1,13))
    transplant = {**excluded,"profile_id":q.physical_profile.key,"physical_id":q.identity,
                  "proof":{**excluded["proof"],"alpha":"15"}}
    transplant["sha256"] = digest({k:v for k,v in transplant.items() if k!="sha256"})
    assert not spatial.verify(q,transplant)
    center = physical("517/500",14)
    box = {**spatial.cube(center,"1/10000"),"half_width":"1/100"}
    box["sha256"] = digest({k:v for k,v in box.items() if k!="sha256"})
    assert not spatial.verify_cube(center,box)
