"""Analytic line events on a fixed-yaw pitch circle."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from itertools import pairwise

from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle, PhysicalJointLimit
from .chart import ChartQuery, components, evaluate_pair, trig
from .lifts import FREE_PROFILE, Witness, pair_witnesses, validate_profile

Interval = tuple[float,float]


@dataclass(frozen=True,slots=True)
class Event:
    pitch: float
    causes: tuple[str,...]
    uncertainty: float


@dataclass(frozen=True,slots=True)
class OpenArc:
    lower: float
    upper: float
    branches: tuple[str,...]
    probe: float
    status: str


@dataclass(frozen=True,slots=True)
class SlicePoint:
    event: Event
    witnesses: tuple[Witness,...]
    status: str


@dataclass(frozen=True,slots=True)
class Slice:
    yaw: float
    domain: tuple[Interval,...]
    events: tuple[Event,...]
    arcs: tuple[OpenArc,...]
    points: tuple[SlicePoint,...]
    unresolved: tuple[Interval,...]
    constant_equations: tuple[str,...]
    scope: str = "Circle-line event cells at the supplied source yaw, with numerical root brackets."

    def as_dict(self) -> dict[str,object]:
        return asdict(self)


@dataclass(frozen=True,slots=True)
class Plan:
    domain: tuple[Interval,...]
    events: tuple[Event,...]
    uncertain: tuple[Interval,...]
    constant_equations: tuple[str,...]


def periodic_piece(low: float,high: float,seam: float) -> tuple[Interval,...]:
    if high-low>=math.tau:
        return ((seam,seam+math.tau),)
    k_min=math.ceil((seam-high)/math.tau)
    k_max=math.floor((seam+math.tau-low)/math.tau)
    answer=[]
    for k in range(k_min,k_max+1):
        a=max(seam,low+k*math.tau)
        b=min(seam+math.tau,high+k*math.tau)
        if a<=b:
            answer.append((a,b))
    return tuple(answer)


def merged(intervals: list[Interval]) -> tuple[Interval,...]:
    answer: list[Interval]=[]
    for lo,hi in sorted(intervals):
        if answer and lo<=answer[-1][1]:
            answer[-1]=(answer[-1][0],max(hi,answer[-1][1]))
        else:
            answer.append((lo,hi))
    return tuple(answer)


def chart_domain(joint: PhysicalJointLimit,seam: float=-math.pi) -> tuple[Interval,...]:
    """Periodic support from the literal actuator domain, with true seam cuts."""
    if not math.isfinite(seam):
        raise ValueError("chart seam must be finite")
    source=joint.source_domain()
    if isinstance(source,LockedAngle):
        return periodic_piece(source.value,source.value,seam)
    if isinstance(source,LiftedIntervalSet):
        return merged([piece for c in source.components for piece in periodic_piece(c.lower,c.upper,seam)])
    return ((seam,seam+math.tau),)


def endpoints(joint: PhysicalJointLimit) -> tuple[float,...]:
    source=joint.source_domain()
    if isinstance(source,LockedAngle):
        return (source.value,)
    if isinstance(source,LiftedIntervalSet):
        return tuple(angle for p in source.components for angle in (p.lower,p.upper))
    return ()


def cut_plan(
    query: ChartQuery,u: float,profile: LimitProfile=FREE_PROFILE,*,seam: float=-math.pi,
) -> Plan:
    if not profile.joints[0].lift_ranges(u) or not query.ideal_reachable:
        return Plan((),(),(),())
    H,J,_,_,K,_,_,_,_=components(query,u,0.)
    a,b,c=query.normalized_lengths
    z=query.normalized_target[2]
    radius=math.hypot(H,z)
    phase=math.atan2(-z,H)
    domain=chart_domain(profile.joints[1],seam)
    rows=[(x,"pitch-domain-end",0.) for span in domain for x in span]
    constants=[]
    # Intersect every supporting line. A root that fails its signed ray
    # equation still subdivides a cell but only a literal lift may admit it.
    lines=[
        (a,0.,K,"wrist-x-zero"),
        (a,0.,K+b*b,"effective-distal-x-zero"),
        (1.,0.,a,"proximal-x-zero"),
        (0.,1.,0.,"proximal-transverse-zero"),
    ]

    def terminal_roots(squared: float,label: str) -> None:
        slack=64*math.ulp(1.)*max(c*c,J*J,1e-30)
        if squared < -slack:
            return
        radius_x=math.sqrt(max(0.,squared))
        for x in {radius_x,-radius_x}:
            lines.append((a,0.,K-b*x,label))

    terminal_roots(c*c-J*J,"reach-fold")
    for theta in endpoints(profile.joints[2]):
        co,si=trig(theta)
        lines.append((co+a/b,si,a*co+b+K/b,f"elbow@{theta.hex()}"))
    for theta in (0.,math.pi):
        co,si=trig(theta)
        lines.append((co+a/b,si,a*co+b+K/b,f"elbow-argument-cut@{theta.hex()}"))
    for theta in endpoints(profile.joints[3]):
        co,si=trig(theta)
        lines.append((a*si,0.,K*si-b*J*co,f"wrist-yaw@{theta.hex()}"))
    for theta in endpoints(profile.joints[4]):
        co,_=trig(theta)
        terminal_roots(c*c*co*co-J*J,f"wrist-pitch@{theta.hex()}")

    for nx,ny,level,label in lines:
        amplitude=radius*math.hypot(nx,ny)
        if not amplitude:
            if level==0:
                constants.append(label)
            continue
        comparison=level/amplitude
        # Detect rounded roots and carry the conservatively sized uncertainty
        # as an open event bracket even when an approximate root is rendered.
        roundoff=96*math.ulp(1.)*(1+abs(comparison)+1/(1+amplitude))
        if abs(comparison)>1+roundoff:
            continue
        distance=max(0.,1-abs(comparison))
        uncertainty=min(math.sqrt(8*roundoff),4*roundoff/math.sqrt(max(distance,roundoff)))
        arc=math.acos(max(-1.,min(1.,comparison)))
        pivot=phase-math.atan2(ny,nx)
        for solution in {pivot-arc,pivot+arc}:
            folded=seam+(solution-seam)%math.tau
            candidate=(folded,seam+math.tau) if folded==seam else (folded,)
            for s in candidate:
                for lo,hi in domain:
                    if lo-uncertainty<=s<=hi+uncertainty:
                        rows.append((min(hi,max(lo,s)),label+( "/tangent" if distance<=roundoff else ""),uncertainty))
    event_values: dict[float,list[tuple[str,float]]]={}
    for pitch,cause,uncertainty in sorted(rows):
        event_values.setdefault(pitch,[]).append((cause,uncertainty))
    events=tuple(Event(pitch,tuple(sorted({cause for cause,_ in related})),
                       max(v for _,v in related)) for pitch,related in event_values.items())
    brackets=merged([(max(lo,e.pitch-e.uncertainty),min(hi,e.pitch+e.uncertainty))
                     for e in events if e.uncertainty for lo,hi in domain if lo<=e.pitch<=hi])
    return Plan(domain,events,brackets,tuple(sorted(constants)))


def pitch_candidates(plan: Plan) -> tuple[float,...]:
    """Try widest root cells first, including exact locks and zero-width events."""
    intervals=[(b-a,a+(b-a)/2) for a,b in root_arcs(plan)]
    return tuple(p for _,p in sorted(intervals,reverse=True)) + tuple(e.pitch for e in plan.events)


def root_arcs(plan: Plan) -> tuple[Interval,...]:
    return tuple((a,b) for lo,hi in plan.domain
                 for a,b in pairwise([e.pitch for e in plan.events if lo<=e.pitch<=hi]) if a<b)


def pitch_slice(
    query: ChartQuery,u: float,profile: LimitProfile=FREE_PROFILE,*,seam: float=-math.pi,
) -> Slice:
    validate_profile(profile)
    plan=cut_plan(query,u,profile,seam=seam)
    points=[]
    unresolved=list(plan.uncertain)
    for e in plan.events:
        poses=pair_witnesses(query,u,e.pitch,profile)
        pair=evaluate_pair(query,u,e.pitch)
        status="YES" if poses else "OPEN" if e.uncertainty or pair.sign is None else "NO"
        points.append(SlicePoint(e,poses,status))
        if status=="OPEN":
            unresolved.append((e.pitch,e.pitch))
    arcs=[]
    for start,end in root_arcs(plan):
        probe=start+(end-start)/2
        witnesses=pair_witnesses(query,u,probe,profile)
        pair=evaluate_pair(query,u,probe)
        labels=tuple(sorted({pose.branch for pose in witnesses}))
        uncertain=pair.sign is None or any(lo<=probe<=hi for lo,hi in plan.uncertain)
        # A zero-terminal chart can have isolated solutions. Where its
        # zero-length equality is unresolved the cell cannot be excluded.
        status="OPEN" if uncertain else "IN" if witnesses else "OUT"
        if uncertain:
            unresolved.append((start,end))
        arcs.append(OpenArc(start,end,labels,probe,status))
    return Slice(u,plan.domain,plan.events,tuple(arcs),tuple(points),merged(unresolved),plan.constant_equations)
