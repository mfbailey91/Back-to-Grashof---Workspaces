"""All positional branches at one chart pair and their physical stop lifts."""

from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass
from itertools import product

from ..limits import (
    IntegerLiftRange,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
)
from ..source import fk
from .chart import ChartQuery, Pair, Triplet, evaluate_pair

Angles = tuple[float,float,float,float,float]
FREE_PROFILE = LimitProfile.unrestricted_family_a(name="ideal-02e")
FIVE_STOPS = ((-60,60),(-135,120),(15,145),(-165,165),(-165,165))
FIVE_STOP_PROFILE = LimitProfile.from_degrees(name="02e-five-stops",family="A",intervals=FIVE_STOPS)


@dataclass(frozen=True,slots=True)
class Branch:
    angles: Angles
    assembly: int
    wrist: int
    free: tuple[int,...]
    contact: str | None

    @property
    def label(self) -> str:
        return f"V{self.assembly:+d}/wrist{self.wrist:+d}"


@dataclass(frozen=True,slots=True)
class Witness:
    source: Angles
    physical: Angles
    heading: Triplet
    assembly: int
    wrist: int
    branch: str
    contact: str | None
    incident_assemblies: tuple[int,...]
    free: tuple[int,...]
    free_domains: dict[int,object]
    turns: tuple[int,...]
    components: tuple[int | None,...]
    ranges: tuple[tuple[IntegerLiftRange,...],...]
    active_stops: tuple[tuple[bool,bool],...]
    stop_clearance: tuple[float | None,...]
    fk_error: float
    independent_error: float
    witness_id: str

    def as_dict(self) -> dict[str,object]:
        return asdict(self)


def validate_profile(profile: LimitProfile) -> None:
    if profile.family != "A" or len(profile.joints)!=5:
        raise ValueError("02E requires five ordered Family A physical joints")


def independent_position(lengths: Triplet,q: Angles) -> Triplet:
    a,b,c=lengths
    u,s,e,h,v=q
    ce,se=math.cos(s+e),math.sin(s+e)
    x=a*math.cos(s)+(b+c*math.cos(v)*math.cos(h))*ce-c*math.sin(v)*se
    y=c*math.cos(v)*math.sin(h)
    z=-a*math.sin(s)-(b+c*math.cos(v)*math.cos(h))*se-c*math.sin(v)*ce
    cu,su=math.cos(u),math.sin(u)
    return x*cu-y*su,x*su+y*cu,z


def branches(query: ChartQuery,u: float,s: float,pair: Pair | None = None) -> tuple[Branch,...]:
    pair=pair if pair is not None else evaluate_pair(query,u,s)
    if pair.sign is None or pair.sign<0:
        return ()
    if not query.exact_lengths[2]:
        if pair.sign != 0:
            return ()
        e=0. if pair.free_elbow else math.atan2(pair.T,pair.B)
        free: tuple[int,...]=(3,4,5) if pair.free_elbow else (4,5)
        return (Branch((u,s,e,0.,0.),0,0,free,"zero-terminal"),)
    result=[]
    value=math.sqrt(max(0.,pair.F))
    for sign in ((1,-1) if value else (0,)):
        V=sign*value
        elbow=0. if pair.free_elbow else math.atan2(pair.T*pair.A-pair.B*V,pair.B*pair.A+pair.T*V)
        if pair.pole:
            result.append(Branch((u,s,elbow,0.,math.copysign(math.pi/2,V)),sign,0,(4,),"wrist-pole"))
            continue
        radial=math.hypot(pair.X,pair.J)
        if not radial:
            continue
        free=(3,) if pair.free_elbow else ()
        contact="free-elbow" if free else "projected-fold" if not value else None
        for wrist in (1,-1):
            h=math.atan2(wrist*pair.J,wrist*pair.X)
            v=math.atan2(V,wrist*radial)
            result.append(Branch((u,s,elbow,h,v),sign,wrist,free,contact))
    return tuple(result)


def clearance(joint: PhysicalJointLimit, physical: float,component: int | None) -> float | None:
    if isinstance(joint.domain,LockedAngle):
        return 0.
    if isinstance(joint.domain,LiftedIntervalSet) and component is not None:
        stop=joint.domain.components[component]
        return min(physical-stop.lower,stop.upper-physical)
    return None


