"""Point construction and scoped chart regions. No reference solver imports."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import pairwise

from ..limited_a_bounds import exclude_five_stop_boxes
from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle
from .chart import ChartQuery
from .events import Interval, chart_domain, cut_plan, pitch_candidates, pitch_slice
from .lifts import FIVE_STOP_PROFILE, Branch, Witness, branch_lift, pair_witnesses, validate_profile
from .periodic_bounds import ANGLE_PAD, supports_integer_bound


@dataclass(frozen=True,slots=True)
class PositionDecision:
    status: str
    witness: Witness | None
    reason: str
    yaw_evaluations: int
    pitch_evaluations: int
    open_yaw: tuple[Interval,...]
    query_id: str
    profile_id: str
    budget: int
    bound: dict[str,object] | None = None

    def as_dict(self) -> dict[str,object]:
        return asdict(self)


def _yaw_bands(query: ChartQuery,domain: tuple[Interval,...]) -> list[Interval]:
    x,y,_=query.normalized_target
    radius=math.hypot(x,y)
    c=query.normalized_lengths[2]
    if radius<=c:
        return list(domain)
    theta=math.atan2(y,x)
    half=math.asin(c/radius)
    # This filter only orders witness search. Numerical geometry outside
    # these bands is left in the open enclosure if nothing is found.
    result=[]
    for a,b in domain:
        k_min=math.ceil((a-theta-half)/math.pi)
        k_max=math.floor((b-theta+half)/math.pi)
        for k in range(k_min,k_max+1):
            center=theta+k*math.pi
            lo,hi=max(a,center-half),min(b,center+half)
            if lo<=hi:
                result.append((lo,hi))
    return result


def _source_subset(profile: LimitProfile) -> bool:
    """Strict domain check for reuse of the five-stop exact rejection module."""
    for joint,reference in zip(profile.joints,FIVE_STOP_PROFILE.joints,strict=True):
        # No authority from a label or an actuator representation change.
        # A narrowed identity profile remains inside the proven premise.
        if joint.calibration_sign!=1 or joint.calibration_zero!=0:
            return False
        domain=joint.source_domain()
        base=reference.source_domain()
        assert isinstance(base,LiftedIntervalSet)
        a,b=base.components[0].lower,base.components[0].upper
        if isinstance(domain,LockedAngle):
            supported=a<=domain.value<=b
        elif isinstance(domain,LiftedIntervalSet):
            supported=all(a<=p.lower and p.upper<=b for p in domain.components)
        else:
            supported=False
        if not supported:
            return False
    return True


def rotated_triangle_certificate(query: ChartQuery,profile: LimitProfile) -> dict[str,str] | None:
    """Rational necessary shoulder-to-wrist bound for the rotated bank.

    At p=(0,-r,z), |q1|<=60° gives |J|>=r/2. The cosine Taylor upper
    bound at 35° gives cos(145°)>-41/50. The sign test guards squaring.
    """
    x,y,z=query.exact_target
    if x or y>=0 or not _source_subset(profile):
        return None
    a,b,c=query.exact_lengths
    floor=a*a+b*b-2*a*b*Fraction(41,50)
    lateral=y*y/4
    terminal=c*c-lateral
    ground=z*z+3*lateral
    if terminal<0:
        return {"rule":"rotated_lateral_lower_bound","terminal2_upper":str(terminal)}
    gap=floor-ground-terminal
    squared=gap*gap-4*ground*terminal
    if gap>0 and squared>0:
        return {"rule":"rotated_shoulder_triangle","wrist2_lower":str(floor),
                "ground2_upper":str(ground),"terminal2_upper":str(terminal),
                "strict_squared_gap":str(squared)}
    return None


def _zero_terminal(
    query: ChartQuery,profile: LimitProfile,domain: tuple[Interval,...],
) -> Witness | None:
    """Use the exact planar triangle at the two bearing events when c=0."""
    a,b,_=query.exact_lengths
    x,y,z=query.exact_target
    rho2=x*x+y*y+z*z
    cos_e=(rho2-a*a-b*b)/(2*a*b)
    if abs(cos_e)>1:
        return None
    x0,y0,z0=query.normalized_target
    radius=math.hypot(x0,y0)
    theta=math.atan2(y0,x0)
    candidates=(((theta,radius),(theta+math.pi,-radius)) if radius else
                tuple((lo+(hi-lo)/2,0.) for lo,hi in domain))
    u_links=query.normalized_lengths
    options=(1,-1) if abs(cos_e)<1 else (0,)
    sin2=1-cos_e*cos_e
    for u,H in candidates:
        for sign in options:
            sine=sign*math.sqrt(float(sin2))
            cosine=float(cos_e)
            e=math.atan2(sine,cosine)
            free=(4,5) if rho2 else (2,4,5)
            s=(math.atan2(-z0,H)-math.atan2(u_links[1]*sine,u_links[0]+u_links[1]*cosine)
               if rho2 else 0.)
            poses=branch_lift(query,profile,Branch((u,s,e,0.,0.),sign,0,free,"zero-terminal-bearing"))
            if poses:
                return poses[0]
    return None


def find_position(
    query: ChartQuery,profile: LimitProfile,*,yaw_budget: int=48,seam: float=-math.pi,
    use_bounds: bool=False,bound_budget: int=192, wrist: int | None=None,
) -> PositionDecision:
    """One strict signed witness or explicit open remainder; exact inherited bounds optional."""
    validate_profile(profile)
    if yaw_budget<1 or bound_budget<1:
        raise ValueError("query budgets must be positive")
    domain=chart_domain(profile.joints[0],seam)
    qid,pid=query.identity,profile.digest
    if not query.ideal_reachable:
        return PositionDecision("NO",None,"exact_ideal_shell",0,0,(),qid,pid,yaw_budget)
    if not query.exact_lengths[2]:
        witness=_zero_terminal(query,profile,domain)
        if witness is not None and wrist in (None,0):
            return PositionDecision("YES",witness,"exact_zero_terminal_bearing_event",0,0,(),qid,pid,yaw_budget)
    ys=ps=0
    intervals=_yaw_bands(query,domain)
    # Early endpoints catch assemblies entering at an active stop. The
    # interior dyadic order then refines the yaw chart independent of probes.
    seen: set[float]=set()

    def yaws() -> Iterator[float]:
        for lo,hi in intervals:
            yield (lo+hi)/2
            yield lo
            yield hi
        count=4
        while count<=2*yaw_budget and intervals:
            for i in range(1,count,2):
                for lo,hi in intervals:
                    yield lo+(hi-lo)*i/count
            count*=2

    for u in yaws():
        if ys>=yaw_budget:
            break
        if u in seen:
            continue
        seen.add(u)
        ys+=1
        plan=cut_plan(query,u,profile,seam=seam)
        for s in pitch_candidates(plan):
            ps+=1
            poses=pair_witnesses(query,u,s,profile)
            for pose in poses:
                if wrist is None or pose.wrist==wrist:
                    return PositionDecision("YES",pose,"verified_signed_chart_pose",ys,ps,(),qid,pid,yaw_budget)
    if use_bounds and supports_integer_bound(profile) and all(
        value==float(value) for value in (*query.exact_lengths,*query.exact_target)
    ):
        bound=exclude_five_stop_boxes(query.lengths,query.target,max_boxes=bound_budget)
        if bound.excluded:
            return PositionDecision("NO",None,"inherited_exact_five_stop_bound",ys,ps,(),qid,pid,
                                    yaw_budget,{**asdict(bound),"periodic_source_padding_rad":str(ANGLE_PAD)})
        return PositionDecision("UNKNOWN",None,"angular_remainder_and_bound_exhausted",ys,ps,domain,
                                qid,pid,yaw_budget,asdict(bound))
    return PositionDecision("UNKNOWN",None,"angular_remainder",ys,ps,domain,qid,pid,yaw_budget)


def inspect_region(
    query: ChartQuery,profile: LimitProfile,*,yaw_count: int=17,seam: float=-math.pi,
) -> dict[str,object]:
    """Export event cuts and every intervening yaw slab as OPEN."""
    validate_profile(profile)
    if yaw_count<2:
        raise ValueError("a region needs at least two yaw samples per nonlocked interval")
    domain=chart_domain(profile.joints[0],seam)
    samples=sorted({lo+(hi-lo)*i/(yaw_count-1) for lo,hi in domain for i in range(yaw_count)})
    slabs=[(u,v) for u,v in pairwise(samples) if any(lo<=u<v<=hi for lo,hi in domain)]
    return {"query_id":query.identity,"profile_id":profile.digest,"yaw_domain":domain,
            "seam":seam,"fixed_yaw_slices":[pitch_slice(query,u,profile,seam=seam).as_dict() for u in samples],
            "open_yaw_slabs":slabs,"scope":"All intervening yaw slabs are unresolved. Slices are actual-pair candidates."}
