"""Independent replay of the long-elbow axial existence certificate."""
from __future__ import annotations

from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, trig
from ..uru_02f.request import digest
from ..uru_02f1.strict_math import ExactStops
from ..uru_02f3.rays import sqrt_value
from ..uru_02f5a.geometry import cell_input, packet_u

_TOL = Q(1, 2**54)


def _family(q, lo, hi):
    """Find literal centered physical lifts and preserve both elbow signs."""
    stops = ExactStops.read(q)
    if not stops.angle_degrees or not Q(1, 3) <= lo <= hi <= Q(2, 3):
        return None
    calibrated = []
    for joint in stops.source:
        if not joint:
            return None
        lifts = []
        for start, end in joint:
            turn = (start + end + 360) // 720
            lifts.append((start - 360 * turn, end - 360 * turn))
        calibrated.append(tuple(sorted(lifts)))
    yaw, shoulder, elbow, wrist1, wrist2 = calibrated
    if (len(yaw) != 1 or yaw[0][1] not in (13, 14, 15) or yaw[0][0] != -yaw[0][1]
            or shoulder != ((-170, 170),) or elbow != ((-175, -120), (120, 175))
            or wrist1 != ((-165, 165),) or wrist2 != ((-165, 165),)):
        return None
    return yaw[0][1]


def _s(angle):
    return trig(Q(angle), True)[1]


def _c(angle):
    return trig(Q(angle), True)[0]


def _sqrt(a):
    return I(sqrt_value(a.lo).lo, sqrt_value(a.hi).hi)


@lru_cache(maxsize=1)
def _independent_guards():
    # k(e)^2=(5+4 cos e)/3 at the extreme share. Its derivative
    # with respect to the normalized product has sign 1+2 cos e.
    def ks(e):
        return (I.point(5) + _c(e).scale(4)).scale(Q(1, 3))

    w = _s(15)
    K = I(2/(1+w.hi)-1, 2/(1+w.lo)-1)
    result = {
        "elbow_below_172": K - _sqrt(ks(172)),
        "inner_shell_redundant": K - _sqrt(ks(175)),
        "positive_projection_above_150": K - ks(150),
        "forearm_above_16_through_150": _s(46).scale(Q(1, 2)) - _s(16),
        "projected_wrist_cap": (_s(Q(123, 4)) + _s(Q(3, 4))).scale(Q(1, 2)) - w,
    }
    for e, offset in ((167, 155), (170, 161), (172, Q(657, 4))):
        result[f"offset_through_{e}"] = _s(180 - offset) - _s(e - offset).scale(2)
    for e, alpha in ((167, 7), (170, Q(9, 2))):
        # Equivalent to 2*k*(F(k)-cos alpha). Complete the square
        # using F(k)'s two positive coefficients.
        k = _sqrt(ks(e))
        result[f"tilt_monotonic_at_{e}"] = K - ks(e)
        result[f"tilt_bound_above_{e}"] = (I.point(1)-k).square() - (
            I.point(1)-ks(e))*w + (k*(I.point(1)-_c(alpha))).scale(2)
        lower_numerator = I.point(1) - w + (I.point(1) + w) * ks(e)
        if (lower_numerator.lo <= 0 or
                (lower_numerator.square() - (ks(e) * _c(alpha).square()).scale(4)).lo <= 0):
            raise ValueError("independent squared tilt comparison did not close")
    if min(v.lo for v in result.values()) <= 0:
        raise ValueError("independent long-elbow implication did not close")
    return result


def _bounds(value):
    if not isinstance(value, list) or len(value) != 2 or any(type(x) is not str for x in value):
        raise ValueError("invalid directed rational bracket")
    lo, hi = map(Q, value)
    if lo > hi or value != [str(lo), str(hi)]:
        raise ValueError("noncanonical directed rational bracket")
    return I(lo, hi)


def _same_enclosure(declared, actual):
    check = _bounds(declared)
    return (abs(check.lo-actual.lo) <= _TOL and abs(check.hi-actual.hi) <= _TOL
            and check.lo <= actual.hi and actual.lo <= check.hi)


def _checked_packet(packet, expected):
    common = {"schema": "uru.02f5b.long-band.v1", "revision": "02F5B.1",
              "method": "central-long-elbow-axial-equivalence", "covers_workspace": False,
              "construction": {"yaw_sheet": "positive", "elbows": "both",
                               "wrist_forms": "both", "wrist_pole": "zero yaw and signed 90 degree pitch"}}
    body = {k: v for k, v in packet.items() if k != "sha256"}
    if packet["sha256"] != digest(body):
        return False
    declared = body.pop("guard_margins")
    actual = _independent_guards()
    return (body == common | expected and set(declared) == set(actual)
            and all(_bounds(declared[k]).lo > 0 and _same_enclosure(declared[k], v)
                    for k, v in actual.items()))


