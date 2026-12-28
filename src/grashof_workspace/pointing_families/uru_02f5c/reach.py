"""Geometry-led position witnesses. Floating point only proposes certificates."""
from math import atan2, cos, radians, sin
from fractions import Fraction
import numpy as np

from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f3.inner_alignment import BoundaryEngine, reopen_position
from .reach_geometry import RADIUS_WEIGHTS, YAW_FACTORS, pack_code, profile_scope, triples

PROPOSAL_GAP = 2e-12
CARDINALS = ((0,0,1), (0,0,-1), (1,0,0), (-1,0,0), (0,1,0), (0,-1,0))


def candidate_codes(lengths, profile, numerators, denominator):
    """Generate geometric attempts for exact Cartesian centers, never reading old labels."""
    codes = np.zeros(len(numerators), dtype=np.uint16)
    scope = profile_scope(profile)
    if scope is None or min(lengths) <= 0:
        return codes
    scale = sum(lengths)
    x, y, z = (triples(numerators, denominator) / float(scale)).T
    a, b, c = (float(u / scale) for u in lengths)
    max_yaw, lower, upper = map(lambda value: radians(float(value)), scope)
    ca, sa = cos(max_yaw), sin(max_yaw)
    upper_cos, lower_cos = cos(upper), cos(lower)
    shoulder_min = cos(radians(170))
    wrist_slope = sin(radians(15))**2 / cos(radians(15))**2
    pitch_overlap = sin(radians(15))
    m = np.sqrt(a*a + b*b + 2*a*b*upper_cos)
    M = np.sqrt(a*a + b*b + 2*a*b*lower_cos)
    h = np.hypot(x, y)
    raw_delta = np.abs(y)*ca-np.abs(x)*sa
    delta = np.maximum(0, raw_delta)
    rho = np.hypot(np.where(raw_delta > 0, np.abs(x)*ca+np.abs(y)*sa, h), z)
    gap = np.maximum.reduce((m-rho, rho-M, np.zeros_like(rho)))
    codes[delta*delta+gap*gap > c*c+PROPOSAL_GAP] = 1
    if b<a:
        offset = np.arcsin(b/a)
        positive = -x-c
        max_tilt = np.arctan2(np.abs(z)+c, positive)
        no_shoulder = (positive>0) & (max_tilt+offset<radians(10)-PROPOSAL_GAP)
        codes[(codes==0) & no_shoulder] = 2
    # Strict floating margins initially keep near-contact cases for exact
    # fallback. The directional reader rechecks all emitted choices.
    for yaw_index, factor in enumerate(YAW_FACTORS):
        selected = np.flatnonzero(codes==0)
        if not len(selected):
            break
        if factor is None:
            selected = selected[(h[selected]>0) & (raw_delta[selected] < -PROPOSAL_GAP)]
            if not len(selected):
                continue
            radial = np.copysign(h[selected], x[selected])
            normal = np.zeros(len(selected))
        else:
            theta = max_yaw*float(factor)
            ct, st = cos(theta), sin(theta)
            radial = ct*x[selected]+st*y[selected]
            normal = ct*y[selected]-st*x[selected]
        vertical = z[selected]
        rho2 = radial*radial+vertical*vertical
        in_plane = np.sqrt(rho2)
        d2 = c*c-normal*normal
        disk = np.sqrt(np.maximum(0,d2))
        lo = np.maximum(m,np.abs(in_plane-disk))
        hi = np.minimum(M,in_plane+disk)
        possible = (d2 > PROPOSAL_GAP) & (in_plane > PROPOSAL_GAP) & (hi > lo+PROPOSAL_GAP)
        chosen = selected[possible]
        if not len(chosen):
            continue
        radial, normal, vertical, rho2, in_plane, d2, lo, hi = (
            v[possible] for v in (radial,normal,vertical,rho2,in_plane,d2,lo,hi))
        for weight_index, weight in enumerate(RADIUS_WEIGHTS):
            active = codes[chosen]==0
            if not active.any():
                break
            ray = chosen[active]
            px, py, pz, p2, P, disk2, left, right = (
                v[active] for v in (radial,normal,vertical,rho2,in_plane,d2,lo,hi))
            radius = left+float(weight)*(right-left)
            s2 = radius*radius
            axis = (p2+s2-disk2)/(2*P)
            alt2 = s2-axis*axis
            magnitude = np.sqrt(np.maximum(0,alt2))
            ce = (s2-a*a-b*b)/(2*a*b)
            elbow_magnitude = np.sqrt(np.maximum(0,1-ce*ce))
            valid = (alt2>PROPOSAL_GAP) & (ce>upper_cos+PROPOSAL_GAP) & (ce<lower_cos-PROPOSAL_GAP)
            for bend in (0,1):
                alt = magnitude if bend else -magnitude
                wx = (px*axis-pz*alt)/P
                wz = (pz*axis+px*alt)/P
                dx, dy, dz = (px-wx)/c, py/c, (pz-wz)/c
                for elbow in (0,1):
                    se = elbow_magnitude if elbow else -elbow_magnitude
                    near, ecc = a+b*ce,b*se
                    c2 = (wx*near-wz*ecc)/s2
                    s2angle = (-wx*ecc-wz*near)/s2
                    forearm_cos = c2*ce-s2angle*se
                    forearm_sin = s2angle*ce+c2*se
                    local_x = forearm_cos*dx-forearm_sin*dz
                    local_z = forearm_sin*dx+forearm_cos*dz
                    legal = valid & (c2 > shoulder_min + PROPOSAL_GAP)
                    principal = ((local_x>PROPOSAL_GAP) | (dy*dy > local_x*local_x*wrist_slope+PROPOSAL_GAP))
                    alternate = (local_x < -PROPOSAL_GAP) & (np.abs(local_z)>pitch_overlap+PROPOSAL_GAP)
                    for form, admissible in enumerate((principal, alternate)):
                        mask = legal & admissible & (codes[ray] == 0)
                        codes[ray[mask]] = pack_code(yaw_index,weight_index,bend,elbow,form)
    return codes


def fallback(q, raw, engine=None):
    """Only the established exact reader can admit a point missed by the construction."""
    for ray in CARDINALS:
        certificate = heading(q, ray)
        if certificate["strict_status"] == "YES" and verify_heading(q, ray, certificate):
            return "Y", {"ray":list(ray), "heading":certificate}
    engine = engine or BoundaryEngine()
    result = reopen_position(raw, engine.point(raw))
    strict = result["strict_status"]
    if strict in ("YES","NO"):
        return strict[0], {"position":result}
    return "O", None
