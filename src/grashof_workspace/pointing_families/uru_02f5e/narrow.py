"""Narrow physical scope, strict obstructions and verifiable one-tip outcomes."""
from fractions import Fraction as Q
from functools import lru_cache
from math import lcm

import numpy as np

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import digest
from ..uru_02f1.request import physical_input
from ..uru_02f5c import disk, missing, reach, verify_disk, verify_reach
from ..uru_02f5d.balanced import five_axis


P = I.point
STOPS = (((-13, 13),), ((-170, 170),), ((-175, -120), (120, 175)), ((-165, 165),), ((-165, 165),))
STATUS = {"Y": "YES", "N": "NO", "O": "OPEN"}


def describe(profile):
    try:
        reduced = five_axis(profile)
        a, b, c = map(Q, reduced["abc"])
        stops = tuple(tuple(tuple(map(Q, row)) for row in (
            stop if isinstance(stop[0], (tuple, list)) else (stop,))) for stop in reduced["stops"])
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
        return None
    return reduced if stops == STOPS and min(a, b, c) > 0 else None


@lru_cache(maxsize=32)
def constants(a, b, c):
    cos_yaw, sin_yaw = trig(Q(13), True)
    m = root(P(a*a+b*b) + trig(Q(175), True)[0].scale(2*a*b))
    M = root(P(a*a+b*b-a*b))
    yaw_min = I(c/sin_yaw.hi, c/sin_yaw.lo)
    radial_min, upper = m+P(c), M-P(c)
    lower = I(max(yaw_min.lo,radial_min.lo), max(yaw_min.hi,radial_min.hi))
    return m, M, cos_yaw, sin_yaw, radial_min, yaw_min, lower, upper


def necessary(profile, tip=None):
    reduced = describe(profile)
    if reduced is None:
        return None
    a, b, c = map(Q,reduced["abc"])
    m, M, cos_yaw, sin_yaw, radial_min, yaw_min, lower, upper = constants(a,b,c)
    request = {**reduced, "p": list(map(str,map(Q,tip))) if tip is not None else ["0","0","0"]}
    q = physical_input(request)
    global_gap = lower-upper
    full, poss = ("NO","EMPTY") if global_gap.lo > 0 else ("OPEN","UNRESOLVED")
    margins = {"strict_global_gap":global_gap.json()}
    if tip is not None:
        x,y,z = q.query.exact_target
        r = root(P(x*x+y*y+z*z))
        yaw_gap = sin_yaw.scale(abs(x))-cos_yaw.scale(abs(y))-P(c)
        inner_gap, outer_gap = r-radial_min, upper-r
        if min(yaw_gap.hi,inner_gap.hi,outer_gap.hi) < 0:
            full = "NO"
        margins.update(yaw=yaw_gap.json(), inner=inner_gap.json(), outer=outer_gap.json())
    body = {"schema":"uru.02f5e.narrow-necessary.v1", "profile":q.physical_profile.key,
            "lengths":list(map(str,(a,b,c))), "request":q.identity if tip is not None else None,
            "wrist_shell":[m.json(),M.json()], "search_radius":[lower.json(),upper.json()],
            "individual_lower_bounds":{"elbow":radial_min.json(),"yaw":yaw_min.json()},
            "full":full,"existence":poss,"margins":margins}
    return {**body,"sha256":digest(body)}


def read_necessary(profile, tip, receipt):
    """Reopen signed yaw and elbow bounds through the half-angle construction."""
    if receipt is None or necessary(profile,tip) != receipt:
        return False
    a, b, c = map(Q,receipt["lengths"])
    half_fold = trig(Q(175,2), True)[0]
    m = root(P((a-b)**2) + half_fold.square().scale(4*a*b))
    M = root(P((a-b)**2+a*b))
    upper = M-P(c)
    fold_excludes = m.lo+c>upper.hi
    _, sine = trig(Q(13), True)
    wedge_excludes = c > (upper*sine).hi if upper.lo > 0 else upper.hi <= 0
    global_proof = fold_excludes or wedge_excludes
    if receipt["existence"] == "EMPTY":
        return global_proof and receipt["full"] == "NO"
    if tip is None or receipt["full"] == "OPEN":
        return not global_proof
    x,y,z = map(Q,tip)
    # Compare with rational squared tip radius instead of recovering r.
    r2=P(x*x+y*y+z*z)
    outer = upper.hi < 0 or (upper.square()-r2).hi < 0
    inner = ((m+P(c)).square()-r2).lo > 0
    cos_yaw = trig(Q(77),True)[1]
    yaw = (cos_yaw.scale(abs(y))-sine.scale(abs(x))+P(c)).lo > 0
    return yaw or outer or inner


