"""Checked radial floors and forward-cone guards for the coupled-band cover."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f5g.reader import constants, quotient
from ..uru_02g4 import coupled_bounds as earlier

N = I.point


def lower_envelope(base, slope, curvature):
    """Lower residual on a half-line with origin at the left endpoint."""
    if curvature <= 0:
        raise ValueError("forward residual must be strictly convex")
    return base-min(slope, Q(0))**2/(4*curvature)


def polynomial_minimum(A, B, C, lo, hi):
    """Independent finite minimum, including a stationary point when present."""
    if A <= 0 or lo > hi:
        raise ValueError("invalid quadratic domain")
    stationary = -B/(2*A)
    candidates = [lo, hi]
    if lo < stationary < hi:
        candidates.append(stationary)
    return min(A*x*x+B*x+C for x in candidates)


def radial_floor(model, *, second=False, independent=False):
    lower, upper, yaw = earlier.radius_bounds(model)
    if not second:
        return lower, upper, yaw

    a, b, c = model.lengths
    _, U, V = model.half_ranges
    bend, normal = trig(180-V, True)
    projected = trig(180-U, True)[0]*bend
    magnitude = root(projected.square()+normal.square())
    scaled = quotient(projected, magnitude).scale(b)
    discriminant = root(N(a*a-b*b)+scaled.square())
    if independent:
        s = quotient(N(a*a-b*b), discriminant+scaled)
        r2 = (s+magnitude.scale(c)).square()+(N(1)-magnitude.square()).scale(c*c)
    else:
        s = discriminant-scaled
        r2 = s.square()+N(c*c)+(s*magnitude).scale(2*c)
    r = root(r2)
    if not lower.hi < r.lo < r.hi < upper.lo:
        raise ValueError("second wrist floor does not strictly order inside the shell")
    return r, upper, yaw


def geometry_guards(model, radii, *, independent=False):
    a, b, c = model.lengths
    S, _, V = model.half_ranges
    lo, hi = radii[0].lo-c, constants(model)[1].hi
    K, H = a*a-b*b, a*a+b*b
    C, E = trig(180-S, True)
    C, E = C.lo, E.hi
    w = lo*lo
    positive = (w+K)*C-2*a*c
    det2 = ((a+b)**2-w)*(w-(a-b)**2)
    curvature = C*C+E*E
    slope = 2*C*positive+2*E*E*(w-H)
    base = positive**2-E*E*det2
    minimum = lower_envelope(base, slope, curvature)
    if independent:
        B = 2*C*(C*K-2*a*c)-2*E*E*H
        constant = (C*K-2*a*c)**2+E*E*(H*H-(2*a*b)**2)
        exact = polynomial_minimum(curvature, B, constant, w, hi*hi)
        if minimum > exact or exact <= 0:
            raise ValueError("independent forward polynomial minimum is not positive")
    jac = 1-c/b*(1+trig(180-V, True)[1].hi*(H-w)/root(N(det2)).lo)
    margins = {
        "radial_width": radii[1].lo-radii[0].hi,
        "yaw_floor_positive": radii[2].lo-c,
        "positive_shoulder_clearance": a*C-b,
        "double_shoulder_separation": C-max((s+K/s)/(2*a) for s in (lo, hi)),
        "forward_unsquared": positive,
        "forward_squared_minimum": minimum,
        "root_derivative": jac,
    }
    if not (a>b>c>0 and H>hi*hi and lo>a-b and hi<a+b):
        raise ValueError("global mixed-band physical guard not proved")
    failed = [name for name, value in margins.items() if value <= 0]
    if failed:
        raise ValueError("nonpositive mixed-band guard: "+", ".join(failed))
    return margins, slope


def starting_boxes(model, radii):
    inherited = earlier.starting_boxes(model)
    return {mode: (I(max(radii[0].lo-model.lengths[2], box[0].lo), box[0].hi), *box[1:])
            for mode, box in inherited.items()}


def radius_squared(model, box, *, independent):
    a, b, c = model.lengths
    s, T, P = box
    w = s.square()
    if independent:
        det = root((N((a+b)**2)-w)*(w-N((a-b)**2)))
        return w+N(c*c)+((N(a*a-b*b)-w)*P+det*T).scale(c/b)
    _, _, t, u = earlier.coordinates(model, s)
    return w+N(c*c)+(s*(t*P+u*T)).scale(2*c)


def leaf(model, mode, box, radii, *, independent):
    lo, hi, _ = radii
    try:
        image = radius_squared(model, box, independent=independent)
        if image.hi<lo.lo**2 or image.lo>hi.hi**2:
            return {"outside_radial_domain": max(lo.lo**2-image.hi, image.lo-hi.hi**2)}
        return earlier.checked_terms(model, mode, box, reader=independent)
    except (ArithmeticError, ValueError):
        return None


def cover(model, mode, initial, radii):
    pending, wire = [(initial, 0)], []
    while pending:
        box, depth = pending.pop()
        if leaf(model, mode, box, radii, independent=False):
            wire.append(".")
        elif depth<earlier.MAX_DEPTH and len(wire)<earlier.MAX_WORK:
            axis = earlier.split_axis(box)
            wire.append(str(axis))
            left, right = earlier.split(box, axis)
            pending.extend(((right, depth+1), (left, depth+1)))
        else:
            return {"unresolved": [part.json() for part in box], "visits": len(wire)}
    return "".join(wire)


def reopen_cover(model, mode, initial, radii, wire):
    if not isinstance(wire, str) or not 1<=len(wire)<=earlier.MAX_WORK:
        raise ValueError("invalid complete topology cover")
    pending, checked = [(initial, 0)], []
    for token in wire:
        if not pending:
            raise ValueError("orphan topology cover token")
        box, depth = pending.pop()
        if token == ".":
            checked.append((box, 0))
        elif token in "012" and depth<earlier.MAX_DEPTH:
            left, right = earlier.split(box, int(token))
            pending.extend(((right, depth+1), (left, depth+1)))
        else:
            raise ValueError("invalid topology cover token")
    if pending:
        raise ValueError("topology cover omitted a closed parameter cell")

    leaves, work = len(checked), 0
    counts, lows = {}, {}
    while checked:
        box, depth = checked.pop()
        work += 1
        if work>earlier.MAX_WORK or depth>10:
            raise ValueError("independent mixed-band readback exhausted")
        result = leaf(model, mode, box, radii, independent=True)
        if result is None:
            checked.extend((part, depth+1) for part in earlier.split(box, earlier.split_axis(box)))
        else:
            for key, value in result.items():
                counts[key] = counts.get(key, 0)+1
                lows[key] = min(lows.get(key, value), value)
    return {"producer_leaves": leaves, "reader_visits": work, "checks": counts,
            "strict_margins": {key: str(value) for key, value in lows.items()}}
