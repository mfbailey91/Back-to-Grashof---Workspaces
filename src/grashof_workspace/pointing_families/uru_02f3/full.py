"""Full-pointing decisions independent of the selected direction."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..uru_02f._predicate_math import Interval, PI_LO, trig
from ..uru_02f.request import digest, encoded
from ..uru_02f1.strict_math import ExactStops
from ..uru_02f2 import pointing as inherited
from .cover import CoverPolicy, cover, verify_cover, verify_cover_geometry
from .directions import heading, verify_heading
from .families import family_certificate, verify_family
from .nominal import display_ray, nominal_exclusion, verify_nominal
from .rays import parse_ray

VERSION = "02F3A.1"
SCHEMA = "uru.02f3a.full-pointing.v1"
ORDERED_SCHEMA = "uru.02f5.full-pointing.v1"
ORDERED_VERSION = "02F5.1"
SUCCESSOR_SCHEMA = "uru.02f5a.full-pointing.v1"
SUCCESSOR_VERSION = "02F5A.1"
SPATIAL_SCHEMA = "uru.02f5b.full-pointing.v1"
SPATIAL_VERSION = "02F5B.1"
HISTORICAL_VERSION = "02F3.1"
HISTORICAL_SCHEMA = "uru.02f3.full-pointing.v1"
INITIAL_CELLS = 192
REFINED_CELLS = 384
REFINEMENT_DEPTH = 5
LABELS = {
    "transverse-ray-exclusion": "An exact horizontal tangent is excluded across all inverse branches.",
    "coupled-shoulder-wrist": "Both shoulders fit and the paired wrists cover every direction.",
    "reversal-obstruction": "The anti-radial direction is excluded by the calibrated wrist stops.",
    "contact-ray-exclusion": "A geometry-derived contact gap contains a verified excluded direction.",
    "ordered-link-geometry": "The independently checked ordered-link construction resolves this tip.",
    "elbow-union": "Both admitted elbow families cover the full sphere.",
    "nominal-obstruction": "A profile-wide obstruction supplies an impossible direction at this tip.",
    "inherited-free-axes": "The inherited free-axis theorem resolves this full-pointing query.",
    "missing-ray": "The exact direction is excluded across all inverse branches.",
    "cube-cover": "A complete closed dyadic sphere cover is verified.",
    "cube-exclusion": "A verified excluded sphere cell supplies an impossible direction.",
    "incomplete-cover": "The finite cover left unresolved or unvisited directions.",
    "position-exclusion": "A verified position exclusion rules out all directions.",
}


@dataclass(frozen=True, slots=True)
class FullPolicy:
    cells: int = 192
    depth: int = 5
    use_family: bool = True
    use_obstructions: bool = True
    use_probes: bool = True
    auto_refine: bool = True

    def __post_init__(self):
        CoverPolicy(self.cells,self.depth)
        if any(type(flag) is not bool for flag in
               (self.use_family,self.use_obstructions,self.use_probes,self.auto_refine)):
            raise ValueError("invalid full-pointing policy")


def _pack(q, policy, status, method, certificate, ray=None, display=None, *, historical=False):
    declared = asdict(policy)
    schema,version = SCHEMA,VERSION
    if method=="ordered-link-geometry":
        schema,version = ORDERED_SCHEMA,ORDERED_VERSION
    if method in {"reversal-obstruction","contact-ray-exclusion"}:
        schema,version = SUCCESSOR_SCHEMA,SUCCESSOR_VERSION
    if method in {"transverse-ray-exclusion","coupled-shoulder-wrist"}:
        schema,version = SPATIAL_SCHEMA,SPATIAL_VERSION
    if historical:
        schema,version = HISTORICAL_SCHEMA,HISTORICAL_VERSION
        declared = {k:v for k,v in declared.items() if k not in {"use_probes","auto_refine"}}
    body = {"schema":schema,"engine":version,"physical_id":q.identity,"policy":declared,
            "calculation_id":digest((schema,version,q.identity,declared)),
            "status":status,"strict_status":status,"method":method,"reason":LABELS[method],
            "certificate":certificate,"missing_ray":ray,"missing_direction":display}
    return {**body,"sha256":digest(body)}


def _bearing_proposals(q):
    """Enclose inward yaw-wedge normals, then require a strict margin for the test ray."""
    stop = ExactStops.read(q)
    x,y,_ = q.query.exact_target
    c = q.query.exact_lengths[2]
    if c <= 0:
        return
    half_turn = 180 if stop.angle_degrees else PI_LO
    for low,high in stop.source[0] or ():
        if high-low > half_turn:
            continue
        cl,sl = trig(low,stop.angle_degrees)
        ch,sh = trig(high,stop.angle_degrees)
        for normal in ((-sl,cl),(sh,-ch)):
            for sheet in (1,-1):
                nx,ny = (u.scale(sheet) for u in normal)
                vector = [((u.lo+u.hi)/2).limit_denominator(2**24) for u in (nx,ny)]
                if not any(vector):
                    continue
                spec,bounds,_ = parse_ray([str(vector[0]),str(vector[1]),0])
                hx,hy = Interval.point(x)-bounds[0].scale(c),Interval.point(y)-bounds[1].scale(c)
                # All other yaw components and branches still have to fail.
                if (nx*hx+ny*hy).hi < 0:
                    yield spec


def suggested_rays(q):
    """Use physical disk supports, radial directions and the invariant yaw axis."""
    unique = {encoded(r):r for r in _bearing_proposals(q)}
    x,y,z = q.query.exact_target
    raw = [(0,0,1),(0,0,-1)]
    if x or y or z:
        raw[:0] = [(x,y,z),(-x,-y,-z)]
    for vector in raw:
        spec,_,_ = parse_ray(list(map(str,vector)))
        unique[encoded(spec)] = spec
    return tuple(unique.values())


def _starts_standard(policy):
    return policy.auto_refine and (policy.cells,policy.depth)==(INITIAL_CELLS,REFINEMENT_DEPTH)


def _checked_position(q, packet, *, historical=False):
    if historical:
        from ..uru_02f2.engine import reopen_position
    else:
        from .inner_alignment import reopen_position
    authored, candidate = packet["authored"], packet["record"]
    actual = reopen_position(authored,candidate)
    return actual["request_id"]==q.identity and actual["strict_status"]=="NO"


def full_pointing(q, policy=FullPolicy(), *, position=None, interrupted=lambda: False):
    """Solve the whole sphere at a physical request with no selected-ray input."""
    if policy.use_family:
        proof = family_certificate(q)
        if proof is not None and verify_family(q,proof):
            return _pack(q,policy,"YES","elbow-union",proof)
    if policy.use_obstructions:
        proof = nominal_exclusion(q)
        if proof is not None and verify_nominal(q,proof):
            ray = proof["missing_ray"]
            return _pack(q,policy,"NO","nominal-obstruction",proof,ray,display_ray(ray))
        selected, legacy = inherited.evaluate_pointing(q,None)
        if legacy["strict_status"] in {"YES","NO"} and inherited.verify_pointing(q,None,selected,legacy):
            return _pack(q,policy,legacy["strict_status"],"inherited-free-axes",
                         {"unselected":selected,"full":legacy},None,legacy.get("missing_direction"))
        if position is not None and _checked_position(q,position):
            return _pack(q,policy,"NO","position-exclusion",position)
        for ray in suggested_rays(q) if policy.use_probes else ():
            candidate = heading(q,ray)
            if candidate["strict_status"]=="NO" and verify_heading(q,ray,candidate):
                return _pack(q,policy,"NO","missing-ray",candidate,ray,candidate["normalized"])
    patch = cover(q,CoverPolicy(policy.cells,policy.depth),interrupted=interrupted)
    if (patch["status"]=="OPEN" and patch["cutoff"]=="budget" and patch["unvisited"]
            and _starts_standard(policy) and not interrupted()):
        patch = cover(q,CoverPolicy(REFINED_CELLS,REFINEMENT_DEPTH),previous=patch,
                      interrupted=interrupted)
    grade = patch["status"]
    ray = patch["missing_ray"]
    spec, _, display = parse_ray(ray) if ray is not None else (None,None,None)
    method = {"YES":"cube-cover","NO":"cube-exclusion","OPEN":"incomplete-cover"}[grade]
    return _pack(q,policy,grade,method,patch,spec,display)


def verify_full(q, record):
    """Reopen a corrected union proof without invoking the full decision routine."""
    return _verify(q,record,historical=False)


def verify_historical_full(q, record):
    """Read 02F3.1 geometry without validating or promoting historical reuse claims."""
    return _verify(q,record,historical=True)


def _verify(q, record, *, historical):
    try:
        policy = FullPolicy(**record["policy"])
        method, proof = record["method"], record["certificate"]
        ray, display = None,None
        if method in {"transverse-ray-exclusion","coupled-shoulder-wrist"}:
            if historical or not policy.use_family or not policy.use_obstructions:
                return False
            if method=="transverse-ray-exclusion":
                from ..uru_02f5b.transverse import verify

                if not policy.use_probes or not verify(q,proof):
                    return False
                grade,ray,display="NO",proof["missing_ray"],proof["missing_direction"]
            else:
                from ..uru_02f5b.verify_fixed_tip import verify

                if not verify(q,proof):
                    return False
                grade="YES"
        elif method in {"reversal-obstruction","contact-ray-exclusion"}:
            if historical or not policy.use_family or not policy.use_obstructions:
                return False
            if method=="reversal-obstruction":
                from ..uru_02f5a.independent import verify_reversal

                if not verify_reversal(q,proof):
                    return False
            else:
                from ..uru_02f5a.contact import verify as verify_contact

                if not policy.use_probes or not verify_contact(q,proof):
                    return False
            if proof["strict_status"]!="NO":
                return False
            grade = "NO"
            ray,display = proof["missing_ray"],proof["missing_direction"]
        elif method=="ordered-link-geometry":
            from ..uru_02f5.verify import verify

            if (historical or not policy.use_family or not policy.use_obstructions
                    or not verify(q,proof) or proof["status"] not in {"YES","NO"}):
                return False
            grade = proof["status"]
            ray,display = proof["missing_ray"],proof["missing_direction"]
        elif method=="elbow-union":
            if not policy.use_family or not verify_family(q,proof):
                return False
            grade = "YES"
        elif method=="nominal-obstruction":
            if not policy.use_obstructions or not verify_nominal(q,proof):
                return False
            grade = "NO"
            ray = proof["missing_ray"]
            display = display_ray(ray)
        elif method=="inherited-free-axes":
            if not policy.use_obstructions or not inherited.verify_pointing(q,None,proof["unselected"],proof["full"]):
                return False
            grade = proof["full"]["strict_status"]
            if grade not in {"YES","NO"}:
                return False
            display = proof["full"].get("missing_direction")
        elif method=="position-exclusion":
            if not policy.use_obstructions or not _checked_position(q,proof,historical=historical):
                return False
            grade = "NO"
        elif method=="missing-ray":
            ray = proof["requested"]
            if (not policy.use_obstructions or not policy.use_probes or proof["strict_status"]!="NO"
                    or not verify_heading(q,ray,proof)):
                return False
            grade, display = "NO",proof["normalized"]
        elif method in {"cube-cover","cube-exclusion","incomplete-cover"}:
            initial = asdict(CoverPolicy(policy.cells,policy.depth))
            final = asdict(CoverPolicy(REFINED_CELLS,REFINEMENT_DEPTH))
            if historical:
                if proof["policy"] != initial or not verify_cover_geometry(q,proof,allow_historical=True):
                    return False
            else:
                if not verify_cover(q,proof,projection=None):
                    return False
                predecessor = proof["predecessor"]
                if predecessor is None:
                    if proof["policy"] != initial:
                        return False
                elif not (_starts_standard(policy) and proof["policy"]==final and
                          predecessor["policy"]==initial and predecessor["predecessor"] is None):
                    return False
            grade = {"cube-cover":"YES","cube-exclusion":"NO","incomplete-cover":"OPEN"}[method]
            if grade!=proof["status"]:
                return False
            if proof["missing_ray"] is not None:
                ray,_,display = parse_ray(proof["missing_ray"])
        else:
            return False
        return encoded(record)==encoded(_pack(q,policy,grade,method,proof,ray,display,historical=historical))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
