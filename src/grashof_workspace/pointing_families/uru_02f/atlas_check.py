"""Reopen a signed X,S ledger from independent request and profile inputs."""
from __future__ import annotations

import json
from collections import defaultdict
from itertools import combinations
from typing import Any

from ..limits import LimitProfile
from ..uru_02e.chart import ChartQuery
from ..uru_02e.lifts import branch_lift
from .arrangement import _fast_branches
from .coordinates import Geometry, Q, Quad, between, quadratic_roots
from .cuts import Endpoints, build_cuts, coefficients, directions
from .lift import angles, exclusion_mask, sheets


def require(test: bool,message: str) -> None:
    if not test:
        raise ValueError(message)


def algebraic(values: list[str]) -> Quad:
    a,b,d=map(Q,values)
    return Quad(a,b,d)


def norm(value: Any) -> Any:
    return json.loads(json.dumps(value,sort_keys=True,allow_nan=False))


def check_atlas(
    query: ChartQuery,profile: LimitProfile,record: dict[str,Any],
    *,endpoint_directions: Endpoints | None=None,
) -> dict[str,Any]:
    """Recompute cuts, required strata, endpoint membership and stored witnesses.

    This checker reconstructs the required topology from the input cuts. It
    neither calls the sampler nor accepts a negative by a stated count.
    The signed radical and physical-lift primitives are shared.
    """
    require(record["schema"]=="uru.02f.xs-arrangement.v1","unrecognized atlas schema")
    require(record["query_id"]==query.identity and record["profile_id"]==profile.digest,
            "stale chart query or physical profile")
    values,exact=directions(profile,endpoint_directions)
    g=Geometry.normalized(query)
    cuts=build_cuts(g,values)
    require(record["hard_cut_values"]==[c.as_dict() for c in cuts],"cut inventory changed")
    expected_directions=[[i,t.hex(),str(v[0]),str(v[1])] for (i,t),v in values.items()] if exact else None
    require(record["exact_direction_payload"]==expected_directions,"source direction declarations changed")
    graphs: dict[tuple[Q,Q,Q],set[str]]=defaultdict(set)
    roots=[Quad(-g.c),Quad(g.c)]
    for cut in cuts:
        if cut.alpha:
            graphs[cut.graph()].add(cut.id)
        else:
            roots.extend(quadratic_roots(cut.beta,cut.gamma,cut.delta))
    for p,q in combinations(graphs,2):
        a,b,c=(v-w for v,w in zip(p,q,strict=True))
        for x in quadratic_roots(a,b,c):
            s=coefficients(*p,x)
            if (-g.c<=x<=g.c and 0<=s<=g.r2 and s<=g.rho2-g.p(x).sq()
                    and s<=g.c*g.c-x.sq()):
                roots.append(x)
    required: list[Quad]=[]
    for x in sorted(v for v in roots if -g.c<=v<=g.c):
        if not required or x!=required[-1]:
            required.append(x)
    reported=[algebraic(e["exact"]) for e in record["x_events"]]
    require(required==reported,"missing, extra or unordered X event")
    require(len(graphs)==record["unique_graphs"],"graph multiplicities changed")
    for x,e in zip(required,record["x_events"],strict=True):
        require(float(x)==e["x"],"rounded event rendering differs")
    rows: dict[str,dict[str,Any]]={}
    for row in record["strata"]:
        require(row["id"] not in rows,"duplicate stratum")
        rows[row["id"]]=row
    if record["status"]=="NO":
        require(bool(rows) and exact,"negative chart lacked a nonempty exact inventory")
    complete=record["coverage"]=="COMPLETE_EXACT_RATIONAL_DIRECTIONS"
    require(not complete or exact,"claimed exact coverage for approximate endpoint curves")
    admitted=0
    visited=set()

    def fiber(anchor: Quad,prefix: str,event: bool,next_x: Quad|None=None) -> None:
        nonlocal admitted
        first=rows.get(prefix+"/level/0")
        x = algebraic(first["exact_sample"][0]) if first else (
            between(anchor,next_x) if next_x is not None else anchor
        )
        require(anchor==x if event else next_x is not None and anchor<x<next_x,
                "vertical sample lies outside its assigned X event or slab")
        cap=min(Quad(g.r2),g.rho2-g.p(x).sq(),g.c*g.c-x.sq())
        if cap<0:
            return
        ordered=sorted((coefficients(*p,x),sorted(names)) for p,names in graphs.items())
        levels: list[tuple[Quad,set[str]]]=[]
        for s,names in ordered:
            if 0<=s<=cap:
                if levels and levels[-1][0]==s:
                    levels[-1][1].update(names)
                else:
                    levels.append((s,set(names)))
        for j,(s,current_walls) in enumerate(levels):
            next_level=levels[j+1] if j+1<len(levels) else None
            for label in (("level","interval") if next_level is not None else ("level",)):
                key=f"{prefix}/{label}/{j}"
                row=rows.get(key)
                require(row is not None,f"missing required fiber stratum {key}")
                assert row is not None
                visited.add(key)
                x0,s0=[algebraic(t) for t in row["exact_sample"]]
                same_y=(s0==s if label=="level" else next_level is not None and
                        s<s0<next_level[0])
                require(x0==x and same_y,"fiber representative escaped its stratum")
                require(row["x"]==float(x0) and row["s"]==float(s0),"display sample changed")
                dim=(0 if event else 1)+(0 if label=="level" else 1)
                walls=[current_walls]
                if label=="interval" and next_level is not None:
                    walls.append(next_level[1])
                require(dim==row["dimension"] and walls==[set(v) for v in row["walls"]],
                        "stratum dimension or endpoint incidence changed")
                if exact:
                    rad,branches=sheets(g,x0,s0)
                    masks={b.id:exclusion_mask(b,rad,profile,values) for b in branches}
                    blocked={name:mask for name,mask in masks.items() if mask}
                    admitted_samples={name for name,mask in masks.items() if not mask}
                    require(blocked==row["rejected"] and admitted_samples==set(row["admitted"]),
                            "exact sheet exclusions or sign inventory changed")
                    admitted+=len(admitted_samples)
                else:
                    numerical_masks={}
                    covered=set()
                    for branch in _fast_branches(g,x0,s0):
                        tag="".join({1:"+",-1:"-",0:"0"}[j] for j in branch.signs)
                        mask=sum(1<<(i-1) for i,(joint,angle) in enumerate(
                            zip(profile.joints,branch.angles,strict=True),1
                        ) if i not in branch.free and not joint.lift_ranges(angle))
                        if mask:
                            numerical_masks[tag]=mask
                        else:
                            covered.add(tag)
                    require(not row["rejected"] and numerical_masks==row["numerical_rejection_mask"]
                            and covered==set(row["admitted"]),"numeric candidate sheet inventory changed")

    for i,x in enumerate(required):
        fiber(x,f"event/{i}",True)
        if i+1<len(required):
            fiber(x,f"slab/{i}",False,required[i+1])
    require(visited==set(rows),"extra or missing vertical fiber inventory")
    alternatives=record["alternatives"]
    sites=record["witness_sites"]
    require(len(sites)==len(alternatives),"missing or duplicate witness IDs")
    for w in alternatives:
        witness_id=w["witness_id"]
        require(witness_id in sites and sites[witness_id] in rows,"missing witness stratum")
        x,s=[algebraic(t) for t in rows[sites[witness_id]]["exact_sample"]]
        if exact:
            rad,branches=sheets(g,x,s)
            physical=[angles(sh,rad,certified=True) for sh in branches
                      if not exclusion_mask(sh,rad,profile,values)]
        else:
            physical=list(_fast_branches(g,x,s))
        rebuilt=[norm(v.as_dict()) for branch in physical if branch is not None and branch.label==w["branch"]
                 for v in branch_lift(query,profile,branch)]
        require(norm(w) in rebuilt,"stored signed branch, physical turn or FK changed")
    if record["status"]=="YES":
        require(bool(alternatives) and norm(record["witness"])==norm(alternatives[0]),"missing selected witness")
    elif record["status"]=="NO":
        require(complete and not admitted and not alternatives and record["witness"] is None,
                "negative ledger does not close all exact sheets")
    else:
        require(record["status"]=="OPEN" and not alternatives and record["witness"] is None,
                "unexpected stratum decision")
    return {"status":"VERIFIED","strata":len(visited),"witnesses":len(alternatives),
            "exact_coverage":complete}
