"""Axial existence and directed share cuts for the centered long-elbow family."""
from __future__ import annotations

from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f.request import digest
from ..uru_02f3.rays import sqrt_interval
from ..uru_02f5a.geometry import (LONG_BAND, axial_family, cell_input, cosine, divide,
                                 packet_u, seal, sine)

SCHEMA = "uru.02f5b.long-band.v1"
REVISION = "02F5B.1"
METHOD = "central-long-elbow-axial-equivalence"
_GRID = 2**48


@lru_cache(maxsize=1)
def proof_margins():
    """Uniform subrange, shoulder, wrist, and inner-shell guards."""
    one = I.point(1)
    z = sine(15)
    k_min = divide(one - z, one + z)
    product = Q(8, 9)

    def k_sq(elbow):
        return (I.point(4) - (one - cosine(elbow)).scale(2 * product)).scale(Q(3, 4))

    guards = {
        "elbow_below_172": k_min - sqrt_interval(k_sq(172)),
        "inner_shell_redundant": k_min - sqrt_interval(k_sq(175)),
        "positive_projection_above_150": k_min - k_sq(150),
        "forearm_above_16_through_150": sine(134).scale(Q(1, 2)) - sine(16),
        "projected_wrist_cap": sine(Q(63, 4)) * cosine(15) - sine(15),
    }
    for end, limit in ((167, 155), (170, 161), (172, Q(657, 4))):
        guards[f"offset_through_{end}"] = sine(limit) - sine(end - limit).scale(2)
    for start, angle in ((167, 7), (170, Q(9, 2))):
        sq = k_sq(start)
        k = sqrt_interval(sq)
        guards[f"tilt_monotonic_at_{start}"] = k_min - sq
        guards[f"tilt_bound_above_{start}"] = (one + z) * sq + one - z - (k * cosine(angle)).scale(2)
    if any(value.lo <= 0 for value in guards.values()):
        raise ValueError("unproved long-elbow construction guard")
    return guards


def _common():
    return {"schema": SCHEMA, "revision": REVISION, "method": METHOD,
            "construction": {"yaw_sheet": "positive", "elbows": "both",
                             "wrist_forms": "both", "wrist_pole": "zero yaw and signed 90 degree pitch"},
            "guard_margins": {key: value.json() for key, value in proof_margins().items()}}


def _eligible(q, share):
    family = axial_family(q)
    return (family if family is not None and (family.low, family.high) == LONG_BAND
            and Q(1, 3) <= share.lo <= share.hi <= Q(2, 3) else None)


def _yaw_margin(yaw, ab, c):
    z = sine(yaw)
    return (I.point(4 - 3 * ab) * z.square()
            - (I.point(1) + z).square().scale(c * c))


def profile(q):
    """Certify finite profile existence or exclusion. Never classify the supplied tip."""
    a, b, c_dim = q.query.exact_lengths
    if min(a, b, c_dim) <= 0:
        return None
    total = a + b
    t, c = a / total, 2 * c_dim / total
    family = _eligible(q, I.point(t))
    if family is None:
        return None
    margin = _yaw_margin(family.yaw, 4*t*(1-t), c)
    status = "NONEMPTY" if margin.lo >= 0 else "EMPTY" if margin.hi < 0 else "OPEN"
    return seal(_common() | {
        "scope": "profile-existence", "profile_id": q.physical_profile.key,
        "source": packet_u(q, total), "ordered_lengths": list(map(str, (a, b, c_dim))),
        "share": str(t), "normalized_finger": str(c), "status": status,
        "yaw_margin": margin.json(),
        "symbolic_tip": ["D(120)-c", "0", "0"] if status == "NONEMPTY" else None,
        "covers_workspace": False,
    })


def _ceiling_product(yaw, c):
    z = sine(yaw)
    k = divide((I.point(1) + z).scale(c), z)
    threshold = (I.point(4) - k.square()).scale(Q(1, 3))
    # Widen by a directed grid step to allow independent unsquared endpoint checks.
    lo = Q(threshold.lo * _GRID // 1 - 1, _GRID)
    hi = Q(-((-threshold.hi * _GRID) // 1) + 1, _GRID)
    return I(lo, hi)


def _feasible(share, ab, certain):
    if ab < 0:
        return []
    if ab >= 1:
        return [share.json()]
    root = sqrt_interval(I.point(1 - ab))
    a = (1 - (root.hi if certain else root.lo)) / 2
    b = 1 - a
    edges = [(share.lo, min(share.hi, a)), (max(share.lo, b), share.hi)]
    return [[str(l), str(r)] for l, r in edges if l <= r]


def cut(row, finger):
    """Enclose both ordered-share branches in a fixed physical finger cut."""
    q, total, share, domain = cell_input(row)
    if type(finger) not in (int, str):
        raise ValueError("the cut requires an exact dimensional finger")
    c_dim = Q(finger)
    if c_dim not in domain:
        raise ValueError("finger outside the physical cell")
    family = _eligible(q, share)
    if family is None:
        return None
    c = 2 * c_dim / total
    bound = _ceiling_product(family.yaw, c)
    inside = _feasible(share, bound.lo, True)
    possible = _feasible(share, bound.hi, False)
    cell = {"total": str(total), "share": share.json(), "finger": domain.json(),
            "source": packet_u(q, total)}
    return seal(_common() | {
        "scope": "fixed-finger-profile-existence", "cell_id": digest(cell), "domain": cell,
        "finger": str(c_dim), "normalized_finger": str(c),
        "yaw_max_product": bound.json(), "included_closed_share": inside,
        "possible_closed_share": possible, "contact_policy": "closed constraints; rational root strips unresolved",
        "status": "NONEMPTY" if inside else "OPEN" if possible else "EMPTY",
        "covers_workspace": False,
    })
