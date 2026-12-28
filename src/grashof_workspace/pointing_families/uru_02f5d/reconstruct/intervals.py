"""Exact radial components and parameterized visualization surfaces."""
from dataclasses import dataclass
from fractions import Fraction
from math import pi

import numpy as np

from .topology import Mesh, combine


@dataclass(frozen=True)
class RadialSet:
    """Each closed interval retains its source's exact endpoint representation."""
    intervals: tuple
    authority: str

    def __post_init__(self):
        previous = -1
        for lo, hi in self.numeric():
            if not 0 <= lo <= hi or previous >= lo:
                raise ValueError("radial intervals must be ordered, nonnegative and disjoint")
            previous = hi

    def numeric(self):
        def endpoint(value):
            return float(value["value"]) if isinstance(value, dict) else float(Fraction(str(value)))

        return [(endpoint(interval["lo"]), endpoint(interval["hi"])) for interval in self.intervals]

    def classification(self):
        return [
            "point" if lo == hi == 0 else "sphere" if lo == hi else "solid"
            for lo, hi in self.numeric()
        ]

    def volume(self):
        return 4 * pi / 3 * sum(hi**3 - lo**3 for lo, hi in self.numeric())

    def mesh(self, divisions=24):
        surfaces = []
        for lo, hi in self.numeric():
            if lo == hi == 0:
                marker = Mesh.empty()
                marker.points = np.zeros((1, 3))
                surfaces.append(marker)
            else:
                surfaces.append(sphere(hi, divisions))
                if 0 < lo < hi:
                    boundary = sphere(lo, divisions)
                    boundary.faces = boundary.faces[:, ::-1]
                    surfaces.append(boundary)
        return combine(surfaces)


def sphere(radius, divisions):
    """Sample an exact sphere with nonduplicated poles, outward winding and no seams."""
    if radius <= 0 or divisions < 4:
        raise ValueError("sphere requires a positive radius and at least four divisions")
    longitudes = 2 * divisions
    theta = np.arange(1, divisions) * pi / divisions
    phi = np.arange(longitudes) * 2 * pi / longitudes
    s = np.sin(theta)[:, None]
    z = np.broadcast_to(np.cos(theta)[:, None], (len(theta), len(phi)))
    rings = np.stack((s * np.cos(phi), s * np.sin(phi), z), axis=-1).reshape(-1, 3)
    north = 0
    vertices = radius * np.vstack(([0, 0, 1], rings, [0, 0, -1]))
    south = len(vertices) - 1

    def point(row, column):
        return 1 + row * longitudes + column % longitudes

    faces = []
    for j in range(longitudes):
        faces.append((north, point(0, j), point(0, j + 1)))
        for i in range(divisions - 2):
            a, b = point(i, j), point(i, j + 1)
            c, d = point(i + 1, j), point(i + 1, j + 1)
            faces.extend(((a, c, d), (a, d, b)))
        faces.append((point(divisions - 2, j), south, point(divisions - 2, j + 1)))
    return Mesh(vertices, np.asarray(faces, dtype=np.int32), np.empty((0, 3)))
