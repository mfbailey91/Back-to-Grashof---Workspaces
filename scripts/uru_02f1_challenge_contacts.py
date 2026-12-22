"""Physical-only fresh contact triplets with separately retained exact oracles."""
from __future__ import annotations

from fractions import Fraction as Q
from random import Random

FAMILIES = (
    "lateral-equality", "full-extension", "inner-fold", "yaw-pole",
    "wrist-singularity", "seam", "coupled-stop", "zero-terminal",
)
VARIANTS = ("lower", "contact", "upper")


def _row(lengths, position, stops, **angles):
    row = {"abc": [str(Q(v)) for v in lengths], "p": [str(Q(v)) for v in position], "stops": stops}
    if angles:
        row["angles"] = angles
    return row


def _radial(lengths, distance, stops):
    return _row(lengths, (distance, 0, 0), stops)


def _interior_lens():
    return [(-15, 15), None, None, 0, None]


def _construct(block, a, b, c, delta, t, flip, shift):
    angle_cos, angle_sin = (1-t*t)/(1+t*t), 2*t/(1+t*t)
    total = a+b+c
    if block == "lateral-equality":
        # For yaw 0, X=0, e' obeys cos e'=-(c²-y²)/(2a√(b²+c²-y²)).
        # It gives a planar triangle inside the permitted branch for the
        # inward sample. For yaw -30°, a/2+y√3/2 strictly exceeds c
        # since a>2c and y>0. The no-zero concave yaw arc excludes the exterior.
        stops = [(-30, 0), None, None, None, None]
        points = [_row((a,b,c), (a,c+j*delta,-b), stops) for j in (-1,0,1)]
        return points, ("YES","YES","NO"), "Yaw endpoint minimum and the inward exact planar triangle."
    if block == "full-extension":
        points = [_radial((a,b,c), total+j*delta, _interior_lens()) for j in (-1,0,1)]
        return points, ("YES","YES","NO"), "Horizontal planar shell with a free terminal pitch."
    if block == "inner-fold":
        a += b+c
        inner = a-b-c
        points = [_radial((a,b,c), inner+j*delta, _interior_lens()) for j in (-1,0,1)]
        return points, ("NO","YES","YES"), "Planar triangle shell near its smallest radius."
    if block == "yaw-pole":
        stops = [[(170, 180), (250, 280)], -90*flip, 0, 0, 0]
        points = [_row((a,b,c), (j*delta,0,flip*total), stops) for j in (-1,0,1)]
        return points, ("NO","YES","NO"), "All allowed yaw values share the axial tip. Both neighbors exceed the ideal radius."
    if block == "wrist-singularity":
        stops = [0,0,0,[(-78, -21), (19, 68)], flip*90]
        points = [_row((a,b,c), (a+b,0,-flip*c+j*delta), stops) for j in (-1,0,1)]
        return points, ("NO","YES","NO"), "A locked wrist pitch at its pole removes the wrist-yaw dependence; the locked proximal chain fixes the tip."
    if block == "seam":
        # The target at the negative X ray has two lifts, ±180. Only
        # the declared source arc has a legal approach to that ray.
        physical = (shift+170,shift+180) if flip == 1 else (shift-180,shift-170)
        stops = [physical,0,0,0,0]
        points = [
            _row((a,b,c), (-total*co,total*si,0), stops, offsets=[shift,0,0,0,0])
            for co, si in ((angle_cos,-angle_sin),(Q(1),Q(0)),(angle_cos,angle_sin))
        ]
        expected = ("NO","YES","YES") if flip == 1 else ("YES","YES","NO")
        return points, expected, "Exact rational rays flank the lifted half-turn; only one side lies in the closed yaw arc."
    if block == "coupled-stop":
        final = b+c
        stops = [0,(0,10),(90,100),0,0]
        points = [
            _row((a,b,c), (a*co-final*si,0,-a*si-final*co), stops)
            for co, si in ((angle_cos,-angle_sin),(Q(1),Q(0)),(angle_cos,angle_sin))
        ]
        return points, ("NO","YES","YES"), "The norm forces elbow 90 degrees. The unique planar shoulder rotation crosses its lower stop."
    if block == "zero-terminal":
        stops = [0,0,(90,100) if flip == 1 else (-100,-90),(-165,165),0]
        points = [
            _row((a,b,0), (a-b*si,0,-flip*b*co), stops)
            for co, si in ((angle_cos,-angle_sin*flip),(Q(1),Q(0)),(angle_cos,angle_sin*flip))
        ]
        expected = ("NO","YES","YES") if flip == 1 else ("YES","YES","NO")
        return points, expected, "Only the admitted signed elbow arc moves the tip. The two wrist axes cannot alter a zero-terminal position."
    raise ValueError("unknown contact family")


def contact_cases(rng: Random):
    """Yield exactly 16 independent triplets per scoped mechanical family."""
    for block in FAMILIES:
        for index in range(16):
            a = Q(rng.randrange(180,410),128)
            b = Q(rng.randrange(125,350),128)
            c = Q(rng.randrange(21,55),128)
            # These perturbations are tiny but remain exact fractions. Their
            # amplitude cannot depend on a solver or on evaluation results.
            delta = c * Q(rng.randrange(1,16), 1 << rng.randrange(18,28))
            t = Q(rng.randrange(1,16), 1 << rng.randrange(19,26))
            flip = rng.choice((-1,1))
            shift = rng.randrange(-90,91)
            points, expected, note = _construct(block,a,b,c,delta,t,flip,shift)
            for physical, variant, decision in zip(points, VARIANTS, expected, strict=True):
                yield physical, {"block": block, "exact_variant": variant, "expected": decision,
                                 "note": note, "triplet": index}
