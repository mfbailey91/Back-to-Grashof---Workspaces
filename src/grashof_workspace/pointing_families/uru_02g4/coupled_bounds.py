"""Directed interval checks for the selected mixed-band projections."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f5g.reader import constants, quotient
from ..uru_02g2.topology_reader import require

N = I.point
SPLIT = Q(13, 20)
MAX_DEPTH = 30
MAX_WORK = 40_000


def radius_bounds(model):
    _, _, c = model.lengths
    m, M, _, _, h, floor = constants(model)
    lower = I(max(m.lo+c, h.lo, floor.lo+c), max(m.hi+c, h.hi, floor.hi+c))
    return lower, M-N(c), h


def global_checks(model):
    """Independent uniform existence, uniqueness, and branch guards."""
    a, b, c = model.lengths
    S, _, V = model.half_ranges
    lower, upper, h = radius_bounds(model)
    _, M, _, _, _, _ = constants(model)
    lo, hi = lower.lo-c, M.hi
    K, H = a*a-b*b, a*a+b*b
    C, E = trig(180-S, True)
    sine = trig(180-V, True)[1]
    x = (lo*lo+K)*C.lo-2*a*c
    d2 = (2*a*b)**2-(lo*lo-H)**2
    discriminant = root(N(d2))
    # s cos(gamma + eta)>c, from a positive side of the squared
    # inequality and its increasing convex residual in w=s².
    residual = x*x-E.hi**2*d2
    slope = 2*C.lo*x+2*E.hi**2*(lo*lo-H)
    # dr²/dw for fixed local wrist coordinates, worst at the smallest s.
    jac = 1-c/b*(1+sine.hi*(H-lo*lo)/discriminant.lo)
    terms = {
        "radial_width": upper.lo-lower.hi,
        "yaw_floor_positive": h.lo-c,
        "positive_shoulder_clearance": a*C.lo-b,
        "double_shoulder_separation": C.lo-max((s+K/s)/(2*a) for s in (lo, hi)),
        "forward_unsquared": x, "forward_squared": residual,
        "forward_residual_slope": slope, "root_derivative": jac,
    }
    require(a>b>c>0 and H>hi*hi and lo>a-b and hi<a+b
            and all(value>0 for value in terms.values()), "global mixed-band guard not proved")
    return terms


def starting_boxes(model):
    _, _, c = model.lengths
    _, M, _, _, _, _ = constants(model)
    lower, _, _ = radius_bounds(model)
    _, U, V = model.half_ranges
    cv, sv = trig(180-V, True)
    cu = trig(180-U, True)[0]
    start, finish = lower.lo-c, M.hi
    tail = (I(-sv.hi, sv.hi), I((cu*cv).lo, Q(1)))
    if c == Q(1, 20):
        require(start<SPLIT<finish, "changed polar activation split")
        return {"below-split": (I(start, SPLIT), *tail), "above-split": (I(SPLIT, finish), *tail)}
    return {"all-radii": (I(start, finish), *tail)}


def coordinates(model, s):
    a, b, _ = model.lengths
    K = a*a-b*b
    endpoint = [(v+K/v)/(2*a) for v in (s.lo, s.hi)]
    cos_min = root(N(K)).lo/a if s.lo*s.lo <= K <= s.hi*s.hi else min(endpoint)
    cos_gamma = I(cos_min, max(endpoint))
    fore = I((K/s.hi-s.hi)/(2*b), (K/s.lo-s.lo)/(2*b))
    return cos_gamma, root(N(1)-cos_gamma.square()), fore, root(N(1)-fore.square())


def endpoint_terms(model, box, *, reader):
    s, T, P = box
    a, b, c = model.lengths
    S, _, _ = model.half_ranges
    w = s.square()
    H, K = a*a+b*b, a*a-b*b
    C, E = trig(180-S, True)
    lo, hi, yaw = radius_bounds(model)
    if reader:
        det = root((N((a+b)**2)-w)*(w-N((a-b)**2)))
        cg, sg = quotient(w+N(K), s.scale(2*a)), quotient(det, s.scale(2*a))
        fore, normal = quotient(N(K)-w, s.scale(2*b)), quotient(det, s.scale(2*b))
        rad2 = w+N(c*c)+((N(K)-w)*P+det*T).scale(c/b)
    else:
        cg, sg, fore, normal = coordinates(model, s)
        rad2 = w+N(c*c)+(s*(fore*P+normal*T)).scale(2*c)
    # Pruning uses an interval bound over the complete box.
    if rad2.hi < lo.lo**2 or rad2.lo > hi.hi**2:
        return {"outside_radial_domain": max(lo.lo**2-rad2.hi, rad2.lo-hi.hi**2)}
    lower_c, lower_s = cg*C+sg*E, sg*C-cg*E
    upper_c, upper_s = cg*C-sg*E, sg*C+cg*E
    gamma_prime = quotient(quotient(N(K), w)-N(1), sg).scale(1/(2*a))
    fore_prime = (N(1)+quotient(N(K), w)).scale(-1/(2*b))
    if reader:
        # Resolve the wrist displacement directly in horizontal/vertical
        # axes as a difference of the forearm and shoulder angles.
        lower_sine = normal*lower_c+fore*lower_s
        lower_cosine = -fore*lower_c+normal*lower_s
        upper_sine = normal*upper_c+fore*upper_s
        upper_cosine = -fore*upper_c+normal*upper_s
        z_low = s*lower_s+(P*lower_sine+T*lower_cosine).scale(c)
        x_high = s*upper_c+(-P*upper_cosine+T*upper_sine).scale(c)
        beta_prime = quotient(fore_prime, normal)
        x_prime = upper_c-s*upper_s*gamma_prime+(P*upper_sine+T*upper_cosine).scale(c)*(beta_prime-gamma_prime)
    else:
        D = s+(fore*P+normal*T).scale(c)
        V = (normal*P-fore*T).scale(c)
        normal_prime = quotient(-fore*fore_prime, normal)
        Dp = N(1)+(fore_prime*P+normal_prime*T).scale(c)
        Vp = (normal_prime*P-fore_prime*T).scale(c)
        z_low = D*lower_s+V*lower_c
        x_high = D*upper_c-V*upper_s
        x_prime = Dp*upper_c-Vp*upper_s-(D*upper_s+V*upper_c)*gamma_prime
    lateral_square = (N(1)-T.square()-P.square()).scale(c*c)
    return {"lower_height": z_low, "polar_full": x_high-yaw,
            "polar_absent": yaw.square()-x_high.square()-lateral_square, "polar_growth": x_prime}


def checked_terms(model, mode, box, *, reader):
    try:
        terms = endpoint_terms(model, box, reader=reader)
    except (ValueError, ArithmeticError):
        return None
    if "outside_radial_domain" in terms:
        return terms
    polar = {"all-radii": "polar_full", "below-split": "polar_absent", "above-split": "polar_growth"}[mode]
    selected = {"lower_height": terms["lower_height"], polar: terms[polar]}
    return {key: bound.lo for key, bound in selected.items()} if all(v.lo>0 for v in selected.values()) else None


def split(box, axis):
    lo, hi = box[axis].lo, box[axis].hi
    mid = (lo+hi)/2
    return (box[:axis]+(I(lo, mid),)+box[axis+1:], box[:axis]+(I(mid, hi),)+box[axis+1:])


def split_axis(box):
    return max(range(len(box)), key=lambda j:(box[j].hi-box[j].lo)*(8, 1, 2)[j])


def produce_cover(model, mode, initial):
    """Write a pre-order cover whose leaves each prove a whole closed cell."""
    pending = [(initial, 0)]
    wire = []
    while pending:
        box, depth = pending.pop()
        if checked_terms(model, mode, box, reader=False):
            wire.append(".")
        elif depth < MAX_DEPTH and len(wire) < MAX_WORK:
            axis = split_axis(box)
            wire.append(str(axis))
            left, right = split(box, axis)
            pending.extend(((right, depth+1), (left, depth+1)))
        else:
            return {"unresolved": [bound.json() for bound in box], "visits": len(wire)}
    return "".join(wire)


def reopen_cover(model, mode, initial, wire):
    require(isinstance(wire, str) and 0<len(wire)<=MAX_WORK, "invalid complete topology cover")
    pending = [(initial, 0)]
    checks = []
    for token in wire:
        require(bool(pending), "orphan topology cover token")
        box, depth = pending.pop()
        if token == ".":
            checks.append((box, 0))
        else:
            require(token in "012" and depth<MAX_DEPTH, "invalid topology cover split")
            left, right = split(box, int(token))
            pending.extend(((right, depth+1), (left, depth+1)))
    require(not pending, "topology cover omitted a closed parameter cell")
    counts = {}
    lows = {}
    work = 0
    leaves = len(checks)
    while checks:
        box, depth = checks.pop()
        require(work<MAX_WORK, "independent topology cover exhausted")
        work += 1
        result = checked_terms(model, mode, box, reader=True)
        if result:
            for key, margin in result.items():
                counts[key] = counts.get(key, 0)+1
                lows[key] = min(lows.get(key, margin), margin)
        else:
            require(depth<10, "independent topology leaf is unresolved")
            for part in split(box, split_axis(box)):
                checks.append((part, depth+1))
    return {"producer_leaves": leaves, "reader_visits": work, "checks": counts,
            "strict_margins": {key: str(value) for key, value in lows.items()}}
