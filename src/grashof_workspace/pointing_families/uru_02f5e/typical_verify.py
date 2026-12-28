"""Independent outward reader for the Typical-90 analytic workspace."""
from fractions import Fraction as Q
from functools import lru_cache
from math import isqrt

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import digest


P = I.point
YES, NO, OPEN = "YES", "NO", "OPEN"
PHYSICAL_FIELDS = {"family", "abc", "axes", "slots", "flange", "task", "stops_deg"}


def scope(profile):
    """Reconstruct the calibrated six-axis guard without the producer."""
    try:
        if (set(profile) != PHYSICAL_FIELDS or profile["family"] != "A"
                or tuple(profile["axes"]) != ("Z","Y","Y","Z","Y","X")
                or tuple(profile["slots"]) != (0,0,1,2,2,3)
                or profile["task"] != "tip + unit tool axis, roll free"
                or profile["flange"] != "coaxial with local +X at the tip, no lateral offset"):
            return None
        stops = tuple(tuple(map(Q, domain)) for domain in profile["stops_deg"])
        if (len(stops) != 6 or stops[:5] != ((-170,170),(-90,90),(-135,135),(-180,180),(-120,120))
                or len(stops[5]) != 2 or not stops[5][0] <= 0 <= stops[5][1]):
            return None
        a,b,c = map(Q,profile["abc"])
    except (KeyError,TypeError,ValueError,ZeroDivisionError):
        return None
    return (a,b,c), stops if a >= b > 0 and 0 < c < a+b else None


def good_scope(profile):
    result = scope(profile)
    return result if result is not None and result[1] is not None else None


def i_sqrt(value):
    if value.lo == value.hi and value.lo >= 0:
        n,d = isqrt(value.lo.numerator),isqrt(value.lo.denominator)
        exact = Q(n,d)
        if exact*exact == value.lo:
            return P(exact)
    return root(I(max(value.lo,0),max(value.hi,0)))


def ibs(value):
    return I(max(0,value.lo,-value.hi), max(value.hi,-value.lo))


def positive(value):
    return I(max(0,value.lo),max(0,value.hi))


def join(values):
    return I(min(v.lo for v in values),max(v.hi for v in values))


def nonnegative(value):
    if value.lo >= 0:
        return YES
    if value.hi < 0:
        return NO
    return OPEN


def negation(grade):
    return {YES:NO,NO:YES,OPEN:OPEN}[grade]


def all_grades(*grades):
    return NO if NO in grades else OPEN if OPEN in grades else YES


def any_grade(*grades):
    return YES if YES in grades else OPEN if OPEN in grades else NO


def one_of(grade, yes_result, no_result):
    if grade == YES:
        return yes_result
    if grade == NO:
        return no_result
    return yes_result if yes_result == no_result else OPEN


@lru_cache(maxsize=32)
def constants(a,b,c):
    fold = i_sqrt(P(2))
    m2 = P(a*a+b*b) - fold.scale(a*b)
    vertex_u = fold.scale(b/2)
    vertex_v = P(a) - vertex_u
    # Complementary angles reconstruct the two rear edge unit vectors.
    edge_s = trig(Q(80),True)[0]
    edge_c = trig(Q(80),True)[1]
    return i_sqrt(m2), m2, vertex_u, vertex_v, edge_s, edge_c


