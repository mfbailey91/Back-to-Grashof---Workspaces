"""Directed closed-cell coverage of the six normalized cube faces."""
from __future__ import annotations

import heapq
import math
from dataclasses import asdict, dataclass
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f.request import digest, encoded
from .directions import patch_conditions

SCHEMA = "uru.02f3a.cube-cover.v1"
HISTORICAL_SCHEMA = "uru.02f3.cube-cover.v1"
MAX_LINEAGE_DEPTH = 8
FACES = ("+X", "-X", "+Y", "-Y", "+Z", "-Z")
OWNERSHIP = "closed faces and children; count shared edges on the first face and lowest child only"
STATES = {"COVERED", "EXCLUDED", "OPEN", "UNVISITED"}
SCORING_UNIT = "cube parameter area; solid angle is a numeric display estimate"


@dataclass(frozen=True, slots=True)
class CoverPolicy:
    cells: int = 192
    depth: int = 5
    mode: str = "verdict"

    def __post_init__(self):
        if (type(self.cells) is not int or type(self.depth) is not int
                or not 6 <= self.cells <= 8192 or not 0 <= self.depth <= 10
                or self.mode not in {"verdict", "map"}):
            raise ValueError("unsupported cube refinement policy")


def bounds(cell):
    u0 = v0 = Q(-1)
    side = Q(2)
    for child in cell:
        side /= 2
        u0 += (int(child) % 2) * side
        v0 += (int(child) // 2) * side
    return I(u0, u0 + side), I(v0, v0 + side)


def directions(face, cell):
    u, v = bounds(cell)
    norm = root(I.point(1) + u.square() + v.square())
    inverse = I(1 / norm.hi, 1 / norm.lo)
    x = [u * inverse, v * inverse]
    x.insert(face // 2, inverse.scale(1 if face % 2 == 0 else -1))
    return tuple(x)


def center_ray(face, cell):
    u, v = bounds(cell)
    xyz = [str((z.lo+z.hi)/2) for z in (u,v)]
    xyz.insert(face//2, "1" if face % 2 == 0 else "-1")
    return xyz


def _spherical_area(cell):
    u, v = [(float(a.lo), float(a.hi)) for a in bounds(cell)]
    def primitive(x, y):
        return math.atan2(x*y, math.sqrt(1+x*x+y*y))
    return (primitive(u[1], v[1]) - primitive(u[0], v[1])
            - primitive(u[1], v[0]) + primitive(u[0], v[0]))


def _account(rows):
    area = dict.fromkeys(sorted(STATES), Q(0))
    solid = dict.fromkeys(sorted(STATES), 0.)
    for row in rows:
        k, path = row["state"], row["path"]
        area[k] += Q(4, 4**len(path))
        solid[k] += _spherical_area(path)
    return {"meaning": SCORING_UNIT, "parameter_area": {k: str(v) for k,v in area.items()},
            "steradians_estimate": solid}


def _bounds_evidence(q, face, path, elbow_sign):
    args = {"elbow_sign": elbow_sign} if elbow_sign is not None else {}
    return patch_conditions(q,directions(face,path),**args)


def _checked_cell(q, face, path, elbow_sign=None):
    result = _bounds_evidence(q,face,path,elbow_sign)
    state = result["kind"]
    branch = next((row for row in result["branches"] if all(v is True for v in row["checks"])), None)
    selected = {key: branch[key] for key in ("bearing_sign","locked_yaw","elbow_sign","wrist_form")
                if key in branch} if state=="COVERED" and branch else None
    return {"state": state, "branch": selected, "reason": result["reason"]}


def _split_priority(path, tag):
    # Prefer short path length. At equal depth, a documented contact signal
    # advances ahead of other unknown leaves. It is never proof of the grade.
    reason = str(tag.get("reason", "")).lower()
    return -int(any(word in reason for word in ("stop", "axis", "discriminant", "singular")))


def _projection_sign(q, projection, policy):
    if projection is None:
        return None
    from .signed_view import verify_projection
    if (projection["status"] != "READY" or type(projection["elbow_sign"]) is not int
            or projection["elbow_sign"] not in {-1, 1}
            or not verify_projection(q,projection,projection["branch"],asdict(policy))):
        raise ValueError("signed projection does not reopen for this request and policy")
    return projection["elbow_sign"]


def _compatible_predecessor(previous, policy, projection):
    prior = CoverPolicy(**previous["policy"])
    return (previous["status"] == "OPEN" and previous["cutoff"] == "budget"
            and prior.mode == policy.mode and prior.depth <= policy.depth and prior.cells <= policy.cells
            and (prior.cells < policy.cells or prior.depth < policy.depth)
            and encoded(previous["projection"]) == encoded(projection))


def cover(q, policy=CoverPolicy(), *, previous=None, projection=None, interrupted=lambda: False):
    """Resume verified leaves or spend a deterministic cell budget from the cube roots."""
    elbow_sign = _projection_sign(q,projection,policy)
    if previous is not None and (not verify_cover(q,previous)
                                or not _compatible_predecessor(previous,policy,projection)):
        raise ValueError("prior cover is not verified compatible budget ancestry")
    pool = []
    leaves = {}
    tested = 0
    evaluated = {}
    if previous is not None:
        evaluated = {(n["face"], n["path"]): n for n in previous["checked"]}
    for i in range(len(FACES)):
        heapq.heappush(pool, (0,0,i,""))
    cutoff = None
    reused = 0
    missing = False
    while pool:
        _, _, face, path = heapq.heappop(pool)
        key = face, path
        if cutoff is None:
            if missing and policy.mode=="verdict":
                cutoff = "excluded-witness"
            elif key not in evaluated and interrupted():
                cutoff = "interrupted"
            elif tested >= policy.cells:
                cutoff = "budget"
        if cutoff is not None:
            leaves[key] = {"state":"UNVISITED"}
            continue
        prior = evaluated.get(key)
        row = ({k:v for k,v in prior.items() if k not in {"face","path"}} if prior is not None
               else _checked_cell(q,face,path,elbow_sign))
        tested += 1
        reused += prior is not None
        if row["state"] != "OPEN" or len(path) >= policy.depth:
            leaves[key] = row
            missing |= row["state"]=="EXCLUDED"
            continue
        evaluated[key] = {"face":face,"path":path,**row}
        for child in "0123":
            heapq.heappush(pool, (len(path)+1, _split_priority(path,row), face, path+child))
    rows = [{"face":i,"path":p,**v} for (i,p),v in sorted(leaves.items())]
    inner = {(row["face"],row["path"][:i]) for row in rows for i in range(len(row["path"]))}
    checked = [evaluated[key] for key in sorted(inner)]
    checked += [r for r in rows if r["state"]!="UNVISITED"]
    negative = next((r for r in rows if r["state"]=="EXCLUDED"), None)
    status = "NO" if negative is not None else ("YES" if all(r["state"]=="COVERED" for r in rows) else "OPEN")
    body = {"schema":SCHEMA,"physical_id":q.identity,"faces":FACES,"ownership":OWNERSHIP,
            "policy":asdict(policy),"visited":tested,"cutoff":cutoff,"leaves":rows,
            "projection":projection,"previous":previous["sha256"] if previous is not None else None,
            "predecessor":previous,"reused":reused,"newly_evaluated":tested-reused,
            "unvisited":sum(r["state"]=="UNVISITED" for r in rows),
            "unresolved":sum(r["state"]=="OPEN" for r in rows),
            "checked":checked,"area":_account(rows),"status":status,
            "missing_ray":center_ray(negative["face"],negative["path"]) if negative is not None else None}
    return {**body, "sha256":digest(body)}


def _partition(paths, path=""):
    if path in paths:
        return not any(p!=path and p.startswith(path) for p in paths)
    return any(p.startswith(path) for p in paths) and all(_partition(paths,path+k) for k in "0123")


def _canonical_schedule(policy, indexed, checked, inner, cutoff):
    """Reconstruct the visit order from verified row states, without solving cells."""
    queue = [(0,0,i,"") for i in range(len(FACES))]
    saw_cutoff = False
    missing = False
    for _ in range(len(indexed)+len(inner)):
        if not queue:
            return False
        _, _, face, path = heapq.heappop(queue)
        key = face,path
        if key not in checked:
            if key not in indexed or (missing and cutoff != "excluded-witness"):
                return False
            saw_cutoff = True
            continue
        if saw_cutoff or missing:
            return False
        row = checked[key]
        if key in inner:
            if len(path) >= policy.depth:
                return False
            for child in "0123":
                heapq.heappush(queue,(len(path)+1,_split_priority(path,row),face,path+child))
        elif row["state"] == "OPEN" and len(path) < policy.depth:
            return False
        missing = row["state"] == "EXCLUDED" and policy.mode == "verdict"
    return not queue


def verify_cover_geometry(q, proof, *, allow_historical=False):
    """Check the partition and branch geometry without granting lineage credit."""
    try:
        body = {key:value for key,value in proof.items() if key!="sha256"}
        policy = CoverPolicy(**proof["policy"])
        historical = proof["schema"] == HISTORICAL_SCHEMA and allow_historical
        common = {"schema","physical_id","faces","ownership","policy","visited","cutoff","leaves",
                  "reused","previous","checked","area","status","missing_ray"}
        expected = common if historical else common | {"projection","predecessor","newly_evaluated","unvisited","unresolved"}
        if (set(body)!=expected or digest(body)!=proof["sha256"]
                or not (proof["schema"]==SCHEMA or historical) or proof["physical_id"]!=q.identity
                or list(proof["faces"])!=list(FACES) or proof["ownership"]!=OWNERSHIP
                or proof["cutoff"] not in {None,"budget","interrupted","excluded-witness"}
                or type(proof["visited"]) is not int):
            return False
        elbow_sign = _projection_sign(q,proof.get("projection"),policy)
        rows = proof["leaves"]
        indexed = {(r["face"],r["path"]):r for r in rows}
        if (len(indexed)!=len(rows) or any(type(i) is not int or not 0<=i<6
                or not isinstance(p,str) or set(p)-set("0123") or len(p)>policy.depth for i,p in indexed)
                or any(not _partition({p for j,p in indexed if j==i}) for i in range(6))):
            return False
        checked = {(r["face"],r["path"]):r for r in proof["checked"]}
        inner = {(i,p[:k]) for i,p in indexed for k in range(len(p))}
        final = {key for key,r in indexed.items() if r["state"]!="UNVISITED"}
        if (set(checked)!=inner|final or len(checked)!=len(proof["checked"])
                or len(checked)!=proof["visited"] or len(checked)>policy.cells
                or any(r["state"] not in STATES for r in rows)):
            return False
        if not historical:
            keys = {"face","path","state"}
            evaluated = keys | {"branch","reason"}
            if (any(set(r)!=(keys if r["state"]=="UNVISITED" else evaluated) for r in rows)
                    or any(set(r)!=evaluated for r in checked.values())
                    or list(indexed)!=sorted(indexed) or list(checked)!=sorted(inner)+sorted(final)):
                return False
        for key, claimed in checked.items():
            i, path = key
            evidence = _bounds_evidence(q,i,path,elbow_sign)
            state = claimed["state"]
            branch = claimed["branch"]
            if (state!=evidence["kind"] or claimed["reason"]!=evidence["reason"]
                    or key in inner and state!="OPEN"
                    or key in final and encoded(indexed[key])!=encoded(claimed)):
                return False
            if state=="COVERED":
                fields = ("bearing_sign","locked_yaw","elbow_sign","wrist_form")
                accepted = [{field:item[field] for field in fields if field in item}
                            for item in evidence["branches"] if all(v is True for v in item["checks"])]
                if encoded(branch) not in {encoded(signature) for signature in accepted}:
                    return False
            elif branch is not None:
                return False
        has_unvisited = any(r["state"]=="UNVISITED" for r in rows)
        if (has_unvisited != (proof["cutoff"] is not None)
                or proof["cutoff"]=="budget" and proof["visited"]!=policy.cells):
            return False
        negative = next((r for _,r in sorted(indexed.items()) if r["state"]=="EXCLUDED"),None)
        if proof["cutoff"]=="excluded-witness" and (negative is None or policy.mode!="verdict"):
            return False
        if not historical and not _canonical_schedule(policy,indexed,checked,inner,proof["cutoff"]):
            return False
        result = "NO" if negative is not None else ("YES" if all(r["state"]=="COVERED" for r in rows) else "OPEN")
        ray = center_ray(negative["face"],negative["path"]) if negative is not None else None
        return (proof["status"]==result and proof["missing_ray"]==ray
                and encoded(proof["area"])==encoded(_account(rows)))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


_UNSPECIFIED = object()


def verify_cover(q, proof, *, projection=_UNSPECIFIED):
    """Verify geometry, the declared signed scope and every predecessor."""
    try:
        return _verify_lineage(q,proof,projection,MAX_LINEAGE_DEPTH)
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return False


def _verify_lineage(q, proof, projection, remaining):
    if remaining < 0 or not verify_cover_geometry(q,proof):
        return False
    if projection is not _UNSPECIFIED and encoded(proof["projection"]) != encoded(projection):
        return False
    counts = {"unvisited":sum(row["state"]=="UNVISITED" for row in proof["leaves"]),
              "unresolved":sum(row["state"]=="OPEN" for row in proof["leaves"])}
    if any(type(proof[k]) is not int or proof[k]!=v for k,v in counts.items()):
        return False
    if any(type(proof[k]) is not int or proof[k]<0 for k in ("reused","newly_evaluated")):
        return False
    if proof["reused"]+proof["newly_evaluated"] != proof["visited"]:
        return False
    prior = proof["predecessor"]
    if prior is None:
        return proof["previous"] is None and proof["reused"] == 0
    if (not _verify_lineage(q,prior,proof["projection"],remaining-1)
            or proof["previous"] != prior["sha256"]
            or not _compatible_predecessor(prior,CoverPolicy(**proof["policy"]),proof["projection"])):
        return False
    checked = {(r["face"],r["path"]):encoded(r) for r in proof["checked"]}
    return proof["reused"] == len(prior["checked"]) and all(
        checked.get((r["face"],r["path"]))==encoded(r) for r in prior["checked"])
