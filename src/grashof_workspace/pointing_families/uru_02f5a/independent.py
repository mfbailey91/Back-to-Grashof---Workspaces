"""Independent replay of 02F.5A certificates without classifier imports."""
from __future__ import annotations

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f.request import digest
from ..uru_02f1.strict_math import ExactStops
from ..uru_02f3.rays import parse_ray,sqrt_value
from .geometry import (CENTRAL_BANDS,LONG_BAND,REVISION,axial_family,cell_input,centered,
                       cosine,divide,packet_u,reopened,sine)

_TOL=Q(1,2**54)


def _read_range(value):
    if not isinstance(value,list) or len(value)!=2 or any(type(item) is not str for item in value):
        raise ValueError("expected two canonical rational bounds")
    lo,hi=map(Q,value)
    if lo>hi or [str(lo),str(hi)]!=value:
        raise ValueError("reversed or noncanonical interval")
    return I(lo,hi)


def _agrees(value,other):
    """Require equivalent directed enclosures from algebraically different calculations."""
    declared=_read_range(value)
    return (abs(declared.lo-other.lo)<=_TOL and abs(declared.hi-other.hi)<=_TOL and
            declared.lo<=other.hi and other.lo<=declared.hi)


def _expect(packet,fields,body_field="proof"):
    return reopened(packet) and {k:v for k,v in packet.items() if k not in (body_field,"sha256")}==fields


def verify_reversal(q,packet):
    """Check a squared forearm/angular inequality and reconstruct the inward ray."""
    try:
        a,b,c=q.query.exact_lengths
        stops=ExactStops.read(q)
        wrists=tuple(map(centered,stops.source[3:]))
        if (min(a,b,c)<=0 or a>=b or not stops.angle_degrees
                or any(w is None or not 90<=w<=180 for w in wrists)):
            return False
        limit=180-max(wrists)
        ratio=a/b
        # w.f >= b-a > 0 selects the positive cosine. Compare its squared
        # lower bound against the largest absolute negative wrist product.
        upper=Q(3,4) if limit==30 else cosine(limit).square().hi
        if 1-ratio*ratio<=upper:
            return False
        scope=packet["scope"]
        shared={"schema":"uru.02f5a.reversal.v1","revision":REVISION,"scope":scope,
                "profile_id":q.physical_profile.key,"method":"short-first-link-wrist-obstruction"}
        if scope=="profile":
            expected=shared|{"ordered_lengths":list(map(str,(a,b,c))),"status":"EMPTY","source":packet_u(q,a+b)}
            margin=_read_range(packet["proof"]["sine_margin"])
            return (_expect(packet,expected) and margin.lo>0 and
                    set(packet["proof"])=={"wrist_radii","a_over_b","sine_margin"} and
                    packet["proof"]["wrist_radii"]==list(map(str,wrists)) and packet["proof"]["a_over_b"]==str(ratio)
                    and _agrees(packet["proof"]["sine_margin"],sine(limit)-I.point(ratio)))
        if scope!="point":
            return False
        tip=q.query.exact_target
        ray,_,display=parse_ray(tuple(str(-x) for x in tip) if any(tip) else (0,0,1))
        expected=shared|{"physical_id":q.identity,"tip":list(map(str,tip)),"status":"NO","strict_status":"NO",
                         "reason":"At this tip the inward tool ray would require a wrist product below the legal minimum.",
                         "missing_ray":ray,"missing_direction":list(display)}
        return (packet["proof"]["scope"]=="profile" and _expect(packet,expected)
                and verify_reversal(q,packet["proof"]))
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def _radius_squared(angle,ab):
    return I.point(4-2*ab)+cosine(angle).scale(2*ab)


def _radius(angle,ab):
    square=_radius_squared(angle,ab)
    return I(sqrt_value(square.lo).lo,sqrt_value(square.hi).hi)


def _product(share):
    from_left=abs(1-2*share.lo)
    from_right=abs(1-2*share.hi)
    near=0 if (2*share.lo-1)*(2*share.hi-1)<=0 else min(from_left,from_right)
    return I(1-max(from_left,from_right)**2,1-near**2)


def originals(family,ab,finger):
    """Directed unsquared necessity tests at an exact normalized mechanism."""
    M,m=_radius(family.low,ab),_radius(family.high,ab)
    z=sine(family.yaw)
    radial=M-m-I.point(2*finger)
    yaw=(M-I.point(finger))*z-I.point(finger)
    return radial,yaw


