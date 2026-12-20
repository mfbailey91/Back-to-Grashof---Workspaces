"""Static point decisions with explicit analytical and assistance lanes."""
from __future__ import annotations

import builtins
import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Literal

from ..limited_a_position import position as direct_position
from ..limits import LiftedIntervalSet, LockedAngle
from ..source import fk
from ..uru_02e.lifts import independent_position
from ..uru_02e.region import find_position
from .request import FamilyCache, Request, digest

Status = Literal["YES","NO","OPEN","CONFLICT","INVALID"]
Angles = tuple[float,float,float,float,float]
FK_CEILING = 1e-10


@dataclass(frozen=True)
class Decision:
    status: Status
    method: str
    lane: str
    witness: dict[str,Any] | None = None
    certificate: dict[str,Any] | None = None
    unresolved: str | None = None

    def as_dict(self) -> dict[str,Any]:
        return {"status":self.status,"method":self.method,"lane":self.lane,
                "witness":self.witness,"certificate":self.certificate,"unresolved":self.unresolved}


def shell(request: Request) -> Decision | None:
    q=request.query
    a,b,c=q.exact_lengths
    lower=max(Fraction(0),a-b-c,b-a-c,c-a-b)
    rho2=sum(x*x for x in q.exact_target)
    for sign,gap in (("inner",lower*lower-rho2),("outer",rho2-(a+b+c)**2)):
        if gap>0:
            return Decision("NO","ideal_shell","analytic",
                            certificate={"side":sign,"positive_squared_gap":str(gap)})
    return None


def witness_record(request: Request, source: Angles, *, contact: str | None=None,
                   free: tuple[int,...]=(), incident: Any=None) -> dict[str,Any] | None:
    if len(source)!=5 or not all(map(math.isfinite,source)) or not request.profile.admits_literal(source):
        return None
    q=request.query
    forward=fk("A",q.lengths,source)
    errors=(math.dist(forward.position,q.target)/q.scale,
            math.dist(independent_position(q.lengths,source),q.target)/q.scale)
    if any(error>FK_CEILING or not math.isfinite(error) for error in errors):
        return None
    p=tuple(j.physical_value(v) for j,v in zip(request.profile.joints,source,strict=True))
    principal=tuple(math.remainder(a,math.tau) for a in source)
    turns=tuple(round((a-b)/math.tau) for a,b in zip(source,principal,strict=True))
    components=[]
    margins=[]
    active=[]
    for value,joint in zip(p,request.profile.joints,strict=True):
        if isinstance(joint.domain,LockedAngle):
            k,margin,ends=0,0.,(True,True)
        elif isinstance(joint.domain,LiftedIntervalSet):
            k,interval=next((i,v) for i,v in builtins.enumerate(joint.domain.components) if v.contains(value))
            margin=min(value-interval.lower,interval.upper-value)
            ends=(value==interval.lower,value==interval.upper)
        else:
            k,margin,ends=None,None,(False,False)
        components.append(k)
        margins.append(margin)
        active.append(ends)
    v=principal[4]
    assembly=0 if q.lengths[2]==0 or v in (0.,math.pi,-math.pi) else (1 if v>0 else -1)
    wrist=0 if q.lengths[2]==0 or abs(v)==math.pi/2 else (1 if abs(v)<math.pi/2 else -1)
    branch=f"V{assembly:+d}/wrist{wrist:+d}"
    return {"source":source,"physical":p,"principal":principal,"turns":turns,"components":components,
            "active_stops":active,"stop_clearance":margins,"assembly":assembly,"wrist":wrist,"branch":branch,
            "incident_assemblies":incident if incident is not None else ([-1,1] if assembly==0 else [assembly]),
            "free":free,"free_domains":{str(i):request.profile.joints[i-1].source_domain().to_json_dict() for i in free},
            "contact":contact,"heading":tuple(map(float,forward.direction)),
            "fk_error":errors[0],"independent_error":errors[1],
            "witness_id":digest((request.identity,source,turns,components,branch))}


