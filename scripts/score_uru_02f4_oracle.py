#!/usr/bin/env python3
"""Independent W5 and Wfree scoring by exact radii and signed wedge supports."""

from __future__ import annotations

import argparse
import json
from fractions import Fraction as Q
from itertools import product
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, trig


def bounds(alpha, maximum, c):
    cosine, sine = trig(Q(alpha), True)
    inner = (trig(Q(70), True)[0].scale(2) + Interval.point(c)).square()
    outer = (trig(Q(maximum), True)[0].scale(2) - Interval.point(c)).square()
    return cosine, sine, inner, outer


def wedge_vote(x, y, c, cosine, sine):
    # An open disk cannot straddle the two disjoint interiors through their apex.
    # The weaker of the two inward unit wall normals gives exact containment.
    lo = abs(x) * sine.lo - abs(y) * cosine.hi
    hi = abs(x) * sine.hi - abs(y) * cosine.lo
    if hi < c:
        return "NO"
    return "YES" if lo >= c else "OPEN"


def radial_vote(r2, inner, outer):
    if r2 < inner.lo or r2 > outer.hi:
        return "NO"
    return "YES" if inner.hi <= r2 <= outer.lo else "OPEN"


def both(wedge, shell):
    if "NO" in (wedge, shell):
        return "NO"
    return "YES" if wedge == shell == "YES" else "OPEN"


def axis(n, binary):
    if binary:
        return tuple(Q(2.25 * (2 * i + 1 - n) / n) for i in range(n))
    return tuple(Q(9, 4) * (2 * i + 1 - n) / n for i in range(n))


def grid(alpha, outer_angle, coords):
    n = len(coords)
    c = Q(1, 4)
    cosine, sine, inner, outer = bounds(alpha, outer_angle, c)
    squares = [x * x for x in coords]
    row = [wedge_vote(x, y, c, cosine, sine) for y, x in product(coords, repeat=2)]
    admitted, unresolved = [], []
    for j, i in product(range(n), repeat=2):
        if row[i + n * j] == "NO":
            continue
        for k in range(n):
            result = both(
                row[i + n * j],
                radial_vote(squares[i] + squares[j] + squares[k], inner, outer),
            )
            index = i + n * (j + n * k)
            if result == "YES":
                admitted.append(index)
            elif result == "OPEN":
                unresolved.append(index)
    return sorted(admitted), sorted(unresolved)


def local():
    n = 121
    c = Q(1, 4)
    cosine, sine, inner, outer = bounds(14, 50, c)
    xs = [Q(1031, 1000) + Q(i, 20000) for i in range(n)]
    ys = [-Q(3, 1000) + Q(j, 20000) for j in range(n)]
    admitted, unresolved = [], []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            result = both(
                wedge_vote(x, y, c, cosine, sine),
                radial_vote(x * x + y * y, inner, outer),
            )
            if result == "YES":
                admitted.append(i + n * j)
            elif result == "OPEN":
                unresolved.append(i + n * j)
    return {
        "x": [str(xs[0]), str(xs[-1])],
        "y": [str(ys[0]), str(ys[-1])],
        "z": "0",
        "n": n,
        "full": admitted,
        "open": unresolved,
        "counts": {
            "FULL": len(admitted),
            "OPEN": len(unresolved),
            "NO": n * n - len(admitted) - len(unresolved),
        },
    }


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("output", type=Path)
    opts = args.parse_args()
    result = {}
    for name, hi in [("W5", 50), ("Wfree", 40)]:
        for n in (27, 41):
            exact, binary = axis(n, False), axis(n, True)
            delta = max(abs(x - y) for x, y in zip(exact, binary, strict=True))
            prior = None
            for alpha in (15, 14, 13):
                full, opened = grid(alpha, hi, exact)
                actual, uncertainty = grid(alpha, hi, binary)
                row = {
                    "rational_full": full,
                    "binary64_full": actual,
                    "rational_open": opened,
                    "binary64_open": uncertainty,
                    "rational_only": sorted(set(full) - set(actual)),
                    "binary64_only": sorted(set(actual) - set(full)),
                    "max_coordinate_rounding": str(delta),
                    "denominator": n**3,
                    "binary64_no": n**3 - len(actual) - len(uncertainty),
                }
                if prior is not None:
                    row.update(
                        lost=sorted(set(prior) - set(actual)),
                        gained=sorted(set(actual) - set(prior)),
                    )
                prior = actual
                result[f"{name}-{n}-{alpha}"] = row
                print(name, n, alpha, len(actual), len(uncertainty), flush=True)
    result["local"] = local()
    print("local", result["local"]["counts"])
    with opts.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")


if __name__ == "__main__":
    main()