def _reconstruct(family,share,finger,declared):
    if not (Q(1,3)<=share.lo<=share.hi<=Q(2,3) and 0<finger.lo<=finger.hi):
        return None
    long=(family.low,family.high)==LONG_BAND
    if not ((family.low,family.high) in CENTRAL_BANDS or long and finger.hi<=Q(1,5)):
        return None
    ab=_product(share)
    z=sine(family.yaw)
    off=divide(z,I.point(1)+z)
    M_min,M_max=_radius(family.low,ab.hi),_radius(family.low,ab.lo)

    def radial_cap(prod):
        # Rationalize M-m independently of the producer's subtraction.
        return divide((cosine(family.low)-cosine(family.high)).scale(prod),
                      _radius(family.low,prod)+_radius(family.high,prod))

    shell=I(radial_cap(ab.lo).lo,radial_cap(ab.hi).hi)
    yaw=I((M_min*off).lo,(M_max*off).hi)
    expected={"radial_cap":shell,"yaw_cap":yaw,"product":ab,
              "shoulder_separation":(sine(30)-sine(10).scale(2)).scale(Q(1,2)),
              "acute_elbow_offset_separation":(sine(52)-sine(22).scale(2)).scale(Q(1,2)),
              "acute_elbow_wrist_separation":cosine(15)*cosine(15)-cosine(22)}
    if min(expected[key].lo for key in ("shoulder_separation","acute_elbow_offset_separation",
                                       "acute_elbow_wrist_separation"))<=0:
        return None
    if long:
        gap_numerator=(cosine(120)-cosine(160)).scale(2*ab.lo)
        gap=divide(gap_numerator,_radius(120,ab.lo)+_radius(160,ab.lo))
        ratio=divide(_radius_squared(150,ab.lo),_radius_squared(120,ab.lo))
        wrist=cosine(15)*cosine(15)-cosine(30)
        if gap.lo<=2*finger.hi or ratio.hi>=Q(3,5) or M_min.lo<1 or wrist.lo<=0:
            return None
        expected|={"long_elbow_clearance":gap-I.point(2*finger.hi),
                   "long_elbow_normalized_radius":ratio,"long_elbow_radius_lower":M_min,
                   "long_elbow_wrist_separation":wrist}
    if set(declared)!=set(expected) or not all(_agrees(declared[key],value) for key,value in expected.items()):
        return None
    # Verify the original unsquared predicates at each adverse endpoint.
    r_high,_=originals(family,ab.hi,finger.lo)
    _,y_high=originals(family,ab.lo,finger.lo)
    r_low,_=originals(family,ab.lo,finger.hi)
    _,y_low=originals(family,ab.hi,finger.hi)
    radial_proof=r_low.lo>=0 or finger.hi<=shell.lo
    yaw_proof=y_low.lo>=0 or finger.hi<=yaw.lo
    if r_high.hi<0 or y_high.hi<0:
        return "EMPTY"
    if radial_proof and yaw_proof:
        return "NONEMPTY"
    return None


def verify_axial(q,packet):
    """Reconstruct the finite axial existential, or the necessary geometric exclusion."""
    try:
        a,b,c=q.query.exact_lengths
        if min(a,b,c)<=0:
            return False
        total=a+b
        share,finger=I.point(a/total),I.point(2*c/total)
        family=axial_family(q)
        if family is None:
            return False
        status=_reconstruct(family,share,finger,packet["proof"])
        if status is None:
            return False
        expected={"schema":"uru.02f5a.finite-axial-profile.v1","revision":REVISION,"scope":"profile",
                  "profile_id":q.physical_profile.key,"ordered_lengths":list(map(str,(a,b,c))),
                  "source":packet_u(q,total),"share":share.json(),"finger_total_two":finger.json(),"status":status,
                  "method":"finite-positive-axial-construction","complete_domain":False,
                  "symbolic_tip":["D(elbow_lower)-c","0","0"] if status=="NONEMPTY" else None}
        return _expect(packet,expected)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def verify_axial_cell(row,packet):
    try:
        q,total,share,c=cell_input(row)
        family=axial_family(q)
        if family is None or _reconstruct(family,share,c.scale(2/total),packet["proof"])!="NONEMPTY":
            return False
        identity={"total":str(total),"share":share.json(),"finger":c.json(),"source":packet_u(q,total)}
        expected={"schema":"uru.02f5a.finite-axial-cell.v1","revision":REVISION,"scope":"cell",
                  "status":"NONEMPTY","method":"finite-positive-axial-construction","cell_id":digest(identity),
                  "domain":identity,"finger_total_two":c.scale(2/total).json(),"complete_domain":False,
                  "symbolic_tip":["D(elbow_lower)-c","0","0"]}
        return _expect(packet,expected)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def _map_products(a,b,share,certified):
    """Recover both roots of the ordered-share quadratic on each closed branch."""
    scale=Q(1,2)
    p_low,p_high=max(Q(0),a),min(Q(1),b)
    if p_low>p_high:
        return []
    reached=[]
    for sign in (-1,1):
        ends=[]
        for product in (p_low,p_high):
            root=sqrt_value(1-product)
            ends.append((I.point(1)+root.scale(sign)).scale(scale))
        if sign>0:
            ends.reverse()
        lo=max(share.lo,ends[0].hi if certified else ends[0].lo)
        hi=min(share.hi,ends[1].lo if certified else ends[1].hi)
        if lo<=hi:
            if reached and reached[-1][1]>=lo:
                reached[-1][1]=max(reached[-1][1],hi)
            else:
                reached.append([lo,hi])
    return [[str(x),str(y)] for x,y in reached]