def _analytic(request: Request, *, budget: int, names: tuple[str,...] | None=None) -> tuple[Decision,list[dict[str,Any]]]:
    from .predicates import analytical_rules

    q=request.query
    rows=analytical_rules(q,request.profile,degrees=request.physical_profile.source_degrees,
                          names=names,box_budget=budget)
    attempted=[]
    answers=[]
    for row in rows:
        attempted.append({"rule":row.rule,"status":row.decision})
        if row.decision=="NO":
            answers.append(Decision("NO",row.rule,"analytic",certificate=row.certificate))
        if row.decision=="YES" and row.witness is not None:
            w=witness_record(request,row.witness.source,contact=row.witness.contact,
                             free=row.witness.free,incident=row.witness.incident_assemblies)
            if w is not None:
                answers.append(Decision("YES",row.rule,"analytic",w,row.certificate))
    if len({answer.status for answer in answers})>1:
        return Decision("CONFLICT","analytical_rules_disagree","analytic",
                        certificate={"records":[v.as_dict() for v in answers]}),attempted
    if answers:
        return max(answers,key=lambda a: min((x for x in a.witness["stop_clearance"] if x is not None),
                                          default=math.inf) if a.witness else 0.),attempted
    return Decision("OPEN","analytical_remainder","analytic",
                    unresolved="no exact duplicate-free event or rule covers the remaining sheets"),attempted


def _direct_witness(request: Request) -> Decision | None:
    """Use only the position witness from 02C. Its legacy labels cannot close a 02F exclusion."""
    r=direct_position(request.query.lengths,request.query.target,request.profile)
    if r.decision=="YES" and r.witness is not None:
        record=witness_record(request,r.witness.source_angles)
        if record is not None:
            return Decision("YES","02C_constructive_assistance","assisted",record,
                            {"source_method":r.method,"proof_class":"dual_FK_numerical_witness"})
    return None


def _chart_witness(request: Request,budget: int) -> Decision | None:
    r=find_position(request.query,request.profile,yaw_budget=budget)
    if r.witness is None:
        return None
    record=witness_record(request,r.witness.source,contact=r.witness.contact,
                          free=r.witness.free,incident=r.witness.incident_assemblies)
    if record is None:
        return None
    return Decision("YES","02E_signed_yaw_assistance","assisted",record,
                    {"yaw_evaluations":r.yaw_evaluations,"pitch_evaluations":r.pitch_evaluations,
                     "proof_class":"dual_FK_numerical_witness"})


def decide(request: Request, *, assisted: bool=True, bulk: bool=False, box_budget: int=8192,
           yaw_budget: int=48, cache: FamilyCache | None=None) -> dict[str,Any]:
    """Return separate analytical and combined decisions; audit no shared heading state."""
    if cache is not None and not cache.matches(request):
        raise ValueError("position request does not match cached mechanism and calibrated profile")
    intrinsic=shell(request)
    trace=[]
    if intrinsic:
        analytic=combined=intrinsic
    elif bulk and assisted:
        # Large display sets explicitly use a fast witness policy and keep it
        # distinct from the rule coverage measured in the full benchmark.
        hit=_direct_witness(request)
        if hit is None:
            analytic,trace=_analytic(request,budget=box_budget,names=("five-stop-boxes",))
            combined=analytic if analytic.status!="OPEN" else _chart_witness(request,yaw_budget) or analytic
        else:
            analytic=Decision("OPEN","bulk_positive_assistance","analytic",
                              unresolved="display policy leaves analytical-only coverage unclassified")
            combined=hit
    else:
        analytic,trace=_analytic(request,budget=box_budget)
        combined=analytic
        if assisted and analytic.status=="OPEN":
            combined=_chart_witness(request,yaw_budget) or _direct_witness(request) or analytic
    return {"schema":"uru.02f.decision.v1","request_id":request.identity,"profile_id":request.physical_profile.key,
            "analytic":analytic.as_dict(),"combined":combined.as_dict(),"attempted":trace,
            "requested_heading":request.as_dict()["requested_heading"]}


def enumerate(request: Request, **options: Any) -> dict[str,Any]:
    from .arrangement import enumerate_atlas

    if "endpoint_directions" not in options and request.physical_profile.source_degrees is not None:
        cardinals=((1,0),(0,1),(-1,0),(0,-1))
        exact={}
        for joint,components in zip(request.profile.joints,request.physical_profile.source_degrees,strict=True):
            domain=joint.source_domain()
            if components is None:
                continue
            endpoints=((domain.value,domain.value),) if isinstance(domain,LockedAngle) else tuple(
                (v.lower,v.upper) for v in domain.components) if isinstance(domain,LiftedIntervalSet) else ()
            for authored,literal in zip(components,endpoints,strict=True):
                for degrees,radians in zip(authored,literal,strict=True):
                    if degrees%90==0:
                        exact[joint.order,radians]=cardinals[int(degrees/90)%4]
        options["endpoint_directions"]=exact
    result=enumerate_atlas(request.query,request.profile,**options).as_dict()
    return {"schema":"uru.02f.enumeration.v1","request_id":request.identity,
            "profile_id":request.physical_profile.key,**result}
