"""Keep variable-stop rules, independent point coverage and fallback distinct."""
from collections import Counter
from fractions import Fraction as Q
from functools import lru_cache
from json import loads

from ..uru_02f.request import encoded
from ..uru_02f3.directions import heading,verify_heading
from ..uru_02f5c.missing import GeneralGeometry,general_proposals,primitive
from ..uru_02f5f import baseline,point,scope as fixed_scope,topology,verify_point
from . import disk_cover,domain,reader
from .roster import seal
from .scope import ARMS,admits


CATALOG=fixed_scope.Catalog(fixed_scope.LOCKED_IDS,"5G-physical-anchor")
POLICY={"reference-disk-budget":768,"reference-depth":18,"maximum-exact-rays":12}


@lru_cache(maxsize=128)
def anchor_packet(lengths,tip):
    model=admits(fixed_scope.make_profile(lengths,fixed_scope.CLASSES["narrow"]))
    q=fixed_scope.request(model.physical,tip,registry=CATALOG)
    cover=anchor_topology(lengths)
    proof=point.classify(q,topology=cover)
    if not verify_point.verify(q,proof,topology=cover):
        raise ValueError("independent anchor receipt did not reopen")
    return encoded(proof)


@lru_cache(maxsize=3)
def anchor_cover(lengths):
    return encoded(topology.produce(admits(fixed_scope.make_profile(lengths,fixed_scope.CLASSES["narrow"])).physical))


def anchor_topology(lengths):
    return loads(anchor_cover(lengths)) if lengths==ARMS["02"] else None


def analytical(model,tip):
    grade,why,_=domain.assessment(model,tip)
    proof=None
    if grade=="OPEN" and (model.contains_anchor or model.anchor_contains):
        anchor=loads(anchor_packet(model.lengths,tip))
        candidate=anchor["grade"]
        if (candidate=="YES" and model.contains_anchor) or (candidate=="NO" and model.anchor_contains):
            grade=candidate
            why="admitted-same-tip-anchor-inclusion" if grade=="YES" else "admitted-same-tip-anchor-exclusion"
            proof=anchor
    return {"grade":grade,"reason":why,"anchor":proof}


def verify_analytic(model,tip,item):
    grade,why,proof=item["grade"],item["reason"],item["anchor"]
    if proof is None:
        return reader.prove(model,tip,grade,why)
    if why not in ("admitted-same-tip-anchor-inclusion","admitted-same-tip-anchor-exclusion"):
        return False
    q=fixed_scope.request(model.anchor(),tip,registry=CATALOG)
    return (grade==proof["grade"] and verify_point.verify(q,proof,topology=anchor_topology(model.lengths))
            and ((grade=="YES" and model.contains_anchor and why.endswith("inclusion"))
                 or (grade=="NO" and model.anchor_contains and why.endswith("exclusion"))))


def proposals(tip):
    q=tuple(map(Q,tip))
    x,y,_=q
    cy,sy=domain.dimensions(ARMS["06"])[2:4]
    scale=10**10
    yaw=[round(sy.lo*scale)*(1 if x>=0 else -1),
         round(cy.lo*scale)*(-1 if y>=0 else 1),0]
    if not any(q):
        # The origin has no radial direction. The signed yaw exclusion still applies.
        return [yaw]
    ray=baseline.outward(q)
    return [ray,[-i for i in ray],yaw]


def blocked(model,tip,as_needed=True):
    q=model.query(tip)
    rays=proposals(tip)
    for count,ray in enumerate(rays,1):
        fact=heading(q,ray)
        if fact["strict_status"]=="NO":
            if not verify_heading(q,ray,fact):
                raise ValueError("failed strict directed exclusion replay")
            return {"grade":"NO","method":"exact-directed","ray":ray,"proof":fact,"attempted":count}
    if as_needed:
        for i,vector in enumerate(general_proposals(q)[:POLICY["maximum-exact-rays"]-len(rays)],len(rays)+1):
            ray=list(primitive(vector,10**10))
            fact=heading(q,ray)
            if fact["strict_status"]=="NO":
                if not verify_heading(q,ray,fact):
                    raise ValueError("failed strict directed exclusion replay")
                return {"grade":"NO","method":"exact-directed","ray":ray,"proof":fact,"attempted":i}
    return {"grade":"OPEN","method":"no-strict-directed-proof"}


def reference(model,tip,proposal):
    # Each newly derived exclusion and every still-open point gets an
    # autonomous physical ray or a separately reopened direction-disk cover.
    if proposal["grade"]!="YES":
        veto=blocked(model,tip,as_needed=proposal["grade"]=="OPEN")
        if veto["grade"]=="NO":
            return veto
    if proposal["grade"]=="NO":
        return {"grade":"OPEN","method":"no-strict-directed-proof"}
    packet=disk_cover.propose(model,tip,budget=POLICY["reference-disk-budget"],max_depth=POLICY["reference-depth"])
    if not disk_cover.verify(model,tip,packet):
        raise ValueError("variable direction-disk reader rejected stored packet")
    return {"grade":packet["grade"],"method":"bounded-variable-disk","proof":packet}


def solve(job):
    physical,raw_tip=job
    model=admits(physical)
    tip=tuple(map(Q,raw_tip))
    claim=analytical(model,tip)
    if not verify_analytic(model,tip,claim):
        raise ValueError(f"independent analytical readback failed at {model.key(tip)}: {claim['reason']}")
    independent=reference(model,tip,claim)
    grade=combine(claim["grade"],independent["grade"])
    return seal({"physical_id":model.identity,"request":model.key(tip),
          "tip":list(map(str,tip)),"analytical":claim,"independent":independent,"combined":grade,"policy":POLICY})


def combine(a,b):
    if {a,b}=={"NO","YES"}:
        return "CONFLICT"
    return a if a!="OPEN" else b


def verify(model,tip,row):
    if (row!=seal({k:v for k,v in row.items() if k!="sha256"})
            or row["physical_id"]!=model.identity or row["request"]!=model.key(tip)
            or row["tip"]!=list(map(str,tip)) or row["policy"]!=POLICY
            or not verify_analytic(model,tip,row["analytical"])):
        return False
    body=row["independent"]
    grade=body["grade"]
    if body["method"]=="exact-directed":
        good=(grade==body["proof"]["strict_status"]=="NO"
              and verify_heading(model.query(tip),body["ray"],body["proof"]))
    elif body["method"]=="bounded-variable-disk":
        good=(grade==body["proof"]["grade"] and disk_cover.verify(model,tip,body["proof"]))
    else:
        good=grade=="OPEN" and body["method"]=="no-strict-directed-proof"
    return good and row["combined"]==combine(row["analytical"]["grade"],grade)
