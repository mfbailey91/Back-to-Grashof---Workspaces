"""Physical certificates for the D07 topology lanes."""
from fractions import Fraction as Q
from itertools import product

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f3.directions import heading
from ..uru_02f5g import disk_cover, domain
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g1.parameter_experiments import propose as prior_guards

N = I.point
WRIST_PAIRS = ((Q(150), Q(150)), (Q(150), Q(165)), (Q(165), Q(150)))
DISK_POLICY = {"budget": 4096, "max_depth": 22}
WIRE_GRID = 2**42
WRIST_SCHEMA = "uru.02g2.d07.full-shoulder.v1"
COUPLED_SCHEMA = "uru.02g2.d07.coupled.v1"
TERMS = ("shoulder-shoulder", "wrist-wrist", "shoulder-positive-wrist-negative",
         "wrist-positive-shoulder-negative")


def outward(value):
    lo = Q(value.lo * WIRE_GRID // 1 - 1, WIRE_GRID)
    hi = Q(-(-value.hi * WIRE_GRID // 1) + 1, WIRE_GRID)
    return I(lo, hi).json()


def term_enclosures(terms):
    return {name: outward(value) for name, value in terms.items()}


def intersect_bounds(*values):
    return I(max(v.lo for v in values), max(v.hi for v in values))


def inverse_t(lengths, t):
    a, b, _ = lengths
    bt = t.scale(b)
    return root(N(a*a-b*b) + bt.square()) - bt


def arm_name(model):
    return next(name for name, lengths in ARMS.items() if lengths == model.lengths)


def wrist_basics(model):
    a, b, c = model.lengths
    _, U, V = model.half_ranges
    m, M, _, _, h0 = domain.dimensions(model.lengths)
    C, Z = trig(180-V, True)
    L = trig(180-U, True)[0] * C
    return m, M, h0, C, Z, L, inverse_t(model.lengths, C)


def axis_witnesses(model, axial):
    return [{"tip": [str(sign*axial), "0", "0"],
             "disk": disk_cover.propose(model, (sign*axial, Q(0), Q(0)), **DISK_POLICY)}
            for sign in (-1, 1)]


def full_shoulder(model):
    """Build a two-component proof packet on its exact mechanical guard."""
    S, U, V = model.half_ranges
    if S != 180 or (U, V) not in WRIST_PAIRS:
        raise ValueError("expected a full shoulder and a selected short wrist pair")
    a, b, c = model.lengths
    arm = arm_name(model)
    m, M, h0, C, Z, L, s0 = wrist_basics(model)
    inner = intersect_bounds(m + N(c), h0, s0 + N(c))
    outer = M - N(c)
    terms = {"elbow_inner": m, "elbow_outer": M, "yaw_floor": h0,
             "outward_wrist_floor": s0, "wrist_cosine_threshold": L,
             "r_outer": outer}
    if arm in ("02", "10"):
        lower = max(m.lo, h0.lo-c, s0.lo)
        t_low = domain.back(N(lower), model.lengths)
        t_high = domain.back(N(M.hi), model.lengths)
        separation = L - intersect_bounds(t_low, -t_high)
        if separation.lo <= 0:
            raise ValueError("uniform wrist separation not certified")
        terms.update({"r_inner": inner, "wrist_separation": separation})
        axial = Q("1.2")
        method = "uniform-wrist-separation"
        extra = False
    else:
        span = root(L.square()+Z.square())
        s_star = inverse_t(model.lengths, domain.ratio(L, span))
        r0 = s0 + N(c)
        r_star2 = s_star.square()+N(c*c)+(s_star*span).scale(2*c)
        r_star = root(r_star2)
        gap = r_star2 - r0.square()
        extra = gap.lo > 0
        if not extra and gap.hi >= 0:
            raise ValueError("second wrist bound ordering unresolved")
        if extra:
            inner = r_star
        else:
            inner = r0
        method = "double-wrist-strip" if extra else "outward-wrist-floor"
        terms.update({"r_inner": inner, "strip_rear_span": span, "strip_wrist_upper": s_star,
                      "outward_radius": r0, "second_radius": r_star, "second_minus_outward_squared": gap})
        axial = Q("1.268") if extra else Q("1.267")
    return {"schema": WRIST_SCHEMA, "task": "full-pointing", "physical_id": model.identity,
            "method": method, "bounds": term_enclosures(terms),
            "endpoint": "closed", "components": 2,
            "attainment": "connected-open-planar-shoulder-normal-strip" if extra else None,
            "witnesses": axis_witnesses(model, axial)}


def control_inputs():
    return [(admits(profile(ARMS["06"], (S, 150, 150))), (Q("1.267"), Q(0), Q(0)), ray)
            for S, ray in product((160, 170, 180), ((1, 0, 0), (2419, 900, 0)))]


def ray_controls():
    return [{"physical_id": model.identity, "tip": list(map(str, tip)), "ray": list(ray),
             "proof": heading(model.query(tip), ray)}
            for model, tip, ray in control_inputs()]


def cosine_gamma(model, s):
    a, b, _ = model.lengths
    return domain.ratio(s.square()+N(a*a-b*b), s.scale(2*a))


def length_span(model):
    a, b, c = model.lengths
    m, M, h0, _, _, _, s0 = wrist_basics(model)
    return I(max(m.lo,h0.lo-c,s0.lo), M.hi), I(max(m.hi, h0.hi-c, s0.hi), M.lo)


def shoulder_gap(model, span):
    S, _, _ = model.half_ranges
    return trig(180-S, True)[0] - intersect_bounds(cosine_gamma(model, N(span.lo)),
                                                    cosine_gamma(model, N(span.hi)))


def wrist_edge(model, edge, parameter):
    _, U, V = model.half_ranges
    C4, _ = trig(180-U, True)
    C5, S5 = trig(180-V, True)
    if edge in ("planar", "swivel"):
        normal = S5*(parameter.scale(2)-N(1))
        reach = root(N(1)-normal.square())
        return (reach if edge=="planar" else C4*reach), normal
    low = C4*C5
    return low+(C5-low)*parameter, (S5 if edge=="upper-bend" else -S5)


EDGES = ("planar", "swivel", "lower-bend", "upper-bend")


def area(model, s2):
    a, b, _ = model.lengths
    return root(N(4*a*a*b*b)-(s2-N(a*a+b*b)).square())


def radius_image(model, s, P, T):
    a,b,c = model.lengths
    x=s.square()
    return (x+N(c*c)+(P*(N(a*a-b*b)-x)+T*area(model,x)).scale(c/b))


def root_cover(model, span, radial, P, T):
    """Bracket the family of roots using monotonicity checked separately."""
    low, high = span.lo, span.hi
    want = radial.square()
    if radius_image(model, N(low), P, T).hi >= want.lo:
        return None, "lower-endpoint-overlap"
    if radius_image(model, N(high), P, T).lo <= want.hi:
        return None, "upper-endpoint-overlap"
    left, right = low, high
    for _ in range(20):
        midpoint = (left+right)/2
        if radius_image(model,N(midpoint),P,T).hi < want.lo:
            left = midpoint
        else:
            right = midpoint
    lower = left
    left, right = lower, high
    for _ in range(20):
        midpoint = (left+right)/2
        if radius_image(model,N(midpoint),P,T).lo > want.hi:
            right = midpoint
        else:
            left = midpoint
    return I(lower,right), None


def edge_heights(model, roots, P, T):
    a,b,c = model.lengths
    S,_,_ = model.half_ranges
    K=a*a-b*b
    s2=roots.square()
    det=area(model,s2)
    cg=domain.ratio(s2+N(K), roots.scale(2*a))
    sg=domain.ratio(det, roots.scale(2*a))
    t=domain.ratio(N(K)-s2, roots.scale(2*b))
    u=domain.ratio(det, roots.scale(2*b))
    C,E=trig(180-S,True)
    center=roots+(P*t+T*u).scale(c)
    offset=(P*u-T*t).scale(c)
    return tuple(center*(sg*C+cg*E.scale(sign))+offset*(cg*C-sg*E.scale(sign))
                 for sign in (-1,1))


def radial_cell(model):
    _, _, c=model.lengths
    _, M, *_=wrist_basics(model)
    far=(M.lo-c)*1000 // 1
    return I(Q(far-2,1000),Q(far-1,1000))


def backward_probe(model, radius):
    """Test the proposed 5-degree construction on the admitted tip wedge."""
    a,b,c=model.lengths
    r=N(radius)
    K=a*a-b*b
    s2=(r.square()-N(c*c+c*K/b)).scale(b/(b-c))
    s=root(s2)
    h0=wrist_basics(model)[2]
    cg=cosine_gamma(model,s)
    sg=domain.ratio(area(model,s2),s.scale(2*a))
    t=domain.ratio(N(K)-s2,s.scale(2*b))
    u=domain.ratio(area(model,s2),s.scale(2*b))
    C,T=trig(5,True)
    height=(s+t.scale(c))*(sg*C-cg*T)+u.scale(c)*(cg*C+sg*T)
    cap=root(r.square()-h0.square())
    return {"radius":str(radius), "shoulder_offset_deg":"-5", "wrist_radius":outward(s),
            "absolute_height":outward(height), "yaw_maximum_height":outward(cap),
            "outside_yaw_wedge":height.lo>cap.hi}


def height_order(height, cap):
    if height.lo>cap.hi:
        return "above-yaw-cap"
    if height.hi < -cap.hi:
        return "below-yaw-cap"
    if -cap.lo<=height.lo<=height.hi<=cap.lo:
        return "within-yaw-height-range"
    return "yaw-crossing-unisolated"


def coupled(model):
    """Check local constraints. Emit no claimed connectivity of their projection."""
    S,U,V=model.half_ranges
    if S not in (160,170) or U not in (150,165) or V not in (150,165):
        raise ValueError("unsupported coupled profile")
    cover, inside=length_span(model)
    trial=radial_cell(model)
    _,M,h0,*_=wrist_basics(model)
    cap=root(trial.square()-h0.square())
    cells=[]
    for edge in EDGES:
        parameter=I(Q(7,16),Q(9,16))
        P,T=wrist_edge(model,edge,parameter)
        roots,gap=root_cover(model,inside,trial,P,T)
        heights=edge_heights(model,roots,P,T) if roots is not None else None
        cells.append({"edge":edge,"parameter":parameter.json(),"inverse_root":roots.json() if roots else None,
                      "contact_heights":[outward(z) for z in heights] if heights else None,
                      "cap_order":[height_order(I(*map(Q,outward(z))),cap) for z in heights] if heights else None,
                      "first_limit":gap})
    sep=shoulder_gap(model,cover)
    no_wrist=domain.wrist_cover(model)[0]
    deleted=[name for name,remove in (("shoulder-shoulder",sep.lo>0),("wrist-wrist",no_wrist)) if remove]
    planar=backward_probe(model,trial.hi) if arm_name(model)=="02" else None
    a,b,c=model.lengths
    tight=min(cover.hi,max(cover.lo,root(N(a*a-b*b)).lo))
    angle={"cosine_at_radius_min":outward(cosine_gamma(model,N(cover.lo))),
           "cosine_at_radius_max":outward(cosine_gamma(model,N(cover.hi))),
           "cosine_near_stationary_symmetry":outward(cosine_gamma(model,N(tight))),
           "cosine_global_lower":outward(root(N(a*a-b*b)).scale(1/a)),
           "sin_latitude_cap":outward(domain.ratio(cap,trial))}
    gamma_min=root(N(a*a-b*b)).lo/a
    gamma_max=max(cosine_gamma(model,N(s)).hi for s in (cover.lo,cover.hi))
    angle_screen={"gamma_strictly_between_43_and_49":trig(Q(49),True)[0].hi<gamma_min and
                  gamma_max<trig(Q(43),True)[0].lo,
                  "latitude_strictly_below_45":(M.hi-c)*trig(Q(45),True)[0].hi<h0.lo}
    return {"schema":COUPLED_SCHEMA,"physical_id":model.identity,"derivative_guard":prior_guards(model),
            "radius_of_wrist":cover.json(),"cosine_separation":outward(sep),"eliminated":deleted,
            "remaining":[key for key in TERMS if key not in deleted],"radial_cell":trial.json(),
            "directed_assembly_pair":["positive-elbow-shoulder","negative-elbow-wrist"],
            "tracked_cells":cells,"angle_bounds":angle,"angle_screen":angle_screen,"planar_five_degree":planar}
