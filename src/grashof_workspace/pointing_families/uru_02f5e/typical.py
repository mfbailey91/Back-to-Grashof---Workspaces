"""Typical shoulder workspace producer and explicitly numerical contour margins."""
from fractions import Fraction as Q
from math import cos, radians, sin, sqrt

import numpy as np

from ..uru_02f5d.balanced import five_axis


STOPS = ((-170, 170), (-90, 90), (-135, 135), (-180, 180), (-120, 120))


def describe(profile):
    """Admit only the literal centered six-axis task and ordered proximal links."""
    try:
        reduced = five_axis(profile)
        a, b, c = map(Q, reduced["abc"])
        stops = tuple(tuple(map(Q, row)) for row in reduced["stops"])
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return (a, b, c) if stops == STOPS and a >= b > 0 and 0 < c < a + b else None


def margins(profile, x, y, z):
    """Signed numerical reach and all-directions margins for visualization."""
    lengths = describe(profile)
    if lengths is None:
        raise ValueError("unsupported Typical shoulder geometry or stops")
    a, b, c = map(float, lengths)
    H = a + b
    m = sqrt(a*a + b*b - sqrt(2)*a*b)
    s, C = sin(radians(10)), cos(radians(10))
    y, z = np.abs(y), np.abs(z)
    h = np.hypot(x, y)
    r = np.hypot(h, z)
    rear = -x*s - y*C

    projection = np.where(rear > 0, h, np.maximum(0, -x*C + y*s))
    separation = np.sqrt(np.maximum(0, h*h - projection*projection))
    slice_radius = np.sqrt(np.maximum(0, c*c - separation*separation))
    polar_clearance = b - np.hypot(projection, z-a) - slice_radius
    rear_clearance = np.where(projection > 0, np.maximum(separation-c, polar_clearance), np.inf)
    full = np.minimum(np.minimum(r-m-c, H-c-r), rear_clearance)

    side_normal = np.maximum(0, rear)
    side_radial = np.sqrt(np.maximum(0, r*r - side_normal*side_normal))
    side_distance = np.hypot(side_normal, side_radial - np.clip(side_radial, m, H))

    cap_radius = np.hypot(h, z-a)
    junction_h, junction_z = b/sqrt(2), a-b/sqrt(2)
    cap_inside = np.where((r >= m) & (cap_radius <= b), 0.0, np.inf)
    cap_join = np.hypot(h-junction_h, z-junction_z)
    cap_axis = np.hypot(h, z-np.clip(z, m, H))
    inner_arc = np.where(m*z >= junction_z*r, np.abs(r-m), np.inf)
    polar_arc = np.where(b*(z-a) >= (junction_z-a)*cap_radius, np.abs(cap_radius-b), np.inf)
    cap_distance = np.minimum(np.minimum(cap_inside, cap_join), np.minimum(cap_axis, np.minimum(inner_arc, polar_arc)))
    return c - np.minimum(side_distance, cap_distance), full
