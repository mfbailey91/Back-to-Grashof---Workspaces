"""Finite signed X,J² arrangement for static joint-limit queries."""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations, product
from typing import Any

from ..limits import LimitProfile
from ..uru_02e.chart import ChartQuery
from ..uru_02e.lifts import Witness, branch_lift, validate_profile
from .coordinates import Geometry, Q, Quad, between, quadratic_roots
from .cuts import Cut, Endpoints, build_cuts, coefficients, directions
from .lift import SignedBranch, angles, exclusion_mask, sheets

Graph = tuple[Q,Q,Q]


@dataclass(frozen=True,slots=True)
class AxisEvent:
    x: Quad
    labels: tuple[str,...]


@dataclass(frozen=True,slots=True)
class Stratum:
    id: str
    x: Quad
    s: Quad
    dim: int
    bounds: tuple[tuple[str,...],...]


@dataclass(frozen=True,slots=True)
class AtlasResult:
    status: str
    witness: Witness | None
    alternatives: tuple[Witness,...]
    evidence: dict[str,Any]

    def as_dict(self) -> dict[str,Any]:
        return {
            "status":self.status,
            "witness":self.witness.as_dict() if self.witness else None,
            "alternatives":[w.as_dict() for w in self.alternatives],
            **self.evidence,
        }


def groups(cuts: tuple[Cut,...]) -> tuple[tuple[Graph,tuple[str,...]],...]:
    by_graph: dict[Graph,list[str]]={}
    for cut in cuts:
        if cut.alpha:
            by_graph.setdefault(cut.graph(),[]).append(cut.id)
    return tuple((p,tuple(labels)) for p,labels in by_graph.items())


def ideal_top(g: Geometry,x: Quad) -> Quad:
    return min(Quad(g.r2),g.rho2-g.p(x).sq(),g.c*g.c-x.sq())


def axis_events(
    geometry: Geometry,cuts: tuple[Cut,...],graphs: tuple[tuple[Graph,tuple[str,...]],...],
) -> tuple[AxisEvent,...]:
    c=geometry.c
    values=[(Quad(-c),("domain lower",)),(Quad(c),("domain upper",))]
    for cut in cuts:
        if not cut.alpha:
            values.extend((x,(cut.id,)) for x in quadratic_roots(cut.beta,cut.gamma,cut.delta)
                          if -c<=x<=c)
    for (g0,l0),(g1,l1) in combinations(graphs,2):
        a,b,g=(u-v for u,v in zip(g0,g1,strict=True))
        for x in quadratic_roots(a,b,g):
            if -c<=x<=c:
                s=coefficients(*g0,x)
                if 0<=s<=ideal_top(geometry,x):
                    values.append((x,("intersection:"+"|".join((l0[0],l1[0])),)))
    values.sort(key=lambda k:k[0])
    result: list[AxisEvent]=[]
    for x,labels in values:
        if result and result[-1].x==x:
            old=result[-1]
            result[-1]=AxisEvent(old.x,old.labels+labels)
        else:
            result.append(AxisEvent(x,labels))
    return tuple(result)


def strata(
    geometry: Geometry,events: tuple[AxisEvent,...],graphs: tuple[tuple[Graph,tuple[str,...]],...],
) -> Iterator[Stratum]:
    for i,event in enumerate(events):
        x_fibers=[(event.x,"event",0)]
        if i+1<len(events):
            x_fibers.append((between(event.x,events[i+1].x),"slab",1))
        for x,kind,xd in x_fibers:
            upper=ideal_top(geometry,x)
            if upper<0:
                continue
            selected=[]
            for graph,labels in graphs:
                s=coefficients(*graph,x)
                if 0<=s<=upper:
                    selected.append((s,labels))
            selected.sort(key=lambda k:k[0])
            levels: list[tuple[Quad,tuple[str,...]]]=[]
            for s,labels in selected:
                if levels and levels[-1][0]==s:
                    old,ls=levels[-1]
                    levels[-1]=(old,ls+labels)
                else:
                    levels.append((s,labels))
            if not levels or levels[0][0]!=0 or levels[-1][0]!=upper:
                raise ArithmeticError("clipped fiber lost a domain wall")
            for j,(s,labels) in enumerate(levels):
                yield Stratum(f"{kind}/{i}/level/{j}",x,s,xd,(labels,))
                if j+1<len(levels):
                    ns,ls=levels[j+1]
                    yield Stratum(f"{kind}/{i}/interval/{j}",x,between(s,ns),xd+1,(labels,ls))


def _fast_branches(g: Geometry,x: Quad,s: Quad) -> Iterator[SignedBranch]:
    radicands=g.roots(x,s)
    signs=tuple(t.sign() for t in radicands)
    if min(signs)<0:
        return
    values=tuple(math.sqrt(max(0.,float(t))) for t in radicands)
    gx,gy,gz=map(float,(g.x,g.y,g.z))
    p=g.p(x)
    A=g.b+x
    af,bf,pf,xf=map(float,(A,p-g.a,p,x))
    free=[]
    if not g.r2:
        free.append(1)
    if not g.z and not signs[1]:
        free.append(2)
    if not A and not signs[3]:
        free.append(3)
    if not signs[4] or not g.c:
        free.append(4)
    if not g.c:
        free.append(5)
    for js,hs,ts,vs,ws in product(*[(0,) if not i else (1,-1) for i in signs]):
        J,H,T,V,w=(value*sgn for value,sgn in zip(values,(js,hs,ts,vs,ws),strict=True))
        z=(
            (gx*H+gy*J,gy*H-gx*J),
            (H*pf-gz*T,-H*T-gz*pf),
            (bf*af+T*V,T*af-bf*V),
            (xf*ws,J*ws),
            (w,V),
        )
        if any(not re and not im for i,(re,im) in enumerate(z,1) if i not in free):
            continue
        q=tuple(0. if i in free else math.atan2(im,re) for i,(re,im) in enumerate(z,1))
        u0,s0,e0,h0,v0=q
        contact=("zero-terminal" if 5 in free else "distal-collapse" if 3 in free else
                 "wrist-pole" if 4 in free else "projection-fold" if not vs else None)
        yield SignedBranch((u0,s0,e0,h0,v0),vs,ws,tuple(free),contact,(js,hs,ts,vs,ws))