def _shape(lengths, tip):
    a,b,c = lengths
    x,y,z = tip
    y,z = abs(y),abs(z)
    H = a+b
    h2,r2 = P(x*x+y*y),P(x*x+y*y+z*z)
    h,r = i_sqrt(h2),i_sqrt(r2)
    m,m2,join_u,join_v,s,C = constants(a,b,c)
    omitted = s.scale(-x)-C.scale(y)
    directly_admitted = nonnegative(-omitted)
    c2 = P(c*c)
    cap_norm2 = h2+P((z-a)**2)
    cap_norm = i_sqrt(cap_norm2)
    # The side is a closed meridian sector. Only an outward signed yaw
    # departure requires projection to its nearest allowed edge.
    excess = positive(omitted)
    side_radius = i_sqrt(r2-excess.square())
    side_gap = positive(m-side_radius)+positive(side_radius-P(H))
    side_sq = excess.square()+side_gap.square()
    inside_side = all_grades(nonnegative(P((H+c)**2)-r2),nonnegative(r+P(c)-m))
    nearest_side = one_of(directly_admitted,inside_side,nonnegative(c2-side_sq))

    # The meridian cap is the closed polar disk exterior to the inner shell.
    # Its four boundary features and the interior exhaust distance minimizers.
    inside_cap = all_grades(nonnegative(r2-m2),nonnegative(P(b*b)-cap_norm2))
    near_join = nonnegative(c2-(h-join_u).square()-(P(z)-join_v).square())
    axial_gap = positive(m-P(z))+P(max(0,z-H))
    near_axis = nonnegative(c2-h2-axial_gap.square())
    on_inner_arc = nonnegative(m.scale(z)-join_v*r)
    near_inner_arc = all_grades(on_inner_arc,nonnegative(P(c)-ibs(r-m)))
    on_outer_arc = nonnegative(P(b*(z-a))+join_u*cap_norm)
    near_outer_arc = all_grades(on_outer_arc,nonnegative(P(c)-ibs(cap_norm-P(b))))
    reach = any_grade(nearest_side,inside_cap,near_join,near_axis,near_inner_arc,near_outer_arc)

    outer_shell = nonnegative(P((H-c)**2)-r2)
    inner_shell = nonnegative(r2-(m+P(c)).square())
    # If the tip is outside the omitted sector, its maximal forward
    # projection occurs on the adjacent yaw edge. If it is in the sector,
    # that maximum is exactly h. The A=0 branch is checked separately.
    projection_to_edge = positive(C.scale(-x)+s.scale(y))
    projection = (h if directly_admitted == NO else projection_to_edge if directly_admitted == YES
                  else join((h,projection_to_edge)))
    separation2 = (P(0) if directly_admitted == NO else positive(h2-projection.square()))
    intersects = nonnegative(separation2-c2)
    no_forward_ray = YES if projection.hi == 0 else NO if projection.lo > 0 else OPEN
    polar_clearance = P(b)-i_sqrt(projection.square()+P((z-a)**2))-i_sqrt(c2-separation2)
    full = all_grades(outer_shell,inner_shell,any_grade(no_forward_ray,intersects,nonnegative(polar_clearance)))
    if full == YES and reach == NO:
        raise ValueError("Typical analytic branches contradict full implies reach")
    if full == YES:
        reach = YES
    evidence = {"signed_rear":omitted.json(),"first_link_polar_center":str(a),
                "inner_radius":m.json(),"meridian_junction":[join_u.json(),join_v.json()],
                "radial_full":[inner_shell,outer_shell],"edge_separation_squared":separation2.json(),
                "largest_forward_slice_intercept":projection.json(),"polar_full_clearance":polar_clearance.json(),
                "reach_features":{"yaw_side":nearest_side,"cap_interior":inside_cap,"cap_junction":near_join,
                                  "cap_axis":near_axis,"inner_arc":near_inner_arc,"polar_arc":near_outer_arc}}
    return reach,full,evidence


def read_point(profile,tip):
    packet = receipt(profile,tip)
    return (OPEN,OPEN) if packet is None else (packet["reach"],packet["full"])


def receipt(profile,tip):
    found = good_scope(profile)
    if found is None:
        return None
    lengths,stops = found
    tip = tuple(map(Q,tip))
    reach,full,derivation = _shape(lengths,tip)
    body = {"schema":"uru.02f5e.typical-meridian.v1","ordered_lengths":list(map(str,lengths)),
            "exact_tip":list(map(str,tip)),"literal_stops":[list(map(str,row)) for row in stops],
            "task":"roll-free local +X tool axis","workspace_question":"reach and universal pointing",
            "reach":reach,"full":full,"derivation":derivation}
    return {**body,"sha256":digest(body)}


def verify(profile,tip,packet):
    return packet is not None and packet == receipt(profile,tip)


def classification(profile):
    found = good_scope(profile)
    if found is None:
        return None
    (a,b,c),_ = found
    m,*_ = constants(a,b,c)
    H = a+b
    margin = P(H-2*c)-m
    status = "EMPTY" if margin.hi < 0 else "NONEMPTY" if margin.lo >= 0 else "OPEN"
    witness = None
    if status == "NONEMPTY":
        if margin.lo > 0:
            # Pick a rational on the analytically established positive-X radial
            # band, including tiny gaps without rushing to a rounded endpoint.
            tip_x = (m.hi+H)/2
        else:
            tip_x = H-c
        witness = receipt(profile,(tip_x,0,0))
        if witness["full"] != YES:
            raise ValueError("independent Typical existence witness failed")
    center = receipt(profile,(0,0,0))
    body = {"schema":"uru.02f5e.typical-existence.v1","ordered_lengths":list(map(str,(a,b,c))),
            "existence":status,"outer_alternative_overlap":margin.json(),"witness":witness,
            "center":{"typical_full":center["full"],"typical_receipt":center["sha256"],
                      "full_shoulder_control":"YES" if m.hi<=c else "NO" if m.lo>c else "OPEN"},
            "discarded_inner_alternative":"wrist sphere meets the obstructed open rear equator"}
    return {**body,"sha256":digest(body)}
