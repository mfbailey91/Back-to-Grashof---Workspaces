"""Equatorial symbolic tangent sections of the calibrated Typical90 region."""

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02g2 import records
from ..uru_02g5 import geometry, patches
from .sections import OUTSIDE, Location, _event, _reverse_payload, _strata

SCHEMA = "uru.02h.circle-tangent-section.v1"


def _guarded_contact(profile, lo, hi, *, reader):
    C, S = geometry.independent_angles() if reader else patches.rear_angles()
    a, b, c = profile.lengths
    X, Y = C.scale(b) - I.point(c), S.scale(b)
    if not 0 <= lo < Y.lo <= Y.hi < hi or X.lo <= 0:
        raise ValueError("tangent is outside the supported signed request")
    r2 = I.point(a*a) + X.square() + I(lo, hi).square()
    if r2.lo < profile.inner.square().hi or r2.hi > profile.outer**2:
        raise ValueError("tangent request cannot prove radial clips")
    h = C * X + S * I(lo, hi)
    d = -S * X + C * I(lo, hi)
    u = (I.point(b*b + c*c) - X.square() - I(lo, hi).square()).scale(Q(1, 2*b))
    if h.lo <= 0 or h.hi >= b or d.hi >= c or u.lo <= 0:
        raise ValueError("tangent request leaves the guarded inner meridian")
    # At d=0 we have horizontal radius X/C. The rear sphere includes
    # every requested point between Y=0 and that seam since X/C <= b-c.
    if (C.scale(b-c) - X).lo < 0:
        raise ValueError("tangency setup cannot verify the rear join")
    # In the middle chart rho=h because |z|=a and h>0. The orthogonal
    # (X,Y) -> (h,d) rotation gives
    # (h-b)^2+d^2-c^2 = (X-bC)^2+(Y-bS)^2-c^2 = (Y-bS)^2.
    # The inner-meridian sign is h<b. The only contact is the double
    # zero at Y=bS, with YES on both sides independently of sampling.
    return (Y - I.point(lo)).scale(1/(hi-lo))


def _sign(sign):
    if type(sign) is not int or sign not in (-1, 1):
        raise ValueError("expected literal signed chart copy")
    return sign


def circle_tangent(physical, y_start, y_finish, *, sign_y=1, sign_z=1):
    """Trace the symbolic line X=b cos(10°)-c, |z|=a across its tangency."""
    profile = patches.bind(physical)
    sign_y, sign_z = _sign(sign_y), _sign(sign_z)
    begin, end = Q(y_start), Q(y_finish)
    lo, hi = sorted((begin, end))
    root = _guarded_contact(profile, lo, hi, reader=False)
    start, finish = (["c-b*cos(pi/18)", str(sign_y*y), str(sign_z*profile.a)] for y in (lo, hi))
    events = [
        _event(Location(Q(0), Q(0), (), ("y-sign",) if lo == 0 else ()), OUTSIDE, "YES", "YES", []),
        # Exact symbolic root, with a certified interval parameter enclosure.
        {**_event(Location(root.lo, root.hi, ()), "YES", "YES", "YES", ["middle-lateral"]),
         "location": "ISOLATED", "parameter_formula": "(b*sin(pi/18)-abs(y_start))/abs(y_finish-y_start)"},
        _event(Location(Q(1), Q(1), ()), "YES", "YES", OUTSIDE, []),
    ]
    intervals, contacts, unresolved = _strata(events)
    body = {"schema": SCHEMA, "physical_id": profile.identity, "task": patches.TASK,
            "frame": patches.FRAME, "units": patches.UNITS, "sign_y": sign_y, "sign_z": sign_z,
            "start": start, "finish": finish, "events": events, "intervals": intervals,
            "contacts": contacts, "unresolved": unresolved, "status": "ACCEPT"}
    if begin > end:
        body = _reverse_payload(body)
        body["events"][1]["parameter_formula"] = "(abs(y_start)-b*sin(pi/18))/abs(y_finish-y_start)"
    return records.sealed(body)


def reopen_circle_tangent(physical, packet):
    """Prove the unsquared meridian guards and verify exact contact ownership."""
    try:
        body = records.unseal(packet)
        sign_y, sign_z = _sign(body["sign_y"]), _sign(body["sign_z"])
        begin, end = (sign_y * Q(body[key][1]) for key in ("start", "finish"))
        reference = _guarded_contact(patches.bind(physical), *sorted((begin, end)), reader=True)
        lo, hi = (reference.lo, reference.hi) if begin <= end else (1 - reference.hi, 1 - reference.lo)
        claimed = tuple(map(Q, body["events"][1]["parameter"]))
        # Independent angle isolation can be narrower or shifted. Require
        # overlapping certified enclosures of the same exact symbolic root.
        if max(lo, claimed[0]) > min(hi, claimed[1]):
            raise ValueError("independent tangent enclosure is detached")
        authored = circle_tangent(physical, begin, end, sign_y=sign_y, sign_z=sign_z)
        if records.encoded(authored) != records.encoded(packet):
            raise ValueError("detached symbolic circle section")
    except (KeyError, IndexError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("invalid tangent section record") from exc
    return packet