def _originals(yaw, product, finger):
    m = _sqrt(I.point(4-2*product) + _c(175).scale(2*product))
    M = _sqrt(I.point(4-3*product))
    return M - m - I.point(2*finger), (M-I.point(finger))*_s(yaw) - I.point(finger)


def verify_profile(q, packet):
    """Reopen exact physical identity and unsquared necessary constraints."""
    try:
        a, b, c_dim = q.query.exact_lengths
        if min(a, b, c_dim) <= 0:
            return False
        total = a + b
        share, finger = a/total, 2*c_dim/total
        yaw = _family(q, share, share)
        if yaw is None:
            return False
        prod = 1-(2*share-1)**2
        radial, yaw_margin = _originals(yaw, prod, finger)
        # Recover the squared packet margin by factoring a difference of squares.
        M = _sqrt(I.point(4-3*prod))
        z = _s(yaw)
        squared = yaw_margin * (M*z + (I.point(1)+z).scale(finger))
        declared = _bounds(packet["yaw_margin"])
        if not _same_enclosure(packet["yaw_margin"], squared):
            return False
        candidate = packet["status"]
        if candidate == "NONEMPTY":
            if yaw_margin.lo < 0 or radial.lo < 0 or declared.lo < 0:
                return False
        elif candidate == "EMPTY":
            if yaw_margin.hi >= 0 or declared.hi >= 0:
                return False
        elif candidate != "OPEN" or not (0 in declared and (0 in squared or 0 in yaw_margin)):
            return False
        return _checked_packet(packet, {"scope": "profile-existence", "profile_id": q.physical_profile.key,
            "source": packet_u(q, total), "ordered_lengths": list(map(str, (a,b,c_dim))),
            "share": str(share), "normalized_finger": str(finger), "status": candidate,
            "yaw_margin": declared.json(),
            "symbolic_tip": ["D(120)-c","0","0"] if candidate=="NONEMPTY" else None})
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False


def _image(box, ab, guaranteed):
    if ab < 0:
        return []
    if ab >= 1:
        return [box.json()]
    # Use the inverse of the symmetric product and clip each branch.
    root = sqrt_value(1-ab)
    result = []
    for sign in (-1, 1):
        edge = (I.point(1) + root.scale(sign)).scale(Q(1, 2))
        if sign < 0:
            lo, hi = box.lo, min(box.hi, edge.lo if guaranteed else edge.hi)
        else:
            lo, hi = max(box.lo, edge.hi if guaranteed else edge.lo), box.hi
        if lo <= hi:
            result.append([str(lo), str(hi)])
    return result


def verify_cut(row, packet):
    """Certify monotone endpoint signs and reconstruct both closed share images."""
    try:
        q,total,share,domain = cell_input(row)
        dimensional = Q(packet["finger"])
        c = 2*dimensional/total
        yaw = _family(q, share.lo, share.hi)
        if yaw is None or not 0 < dimensional or dimensional not in domain:
            return False
        bound = _bounds(packet["yaw_max_product"])
        if not 0 < bound.hi-bound.lo <= Q(1, 2**40):
            return False
        z = _s(yaw)
        # Different from producer: directly check signs of the physical
        # yaw inequality at both endpoints of the submitted product enclosure.
        outer = lambda p: _sqrt(I.point(4-3*p))
        if (bound.hi > Q(4, 3) or
                (outer(bound.lo)*z-(I.point(1)+z).scale(c)).lo < 0 or
                (outer(bound.hi)*z-(I.point(1)+z).scale(c)).hi > 0):
            return False
        inside = _image(share, bound.lo, True)
        possible = _image(share, bound.hi, False)
        for left, right in inside:
            # Recheck the radial cap separately. Its margin increases in
            # product, so an adverse endpoint bounds each mirrored branch.
            P_min = min(1-(2*Q(t)-1)**2 for t in (left,right))
            if _originals(yaw,P_min,c)[0].lo < 0:
                return False
        cell = {"total": str(total), "share": share.json(), "finger": domain.json(),
                "source": packet_u(q,total)}
        return _checked_packet(packet, {"scope":"fixed-finger-profile-existence",
            "cell_id":digest(cell),"domain":cell,"finger":str(dimensional),"normalized_finger":str(c),
            "yaw_max_product":bound.json(),"included_closed_share":inside,"possible_closed_share":possible,
            "contact_policy":"closed constraints; rational root strips unresolved",
            "status":"NONEMPTY" if inside else "OPEN" if possible else "EMPTY"})
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
