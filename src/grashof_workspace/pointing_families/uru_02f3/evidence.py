"""Independent, scope-preserving reconciliation of admitted-union evidence."""
from __future__ import annotations

from ..uru_02f.request import digest, encoded
from .cover import verify_cover
from .directions import verify_heading
from .full import verify_full
from .rays import parse_ray

SCHEMA = "uru.02f4a.effective-sphere.v2"
HISTORICAL = "uru.02f3a.effective-sphere.v1"
WIRE_CLAIMS = 24
REASONS = {
    "YES": "Checked evidence covers the whole admitted sphere.",
    "NO": "Checked evidence rules out full pointing over the admitted union.",
    "OPEN": "The admitted union remains unresolved.",
    "CONFLICT": "Checked sphere or position evidence disagrees.",
}


def read_position(q, packet):
    from .inner_alignment import reopen_position

    if packet is None:
        return None
    if set(packet) != {"authored","record"}:
        raise ValueError("invalid position packet inventory")
    position = reopen_position(packet["authored"],packet["record"])
    if position["request_id"] != q.identity:
        raise ValueError("position packet belongs to another physical query")
    return position


def verify_map(q, record):
    """Bind parent, mode, and signed projection to the actual map certificate."""
    from ..uru_02f1.request import physical_input
    from .signed_view import verify_projection

    try:
        proof, branch = record.get("certificate"), record["branch"]
        projected = record["projection"]
        if record["parent_id"] != q.identity or branch not in {"union","positive","negative"}:
            return False
        if proof is None:
            return (set(record) == {"status","parent_id","branch","reason","projection"}
                    and branch != "union" and record["status"] == "UNCOMPUTED"
                    and projected["status"] == "UNCOMPUTED" and record["reason"] == projected["reason"]
                    and projected["policy"]["mode"] == "map"
                    and verify_projection(q,projected,branch,projected["policy"]))
        if (set(record) != {"status","parent_id","branch","profile","certificate","projection"}
                or physical_input(record["profile"]).identity != q.identity
                or proof["policy"]["mode"] != "map" or proof["status"] != record["status"]):
            return False
        if branch == "union":
            return projected is None and verify_cover(q,proof,projection=None)
        return (projected is not None and verify_projection(q,projected,branch,proof["policy"])
                and verify_cover(q,proof,projection=projected))
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False


def verify_union_map(q, record):
    return isinstance(record,dict) and record.get("branch") == "union" and verify_map(q,record)


def _missing(candidate):
    return candidate.get("missing_ray"),candidate.get("missing_direction")


def _parse_missing(ray):
    spec,_,shown=parse_ray(ray)
    return spec,shown


def _claim(q, item, *, historical):
    """Check each contribution before any duplicate or discarded packet is ignored."""
    if not isinstance(item,dict) or set(item)!={"kind","proof"}:
        raise ValueError("unknown contributor or cyclic reference")
    kind, proof = item["kind"],item["proof"]
    ray = None
    if kind=="union-map":
        if not verify_union_map(q,proof):
            raise ValueError("union map scope, policy or proof did not reopen")
        if proof["status"]=="NO":
            ray=_parse_missing(proof["certificate"]["missing_ray"])
    elif kind=="selected":
        if not verify_heading(q,proof["requested"],proof):
            raise ValueError("selected ray proof did not reopen")
        if proof["strict_status"]=="NO":
            ray=proof["requested"],proof["normalized"]
    elif kind=="spatial":
        from ..uru_02f4.spatial import verify

        if not verify(q,proof) or proof["status"] not in {"YES","NO"}:
            raise ValueError("full-pointing spatial proof did not reopen")
        if proof["status"]=="NO" and proof.get("missing_ray") is not None:
            ray=_parse_missing(proof["missing_ray"])
    elif kind=="full":
        if not verify_full(q,proof):
            raise ValueError("contributing full packet did not reopen")
        if proof["strict_status"]=="NO":
            ray=_missing(proof)
    elif kind=="position" and not historical:
        if read_position(q,proof)["strict_status"] not in {"YES","NO"}:
            raise ValueError("expected independently confirmed position evidence")
        proof=proof["record"]
    else:
        raise ValueError("unknown contributor scope")
    grade=proof.get("strict_status",proof.get("status"))
    if grade not in REASONS:
        raise ValueError("unknown contributor grade")
    return kind,grade,ray


