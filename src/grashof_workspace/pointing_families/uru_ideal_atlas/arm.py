"""Ideal URU arm images and the primary yaw/elbow inverse chart."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import pairwise

from .circular import AngleSet, AngularPrecisionError
from .model import Lift, Query, WristContact, validate_lift
from .wrist import wrist_lifts


def _sincos(angle: float) -> tuple[float, float]:
    """Respect representable canonical cardinal angles in exact contacts."""
    t = math.remainder(angle, math.tau)
    if t == 0.0:
        return 0.0, 1.0
    if abs(t) == math.pi:
        return 0.0, -1.0
    if abs(t) == math.pi / 2:
        return math.copysign(1.0, t), 0.0
    return math.sin(t), math.cos(t)


def _radical(value: Fraction, coeff: Fraction, radicand: Fraction) -> float:
    """Evaluate a signed rational plus a square root without close cancellation."""
    sq = coeff * coeff * radicand
    if value and coeff and (value < 0) != (coeff < 0) and value * value / 4 <= sq <= 4 * value * value:
        ratio = sq / (value * value)
        return float((value * value - sq) / value) / (1 + math.sqrt(float(ratio)))
    return float(value) + math.copysign(math.sqrt(float(sq)), coeff)


def _elbow_image(low: float, high: float) -> AngleSet:
    return AngleSet.from_arcs(((low, high), (math.tau - high, math.tau - low)))


def _periodic(angle: float) -> float:
    canonical = angle % math.tau
    if canonical == math.tau:
        raise AngularPrecisionError("arm event rounds onto the angular seam")
    return canonical


def elbow(query: Query) -> AngleSet:
    """Closed image of the two cosine branches under diagonal overlap."""
    if not query.reachable:
        return AngleSet.empty()
    if query.elbow_full:
        return AngleSet.full()
    a, b, c = query.exact_lengths
    rho2 = query.rho2_exact
    base = (rho2 + c * c - a * a - b * b) / (2 * a * b)
    slope = c / (a * b)

    def angle(sign: int) -> float:
        above_minus_one = _radical(1 + base, sign * slope, rho2)
        below_plus_one = _radical(1 - base, -sign * slope, rho2)
        if above_minus_one <= 0:
            return math.pi
        if below_plus_one <= 0:
            return 0.
        return math.atan2(math.sqrt(above_minus_one * below_plus_one),
                          (above_minus_one - below_plus_one) / 2)

    result = _elbow_image(angle(1), angle(-1))
    if result.kind == "FULL":
        raise AngularPrecisionError("elbow exclusion is narrower than its stored endpoints")
    return result


def _yaw_limit(query: Query) -> tuple[Fraction, Fraction | None]:
    a, b, c = query.exact_lengths
    c2 = c * c
    j2 = min(c2, query.r2_exact)
    delta = query.rho2_exact - c2
    threshold = max(abs(a - b), abs(delta) / (a + b))
    g2, ell2 = query.rho2_exact - j2, c2 - j2
    squared_gap = threshold * threshold - g2 - ell2
    reaches_limit = squared_gap <= 0 or squared_gap * squared_gap <= 4 * g2 * ell2
    if reaches_limit:
        return j2, None
    ell = (threshold - delta / threshold) / 2
    j2 = c2 - ell * ell
    if j2 < 0:
        raise ArithmeticError("projected yaw contact contradicts the reach shell")
    return j2, abs(a - b) if threshold == abs(a - b) else a + b


def _yaw_cones(query: Query, j2: Fraction) -> tuple[tuple[float, float], ...]:
    ratio = j2 / query.r2_exact
    width = math.atan2(math.sqrt(float(ratio)), math.sqrt(float(1 - ratio)))
    theta = query.theta
    assert theta is not None
    return tuple((_periodic(midpoint - width), _periodic(midpoint + width))
                 for midpoint in (theta, theta + math.pi))


def yaw(query: Query) -> AngleSet:
    """Closed yaw cones from the monotone projected four-bar closure."""
    if not query.reachable:
        return AngleSet.empty()
    r2 = query.r2_exact
    j2, _ = _yaw_limit(query)
    if j2 == r2:
        return AngleSet.full()
    arcs: list[tuple[float, float]] = []
    for start, end in _yaw_cones(query, j2):
        if j2 and start == end:
            raise AngularPrecisionError("positive yaw arc collapsed into its midpoint")
        arcs.extend(((start, end),) if start <= end else ((start, math.tau), (0., end)))
    result = AngleSet.from_arcs(arcs)
    if result.kind == "FULL":
        raise AngularPrecisionError("yaw exclusion is narrower than its stored endpoints")
    return result


def pitch_full_criterion(query: Query) -> bool:
    """Exact compact full-image test, including mismatched aligned bands."""
    if not query.reachable:
        return False
    a, b, c = query.exact_lengths
    rho2, r2 = query.rho2_exact, query.r2_exact
    z2 = query.z2_exact
    delta = abs(b * b + c * c - rho2 - a * a) / (2 * a)
    k = b * c / a
    if k < delta or z2 > (k-delta)**2:
        return False
    if b <= c:
        return True
    # Maximize r sqrt(1-t²)-|z t-delta|. Check t=0, the cusp, and
    # the stationary point on the increasing-linear side of the cusp.
    if r2 > (k + delta) ** 2:
        return False
    if z2 and delta**2 <= z2 and r2 * (z2 - delta * delta) > k*k*z2:
        return False
    return z2**2 > delta * delta * rho2 or rho2 <= (k + delta) ** 2


def _pitch_events(query: Query) -> list[float]:
    a, b, c = query.exact_lengths
    rho2 = query.rho2_exact
    amp2 = 4 * a * a * rho2
    base = rho2 + a * a
    events: set[float] = set()
    for sign in (-1, 1):
        center = math.atan2(query.z, sign * query.r)
        for distance in (abs(b - c), b + c):
            difference = distance * distance - base
            ratio = difference * difference / amp2
            if ratio == 1:
                events.add(_periodic(center if difference > 0 else center + math.pi))
            elif ratio < 1:
                halfwidth = math.atan2(math.sqrt(float(1 - ratio)),
                                      math.copysign(math.sqrt(float(ratio)), difference))
                events.update((_periodic(center - halfwidth), _periodic(center + halfwidth)))
    return sorted(events)


def _pitch_band(
    left: tuple[bool, bool], right: tuple[bool, bool], same_branch: bool,
) -> bool:
    if same_branch:
        return all(left) or all(right)
    return (left[0] or right[0]) and (left[1] or right[1])


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _precise_pitch_accepts(query: Query, angle: float) -> bool:
    # The exact-sign full test handles any narrower-than-double total gap.
    # Use higher precision to classify a root-free cell when evaluating its
    # midpoint in normalized binary64 nearly hits a distal contact.
    with localcontext() as context:
        context.prec = 80
        authored = query.exact_lengths
        scale = sum(authored, Fraction(0))
        a, b, c = (_decimal(v / scale) for v in authored)
        r = _decimal(query.r2_exact / (scale * scale)).sqrt()
        z = _decimal(query.z2_exact / (scale * scale)).sqrt()
        if query.z < 0:
            z = -z
        t = math.remainder(angle, math.tau)
        sa, ca = _sincos(t)
        if t in (0., math.pi / 2, -math.pi / 2, math.pi, -math.pi):
            sine, cosine = Decimal(sa), Decimal(ca)
        else:
            argument = Decimal.from_float(t)
            squared = -argument * argument
            sine_term = sine = argument
            cosine_term = cosine = Decimal(1)
            for n in range(1, 83):
                sine_term *= squared / (2 * n * (2 * n + 1))
                cosine_term *= squared / (2 * n * (2 * n - 1))
                sine += sine_term
                cosine += cosine_term
        low2, high2 = (b - c) ** 2, (b + c) ** 2
        down2 = (z + a * sine) ** 2
        one = (-r - a * cosine) ** 2 + down2
        two = (r - a * cosine) ** 2 + down2
        return _pitch_band((low2 <= one, one <= high2), (low2 <= two, two <= high2), b > c)


def _pitch_accepts(query: Query, angle: float) -> bool:
    sine, cosine = _sincos(angle)
    a, b, c = query.a, query.b, query.c
    # Compute the squared aligned distances as sums of nonnegative terms.
    d2 = tuple(math.fsum(((sign * query.r - a * cosine) ** 2, (query.z + a * sine) ** 2))
               for sign in (-1, 1))
    low2, high2 = (b - c) ** 2, (b + c) ** 2
    if min(abs(value - limit) for value in d2 for limit in (low2, high2)) <= 16 * math.ulp(1.):
        return _precise_pitch_accepts(query, angle)
    one, two = d2
    return _pitch_band((low2 <= one, one <= high2), (low2 <= two, two <= high2), b > c)


def pitch_event_partition(query: Query) -> AngleSet:
    """Check every analytical event and every root-free circular interval."""
    if not query.reachable:
        return AngleSet.empty()
    if query.rho2_exact == 0:
        return AngleSet.full()
    events = _pitch_events(query)
    if not events:
        return AngleSet.full() if _pitch_accepts(query, 0.) else AngleSet.empty()
    # Each event has an aligned witness on a closed distal contact.
    arcs = [(angle, angle) for angle in events]
    if query.c != 0:
        for lo, hi in pairwise(events):
            if _pitch_accepts(query, lo + (hi - lo) / 2):
                arcs.append((lo, hi))
        first, last = events[0], events[-1]
        if _pitch_accepts(query, last + (math.tau - last + first) / 2):
            # Use the original first endpoint. Rewrapping first+tau can
            # manufacture an ulp of open space between two closed segments.
            arcs.extend(((last, math.tau), (0., first)))
    return AngleSet.from_arcs(arcs)


def pitch(query: Query) -> AngleSet:
    """Physical shoulder pitch image, allowing off-plane connecting sweeps."""
    if pitch_full_criterion(query):
        return AngleSet.full()
    result = pitch_event_partition(query)
    if result.kind == "FULL":
        raise AngularPrecisionError("pitch exclusion is narrower than its stored endpoints")
    return result


@dataclass(frozen=True, slots=True)
class Projected:
    """Yaw-local projected terminal and ground lengths in normalized units."""

    h: float
    j: float
    ground: float
    terminal: float
    diagonal: tuple[float, float]


def _near(*values: float) -> float:
    """Replay arithmetic guard, never used for an angular image sign test."""
    return 32 * math.ulp(max((1., *(abs(value) for value in values))))


def projected(query: Query, q1: float) -> Projected | None:
    available = yaw(query)
    if not available.contains(q1):
        return None
    if query.theta is None:
        h = j = 0.
    else:
        sine, cosine = _sincos(query.theta - q1)
        h, j = query.r * cosine, query.r * sine
        if available.kind != "FULL":
            j2, contact = _yaw_limit(query)
            if any(q1 % math.tau in limits for limits in _yaw_cones(query, j2)):
                # Recover the algebraic endpoint from its squared lateral
                # component. Inverting the printed yaw with sin and then
                # taking a near-zero terminal square root can miss tangency.
                scale = sum(query.exact_lengths, Fraction(0))
                scale2 = scale * scale
                h = math.copysign(math.sqrt(float((query.r2_exact - j2) / scale2)), cosine)
                j = math.copysign(math.sqrt(float(j2 / scale2)), sine)
                ground = math.sqrt(float((query.rho2_exact - j2) / scale2))
                terminal = math.sqrt(float((query.exact_lengths[2] ** 2 - j2) / scale2))
                distance = ground if contact is None else float(contact / scale)
                return Projected(h, j, ground, terminal, (distance, distance))
    c = query.c
    terminal = math.sqrt(max(0., (c - abs(j)) * (c + abs(j))))
    ground = math.hypot(h, query.z)
    lo = max(abs(ground - terminal), abs(query.a - query.b))
    hi = min(ground + terminal, query.a + query.b)
    if lo > hi:
        # A closed image endpoint can round on either side of the diagonal.
        if lo - hi > _near(lo, hi):
            return None
        lo = hi = (lo + hi) / 2
    return Projected(h, j, ground, terminal, (lo, hi))


def elbow_at_yaw(query: Query, q1: float) -> AngleSet:
    """Conditional image for the linked yaw/elbow configuration map."""
    plane = projected(query, q1)
    if plane is None:
        return AngleSet.empty()
    if plane.j == 0:
        return elbow(query)
    a, b = query.a, query.b
    shortest, longest = abs(a - b), a + b

    def angle(distance: float) -> float:
        plus = max(0., (distance - shortest) * (distance + shortest))
        minus = max(0., (longest - distance) * (longest + distance))
        return 2 * math.atan2(math.sqrt(minus), math.sqrt(plus))

    lo, hi = plane.diagonal
    return _elbow_image(angle(hi), angle(lo))


def _zero_ground_contact(query: Query, h: float, j: float, down: float) -> WristContact | None:
    """Keep the exact terminal event at a coincident projected ground."""
    if h or query.z2_exact:
        return None
    a, b, c = query.exact_lengths
    scale = a+b+c
    x = (query.rho2_exact+a*a-b*b-c*c)/(2*b*scale)
    y2 = query.r2_exact/scale**2
    z2 = (c/scale)**2-x*x-y2
    if z2 < 0 or z2 and not down or y2 and not j:
        return None
    sy = (j>0)-(j<0)
    sz = (down<0)-(down>0)
    return WristContact(query.identity,"zero projected ground",
                        (str(x),"0","0"),(str(y2),"0","0"),(str(z2),"0","0"),(sy,sz))


def _tip_lifts(
    query: Query, q1: float, q2: float, q3: float, wrist: complex, h: float, j: float,
    *, chart: str, branch: str, free: tuple[int, ...] = (), wrist_yaw: float | None = None,
) -> tuple[Lift, ...]:
    if query.c == 0:
        return (Lift((q1, q2, q3, wrist_yaw or 0., 0.), chart, branch + "/zero-offset",
                     (*free, 4, 5)),)
    sine, cosine = _sincos(q2 + q3)
    terminal = complex(h, -query.z) - wrist
    local = terminal * complex(cosine, -sine)
    hor = math.hypot(local.real, j)
    if abs(math.hypot(hor, local.imag) - query.c) > _near(query.c):
        return ()
    if hor <= 8 * math.ulp(max(query.c, abs(query.a), abs(query.b))):
        pose = (q1, q2, q3, wrist_yaw or 0., math.copysign(math.pi / 2, local.imag))
        matches = wrist_lifts(query,pose[3],pose[4])
        for candidate in matches:
            if all(i+1 in candidate.free or abs(math.remainder(got-want,math.tau))<=1e-12
                   for i,(got,want) in enumerate(zip(pose,candidate.angles,strict=True))):
                return (Lift(pose,chart,branch+"/pole",(*free,4),candidate.wrist_contact),)
        if not hor:
            return ()
    contact = _zero_ground_contact(query,h,j,local.imag)
    q4 = math.atan2(j, local.real)
    q5 = math.atan2(local.imag, hor)
    alternate = (q1, q2, q3, math.remainder(q4 + math.pi, math.tau),
                 math.remainder(math.pi - q5, math.tau))
    return (Lift((q1, q2, q3, q4, q5), chart, branch + "/direct", free,contact),
            Lift(alternate, chart, branch + "/reflected", free,contact))


def _intersection_angles(ground: float, diagonal: float, terminal: float) -> tuple[float, ...]:
    """Angles of a circle intersection relative to the target centerline."""
    distance = abs(ground - diagonal)
    left = (terminal - distance) * (terminal + distance)
    total = ground + diagonal
    right = (total - terminal) * (total + terminal)
    # Caller has checked closure and the free-circle cases.
    halfwidth = 2 * math.atan2(math.sqrt(max(0., left)), math.sqrt(max(0., right)))
    return (halfwidth,) if halfwidth in (0., math.pi) else (halfwidth, -halfwidth)


def _cardinal_intersection(
    query: Query, yaw_angle: float, elbow_angle: float,
) -> tuple[float, ...] | None:
    """Resolve exact aligned/transverse circle contacts before rounding their sides."""
    sine, cosine = _sincos((query.theta or 0.) - yaw_angle)
    if query.theta is not None and sine and cosine:
        return None
    elbow_sine, elbow_cosine = _sincos(elbow_angle)
    if elbow_sine and elbow_cosine:
        return None
    a, b, c = query.exact_lengths
    j2 = query.r2_exact if query.theta is not None and not cosine else Fraction(0)
    ground2 = query.rho2_exact - j2
    terminal2 = c*c - j2
    diagonal2 = a*a + b*b + 2*a*b*int(elbow_cosine)
    if ground2 == 0 or diagonal2 == 0:
        return None
    numerator = ground2 + diagonal2 - terminal2
    cross2 = 4*ground2*diagonal2 - numerator*numerator
    if terminal2 < 0 or cross2 < 0:
        return ()
    scale4 = (a+b+c)**4
    angle = math.atan2(math.sqrt(float(cross2/scale4)), float(numerator/(a+b+c)**2))
    return (angle,) if cross2 == 0 else (angle, -angle)


def primary_lifts(
    query: Query, q1: float, q3: float, *, shoulder: float | None = None,
    wrist_yaw: float | None = None, wrist_pitch: float | None = None,
) -> tuple[Lift, ...]:
    """All finite branches and free families, optionally replaying a supplied pole lift."""
    if not elbow(query).contains(q3):
        return ()
    plane = projected(query, q1)
    if plane is None:
        return ()
    bend = math.remainder(q3, math.tau)
    half_sin, half_cos = _sincos(bend / 2)
    a, b, c = query.exact_lengths
    scale = a + b + c
    # The half-angle form retains small real components near a folded equal
    # pair. Computing a+b*cos(q3) directly loses them to cancellation.
    proximal = complex(float((a - b) / scale) + 2 * query.b * half_cos * half_cos,
                       2 * query.b * half_sin * half_cos)
    diagonal = abs(proximal)
    lo, hi = plane.diagonal
    if not lo - _near(lo) <= diagonal <= hi + _near(hi):
        return ()
    ground = complex(plane.h, -query.z)
    free = diagonal == 0 or plane.ground == 0
    result: list[Lift] = []
    if wrist_pitch is not None and abs(plane.j) <= _near(query.c):
        _, cosine = _sincos(wrist_pitch)
        if not cosine and c:
            # The signed inverse checks the generating event exactly, then
            # selects this yaw and elbow branch rather than trusting its residual.
            for source in wrist_lifts(query,wrist_yaw or 0.,wrist_pitch):
                if any(i+1 not in source.free and abs(math.remainder(got-want,math.tau))>1e-12
                       for i,got,want in ((0,q1,source.angles[0]),(2,q3,source.angles[2]))):
                    continue
                lifted_q2 = source.angles[1]
                if shoulder is not None:
                    lifted_q2 = (shoulder if 2 in source.free else lifted_q2 +
                                 math.tau*round((shoulder-lifted_q2)/math.tau))
                hinted = Lift((q1,lifted_q2,q3,wrist_yaw or 0.,wrist_pitch),
                              "yaw-elbow","source-pole",source.free,source.wrist_contact)
                if validate_lift(query,hinted) is not None:
                    result.append(hinted)
    candidates: tuple[tuple[float, str], ...]
    if free:
        candidates = ((shoulder or 0., "zero-diagonal" if diagonal == 0 else "coincident"),)
    else:
        offsets: tuple[float, ...]
        exact_contact = _cardinal_intersection(query, q1, bend)
        if exact_contact is not None:
            offsets = exact_contact
        elif diagonal < 1e-4 * max(query.a, query.b):
            # The rounded plane lengths can differ by only a few significant
            # bits near a fold. Here use the exact yaw-invariant g²-ell².
            numerator = diagonal ** 2 + float((query.rho2_exact - c * c) / (scale * scale))
            denominator = 2 * plane.ground * diagonal
            width = math.atan2(
                math.sqrt(max(0., (denominator - numerator) * (denominator + numerator))), numerator,
            )
            offsets = (width,) if width in (0., math.pi) else (width, -width)
        else:
            offsets = _intersection_angles(plane.ground, diagonal, plane.terminal)
        base = math.atan2(ground.imag, ground.real) - math.atan2(proximal.imag, proximal.real)
        if not offsets:
            return ()
        names = ("contact",) if len(offsets) == 1 else ("elbow-plane+", "elbow-plane-")
        candidates = tuple((base + offset, branch) for offset, branch in zip(offsets, names, strict=True))
    for q2, branch in candidates:
        sine, cosine = _sincos(q2)
        wrist = proximal * complex(cosine, sine)
        result.extend(_tip_lifts(query, q1, q2, q3, wrist, plane.h, plane.j,
                                 chart="yaw-elbow", branch=branch, free=(2,) if free else (),
                                 wrist_yaw=wrist_yaw))
    return tuple(result)


def _direction(angle: float) -> complex:
    sine, cosine = _sincos(angle)
    return complex(cosine, sine)


def _arg(value: complex) -> float:
    return math.atan2(value.imag, value.real)


def _segment_roots(
    start: float, end: float, constant: float, cosine: float, sine: float, target: float,
) -> tuple[float, ...]:
    amplitude = math.hypot(cosine, sine)
    if not amplitude:
        return (start,) if abs(constant - target) <= _near(constant, target) else ()
    ratio = (target - constant) / amplitude
    if abs(ratio) > 1 + _near(ratio):
        return ()
    offset = math.acos(max(-1., min(1., ratio)))
    center = math.atan2(sine, cosine)
    lo, hi = sorted((start, end))
    result = set()
    for t in (center + offset, center - offset):
        root = t + math.tau * math.ceil((lo - t - _near(lo)) / math.tau)
        if lo - _near(lo) <= root <= hi + _near(hi):
            result.add(min(hi, max(lo, root)))
    return tuple(sorted(result))


def _lift_pitch(query: Query, q2: float) -> tuple[Lift, ...]:
    if not pitch(query).contains(q2):
        return ()
    a, b, c = query.a, query.b, query.c
    first = a * _direction(q2)
    theta = 0. if query.theta is None else query.theta
    # The aligned yaws attain the global minimum and maximum elbow circles.
    meridians = ((theta, query.r), (theta + math.pi, -query.r)) if query.r else ((theta, 0.),)
    aligned = tuple((q1, complex(h, -query.z) - first) for q1, h in meridians)
    free_yaw = (1,) if query.theta is None else ()

    def finish(q1: float, forearm: float, branch: str, free: tuple[int, ...] = ()) -> tuple[Lift, ...]:
        sine, cosine = _sincos(theta - q1)
        return _tip_lifts(query, q1, q2, forearm - q2, first + b * _direction(forearm),
                          query.r * cosine, query.r * sine, chart="shoulder-pitch", branch=branch,
                          free=(*free_yaw, *free))

    result: list[Lift] = []
    for q1, ground in aligned:
        d = abs(ground)
        if not abs(d - b) - _near(d, b) <= c <= d + b + _near(d, b):
            continue
        if not d:
            result.extend(finish(q1, q2, "free-forearm", free=(3,)))
        else:
            for offset in _intersection_angles(d, b, c):
                result.extend(finish(q1, _arg(ground) + offset, "aligned"))
    if result:
        return tuple(result)

    # Join the far and near configurations by turning the forearm, then
    # yaw. Each segment has exactly the sinusoidal form solved here.
    q_far, g_far = max(aligned, key=lambda pair: abs(pair[1]))
    q_near, g_near = min(aligned, key=lambda pair: abs(abs(pair[1]) - b))
    t_far, t_near = _arg(-g_far), _arg(g_near)
    end = t_far + math.remainder(t_near - t_far, math.tau)
    for t in _segment_roots(t_far, end, abs(g_far) ** 2 + b * b,
                            -2 * b * g_far.real, -2 * b * g_far.imag, c * c):
        result.extend(finish(q_far, t, "forearm-crossing"))
    wrist = first + b * _direction(t_near)
    constant = query.r ** 2 + wrist.real ** 2 + (query.z + wrist.imag) ** 2
    for t in _segment_roots(q_far - theta, q_near - theta,
                            constant, -2 * query.r * wrist.real, 0., c * c):
        result.extend(finish(theta + t, t_near, "yaw-crossing"))
    return tuple(result)


def lift_arm(query: Query, joint: int, angle: float) -> tuple[Lift, ...]:
    """Return chart representatives at a requested physical arm angle."""
    if joint == 2:
        return _lift_pitch(query, angle)
    if joint == 3:
        if query.theta is not None:
            return primary_lifts(query, query.theta, angle)
        return tuple(replace(lift, free=(1, *lift.free))
                     for lift in primary_lifts(query, 0., angle))
    if joint != 1:
        raise ValueError("arm joints are numbered 1 through 3")
    conditional = elbow_at_yaw(query, angle)
    return tuple(lift for lo, hi in conditional.arcs
                 for lift in primary_lifts(query, angle, lo + (hi - lo) / 2))
