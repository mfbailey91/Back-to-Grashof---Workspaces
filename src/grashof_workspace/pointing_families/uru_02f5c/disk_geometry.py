"""Physical scope and exploratory inverse map for the centered direction disk.

Floating evaluations in this module only propose directions. Positive disk coverage
uses the outward arithmetic in disk.py and reopens in verify_disk.py.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import atan2, cos, hypot, radians, sin, sqrt

from ..uru_02f.request import decode_scalar


@dataclass(frozen=True, slots=True)
class Geometry:
    lengths: tuple[Fraction, Fraction, Fraction]
    tip: tuple[Fraction, Fraction, Fraction]
    scale: Fraction
    yaw: Fraction
    band: tuple[Fraction, Fraction]
    sheet: int

    def wire(self):
        return {"abc": [str(i) for i in self.lengths], "p": [str(i) for i in self.tip],
                "scale": str(self.scale), "yaw": str(self.yaw),
                "elbow": [str(x) for x in self.band], "sheet": self.sheet}


def geometry(q):
    if q.requested_heading is not None:
        return None
    profile = q.physical_profile.record
    if (profile["units"] != "degrees" or profile["signs"] != [1] * 5
            or any(decode_scalar(value) != 0 for value in profile["offsets"])):
        return None
    components = q.physical_profile.source_degrees
    yaw, shoulder, elbow, wrist_yaw, wrist_pitch = components
    if (not yaw or len(yaw) != 1 or yaw[0][0] != -yaw[0][1]
            or not 0 < yaw[0][1] < 90 or shoulder != ((-170, 170),)
            or wrist_yaw != ((-165, 165),) or wrist_pitch != ((-165, 165),)
            or not elbow or len(elbow) != 2):
        return None
    lo, hi = elbow[1]
    if not (elbow[0] == (-hi, -lo) and 0 < lo < hi < 180):
        return None
    a, b, c = (Fraction(decode_scalar(value)) for value in q.coordinates["lengths"])
    x, y, z = (Fraction(decode_scalar(value)) for value in q.coordinates["target"])
    if min(a, b, c) <= 0 or x == 0:
        return None
    scale = a + b
    return Geometry((a / scale, b / scale, c / scale), (x / scale, y / scale, z / scale),
                    scale, yaw[0][1], (lo, hi), 1 if x > 0 else -1)


def numerical_columns(model, u, v):
    a, b, c = map(float, model.lengths)
    x, y, z = map(float, model.tip)
    side2 = 1 - u*u - v*v
    if side2 < -2e-15:
        return None
    side2 = max(0.0, side2)
    h2 = x*x + y*y
    fixed = h2 + z*z - c*c
    discriminant = fixed + (c*u)**2
    horizontal = h2 - c*c*side2
    if min(discriminant, horizontal, fixed) <= 0:
        return None
    diagonal, projection = sqrt(discriminant), sqrt(horizontal)
    radius = fixed / (diagonal + c*u)
    square = radius*radius
    if not ((a-b)**2 < square < (a+b)**2):
        return None
    elev = atan2(z, projection) - atan2(c*v, diagonal)
    return radius, radius*radius, elev, projection, side2


def map_ray(model, u, v, lateral_sign):
    if lateral_sign not in (-1, 1):
        raise ValueError("lateral sign must be ±1")
    terms = numerical_columns(model, u, v)
    if terms is None:
        return None
    _, _, elevation, projection, side2 = terms
    c = float(model.lengths[2])
    x, y, _ = map(float, model.tip)
    lateral = lateral_sign * sqrt(side2)
    azimuth = atan2(y, x) - atan2(c*lateral, projection)
    radial = u*cos(elevation) - v*sin(elevation)
    vertical = u*sin(elevation) + v*cos(elevation)
    dx = radial*cos(azimuth) - lateral*sin(azimuth)
    dy = radial*sin(azimuth) + lateral*cos(azimuth)
    norm = hypot(dx, dy, vertical)
    return (dx/norm, dy/norm, vertical/norm)


def margins(model, u, v):
    terms = numerical_columns(model, u, v)
    if terms is None:
        return None
    radius, square, elevation, _, side2 = terms
    a, b, _ = map(float, model.lengths)
    difference = a*a - b*b
    cg, cb = (square+difference)/(2*a*radius), (square-difference)/(2*b*radius)
    common = sqrt(max(0.0, ((a+b)**2-square)*(square-(a-b)**2)))
    sg, sb = common/(2*a*radius), common/(2*b*radius)
    lateral = sqrt(side2)
    s15, c15 = sin(radians(15)), cos(radians(15))
    result = {}
    for epsilon in (1, -1):
        shoulder = model.sheet*(cos(elevation)*cg + epsilon*sin(elevation)*sg) - cos(radians(170))
        forward = u*cb + epsilon*v*sb
        pitch = v*cb - epsilon*u*sb
        # These signs match admission. Their units are dimensionless.
        wrist = max(forward, lateral*c15 + forward*s15, abs(pitch)-s15)
        result[epsilon] = (shoulder, wrist)
    return result
