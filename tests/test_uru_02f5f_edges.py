from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5f import edges,mixed,verify_edges
from grashof_workspace.pointing_families.uru_02f5f.edge_math import UNIT,NAMES


L06=(Q(19,10),Q(9,10),Q(1,5))
INTERIOR=tuple(map(Q,("-0.9952538","0","0.8320621")))
NEARBY=tuple(map(Q,("-0.9948356","0","0.8325621")))


def _seal(values):
    body={k:v for k,v in values.items() if k!="sha256"}
    return {**body,"sha256":digest(body)}


def _physical_envelope(tip,budget=96):
    r2=sum(v*v for v in tip)
    packet=edges.produce(L06,r2,height=tip[-1],budget=budget)
    read=verify_edges.check(L06,r2,packet)
    assert read is not None
    return r2,packet,read


def test_interior_bend_is_strictly_above_all_corners():
    z=INTERIOR[-1]
    radius,_,proof=_physical_envelope(INTERIOR)
    corner_bounds=[verify_edges.value_at(L06,radius,edge,t)[1] for edge in ("lower-bend","upper-bend") for t in (0,1)]
    assert max(Q(v.hi,UNIT) for v in corner_bounds)<z
    interior=verify_edges.value_at(L06,radius,"lower-bend",Q(1,2))[1]
    assert Q(interior.lo,UNIT)>z
    assert Q(proof["L"][1])<z<Q(proof["U"][0])


def test_adjacent_good_tip_bounds_entire_upper_envelope():
    _,cover,proof=_physical_envelope(NEARBY)
    assert Q(proof["U"][1])<NEARBY[-1]
    assert proof["checked_leaves"]>len(NAMES)
    assert "lower-bend" in proof["active_upper_candidates"]
    assert set(cover["edges"])==set(NAMES)


@pytest.mark.parametrize("edge",NAMES)
def test_independent_equation_and_radical_agree_on_all_edges(edge):
    r2=sum(v*v for v in INTERIOR)
    for t in (Q(0),Q(1,8),Q(5,8),Q(1,2),Q(1)):
        source=mixed.values(L06,r2,edge,t)
        check=verify_edges.value_at(L06,r2,edge,t)
        for a,b in zip(source,check,strict=True):
            assert max(a.lo,b.lo)<=min(a.hi,b.hi)
            assert (b.hi-b.lo)/UNIT<1e-10


@pytest.mark.parametrize("mutation",["gap","duplicate","wrong-radius","root-sign","optimism","cutoff"])
def test_resealed_edge_mutations_are_rejected(mutation):
    radius,packet,_=_physical_envelope(NEARBY)
    if mutation=="gap":
        packet["edges"]["lower-bend"]=["0"]
    elif mutation=="duplicate":
        packet["edges"]["lower-bend"]=["0","0","1"]
    elif mutation=="wrong-radius":
        packet["radius_squared"][0]=str(radius-Q(1,1000))
    elif mutation=="root-sign":
        packet["radical_sign"]=-1
    elif mutation=="optimism":
        packet["U"]=["0","1/10"]
    else:
        packet["leaf_budget"]=4
    assert verify_edges.check(L06,radius,_seal(packet)) is None


def test_ordered_physics_and_rational_alias_controls():
    radius,packet,proof=_physical_envelope(INTERIOR)
    aliases=["1.9","0.90","0.2"]
    assert verify_edges.check(aliases,radius,packet)==proof
    assert verify_edges.check(L06[::-1],radius,packet) is None
    assert verify_edges.check(L06,radius+Q(1,10000),packet) is None
    with pytest.raises(ValueError):
        edges.produce(L06,radius,budget=0)


def test_conservative_radius_slab_contains_both_endpoint_extrema():
    radius=sum(v*v for v in INTERIOR)
    interval=(radius-Q(1,10**6),radius+Q(1,10**6))
    packet=edges.produce(L06,interval,budget=96,height=INTERIOR[-1])
    shared=verify_edges.check(L06,interval,packet)
    assert shared
    for rad in interval:
        one=verify_edges.check(L06,rad,edges.produce(L06,rad,height=INTERIOR[-1],budget=96))
        for key in ("L","U"):
            a,b=map(Q,shared[key])
            c,d=map(Q,one[key])
            assert a<=d and c<=b


@pytest.mark.parametrize(("family","tip","reflect"), [
    ("mixed",INTERIOR,False),
    ("mixed",INTERIOR,True),
    ("double-shoulder",(Q(-1217,1000),Q(0),Q(0)),False),
])
def test_geometry_proposes_strict_signed_blocked_headings(family,tip,reflect):
    from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile
    from grashof_workspace.pointing_families.uru_02f5f import rays,scope

    point=(tip[0],tip[1],-tip[2] if reflect else tip[2])
    profile=make_profile(L06,CLASSES["narrow"])
    catalog=scope.Catalog(scope.LOCKED_IDS,"test-physical-catalog")
    query=scope.request(profile,point,registry=catalog)
    partition=edges.produce(L06,sum(v*v for v in point),height=point[-1]) if family=="mixed" else None
    packet=rays.propose(query,family,partition=partition)
    assert packet is not None and rays.verify(query,packet)
    packet["ray"]=[-v for v in packet["ray"]]
    assert not rays.verify(query,_seal(packet))
