"""Independent C07 proofs with squared chords and a checked open cone argument."""
from fractions import Fraction as Q
from itertools import product

from ..uru_02f._predicate_math import Interval as I,root,trig
from ..uru_02f5f import baseline as io
from ..uru_02f5g import disk_cover
from ..uru_02f5g.scope import ARMS


N=I.point
HEIGHT=Q(79,100)
WITNESS_X={(Q("1.6"),Q("1.2"),Q(".2")):Q(".91"),
           (Q("1.9"),Q(".9"),Q(".2")):Q("1.04"),
           (Q("1.55"),Q("1.4"),Q(".05")):Q(".90")}


def div(left,right):
    if right.lo<=0:
        raise ValueError("undefined positive denominator")
    return left*I(1/right.hi,1/right.lo)


def shape(model):
    a,b,c=model.lengths
    folded=trig(Q(175,2),True)[0]
    lo=root(N((a-b)**2)+folded.square().scale(4*a*b))
    hi=root(N((a-b)**2+a*b))
    sin_yaw,cos_yaw=trig(Q(77),True)
    h0=div(N(c),sin_yaw)
    r0=I(max(h0.lo,lo.lo+c),max(h0.hi,lo.hi+c))
    return lo,hi,h0,r0,hi-N(c)


def proof_contains(raw,checked):
    lo,hi=map(Q,raw)
    return raw==[str(lo),str(hi)] and lo<=checked.lo<=checked.hi<=hi and hi-lo<=Q(1,2**43)


def reopen(model,packet):
    if not isinstance(packet,dict):
        return False
    S,U,V=model.half_ranges
    if (model.lengths not in WITNESS_X or S not in (160,170,180)
            or 180 not in (U,V) or min(U,V)<150):
        return False
    try:
        if (io.reopen(packet)!=packet or packet["schema"]!="uru.02g1.c07.full-turn.v1"
                or packet["task"]!="full-pointing" or packet["physical_id"]!=model.identity
                or packet["case"]!=next(k for k,v in ARMS.items() if v==model.lengths)
                or packet["count"]!=2 or packet["half_ranges"]!=list(map(str,(S,U,V)))):
            return False
        wrist={"principal":"closed principal q5 inside [-90,90]" if U==180 else None,
               "alternate":"opposite swivels and legal full-turn bend" if V==180 else None,
               "pole":"arbitrary swivel, principal q5 in {-90,90}"}
        endpoint={"inner_contact":"closed","outer_contact":"closed","yaw_contact":"closed",
                  "reachable_wrist_elevation":"cone-height-interval-with-collapsed-cones",
                  "shoulder_miss":"positive-open-radius-gap-only","remaining_wrist_half_range_min":str(min(U,V))}
        if packet["universal_wrist_representations"]!=wrist or packet["endpoint_policy"]!=endpoint:
            return False
        a,b,c=model.lengths
        K=a*a-b*b
        m,M,h0,lo,hi=shape(model)
        co,si=trig(180-S,True)
        positive=trig(180-S,True)[0]-N(b/a)
        if lo.hi>=hi.lo or positive.lo<=0:
            return False
        bounds={"fold":m,"elbow_far":M,"yaw_inner":h0,"radial_inner":lo,
                "radial_outer":hi,"positive_shoulder":positive}
        scope="full-signed-wedge"
        lower=max(m.lo,h0.lo-c)
        if S!=180 and model.lengths!=ARMS["06"]:
            # A convex quadratic proves separation without a quotient bound.
            endpoints=(lower,M.hi)
            if max(s*s+K-2*a*s*co.lo for s in endpoints)>=0:
                return False
            bounds["negative_separation"]=co-N(max((s+K/s)/(2*a) for s in endpoints))
        elif S!=180:
            scope="joined-negative-corridor"
            radicand=N(b*b)-si.square().scale(a*a)
            if radicand.lo<=0:
                return False
            s_eta=div(N(K),co.scale(a)+root(radicand))
            gap=M-s_eta-N(2*c)
            by_slope=N(K)-M.square()
            floor_y2=(m+N(c)).square()-h0.square()
            height=root(floor_y2)
            clip=M*si+N(c)
            if (m.lo+c<=h0.hi or min(gap.lo,by_slope.lo)<=0 or s_eta.lo<=m.hi
                    or not clip.hi<HEIGHT<height.lo):
                return False
            bounds.update({"wrist_angle_increasing":by_slope,"height_available_at_floor":height,
                           "failure_height_upper":clip,"join_wrist_radius":s_eta,"join_before_outer":gap})
        if packet["rule"]!=scope or packet["enclosures"].keys()!=bounds.keys():
            return False
        if not all(proof_contains(packet["enclosures"][k],value) for k,value in bounds.items()):
            return False
        join=packet["equatorial_join"]
        if scope=="joined-negative-corridor":
            fixed_radius=Q(7,5)
            axial=(-fixed_radius,Q(0),Q(0))
            if (join is None or join["radius"]!=str(fixed_radius) or join["tip"]!=list(map(str,axial))
                    or not bounds["join_wrist_radius"].hi+c<fixed_radius<hi.lo
                    or join["disk"]["grade"]!="YES" or not disk_cover.verify(model,axial,join["disk"])):
                return False
        elif join is not None:
            return False
        registry_x=WITNESS_X[model.lengths]
        expected={(sign_x*registry_x,Q(0),sign_z*HEIGHT) for sign_x,sign_z in product((-1,1),repeat=2)}
        if len(packet["witnesses"])!=len(expected):
            return False
        for item in packet["witnesses"]:
            tip=tuple(map(Q,item["tip"]))
            if tip not in expected or item["disk"]["grade"]!="YES" or not disk_cover.verify(model,tip,item["disk"]):
                return False
            expected.remove(tip)
        return not expected
    except (ArithmeticError,IndexError,KeyError,TypeError,ValueError):
        return False
