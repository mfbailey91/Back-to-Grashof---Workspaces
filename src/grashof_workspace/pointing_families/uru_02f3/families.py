"""Scoped full-pointing proof from complementary signed elbow assemblies."""
from __future__ import annotations

import json
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval, sqrt_bounds, trig
from ..uru_02f.request import Profile, Request, digest, encoded
from ..uru_02f1.strict_math import ExactStops

SCHEMA = "uru.02f3.complementary-elbows.v1"


@lru_cache(maxsize=256)
def _geometry(lengths, target):
    scale = max(lengths)
    return tuple(v/scale for v in lengths), tuple(v/scale for v in target)


@lru_cache(maxsize=512)
def _source_profile(record):
    profile = Profile.reopen(json.loads(record))
    return ExactStops.read(Request.from_profile((1, 1, 1), (0, 0, 0), profile))


def _wire(interval):
    return [str(v) for v in interval]


def _read_interval(record):
    if type(record) is not list or len(record) != 2 or any(type(t) is not str for t in record):
        raise ValueError("expected a rational interval")
    result = tuple(Q(t) for t in record)
    if _wire(result) != record or result[0] > result[1]:
        raise ValueError("noncanonical rational interval")
    return result


def _subinterval(domain, interval):
    return domain is None or any(lo <= interval[0] <= interval[1] <= hi for lo, hi in domain)


@lru_cache(maxsize=512)
def _central_radius(domain, center):
    if domain is None:
        return Q(180)
    best = Q(0)
    for lo, hi in domain:
        turn = round(((lo+hi)/2-center)/360)
        lift = center+360*turn
        best = max(best, min(lift-lo, hi-lift, Q(180)))
    return best


@lru_cache(maxsize=1024)
def _yaw_support(target_xy, sign, interval):
    x, y = (sign*v for v in target_xy)
    lo, hi = interval
    cl, sl = trig(lo, True)
    ch, sh = trig(hi, True)
    return cl.scale(y)-sl.scale(x), sh.scale(x)-ch.scale(y)


def _wedges(domain):
    if domain is None:
        return ((Q(0), Q(360)),)
    result = []
    for lo, hi in domain:
        if hi-lo >= 360:
            result.append((lo, lo+360))
        elif hi-lo <= 180:
            result.append((lo, hi))
        else:
            mid = (lo+hi)/2
            result.extend(((lo, lo+180), (mid-90, mid+90), (hi-180, hi)))
    return tuple(dict.fromkeys(result))


def _yaw_covers(target_xy, c, sign, interval):
    width = interval[1]-interval[0]
    if width == 360:
        return True
    return 0 < width <= 180 and all(t.lo >= c for t in _yaw_support(target_xy, sign, interval))