def _score(w: Witness) -> tuple[float,str]:
    return -min((m for m in w.stop_clearance if m is not None),default=math.tau),w.witness_id


def enumerate_atlas(
    query: ChartQuery,profile: LimitProfile,*,collect: bool=True,
    endpoint_directions: Endpoints | None=None,max_strata: int | None=None,
) -> AtlasResult:
    """Process event fibers and intervening slabs, with a scoped exact decision.

    A rational endpoint declaration must be supplied by the request
    canonicalizer. A binary64 cosine passed through Fraction is used only
    to organize numerical candidates; its graph inventory certifies no NO.
    """
    validate_profile(profile)
    g=Geometry.normalized(query)
    mapped, exact=directions(profile,endpoint_directions)
    cuts=build_cuts(g,mapped)
    graphs=groups(cuts)
    events=axis_events(g,cuts,graphs)
    rows=[]
    metrics: Counter[str]=Counter()
    candidates: dict[str,Witness]={}
    witness_sites: dict[str,str]={}
    interrupted=None
    try:
        for st in strata(g,events,graphs):
            if max_strata is not None and metrics["strata"]>=max_strata:
                interrupted="declared stratum budget exhausted"
                break
            metrics["strata"]+=1
            metrics[f"dim{st.dim}"]+=1
            rejected={}
            survived=[]
            numerical_masks={}
            if exact:
                roots,branches=sheets(g,st.x,st.s)
                for sh in branches:
                    metrics["branches"]+=1
                    mask=exclusion_mask(sh,roots,profile,mapped)
                    if mask:
                        rejected[sh.id]=mask
                        continue
                    survived.append(sh.id)
                    metrics["exact_admitted"]+=1
                    branch=angles(sh,roots,certified=True)
                    if branch is not None:
                        for w in branch_lift(query,profile,branch):
                            candidates[w.witness_id]=w
                            witness_sites.setdefault(w.witness_id,st.id)
            else:
                for branch in _fast_branches(g,st.x,st.s):
                    metrics["branches"]+=1
                    mask=0
                    for i,(joint,angle) in enumerate(zip(profile.joints,branch.angles,strict=True),1):
                        if i not in branch.free and not joint.lift_ranges(angle):
                            mask|=1<<(i-1)
                    tag="".join({1:"+",-1:"-",0:"0"}[s] for s in branch.signs)
                    if mask:
                        numerical_masks[tag]=mask
                        continue
                    survived.append(tag)
                    metrics["numerical_admitted"]+=1
                    for w in branch_lift(query,profile,branch):
                        candidates[w.witness_id]=w
                        witness_sites.setdefault(w.witness_id,st.id)
            if collect:
                rows.append({"id":st.id,"dimension":st.dim,"x":float(st.x),"s":float(st.s),
                             "exact_sample":[st.x.as_list(),st.s.as_list()],"walls":st.bounds,
                             "admitted":survived,"rejected":rejected,
                             "numerical_rejection_mask":numerical_masks})
            if not collect and candidates:
                interrupted="stopped after finding a physical pose"
                break
    except ArithmeticError as ex:
        interrupted=str(ex)
    ws=tuple(sorted(candidates.values(),key=_score)[:24])
    if interrupted is None and exact:
        coverage="COMPLETE_EXACT_RATIONAL_DIRECTIONS"
    else:
        coverage="OPEN"
    if ws:
        status="YES"
        scope=("exact sign membership and independent FK" if exact else
               "verified numerical FK witness from signed terminal chart")
    elif rows and coverage=="COMPLETE_EXACT_RATIONAL_DIRECTIONS" and not metrics["exact_admitted"]:
        status="NO"
        scope="each exact signed stratum rejected"
    else:
        status="OPEN"
        scope=("exactly admitted stratum requires a representable physical witness"
               if exact and metrics["exact_admitted"] else
               "certified arithmetic or complete rejection unavailable")
    return AtlasResult(status,ws[0] if ws else None,ws,{
        "schema":"uru.02f.xs-arrangement.v1","support":"normalized X/L and J²/L²",
        "query_id":query.identity,"profile_id":profile.digest,"coverage":coverage,
        "reason":interrupted or scope,"basis":"rational source directions" if exact else
        "binary64 provisional endpoint directions",
        "normalized_c":float(g.c),"normalized_radius2":float(g.r2),
        "hard_cut_values":[cuts[i].as_dict() for i in range(len(cuts))],
        "unique_graphs":len(graphs),
        "x_events":[{"x":float(e.x),"exact":e.x.as_list(),"labels":e.labels} for e in events],
        "strata":rows,"counts":dict(metrics),"scope":scope,
        "witness_sites":{w.witness_id:witness_sites[w.witness_id] for w in ws} if collect else {},
        "rejection_masks":"bit zero denotes q1; numerical masks are descriptive only",
        "exact_direction_payload":[[i,t.hex(),str(v[0]),str(v[1])] for (i,t),v in mapped.items()] if exact else None,
    })
