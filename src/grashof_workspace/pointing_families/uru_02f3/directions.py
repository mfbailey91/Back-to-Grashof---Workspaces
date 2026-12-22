"""Directed ZYYZY inverse branches at a fixed tip and independent witness checks."""
from __future__ import annotations

import math
from dataclasses import asdict
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import PI_HI, PI_LO, component_list, projection, trig
from ..uru_02f.request import Request, encoded
from ..uru_02f.solver import witness_record
from ..uru_02f1.request import calibrated_components
from ..uru_02f1.strict_math import ExactStops, cardinal_direction, direction_member, named_member
from ..uru_02f1.verify import rotation_product, verify_pose
from ..uru_02f2.extension import (
    _named_display_lift,
    alignment_proof,
    alignment_witnesses,
    exact_outer,
    verify_alignment,
)
from ..uru_02f2.pointing import _examples
from .inner_alignment import (
    CONTACT as INNER_CONTACT,
    exact_inner_heading,
    inner_witnesses,
    verify_inner_alignment,
    verify_inner_pose,
)
from .rays import parse_ray, sqrt_interval

TOLERANCE = 1e-10
BASIS = "uru.02f3.directed-inverse.v1"
ONE = I.point(1)
ZERO = I.point(0)


def _thin(value):
    """Round interval endpoints outward if symbolic products accumulate."""
    if value.lo == value.hi or max(value.lo.denominator.bit_length(), value.hi.denominator.bit_length()) < 113:
        return value
    grid = 2**88
    return I(Q(value.lo*grid//1, grid), Q(-(-value.hi*grid//1), grid))


def _divide(value, denominator):
    return _thin(value * I(1/denominator.hi, 1/denominator.lo))


def _norm2(vector):
    return sum((value.square() for value in vector), ZERO)


def _unit_bound(value):
    lo = min(Q(1), max(Q(-1), value.lo))
    hi = min(Q(1), max(Q(-1), value.hi))
    return _thin(I(lo, hi))


@lru_cache(maxsize=256)
def _elbow_bands(a, b, domain, degrees):
    return tuple(I.point(a*a+b*b) + projection(Q(1), Q(0), arc, degrees).scale(2*a*b)
                 for arc in component_list(domain))


def _entire_circle(domain, degrees):
    return domain is None or any(hi-lo >= (360 if degrees else 2*PI_HI) for lo,hi in domain)


def _covers_antipodes(domain, degrees):
    return domain is None or any(hi-lo >= (180 if degrees else PI_HI) for lo,hi in domain)


def _stop_arc(vector, component, degrees):
    lo,hi = component
    half_hi, turn_lo = (Q(180),Q(360)) if degrees else (PI_HI,2*PI_LO)
    if half_hi < hi-lo < turn_lo:
        # The long closed arc is the complement of an open minor sector.
        # This avoids adding an artificial midpoint seam inside the stop.
        # Rays on either end of the minor sector are admitted exactly.
        c0,s0 = trig(lo,degrees)
        c1,s1 = trig(hi,degrees)
        x,y = vector
        left,right = c1*y-s1*x, s0*x-c0*y
        if left.hi <= 0 or right.hi <= 0:
            return True
        if left.lo > 0 and right.lo > 0:
            return False
        return None
    return direction_member(vector,(component,),degrees)


def _vote(vector, domain, degrees):
    if _entire_circle(domain, degrees):
        return True
    assert domain is not None
    votes = tuple(_stop_arc(vector,component,degrees) for component in domain)
    return True if True in votes else None if None in votes else False


def _record(angles, domains, detail, votes):
    result = {"checks": list(votes), "excluded": [i+1 for i,value in enumerate(votes) if value is False]}
    if detail:
        result["source_bearings"] = [None if pair is None else [v.json() for v in pair] for pair in angles]
        result["source_components"] = [None if domain is None else [[str(lo), str(hi)] for lo,hi in domain]
                                       for domain in domains[:len(votes)]]
    return result


def _latitude(dx, dy, dz, yaw, elbow, shoulder_triangle, planar, radius2):
    """Run the local forearm basis from unnormalized complex products."""
    cu, su = yaw
    ce, se = elbow
    a,b,wz = shoulder_triangle
    # Both orientation products have norm r^2. Express the forearm
    # product directly to avoid repeated dependence on the elbow bounds.
    shoulder = (_thin(planar*(I.point(a)+ce.scale(b))-wz*se.scale(b)),
                _thin(-wz*(I.point(a)+ce.scale(b))-planar*se.scale(b)))
    ct = _unit_bound(_divide(planar*(I.point(b)+ce.scale(a))+wz*se.scale(a),radius2))
    st = _unit_bound(_divide(planar*se.scale(a)-wz*(I.point(b)+ce.scale(a)),radius2))
    local_radial = cu*dx+su*dy
    return shoulder, (_unit_bound(ct*local_radial-st*dz), _unit_bound(cu*dy-su*dx),
                      _unit_bound(st*local_radial+ct*dz))


def patch_conditions(q: Request, unit_bounds, *, detail=False, elbow_sign=None):
    """Classify the directions enclosed by a box whose inputs are unit vectors.

    A covered patch requires one branch throughout the entire closed patch.
    An excluded patch accounts for every branch, including possible poles.
    No angular interval uses the convex hull of lifted stop components.
    """
    if elbow_sign is not None and (type(elbow_sign) is not int or elbow_sign not in (-1,1)):
        raise ValueError("an elbow view must use a regular source sign")
    stops = ExactStops.read(q)
    domains, degrees = stops.source, stops.angle_degrees
    scale = sum(q.query.exact_lengths)
    a,b,c = (v/scale for v in q.query.exact_lengths)
    p = tuple(v/scale for v in q.query.exact_target)
    d = tuple(unit_bounds)
    if len(d) != 3 or any(v.lo > v.hi or v.lo < -1 or v.hi > 1 for v in d):
        raise ValueError("invalid enclosure of a unit direction")
    wx,wy,wz = (I.point(v)-u.scale(c) for v,u in zip(p,d,strict=True))
    r2direct = _norm2((wx,wy,wz))
    r2unit = I.point(sum(v*v for v in p)+c*c) - sum((u.scale(2*c*v) for v,u in zip(p,d,strict=True)),ZERO)
    r2 = _thin(I(max(r2direct.lo,r2unit.lo),min(r2direct.hi,r2unit.hi)))
    if r2.lo > r2.hi:
        raise ValueError("inconsistent enclosure of a unit direction")
    h = sqrt_interval(_norm2((wx,wy)))
    bands = _elbow_bands(a,b,domains[2],degrees)
    proof = {"kind": "OPEN", "rule": BASIS, "branches": []}
    if detail:
        proof.update(unit_bounds=[v.json() for v in d], wrist_center=[v.json() for v in (wx,wy,wz)],
                     radius_squared=r2.json(), allowed_radius_squared=[v.json() for v in bands])
    if all(r2.hi < band.lo or band.hi < r2.lo for band in bands):
        return {**proof,"kind":"EXCLUDED","reason":"wrist-radius-excluded"}
    ce_limit = (r2-I.point(a*a+b*b)).scale(1/(2*a*b))
    if ce_limit.hi < -1 or ce_limit.lo > 1:
        return {**proof,"kind":"EXCLUDED","reason":"outside-two-link-radial-image"}
    geometry_covers = -1 <= ce_limit.lo <= ce_limit.hi <= 1
    ce = _unit_bound(ce_limit)
    se = sqrt_interval(ONE-ce.square())
    elbows = ((0, ZERO),) if se.hi == 0 else ((1,se),(-1,-se))
    if elbow_sign is not None:
        # Collinear configurations are sign zero and shared by both views.
        # An interval reaching a seam retains that endpoint in either branch.
        elbows = tuple(branch for branch in elbows if branch[0] in (0,elbow_sign))
    if r2.lo <= 0:
        return {**proof,"reason":"folded-family-shoulder-and-yaw-not-enumerated"}
    if h.lo > 0:
        bases = [(sign, (wx.scale(sign),wy.scale(sign)), h.scale(sign),None) for sign in (1,-1)]
    elif h.hi == 0 and domains[0] is not None and all(lo == hi for lo,hi in domains[0]):
        bases = [(0,trig(lo,degrees),ZERO,lo) for lo,_ in domains[0]]
    else:
        return {**proof,"reason":"axial-yaw-family-not-enumerated"}

    for sign, bearing, planar, exact_yaw in bases:
        yaw_vote = True if exact_yaw is not None else _vote(bearing,domains[0],degrees)
        basis = {"bearing_sign":sign}
        if exact_yaw is not None:
            basis["locked_yaw"] = str(exact_yaw)
        if yaw_vote is False:
            proof["branches"].append({**basis, **_record((bearing,),domains,detail,(False,))})
            continue
        yaw = bearing if sign == 0 else tuple(_unit_bound(_divide(v,h)) for v in bearing)
        for inverse_elbow_sign, es in elbows:
            elbow = (ce,es)
            elbow_vote = _vote(elbow,domains[2],degrees)
            shoulder, local = _latitude(*d, yaw, elbow,(a,b,wz),planar,r2)
            axes = (bearing,shoulder,elbow)
            joints = (yaw_vote,_vote(shoulder,domains[1],degrees),elbow_vote)
            current = {**basis,"elbow_sign":inverse_elbow_sign}
            if False in joints:
                proof["branches"].append({**current, **_record(axes,domains,detail,joints)})
                continue
            lx,ly,lz = local
            radius = sqrt_interval(_norm2((lx,ly)))
            forms = (0,) if radius.hi == 0 else (1,-1)
            for form in forms:
                wrist_yaw = None if form == 0 else (lx.scale(form),ly.scale(form))
                wrist_pitch = (radius.scale(form),-lz)
                # A box including a possible pole must keep its entire free
                # yaw fibre, even when the neighboring form lies outside Q4.
                wrist_vote = (True if form == 0 or _entire_circle(domains[3],degrees)
                              else None if radius.lo == 0 else _vote(wrist_yaw,domains[3],degrees))
                checks = (*joints,wrist_vote,_vote(wrist_pitch,domains[4],degrees))
                proof["branches"].append({**current,"wrist_form":form,
                    **_record((*axes,wrist_yaw,wrist_pitch),domains,detail,checks)})
            # When the wrist yaw domain plus its antipode covers the
            # circle, two admissible pitch lifts certify their alternative
            # yaw forms together. This retains every free-yaw pole inside
            # a closed cell, including cells where no single form works.
            if (forms == (1,-1) and all(v is True for v in joints) and _covers_antipodes(domains[3],degrees)
                    and all(_vote((radius.scale(form),-lz),domains[4],degrees) is True for form in forms)):
                pair = {**current,"wrist_form":2,"checks":[*joints,True,True],"excluded":[]}
                if detail:
                    pair["wrist_yaw_basis"] = "component-plus-antipode-covers-circle"
                    pair["source_components"] = [
                        None if arc is None else [[str(lo),str(hi)] for lo,hi in arc]
                        for arc in domains
                    ]
                    pair["wrist_pitch_bearings"] = [[radius.scale(form).json(),(-lz).json()] for form in forms]
                proof["branches"].append(pair)

    if geometry_covers and any(all(v is True for v in row["checks"]) for row in proof["branches"]):
        return {**proof,"kind":"COVERED","reason":"one-admitted-inverse-branch"}
    if all(row["excluded"] for row in proof["branches"]):
        return {**proof,"kind":"EXCLUDED","reason":"all-inverse-branches-excluded"}
    return {**proof,"reason":"directed-stop-or-singular-bound-unresolved"}


def _named_contact_candidates(q, proof):
    """Realize exact named-degree bearings that atan2 roundoff can miss."""
    if q.physical_profile.record["units"] != "degrees":
        return
    domains = tuple(calibrated_components(q))
    for branch in proof["branches"]:
        if branch["checks"] != [True]*5 or branch.get("wrist_form") == 2:
            continue
        source, free = [], []
        pairs = branch["source_bearings"]
        for index,(joint,domain,pair) in enumerate(zip(q.profile.joints,domains,pairs,strict=True),1):
            if pair is None:
                name = None
                free.append(index)
            else:
                name = cardinal_direction(tuple(I(Q(lo),Q(hi)) for lo,hi in pair))
                if name is None:
                    break
            axes = {"components": [
                {"component":component,"admitted":name is None or named_member(name,((lo,hi),),True)}
                for lo,hi,_,component,*_ in domain or ()
            ]}
            shown = _named_display_lift(joint,name,domain,axes)
            if shown is None:
                break
            source.append(shown)
        else:
            witness = witness_record(q,tuple(source),contact="named-direction-contact",free=tuple(free))
            if witness is not None:
                yield witness


def _exact_elbow_parity(q, proof):
    """Read the exact extension or fold from the directed wrist geometry."""
    if proof.get("alignment"):
        return 0
    if proof.get("inner_alignment"):
        a,b,c = q.query.exact_lengths
        return 0 if c > max(a,b) else 1
    radius = proof.get("radius_squared")
    if radius is None or radius[0] != radius[1]:
        return None
    a,b,c = q.query.exact_lengths
    wrist_squared = Q(radius[0])*(a+b+c)**2
    if wrist_squared == (a+b)**2:
        return 0
    if wrist_squared == (a-b)**2:
        return 1
    return None


def _pose_record(q, direction, witness, proof):
    verify_pose(q,witness)
    _, tool = rotation_product(q.query.lengths,tuple(witness["source"]))
    errors = (math.dist(witness["heading"],direction),math.dist(tool,direction))
    if not all(v <= TOLERANCE for v in errors):
        raise ValueError("same pose fails dual forward heading check")
    contact = witness["contact"]
    if contact not in {None,"named-direction-contact","exact-full-extension",INNER_CONTACT}:
        raise ValueError("unknown directional contact provenance")
    if contact == "named-direction-contact" and not any(
            tuple(candidate["source"]) == tuple(witness["source"])
            and tuple(candidate["free"]) == tuple(witness["free"])
            for candidate in _named_contact_candidates(q, proof)):
        raise ValueError("named contact lacks a matching exact bearing realization")
    if contact == INNER_CONTACT and not proof.get("inner_alignment"):
        raise ValueError("inner-alignment contact lacks its exact geometry")
    if contact == "exact-full-extension" and not proof.get("alignment"):
        raise ValueError("full-extension contact lacks its exact geometry")
    for index in witness["free"]:
        shifted = list(witness["source"])
        shifted[index-1] += .47
        if math.dist(rotation_product(q.query.lengths,tuple(shifted))[1],tool) > 2*TOLERANCE:
            raise ValueError("declared free coordinate moves the tool ray")
    canonical = witness_record(q,tuple(witness["source"]),contact=contact,free=tuple(witness["free"]),
                               incident=witness["incident_assemblies"])
    principal = canonical["principal"]
    e = principal[2]
    parity = _exact_elbow_parity(q,proof)
    if parity is not None:
        literal = canonical["source"][2]
        turn = round(literal/math.pi)
        seam = turn*math.pi
        # The directed geometry supplies exact collinearity. This check ties
        # its half-turn to the checked floating realization of that lift.
        roundoff = 8*max(math.ulp(literal),math.ulp(seam),math.ulp(math.pi))
        if turn % 2 != parity or abs(literal-seam) > min(TOLERANCE,roundoff):
            raise ValueError("displayed elbow does not realize the proved contact")
        elbow_sign = 0
    elif e in (0., math.pi, -math.pi):
        raise ValueError("rounded elbow seam lacks an exact contact")
    else:
        elbow_sign = 1 if e > 0 else -1
    return {**canonical,"direction_residuals":errors,"elbow_sign":elbow_sign,
            "chart_site":{"base_yaw":principal[0],"shoulder":principal[1],
                          "wrist_yaw":principal[3],"wrist_pitch":principal[4]},
            "lift_ranges":[[asdict(r) for r in j.lift_ranges(v)]
                           for j,v in zip(q.profile.joints,principal,strict=True)]}


def _record_result(q, spec, display, proof, examples):
    strict = {"COVERED":"YES","EXCLUDED":"NO","OPEN":"OPEN"}[proof["kind"]]
    measured = bool(examples)
    status = strict if strict != "OPEN" else "YES" if measured else "OPEN"
    if strict == "NO" and measured:
        status = strict = "CONFLICT"
    return {"schema":"uru.02f3.heading.v1","physical_id":q.identity,"requested":spec,"normalized":display,
            "status":status,"strict_status":strict,"method":"directed-inverse-branches",
            "reason":proof["reason"],"certificate":proof,
            "realization":"quarantined" if status == "CONFLICT" else "checked" if measured
                          else "unrealized" if status=="YES" else "absent",
            "witness":examples[0] if measured and status != "CONFLICT" else None,
            "alternatives":examples[1:] if status != "CONFLICT" else [],
            "quarantine":examples if status == "CONFLICT" else []}


def _heading_proof(q, spec, bounds):
    inner = exact_inner_heading(q, spec)
    if inner is not None:
        return inner
    if exact_outer(q):
        outward, _, _ = parse_ray(tuple(map(str,q.query.exact_target)))
        if spec != outward:
            return {"kind":"EXCLUDED","rule":"uru.02f3.outer-ray.v1","branches":[],
                    "reason":"exact-outer-reach-all-links-aligned","required_ray":outward}
        alignment = alignment_proof(q)
        if alignment is not None and verify_alignment(q,alignment) and alignment["status"] != "OPEN":
            return {"kind":"COVERED" if alignment["status"] == "YES" else "EXCLUDED",
                    "rule":"uru.02f3.outer-ray.v1","branches":[],"reason":"exact-outer-alignment",
                    "required_ray":outward,"alignment":alignment}
    return patch_conditions(q,bounds,detail=True)


def heading(q: Request, requested, *, probe_excluded=False):
    """Solve one ray without inferring or caching any full-sphere result."""
    spec, bounds, display = parse_ray(requested)
    proof = _heading_proof(q,spec,bounds)
    examples = {}
    inner = proof.get("inner_alignment")
    candidates = []
    # Here a display assembly must come from an exactly admitted alignment.
    if inner is not None:
        if proof["kind"] == "COVERED":
            candidates.extend(inner_witnesses(q,inner))
    # Elsewhere, a supplemental falsification run can probe a proved exclusion.
    # A surviving numerical claim is quarantined rather than displayed.
    elif proof["kind"] != "EXCLUDED" or probe_excluded:
        candidates.extend((*_named_contact_candidates(q,proof),*_examples(q,display)))
        if proof.get("alignment") and proof["kind"] == "COVERED":
            candidates.extend(alignment_witnesses(q,proof["alignment"]))
    for raw in candidates:
        try:
            pose = _pose_record(q,display,raw,proof)
            examples[pose["witness_id"]] = pose
        except ValueError:
            continue
    return _record_result(q,spec,display,proof,list(examples.values()))


def verify_heading(q: Request, requested, record) -> bool:
    """Reopen the branch inequalities and both FK products without inverse search."""
    try:
        spec,bounds,display = parse_ray(requested)
        proof = _heading_proof(q,spec,bounds)
        examples = ([record["witness"],*record["alternatives"]] if record["witness"] is not None
                    else record["quarantine"])
        if len({row["witness_id"] for row in examples}) != len(examples):
            return False
        inner = proof.get("inner_alignment")
        if inner is not None and (
                not verify_inner_alignment(q, record["certificate"]["inner_alignment"])
                or examples and (proof["kind"] != "COVERED"
                                 or not all(verify_inner_pose(q, row, inner) for row in examples))):
            return False
        fresh = [_pose_record(q,display,row,proof) for row in examples]
        return encoded(record) == encoded(_record_result(q,spec,display,proof,fresh))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