def _free_choices(joint: PhysicalJointLimit, preferred: float | None) -> tuple[float,...]:
    if preferred is not None:
        return (preferred,) if joint.admits_literal(preferred) else ()
    domain=joint.source_domain()
    if isinstance(domain,LockedAngle):
        return (domain.value,)
    if isinstance(domain,LiftedIntervalSet):
        return tuple(min(max(0.,p.lower),p.upper) if p.lower<=0<=p.upper
                     else p.lower+(p.upper-p.lower)/2 for p in domain.components)
    return (0.,)


def build_witness(query: ChartQuery,profile: LimitProfile,branch: Branch,q: Angles) -> Witness | None:
    selected=profile.select_lifts(q)
    if selected is None:
        return None
    s1,s2,s3,s4,s5=(p.source_angle for p in selected)
    s=s1,s2,s3,s4,s5
    if not profile.admits_literal(s):
        return None
    pose=fk("A",query.lengths,s)
    pos=tuple(map(float,pose.position))
    source_error=math.dist(pos,query.target)/query.scale
    independent_error=math.dist(independent_position(query.lengths,s),query.target)/query.scale
    if max(source_error,independent_error)>1e-10:
        return None
    h1,h2,h3=map(float,pose.direction)
    p1,p2,p3,p4,p5=(q.physical_angle for q in selected)
    physical=p1,p2,p3,p4,p5
    components=tuple(p.component_index for p in selected)
    identity=hashlib.sha256(
        f"{query.identity}|{profile.digest}|{branch.label}|{','.join(map(float.hex,s))}".encode(),
    ).hexdigest()
    return Witness(
        s,physical,(h1,h2,h3),branch.assembly,branch.wrist,branch.label,branch.contact,
        (-1,1) if branch.assembly==0 else (branch.assembly,),branch.free,
        {i:profile.joints[i-1].source_domain().to_json_dict() for i in branch.free},
        tuple(item.turns for item in selected),components,
        tuple(joint.lift_ranges(angle) for joint,angle in zip(profile.joints,q,strict=True)),
        tuple((p.active_lower,p.active_upper) for p in selected),
        tuple(clearance(joint,angle,i) for joint,angle,i in zip(profile.joints,physical,components,strict=True)),
        source_error,independent_error,identity,
    )


def branch_lift(
    query: ChartQuery,profile: LimitProfile,branch: Branch,free_values: dict[int,float] | None = None,
) -> tuple[Witness,...]:
    arrays=[_free_choices(joint,(free_values or {}).get(i)) if i in branch.free else (angle,)
            for i,(joint,angle) in enumerate(zip(profile.joints,branch.angles,strict=True),1)]
    answers=[]
    for u,s,e,h,v in product(*arrays):
        witness=build_witness(query,profile,branch,(u,s,e,h,v))
        if witness is not None:
            answers.append(witness)
    return tuple(answers)


def pair_witnesses(
    query: ChartQuery,u: float,s: float,profile: LimitProfile = FREE_PROFILE,
    *,free_values: dict[int,float] | None = None,
) -> tuple[Witness,...]:
    """Enumerate signed lifts and report entire admitted turn ranges and free domains."""
    validate_profile(profile)
    if not query.ideal_reachable:
        return ()
    if not all(j.lift_ranges(q) for j,q in zip(profile.joints,(u,s))):
        return ()
    return tuple(pose for branch in branches(query,u,s)
                 for pose in branch_lift(query,profile,branch,free_values))


def five_stop_branch(pair: Pair, V: float, c: float) -> bool | None:
    """Exact-profile sector formula evaluated numerically for a comparison only."""
    if pair.free_elbow or pair.pole or pair.sign is None or pair.sign<0:
        return None
    U=pair.B*pair.A+pair.T*V
    W=pair.T*pair.A-pair.B*V
    short,long=map(math.radians,(15.,145.))
    elbow=(W*math.cos(short)-U*math.sin(short)>=0
           and U*math.sin(long)-W*math.cos(long)>=0)
    wrist=(pair.X>=0 or pair.J**2>=pair.X**2*math.tan(short)**2
           or pair.F>=c*c*math.sin(short)**2)
    return elbow and wrist