def point(profile, tip, *, reach_fallback=False, blocked_search=False, disk_budget=disk.DEFAULT_BUDGET):
    limited = necessary(profile,tip)
    if limited is None:
        return None
    if not read_necessary(profile,tip,limited):
        raise ValueError("independent Narrow shell reader disagrees")
    exact_tip = tuple(map(Q,tip))
    raw = {**describe(profile), "p":list(map(str,exact_tip))}
    q = physical_input(raw)
    full, full_method, full_proof = limited["full"], "necessary-geometric-exclusion", limited
    if full == "OPEN":
        packet = disk.produce(q,budget=disk_budget)
        if not verify_disk.verify(q,packet):
            raise ValueError("independent Narrow simultaneous disk reader rejected a packet")
        full, full_method, full_proof = packet["strict_status"], "simultaneous-direction-disk", packet
        if full == "OPEN" and blocked_search:
            blocked = missing.search(q,packet,exhaustive_general=True)
            if not missing.verify(q,packet,blocked):
                raise ValueError("independent Narrow missing-direction reader rejected a packet")
            full = blocked["strict_status"]
            full_method = "separately-verified-missing-direction"
            full_proof = {"disk":packet,"missing":blocked}
    grade, reach_method, reach_proof = "OPEN", "none", None
    denominator = lcm(*(v.denominator for v in exact_tip))
    integers = [int(v*denominator) for v in exact_tip]
    if denominator <= 2**53 and max(map(abs,integers)) <= 2**53:
        positions = np.asarray([integers],dtype=np.int64)
        args = q.query.exact_lengths, q.physical_profile, positions, denominator
        proposal = reach.candidate_codes(*args)
        established = verify_reach.read_codes(*args,proposal)
        grade = STATUS[chr(int(established[0]))]
        if grade != "OPEN":
            reach_method = "independent-reach-circle-or-strict-exclusion"
            reach_proof = {"numerators":integers,"denominator":denominator,"code":int(proposal[0])}
    if grade == "OPEN" and reach_fallback:
        candidate,proof = reach.fallback(q,raw)
        if proof is not None:
            reopened = verify_reach.read_fallback(q,raw,proof)
            if candidate != reopened:
                raise ValueError("independent Narrow fallback reader disagrees")
            grade, reach_method, reach_proof = STATUS[reopened], "strict-fallback", proof
    if full == "YES":
        if grade == "NO":
            raise ValueError("Narrow universal pointing conflicts with independent reach exclusion")
        if grade == "OPEN":
            grade, reach_method, reach_proof = "YES", "implied-by-verified-full", {"full":full_proof["sha256"]}
    body = {"schema":"uru.02f5e.narrow-point.v1","physical":raw,"request":q.identity,
            "reach":{"grade":grade,"method":reach_method,"proof":reach_proof},
            "full":{"grade":full,"method":full_method,"proof":full_proof}}
    return {**body,"sha256":digest(body)}


def search_axis(profile, *, denominator=8192, weights=(4, 5, 3, 6, 2, 7, 1)):
    """Search physics-derived axial radii in both sectors, inflating no OPEN."""
    registered = necessary(profile)
    if not read_necessary(profile,None,registered):
        raise ValueError("bad physical profile or independent narrowed search bound")
    if registered["existence"] == "EMPTY":
        return {"necessary":registered,"sheets":[]}
    lower, upper = [tuple(map(Q,v)) for v in registered["search_radius"]]
    lo, hi = lower[1], upper[0]
    results = []
    for sheet in (1,-1):
        attempts = []
        found = None
        for weight in weights:
            trial = Q(round((lo+(hi-lo)*Q(weight,8))*denominator),denominator)
            if not lo<trial<hi:
                continue
            fact = point(profile,(sheet*trial,0,0))
            attempts.append({"tip":fact["physical"]["p"],"grade":fact["full"]["grade"],
                             "proof_sha256":fact["sha256"]})
            if fact["full"]["grade"] == "YES":
                found=fact
                break
        results.append({"sector":sheet,"attempts":attempts,"witness":found})
    return {"necessary":registered,"sheets":results}
