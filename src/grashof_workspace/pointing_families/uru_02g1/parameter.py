"""Closed full-turn wrist and collar topology on exact proposed URU profiles."""
from fractions import Fraction as Q
from itertools import product

from ..uru_02f._predicate_math import Interval as I,root,trig
from ..uru_02f5f import baseline as io
from ..uru_02f5g import disk_cover,domain
from ..uru_02f5g.scope import ARMS


P=I.point
DILATION=Q(1,2**47)
HEIGHT=Q(79,100)
WITNESS_X={"02":Q(".91"),"06":Q("1.04"),"10":Q(".90")}
MODEL_ARM={value:key for key,value in ARMS.items()}
DISK_POLICY={"budget":4096,"depth":22}


def outward(value):
    return I(value.lo-DILATION,value.hi+DILATION).json()


def scope(model):
    S,U,V=model.half_ranges
    return (180 in (U,V) and min(U,V)>=150 and S in (160,170,180)
            and model.lengths in MODEL_ARM)


def witnesses(model):
    return tuple((sx*WITNESS_X[MODEL_ARM[model.lengths]],Q(0),sz*HEIGHT)
                 for sx,sz in product((1,-1),repeat=2))


def producer_dimensions(model):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    m,M,_,sy,h0=domain.dimensions(model.lengths)
    r_min=domain.minmax(m+P(c),h0)
    r_max=M-P(c)
    co,si=trig(180-S,True)
    accessible_low=max(m.lo,h0.lo-c)
    positive=trig(S-90,True)[1]-P(b/a)
    margins={"fold":m,"elbow_far":M,"yaw_inner":h0,"radial_inner":r_min,
             "radial_outer":r_max,"positive_shoulder":positive}
    if S==180 or model.lengths!=ARMS["06"]:
        limit=max((s*s+a*a-b*b)/(2*a*s) for s in (accessible_low,M.hi))
        if S!=180:
            margins["negative_separation"]=co-P(limit)
        mode="full-signed-wedge"
    else:
        K=a*a-b*b

        cross=co.scale(a)
        s_eta=root(P(b*b)-si.square().scale(a*a))
        cross=cross-s_eta
        yaw_height=root((m+P(c)).square()-h0.square())
        upper=M*si+P(c)
        margins.update({"wrist_angle_increasing":P(K)-M.square(),"height_available_at_floor":yaw_height,
                        "failure_height_upper":upper,"join_wrist_radius":cross,
                        "join_before_outer":r_max-cross-P(c)})
        mode="joined-negative-corridor"
    return mode,margins


def produce(model):
    if not scope(model):
        return None
    rule,margins=producer_dimensions(model)
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    radial_inner=margins["radial_inner"]
    outer=margins["radial_outer"]
    if radial_inner.hi>=outer.lo or margins["positive_shoulder"].lo<=0:
        return None
    if rule=="joined-negative-corridor":
        if (min(margins["wrist_angle_increasing"].lo,margins["join_before_outer"].lo)<=0
                or not margins["failure_height_upper"].hi<HEIGHT<margins["height_available_at_floor"].lo):
            return None
    elif "negative_separation" in margins and margins["negative_separation"].lo<=0:
        return None
    anchors=[]
    for p in witnesses(model):
        receipt=disk_cover.propose(model,p,budget=DISK_POLICY["budget"],max_depth=DISK_POLICY["depth"])
        if receipt["grade"]!="YES":
            return None
        anchors.append({"tip":list(map(str,p)),"disk":receipt})
    join=None
    if rule=="joined-negative-corridor":
        at=Q(7,5)
        if not margins["join_wrist_radius"].hi+c<at<outer.lo:
            return None
        point=(-at,Q(0),Q(0))
        receipt=disk_cover.propose(model,point,budget=DISK_POLICY["budget"],max_depth=DISK_POLICY["depth"])
        if receipt["grade"]!="YES":
            return None
        join={"radius":str(at),"tip":list(map(str,point)),"disk":receipt}
    guard={"inner_contact":"closed","outer_contact":"closed","yaw_contact":"closed",
           "reachable_wrist_elevation":"cone-height-interval-with-collapsed-cones",
           "shoulder_miss":"positive-open-radius-gap-only","remaining_wrist_half_range_min":str(min(U,V))}
    return io.seal({"schema":"uru.02g1.c07.full-turn.v1","task":"full-pointing",
            "physical_id":model.identity,"case":MODEL_ARM[model.lengths],"half_ranges":list(map(str,(S,U,V))),
            "rule":rule,"count":2,"universal_wrist_representations":{
                "principal":"closed principal q5 inside [-90,90]" if U==180 else None,
                "alternate":"opposite swivels and legal full-turn bend" if V==180 else None,
                "pole":"arbitrary swivel, principal q5 in {-90,90}"}, "enclosures":{k:outward(v) for k,v in margins.items()},
            "endpoint_policy":guard,"witnesses":anchors,"equatorial_join":join})
