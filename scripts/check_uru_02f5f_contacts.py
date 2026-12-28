#!/usr/bin/env python3
"""Freeze rational signed contact brackets, then grade them with separate readers."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from functools import partial
from math import isqrt
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I,root,trig
from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f5c import disk,verify_disk
from grashof_workspace.pointing_families.uru_02f5e.registry import read_registry
from grashof_workspace.pointing_families.uru_02f5f import edges,point,rays,scope,verify_edges,verify_point
from uru_02f5c_disk import file_hash,read,sealed,store_json


P=I.point
PRECISIONS=(1000,100000,10000000)


def positive_primitive(v,sense=1):
    from functools import reduce
    from math import gcd,lcm
    common=lcm(*(q.denominator for q in v))
    scaled=[int(q*common) for q in v]
    factor=reduce(gcd,scaled,0)
    return [sense*x//factor for x in scaled]


def pitch_enclosure(bounds,den):
    low=Q((bounds.lo*den).__floor__()-1,den)
    high=Q((bounds.hi*den).__ceil__()+1,den)
    if not low<bounds.lo<=bounds.hi<high:
        raise ValueError("a contact endpoint did not remain strictly within its exact bracket")
    return low,high


def lift(radius,xsign,zsign):
    t,s=Q(1,50),Q(1,25)
    base=1+t*t+s*s
    return tuple(radius*v/base for v in (xsign*(1-t*t-s*s),2*t,zsign*2*s))


def meridian(radius,parameter,xsign,zsign):
    base=1+parameter*parameter
    return radius*xsign*(1-parameter*parameter)/base,Q(0),radius*zsign*2*parameter/base


def address(registry_path):
    registry=read_registry(registry_path)
    catalog=scope.load_registry(registry_path)
    profiles={tuple(map(Q,row["physical"]["abc"])):row["physical"] for row in registry["members"]
              if row["cohort"]=="primary" and row["physical_id"] in catalog.physical_ids}
    if set(profiles)!=set(scope.LENGTHS):
        raise ValueError("missing F5F literal scope")
    rows=[]
    controls=[]
    def place(kind,lengths,coordinate,bounds,signs,fn):
        for den in PRECISIONS:
            old=pitch_enclosure(bounds,den)
            for end,n in zip(("below","above"),old,strict=True):
                raw=fn(n,*signs)
                q=scope.request(profiles[lengths],raw,registry=catalog)
                rows.append({"kind":kind,"tip":list(map(str,raw)),"abc":list(map(str,lengths)),
                             "physical_id":q.physical_id,"query_id":q.query_id,"x_sheet":signs[0],"z_sheet":signs[1],
                             "parameter":coordinate,"side":end,"denominator":den,
                             "exact_value":str(n),"contact_enclosure":bounds.json()})
    for lengths in scope.LENGTHS:
        a,b,c=lengths
        m2=a*a+b*b-a*b
        outer=root(P(m2))-P(c)
        if isqrt(m2.numerator)**2==m2.numerator and isqrt(m2.denominator)**2==m2.denominator:
            raise ValueError("outer contact rationality changed; add the exact world-coordinate test")
        controls.append({"family":"outer-radius","abc":list(map(str,lengths)),
                         "symbolic_contact":"r+c=√(a²+b²−ab)",
                         "exact_tip_encoding":"irrational radius squared for rational c and nonsquare M²",
                         "M_squared":str(m2)})
        for xsign in (1,-1):
            place("outer-radius",lengths,"r",outer,(xsign,xsign),lift)
    a,b,c=scope.CORRECTED
    cosine,sine=trig(Q(15),True)
    corrected=P(c)+root(P(a*a)-sine.square().scale(b*b))-cosine.scale(b)
    for xsign in (1,-1):
        place("corrected-inner-radius",scope.CORRECTED,"r",corrected,(xsign,-xsign),lift)

    # A fixed radial section isolates the height change from any motion of
    # the contact functions with r. The geometric producer selects the
    # section before any old decision engine is called.
    outer=root(P(a*a+b*b-a*b))-P(c)
    radius=Q(round((corrected.hi+outer.lo)*500),1000)
    _,yaw=trig(Q(13),True)
    proposal=edges.produce(scope.CORRECTED,radius*radius,budget=160)
    verified=verify_edges.check(scope.CORRECTED,radius*radius,proposal)
    if verified is None:
        raise ValueError("fixed radial contact failed independent mixed-edge readback")
    low,high=map(Q,verified["U"])
    upper=I(low,high)
    yaw_height=root(P(radius*radius)-I(c/yaw.hi,c/yaw.lo).square())
    if upper.hi>=yaw_height.lo:
        raise ValueError("contact and its exact rational probes must fit inside yaw")
    divisor=P(radius)+root(P(radius*radius)-upper.square())
    t_band=upper*I(1/divisor.hi,1/divisor.lo)
    controls.append({"family":"mixed-upper","r":str(radius),"height":upper.json(),
                     "parameter":t_band.json(),"edge_cover":proposal,"readback":verified})
    for xsign in (1,-1):
        for zsign in (1,-1):
            place("mixed-upper",scope.CORRECTED,"tan(theta/2)",t_band,(xsign,zsign),partial(meridian,radius))
    for lengths in (scope.LENGTHS[0],scope.LENGTHS[2]):
        for sign in (1,-1):
            raw=(sign,0,0)
            q=scope.request(profiles[lengths],raw,registry=catalog)
            rows.append({"kind":"zero-width-shoulders","tip":list(map(str,raw)),
                         "abc":list(map(str,lengths)),"physical_id":q.physical_id,"query_id":q.query_id,
                         "x_sheet":sign,"z_sheet":0,"parameter":"z","side":"exact",
                         "denominator":1,"exact_value":"0","contact_enclosure":["0","0"]})
    if len({r["query_id"] for r in rows})!=len(rows):
        raise ValueError("duplicate exact rational control")
    return rows,controls


def _old_query(q,kind,budget):
    directions=None
    if kind=="mixed-upper" and q.sector==-1:
        proposed=rays.propose(q,"mixed")
        if proposed is not None:
            return "NO","reopened-geometry-proposed-heading",proposed
    elif kind in ("outer-radius","corrected-inner-radius"):
        sign=-1 if kind=="outer-radius" else 1
        value=positive_primitive(q.tip,sense=sign)
        proof=heading(q.q,value)
        if not verify_heading(q.q,value,proof):
            raise ValueError("strict radial directed receipt failed independent readback")
        directions={"ray":value,"proof":proof}
        if proof["strict_status"]=="NO":
            return "NO","reopened-radial-heading",directions
    coverage=disk.produce(q.q,budget=budget,depth=24)
    if not verify_disk.verify(q.q,coverage):
        raise ValueError("bounded direction disk failed independent readback")
    return coverage["strict_status"],"reopened-bounded-disk",{"disk":coverage,"headings":directions}


def solve_row(raw,registry_path,budget):
    lengths=tuple(map(Q,raw["abc"]))
    registry=read_registry(registry_path)
    catalog=scope.load_registry(registry_path)
    physical=next(x["physical"] for x in registry["members"]
                  if x["physical_id"]==raw["physical_id"] and tuple(map(Q,x["physical"]["abc"]))==lengths)
    q=scope.request(physical,raw["tip"],registry=catalog)
    if q.query_id!=raw["query_id"] or q.physical_id!=raw["physical_id"]:
        raise ValueError("contact query differs from the frozen physical identity")
    candidate=point.classify(q)
    if not verify_point.verify(q,candidate):
        raise ValueError("contact point proof failed independent analytical readback")
    reference,method,evidence=_old_query(q,raw["kind"],budget)
    if {"YES","NO"}<={candidate["grade"],reference}:
        conflict=True
    else:
        conflict=False
    return {"query_id":q.query_id,"kind":raw["kind"],"parameter":raw["parameter"],"side":raw["side"],
            "tick_denominator":raw["denominator"],"tip":raw["tip"],"abc":raw["abc"],
            "analytical":candidate,"independent":{"grade":reference,"method":method,"evidence":evidence},
            "conflict":conflict}


def validate_roster(path,registry):
    value=read(path)
    if value!=sealed({k:v for k,v in value.items() if k!="sha256"}) or value["registry_sha256"]!=file_hash(registry):
        raise ValueError("frozen contact roster failed its digest or registry binding")
    cases,controls=address(registry)
    if value["cases"]!=cases or value["controls"]!=controls:
        raise ValueError("frozen control coordinates differ from the exact bracket reproduction")
    return value


def supplement(catalog,frozen,archive):
    if (archive!=sealed({k:v for k,v in archive.items() if k!="sha256"})
            or archive["roster"]!=frozen["sha256"]):
        raise ValueError("original bounded contact evidence is not bound to this roster")
    physical_ids=[row["query_id"] for row in frozen["cases"]]
    if [row["query_id"] for row in archive["rows"]]!=physical_ids:
        raise ValueError("original contact proof order changed")
    rows=[]
    for row in archive["rows"]:
        if row["independent"]["grade"]!="OPEN":
            continue
        old=row["analytical"]
        query=scope.request(old["physical"],row["tip"],registry=catalog)
        if not verify_point.verify(query,old):
            raise ValueError("earlier analytical proof did not reopen")
        proof=rays.propose(query,"mixed",partition=old["proof"]["edges"])
        if proof and not rays.verify(query,proof):
            raise ValueError("supplemental signed heading failed strict readback")
        if proof and old["grade"]=="YES":
            raise ValueError("supplemental strict ray contradicts analytical coverage")
        rows.append({"query_id":query.query_id,"tip":row["tip"],"original_reference":"OPEN",
                     "supplemental_reference":"NO" if proof else "OPEN","independent_signed_heading":proof})
    return sealed({"source":archive["sha256"],"rows":rows})


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("freeze","replay","supplement"))
    p.add_argument("--registry",type=Path,required=True)
    p.add_argument("--roster",type=Path,required=True)
    p.add_argument("--out",type=Path)
    p.add_argument("--prior",type=Path)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--disk-budget",type=int,default=12000)
    o=p.parse_args()
    if o.stage=="freeze":
        cases,controls=address(o.registry)
        store_json(o.roster,sealed({"schema":"uru.02f5f.contact-brackets.v1","cases":cases,"controls":controls,
                                   "registry_sha256":file_hash(o.registry),"role":"physical contact challenges"}))
        print(f"Froze {len(cases)} exact contact queries at {o.roster}.")
        return
    if o.stage=="supplement":
        if o.prior is None or o.out is None:
            p.error("supplement needs --prior RECEIPTS and --out FILE")
        value=supplement(scope.load_registry(o.registry),validate_roster(o.roster,o.registry),read(o.prior))
        store_json(o.out,value)
        print(dict(Counter(r["supplemental_reference"] for r in value["rows"])))
        return
    if o.out is None or not 1<=o.workers<=8 or not 1<=o.disk_budget<=120000:
        p.error("replay needs --out and bounded work settings")
    frozen=validate_roster(o.roster,o.registry)
    o.out.mkdir()
    facts=partial(solve_row,registry_path=o.registry,budget=o.disk_budget)
    with ProcessPoolExecutor(max_workers=o.workers) as pool:
        rows=list(pool.map(facts,frozen["cases"]))
    store_json(o.out/"receipts.json",sealed({"roster":frozen["sha256"],"disk_budget":o.disk_budget,"rows":rows}))
    display=[{"query_id":r["query_id"],"kind":r["kind"],"abc":r["abc"],"tip":r["tip"],
               "side":r["side"],"tick_denominator":r["tick_denominator"],
               "analytical":r["analytical"]["grade"],"reason":r["analytical"]["reason"],
               "independent":r["independent"]["grade"],"conflict":r["conflict"]} for r in rows]
    summary={"schema":"uru.02f5f.contact-bracket-summary.v1","roster":frozen["sha256"],
             "analytical":dict(Counter(r["analytical"] for r in display)),
             "independent":dict(Counter(r["independent"] for r in display)),
             "conflicts":sum(r["conflict"] for r in display),"rows":display}
    store_json(o.out/"summary.json",sealed(summary))
    print({key:summary[key] for key in ("analytical","independent","conflicts")})
    if summary["conflicts"]:
        raise ValueError("analytical and independently decisive contact receipts conflict")


if __name__=="__main__":
    main()
