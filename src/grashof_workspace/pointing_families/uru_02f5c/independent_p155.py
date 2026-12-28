"""Independent physical and scalar replay of the P155 positive and strip proof."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval, sqrt_bounds, trig
from ..uru_02f.request import digest
from .reach_geometry import profile_scope

P = Interval.point
SCOPES = frozenset(("positive-X", "negative-X-strip", "negative-X-infimum"))


def cos(angle):
    return trig(Q(angle), True)[0]


def sin(angle):
    return trig(Q(angle), True)[1]


def radical(value):
    if value.lo < 0:
        raise ValueError("strictly real square-root arguments required")
    return Interval(sqrt_bounds(value.lo).lo,sqrt_bounds(value.hi).hi)


def div(value, divisor):
    if divisor.lo <= 0:
        raise ValueError("strictly positive divisor required")
    quotients = [a / b for a in (value.lo, value.hi) for b in (divisor.lo, divisor.hi)]
    return Interval(min(quotients),max(quotients))


def conjugate_radius(a,b,angle):
    """Half-angle form anchored at the completely folded elbow."""
    return radical(P((a-b)**2) + cos(angle/2).square().scale(4*a*b))


def replay_scope(req, scope):
    """Rederive conclusions using unsigned components and independent margins."""
    if (scope not in SCOPES or profile_scope(req.physical_profile)!=(13,120,175)
            or req.query.exact_lengths!=(Q(4,3),Q(2,3),Q(1,5))):
        return None
    a,b,c = req.query.exact_lengths
    u = a*a-b*b
    inner = conjugate_radius(a,b,Q(175))
    outer = radical(P(u))
    outer_check = conjugate_radius(a,b,Q(120))
    if outer_check.hi < outer.lo or outer_check.lo > outer.hi:
        raise ValueError("inconsistent outer elbow geometry at 120 degrees")
    h0 = div(P(c), sin(13))
    s0 = h0 - P(c)
    far = outer - P(c)
    near_cos_gamma = div(s0.square() + P(u), s0.scale(2*a))
    qcap = div(P(u) - s0.square(), s0.scale(2*b))
    tmin = radical(P(1)-qcap.square())
    mean_tilt = radical(h0.square()-P(c*c))
    gamma_minus_10 = radical(P(1)-near_cos_gamma.square())*cos(10)-near_cos_gamma*sin(10)
    worst_b = tmin*cos(15).square()-qcap*sin(15)
    bump = mean_tilt*gamma_minus_10 + (worst_b*cos(20)).scale(c)
    # Bound projected wrist failure with asin(sin(15°)/cos(15°)),
    # independently from the tangent estimate in the primary packet.
    checked = {
        "yaw_sets_disjoint_at_positive_wrist_radius":h0-P(c),
        "nonempty_matched_interval":far-h0,
        "inner_elbow_redundancy":s0-inner,
        "positive_sheets_two_shoulders":P(170-90-30),
        "smaller_forearm_separation_exceeds_40":cos(20)-qcap,
        "projected_failed_wrist_angular_width_below_40":sin(20)*cos(15)-sin(15),
        "negative_shoulder_failure_intervals_disjoint":cos(10)-near_cos_gamma,
        "strict_failure_witness_B_sign":worst_b,
        "height_increases_during_negative_shoulder_failure":mean_tilt*cos(40)-sin(40).scale(c),
        "negative_strip_boundary_slack":bump-P(Q(1,50)),
    }
    if scope == "negative-X-infimum":
        split = Q(93,100)
        s = P(split-c)
        cos_floor = div(s.square()+P(u),s.scale(2*a))
        # Need comparison heights beyond the whole physical z interval to
        # eliminate the upper strict shoulder limit at each fixed radius.
        checked.update({
            "phase_under_15":mean_tilt*sin(15)-cos(15).scale(c),
            "higher_radius_gamma_above_16":cos(16)-cos_floor,
            "upper_exit_beyond_all_heights_to_split":mean_tilt*sin(20)-radical(P(split*split)-h0.square()),
            "upper_exit_beyond_all_heights_after_split":
                radical(P(split*split-c*c))*sin(26)-radical(far.square()-h0.square()),
        })
    for name, cell in checked.items():
        if cell.lo<=0:
            raise ValueError(f"independent P155 scope has no strict margin: {name}")
    body = {"schema":"uru.02f5c.p155-independent.v1","scope":scope,"physical_profile":req.physical_profile.key,
            "ordered_lengths":[str(a),str(b),str(c)],"strict_margin_lower":
            {k:str(v.lo) for k,v in checked.items()},
            "contacts":["yaw","outer shell","simultaneous below plane","simultaneous above plane"]
                       if scope=="positive-X" else ["equality of upper and lower admissible argument bounds is legal"],
            "result":"VERIFIED"}
    return {**body,"sha256":digest(body)}