@lru_cache(maxsize=512)
def _elbow_arcs(domain, sign):
    start = Q(0 if sign == 1 else -180)
    if domain is None:
        return ((start, start+180),)
    candidates = []
    for lo, hi in domain:
        first = (lo-start)//360
        last = min(first+2, (hi-start)//360)
        for turn in range(first, last+1):
            a = max(lo, start+360*turn)
            b = min(hi, start+180+360*turn)
            if a < b:
                candidates.append((a, b))
    return tuple(dict.fromkeys(candidates))


@lru_cache(maxsize=1024)
def _radial_endpoints(a, b, arc):
    return tuple(Interval.point(a*a+b*b)+trig(t, True)[0].scale(2*a*b) for t in arc)


def _spans_radial_band(a, b, arc, band):
    ends = _radial_endpoints(a, b, arc)
    return min(v.hi for v in ends) <= band[0] and max(v.lo for v in ends) >= band[1]


def _canonical_signed_arc(arc, sign):
    base = 0 if sign == 1 else -180
    turn = (arc[0]-base)//360
    return base+360*turn <= arc[0] < arc[1] <= base+180+360*turn


@lru_cache(maxsize=512)
def _wrist_cosine(yaw_radius, pitch_radius):
    """Dot threshold with a negative forearm axis for a missed wrist ray."""
    if not 90 <= min(yaw_radius, pitch_radius) <= max(yaw_radius, pitch_radius) <= 180:
        return None
    return (trig(180-yaw_radius, True)[0]*trig(180-pitch_radius, True)[0]).lo


def _forearm_dot_bound(a, b, band):
    # The square of the cosine between a forearm and the wrist-center axis is
    # (s + b² - a²)² / (4 b² s). Its second derivative is nonnegative for s > 0.
    return max((s+b*b-a*a)**2/(4*b*b*s) for s in band)


def _clearance(a, b, radius, band, xy_min, z_max):
    # The polar shoulder deviation is bounded by the sum of two acute angles.
    # Directed cosine subtraction avoids using approximate angle inversion.
    pointing_cos = xy_min/sqrt_bounds(xy_min*xy_min+z_max*z_max).hi
    link_cos = (band[0]+a*a-b*b)/(2*a*radius)
    if not 0 < link_cos <= 1:
        return None
    return (pointing_cos*link_cos -
            sqrt_bounds(1-pointing_cos*pointing_cos).hi * sqrt_bounds(1-link_cos*link_cos).hi)


def _geometry_checks(q):
    if min(q.query.exact_lengths) <= 0:
        return None
    lengths, target = _geometry(q.query.exact_lengths, q.query.exact_target)
    a, b, c = lengths
    x, y, z = target
    norm = sqrt_bounds(x*x+y*y+z*z)
    horizontal = sqrt_bounds(x*x+y*y).lo-c
    if horizontal <= 0:
        return None
    band = ((norm.lo-c)**2, (norm.hi+c)**2)
    if (a-b)**2 >= band[0] or band[1] >= (a+b)**2:
        # Collinearities are deliberately outside the signed two-branch rule.
        return None
    clearance = _clearance(a, b, norm.hi+c, band, horizontal, abs(z)+c)
    if clearance is None:
        return None
    return lengths, target, band, clearance


def family_certificate(q: Request):
    """Build a geometric construction valid for all headings, or give no verdict."""
    data = _geometry_checks(q)
    stops = _source_profile(encoded(q.physical_profile.record))
    if data is None or not stops.angle_degrees:
        return None
    (a, b, c), (x, y, _), band, clearance = data
    yaw, shoulder, elbow, wrist_yaw, wrist_pitch = stops.source
    arcs = [next((arc for arc in _elbow_arcs(elbow, sign)
                  if _spans_radial_band(a, b, arc, band)), None) for sign in (-1, 1)]
    if None in arcs:
        return None
    wrist_radii = (_central_radius(wrist_yaw, Q(0)), _central_radius(wrist_pitch, Q(0)))
    cap = _wrist_cosine(*wrist_radii)
    separation = _forearm_dot_bound(a, b, band)
    if cap is None or cap < 0 or separation > cap*cap:
        return None
    for sign, center in ((1, Q(0)), (-1, Q(180))):
        shoulder_radius = _central_radius(shoulder, center)
        if clearance < trig(shoulder_radius, True)[0].hi:
            continue
        for wedge in _wedges(yaw):
            if not _yaw_covers((x, y), c, sign, wedge):
                continue
            body = {
                "schema": SCHEMA, "request_id": q.identity, "source_angle_units": "degrees",
                "lift_convention": "closed literal components after physical calibration",
                "geometry_scale": str(max(q.query.exact_lengths)),
                "direction_sign": sign, "yaw_wedge": _wire(wedge),
                "radial_band_squared": _wire(band),
                "elbow_arcs": [_wire(arc) for arc in arcs],
                "shoulder_radius": str(shoulder_radius), "shoulder_cosine_lower": str(clearance),
                "wrist_radii": _wire(wrist_radii), "cap_cosine_lower": str(cap),
                "forearm_axis_cosine_squared_upper": str(separation),
            }
            return {**body, "sha256": digest(body)}
    return None


def verify_family(q: Request, certificate) -> bool:
    """Read the claimed geometry and literal lifts without any search for a proof."""
    try:
        claimed = {key:value for key, value in certificate.items() if key != "sha256"}
        if (claimed.keys() != {"schema", "request_id", "source_angle_units", "lift_convention",
                              "geometry_scale", "direction_sign", "yaw_wedge", "radial_band_squared",
                              "elbow_arcs", "shoulder_radius", "shoulder_cosine_lower", "wrist_radii",
                              "cap_cosine_lower", "forearm_axis_cosine_squared_upper"}
                or certificate["sha256"] != digest(claimed)
                or claimed["schema"] != SCHEMA or claimed["request_id"] != q.identity
                or claimed["source_angle_units"] != "degrees"
                or claimed["lift_convention"] != "closed literal components after physical calibration"
                or claimed["geometry_scale"] != str(max(q.query.exact_lengths))):
            return False
        source = ExactStops.read(q)
        data = _geometry_checks(q)
        if data is None or not source.angle_degrees:
            return False
        (a, b, c), (x, y, _), band, clearance = data
        yaw, shoulder, elbow, wrist_yaw, wrist_pitch = source.source
        sign = claimed["direction_sign"]
        if type(sign) is not int or sign not in (-1, 1):
            return False
        wedge = _read_interval(claimed["yaw_wedge"])
        if not _subinterval(yaw, wedge) or not _yaw_covers((x, y), c, sign, wedge):
            return False
        if claimed["radial_band_squared"] != _wire(band):
            return False
        arcs = claimed["elbow_arcs"]
        if len(arcs) != 2:
            return False
        for angle_sign, raw in zip((-1, 1), arcs, strict=True):
            arc = _read_interval(raw)
            if not (_subinterval(elbow, arc) and _canonical_signed_arc(arc, angle_sign)
                    and _spans_radial_band(a, b, arc, band)):
                return False
        center = Q(0 if sign == 1 else 180)
        shoulder_radius = _central_radius(shoulder, center)
        if (claimed["shoulder_radius"] != str(shoulder_radius)
                or claimed["shoulder_cosine_lower"] != str(clearance)
                or clearance < trig(shoulder_radius, True)[0].hi):
            return False

        radii = (_central_radius(wrist_yaw, Q(0)), _central_radius(wrist_pitch, Q(0)))
        if claimed["wrist_radii"] != _wire(radii):
            return False
        cap = _wrist_cosine(*radii)
        if cap is None or cap < 0 or claimed["cap_cosine_lower"] != str(cap):
            return False
        # Independent end comparisons of the squared Cauchy inequality.
        margins = [4*b*b*s*cap*cap-(s+b*b-a*a)**2 for s in band]
        return (all(m >= 0 for m in margins)
                and claimed["forearm_axis_cosine_squared_upper"] == str(_forearm_dot_bound(a, b, band)))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def cache_counts():
    """Counters for benchmarking cache reuse and changed physical dependencies."""
    return {fn.__name__: fn.cache_info()._asdict() for fn in (
        _geometry, _source_profile, _central_radius, _yaw_support, _elbow_arcs,
        _radial_endpoints, _wrist_cosine,
    )}
