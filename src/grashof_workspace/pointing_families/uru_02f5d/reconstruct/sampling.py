"""Cartesian support and explicitly distinguished sample evidence."""
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction

import numpy as np


class Evidence(str, Enum):
    ANALYTIC = "analytic-rule"
    VERIFIED = "verified-center"
    NUMERICAL = "independent-numerical-proposal"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Cartesian:
    """Rational axis ticks with constant spacing. Fields use NumPy XYZ indexing."""
    ticks: tuple
    denominator: int

    @classmethod
    def enclosed(cls, limits, intervals, denominator=1_000_000, padding=2):
        steps = [max(1, int(np.ceil((hi-lo)*denominator/n))) for (lo, hi), n in zip(limits, intervals)]
        axes = []
        for (lo, hi), n, d in zip(limits, intervals, steps):
            base = int(np.floor(lo * denominator)) - padding*d
            top = max(base + (n + 2*padding)*d, int(np.ceil(hi * denominator)) + padding*d)
            axes.append(np.arange(base, top+1, d, dtype=np.int64))
        return cls(tuple(axes), denominator)

    def wire(self):
        return {"order": "xyz", "numpy_indexing": "field[ix, iy, iz]", "denominator": self.denominator,
                "ticks": [a.tolist() for a in self.ticks],
                "spacing": [str(Fraction(int(a[1] - a[0]), self.denominator)) for a in self.ticks]}

    @property
    def axes(self):
        return tuple(a / self.denominator for a in self.ticks)

    def matrices(self):
        return np.meshgrid(*self.axes, indexing="ij", sparse=True)

    def coordinates(self):
        return np.stack(np.meshgrid(*self.ticks, indexing="ij"), axis=-1).reshape(-1, 3)


def exterior_guards(field, known):
    edges = [field[index] for axis in range(3) for side in (0, -1)
             for index in [tuple(side if dim == axis else slice(None) for dim in range(3))]]
    masks = [known[index] for axis in range(3) for side in (0, -1)
             for index in [tuple(side if dim == axis else slice(None) for dim in range(3))]]
    outside = [bool(np.all(v[m] < 0)) and bool(np.all(m)) for v, m in zip(edges, masks)]
    return {"faces_all_known_outside": outside, "safe_closed_border": all(outside)}