def _category(fact):
    kind,grade,_=fact
    if grade=="CONFLICT":
        return "conflict"
    if kind=="selected" and grade=="YES":
        return "position-yes"
    if kind=="position":
        return "position-yes" if grade=="YES" else "position-no"
    return {"YES":"sphere-yes","NO":"sphere-no","OPEN":"open"}[grade]


def _retain(checked):
    # Protect the earliest canonical member of every decisive class, then take
    # the earliest remainder in the same ranking. Adding more facts cannot
    # make one of the previously discarded facts outrank a retained fact.
    priority={"conflict":0,"position-no":1,"sphere-no":2,"sphere-yes":3,"position-yes":4,"open":5}
    kinds={"spatial":0,"position":1,"union-map":2,"selected":3,"full":4}
    ranked=sorted(checked,key=lambda key:(priority[_category(checked[key][1])],kinds[checked[key][1][0]],key))
    leaders={}
    for key in ranked:
        category=_category(checked[key][1])
        if category!="open":
            leaders.setdefault(category,key)
    kept=set(leaders.values())
    for key in ranked:
        if len(kept)==WIRE_CLAIMS:
            break
        kept.add(key)
    return sorted(kept)


def merge(q,base,position,claims,*,historical=False,internal=False):
    """Reopen every contributor and compose its verified, bounded receipt."""
    if not verify_full(q,base):
        raise ValueError("base full-pointing packet did not reopen")
    actual=read_position(q,position)
    if not isinstance(claims,(list,tuple)) or len(claims)>(2*WIRE_CLAIMS+4 if internal else WIRE_CLAIMS):
        raise ValueError("invalid contributing evidence inventory")
    checked={}
    for item in claims:
        fact=_claim(q,item,historical=historical)
        checked[digest(item)]=item,fact
    keys=sorted(checked) if historical else _retain(checked)
    canonical=[checked[key][0] for key in keys]
    statuses={base["strict_status"]}
    missing=_missing(base) if base["strict_status"]=="NO" else None
    exclusions=[]
    position_no=actual is not None and actual["strict_status"]=="NO"
    position_yes=actual is not None and actual["strict_status"]=="YES"
    if not historical:
        classes={_category(checked[key][1]) for key in keys}
        position_no=position_no or "position-no" in classes
        position_yes=position_yes or "position-yes" in classes
    if position_no:
        statuses.add("NO")
    if not historical and position_no and position_yes:
        statuses.add("CONFLICT")
    for key in keys:
        kind,status,ray=checked[key][1]
        if ray is not None:
            exclusions.append(ray)
        if kind=="selected":
            if historical and checked[key][0]["proof"]["status"]=="YES" and position_no:
                status="CONFLICT"
            elif status=="YES":
                status="OPEN"
        if kind=="position" and status=="YES":
            status="OPEN"
        statuses.add(status)
    grade=("CONFLICT" if "CONFLICT" in statuses or {"YES","NO"}<=statuses else
           "YES" if "YES" in statuses else "NO" if "NO" in statuses else "OPEN")
    if grade=="NO":
        ray,shown=next((x for x in [missing,*exclusions] if x is not None and x[0] is not None),
                       missing or (None,None))
    else:
        ray=shown=None
    method=("position-exclusion" if position_no and grade=="NO" else
            base["method"] if grade==base["strict_status"] else "admitted-union-reconciliation")
    schema=HISTORICAL if historical else SCHEMA
    body={"schema":schema,"physical_id":q.identity,"base_calculation_id":base["calculation_id"],
          "status":grade,"strict_status":grade,"method":method,"reason":REASONS[grade],
          "missing_ray":ray,"missing_direction":shown,"base":base,"position":position,"claims":canonical}
    calc=digest((schema,q.identity,base["calculation_id"],base["sha256"],
                 None if actual is None else actual["evidence_hash"],keys))
    return {**body,"calculation_id":calc,"sha256":digest((body,calc))}


def verify_effective(q,packet):
    try:
        if packet["schema"] not in {HISTORICAL,SCHEMA}:
            return False
        return encoded(packet)==encoded(merge(q,packet["base"],packet["position"],packet["claims"],
                                               historical=packet["schema"]==HISTORICAL))
    except (ArithmeticError,AttributeError,KeyError,RecursionError,TypeError,ValueError):
        return False


def packet_grade(q,packet):
    if not isinstance(packet,dict):
        return False
    return verify_effective(q,packet) if packet.get("schema") in {HISTORICAL,SCHEMA} else verify_full(q,packet)
