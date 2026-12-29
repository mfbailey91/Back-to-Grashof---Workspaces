"""Frozen geometry-only challenge generator for all admitted Typical90 arms."""

import re
from fractions import Fraction as Q
from itertools import product

from ..uru_02g2 import records
from ..uru_02g2 import triangles as vec
from ..uru_02g2.sections.wire import Plane
from ..uru_02g5 import patches
from .challenges import MODEL_TASK, _chord, _root_below, _unit_circle, plane_key, segment_key

SCHEMA = "uru.02h4.unseen-physical-challenges.v1"
NEAR_TANGENCY_DEPTHS = (3071, 59321, 1129399)
POLAR_CHORD_DEPTHS = (6337, 61417, 585989)
AXIAL_DEPTHS = (109, 397, 1409, 5003, 17383, 59879, 207827, 726307)
OBLIQUE_DEPTHS = (1493, 10429, 73291, 514229)
FAMILY_SIZES = {
    "rear-oblique-near-tangent": 24, "clipped-seam": 12, "polar-chord": 12,
    "polar-axial-plane": 16, "polar-oblique-plane": 8,
}


def policy():
    return records.sealed({
        "schema": SCHEMA, "required_family_sizes_per_physical_id": FAMILY_SIZES,
        "rear_relative_depth_denominators": list(NEAR_TANGENCY_DEPTHS),
        "polar_chord_relative_depth_denominators": list(POLAR_CHORD_DEPTHS),
        "axial_relative_depth_denominators": list(AXIAL_DEPTHS),
        "oblique_relative_depth_denominators": list(OBLIQUE_DEPTHS),
        "rounding": "Exact rational requests with square roots rounded down at 10^-16 for construction anchors.",
        "eligibility": "One attempt per stratum. Physical duplicates including endpoint reversal remain visible.",
        "seed": "A single external 256-bit seed applies symmetric bounded rational physical jitter.",
        "freeze": "Verify a sealed candidate inventory before drawing. Its bytes do not affect the trial geometry.",
    })


def _jitter(seed, identity, family):
    hashed = records.digest([SCHEMA, seed, identity, family])
    return Q(int(hashed[:8], 16)-2**31, 2**38)


def _near_tangencies(a, rear, jitter):
    for elevation, azimuth, denominator, sz in product(
        map(Q, ("0.231", "0.403")), map(Q, ("-0.036", "0.063")), NEAR_TANGENCY_DEPTHS, (-1, 1),
    ):
        az_co, az_si = _unit_circle(azimuth+jitter/10)
        h, v = _unit_circle(elevation)
        normal = (-h*az_co, h*az_si, sz*v)
        meridian = (v*az_co, -v*az_si, sz*h)
        transverse = (az_si, az_co, 0)
        tangent = vec.add(vec.scale(meridian, Q(20, 29)), vec.scale(transverse, Q(21, 29)))
        depth = (1+jitter)/denominator
        # Systematically bracket the ideal carrier with both physical offsets.
        inside = azimuth > 0
        center = vec.add((0, 0, sz*a), vec.scale(normal, rear*(1-depth if inside else 1+depth)))
        yield _chord(center, tangent, rear*Q(13, 83)), {
            "sign_z": sz, "relative_depth": str(depth), "carrier_side": "inside" if inside else "outside",
        }


def _clipped_seams(a, rear, jitter):
    for z_factor, sy, sz in product(map(Q, ("0.297", "0.473", "0.641")), (-1, 1), (-1, 1)):
        margin = (1+jitter)*Q(1, 109)
        horizontal = rear*_root_below(1-z_factor*z_factor)
        x = -horizontal*(1-margin)
        z = sz*(a+rear*z_factor)
        yield ((x, -sy*x*Q(1, 17), z), (x, -sy*x*Q(3, 11), z)), {
            "sign_y": sy, "sign_z": sz, "relative_radial_margin": str(margin),
        }


def _polar_chords(a, outer, jitter):
    for depth_denom, sy, sz in product(POLAR_CHORD_DEPTHS, (-1, 1), (-1, 1)):
        depth = (1+jitter)/depth_denom
        height = outer*(1-depth)
        radius = _root_below((outer-height)*(outer+height))
        center = (0, sy*radius*Q(1, 149), sz*height)
        direction = (1, sy*Q(1, 29), sz*radius*Q(1, 53)/a)
        yield _chord(center, direction, 2*radius), {
            "sign_y": sy, "sign_z": sz, "relative_depth": str(depth),
        }


def _planes(outer, axial, oblique):
    for denominator, sz in product(AXIAL_DEPTHS, (-1, 1)):
        depth = (1+axial)/denominator
        yield "polar-axial-plane", Plane.create((0, 0, 1), sz*outer*(1-depth)), {
            "sign_z": sz, "relative_depth": str(depth),
        }
    for denominator, sz in product(OBLIQUE_DEPTHS, (-1, 1)):
        depth = (1+oblique)/denominator
        # Tilt decreases with depth so the chosen carrier remains near the pole.
        slope = _root_below(depth)*Q(1, 6)
        nz = slope.denominator
        nx = slope.numerator
        yield "polar-oblique-plane", Plane.create((nx, -2*nx, sz*nz), nz*outer*(1-depth)), {
            "sign_z": sz, "relative_depth": str(depth), "tilt_x_over_z": str(slope),
        }


def draw(physical, external_seed, candidate_commitment, *, excluded=()):
    """Draw after candidate freeze with a fixed request count and no retries."""
    if not all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
               for value in (external_seed, candidate_commitment)):
        raise ValueError("require canonical external seed and candidate commitment")
    admitted = patches.bind(physical)
    a, b, c = admitted.lengths
    outer, scale = admitted.outer, a+b+c
    identity = admitted.identity
    domain = [[str(-scale)]*3, [str(scale)]*3]
    seen, rows = set(excluded), []

    def trial(family, kind, key, fields, settings):
        eligibility = "DUPLICATE" if key in seen else "PENDING_REFERENCE"
        seen.add(key)
        rows.append({**MODEL_TASK, "family": family, "kind": kind, "physical_id": identity,
                     "request_id": key, "eligibility": eligibility, **fields, "geometry_draw": settings})

    inputs = {
        "rear-oblique-near-tangent": (_near_tangencies, (a, b-c)),
        "clipped-seam": (_clipped_seams, (a, b-c)),
        "polar-chord": (_polar_chords, (a, outer)),
    }
    for family, (generator, dimensions) in inputs.items():
        for (p, q), settings in generator(*dimensions, _jitter(external_seed, identity, family)):
            trial(family, "segment", segment_key(identity, p, q),
                  {"start": list(map(str, p)), "finish": list(map(str, q))}, settings)
    for family, plane, settings in _planes(outer, _jitter(external_seed, identity, "axial"),
                                           _jitter(external_seed, identity, "oblique")):
        trial(family, "plane", plane_key(identity, plane, domain),
              {"plane": plane.wire(), "domain": domain}, settings)
    return rows