def _root_bracket(family,c,root,increasing):
    """Check unsquared original predicates, including roots beyond physical ab."""
    idx=0 if increasing else 1
    grade=lambda ab:originals(family,ab,c)[idx]
    if root.hi<0:
        observed=grade(Q(0))
        return observed.lo>0 if increasing else observed.hi<0
    if root.lo>1:
        observed=grade(Q(1))
        return observed.hi<0 if increasing else observed.lo>0
    for product,wanted in ((root.lo,not increasing),(root.hi,increasing)):
        if 0<=product<=1:
            observed=grade(product)
            if not (observed.lo>=0 if wanted else observed.hi<=0):
                return False
    return True


def _root_width(family,c,root,radial):
    """Check both submitted endpoints by an independent sign polynomial."""
    if not 0<root.hi-root.lo<=Q(1,2**39):
        return False
    A=I.point(1)-cosine(family.low)
    B=I.point(1)-cosine(family.high)
    z=sine(family.yaw)
    if radial:
        # Positive derivative on ab >= 0, and the additional sign guard
        # m <= M-2c follows throughout the feasible yaw region.
        if root.lo<=0:
            return False
        def evaluated(ab):
            return (B-A).square().scale(ab**2)+(A+B).scale(4*c*c*ab)+I.point(4*c*c*(c*c-4))
        return evaluated(root.lo).hi<=0<=evaluated(root.hi).lo
    def evaluated(ab):
        return (I.point(4)-A.scale(2*ab))*z.square()-(I.point(1)+z).square().scale(c*c)
    return evaluated(root.hi).hi<=0<=evaluated(root.lo).lo


def verify_cut(row,packet):
    """Certify both active constraints and the complete mirrored share image."""
    try:
        q,total,share,fingers=cell_input(row)
        family=axial_family(q)
        c_dim=Q(packet["finger"])
        c=2*c_dim/total
        if (family is None or (family.low,family.high) not in CENTRAL_BANDS or
                not Q(1,3)<=share.lo<share.hi<=Q(2,3) or c_dim not in fingers or not 0<c<2):
            return False
        # sin(yaw) < 1 ensures c <= M*z/(1+z) forces M>2c.
        if sine(family.yaw).hi>=1:
            return False
        radial=_read_range(packet["radial_min_product"])
        yaw=_read_range(packet["yaw_max_product"])
        if not all(_root_bracket(family,c,bound,small) and _root_width(family,c,bound,small)
                   for bound,small in ((radial,True),(yaw,False))):
            return False
        inside=_map_products(radial.hi,yaw.lo,share,True)
        possible=_map_products(radial.lo,yaw.hi,share,False)
        identity={"total":str(total),"share":share.json(),"finger":fingers.json(),"source":packet_u(q,total)}
        expected={"schema":"uru.02f5a.central-share-cut.v1","revision":REVISION,
                  "scope":"fixed-finger-profile-existence","method":"finite-axial-central-product-intersection",
                  "cell_id":digest(identity),"domain":identity,"finger":str(c_dim),"normalized_finger":str(c),
                  "radial_min_product":radial.json(),"yaw_max_product":yaw.json(),
                  "included_closed_share":inside,"possible_closed_share":possible,
                  "status":"NONEMPTY" if inside else "OPEN" if possible else "EMPTY",
                  "contacts":"closed inequalities; undirected root overlap remains OPEN"}
        return _expect(packet,expected)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
