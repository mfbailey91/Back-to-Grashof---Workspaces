"""Independent finite checks of exposed calibrated Typical90 chart neighborhoods."""

from fractions import Fraction as Q
from itertools import product
from math import asin, cos, pi, radians, sin, sqrt

from ...uru_02f5e.typical_verify import read_point
from ...uru_02g5 import patches
from .coverage import certify_transfer


def _coordinates(radius, height, theta, y_sign=1, z_sign=1):
    horizontal = sqrt((radius-height)*(radius+height))
    return horizontal*cos(theta), y_sign*horizontal*sin(theta), z_sign*height


def _sample(profile, physical, p, expected):
    tip = tuple(Q(str(x)) for x in p)
    reach, full = read_point(physical, tip)
    if full != expected or patches.classify(profile, tip, reader=True) != expected:
        raise ValueError(f"independent source rejects the purported {expected} side at {tip}")
    return {"tip": list(map(str, tip)), "position": reach, "full_pointing": full}


def exposure_controls(physical):
    """Test regular signed interiors independently of the exported trim curves."""
    certify_transfer(physical)
    profile = patches.bind(physical)
    a, b, c = map(float, profile.lengths)
    ri = float((profile.inner.lo+profile.inner.hi)/2)
    ro = float(profile.outer)
    r = (ri+ro)/2
    t0 = (r*r+a*a-b*b-c*c)/(2*a)
    t1 = t0+b*c/a
    delta = (ro-ri)/100000
    angular_step = 1/100000
    rows = []

    def add(support, sy, sz, yes, no):
        rows.append({
            "support": support, "y_sign": sy, "z_sign": sz, "evidence": "finite-side-probe",
            "inside": _sample(profile, physical, yes, "YES"),
            "outside": _sample(profile, physical, no, "NO"),
        })

    add("radial-inner", None, None, (ri+delta, 0, 0), (ri-delta, 0, 0))
    add("radial-outer", None, None, (ro-delta, 0, 0), (ro+delta, 0, 0))
    for sz in (-1, 1):
        add("rear-cap", None, sz, _coordinates(r, t1+delta, pi, z_sign=sz),
            _coordinates(r, t1-delta, pi, z_sign=sz))
    for sy, sz in product((-1, 1), repeat=2):
        for name, z, d in (("low-lateral", t0/2, c), ("middle-lateral", t0+(b*c/a)*.6, c*.8)):
            horizontal = sqrt((r-z)*(r+z))
            theta = radians(170)-asin(d/horizontal)
            add(name, sy, sz, _coordinates(r, z, theta-angular_step, sy, sz),
                _coordinates(r, z, theta+angular_step, sy, sz))
    return rows
