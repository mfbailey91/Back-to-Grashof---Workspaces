"""Physical-only generation of the held 24-tip-per-profile evaluation."""
from fractions import Fraction as Q
from math import cos, pi, sin, sqrt
from random import Random

from ..uru_02f5e.model import solve_chain
from ..uru_02f5f.scope import canonical, vector
from ..uru_02f5g.scope import admits

from .point_binding import task_record

STRATA = ("radial-or-yaw", "shoulder-or-elbow", "wrist-or-assembly", "interior-or-exterior")
TICKS = 10**12
# Locally sampled once after fixing the evaluation method and before the first
# evaluation of the generated cohort. Clean and resumed runs use this value.
SEED = 6952894955553527473


def rational_tip(values):
    return list(map(str, (Q(round(v*TICKS),TICKS) for v in values)))


def _radial_or_yaw(a,b,c,i,phase,rng):
    bound=sqrt(a*a+b*b-a*b)-c
    yaw=13*pi/180
    h0=c/sin(yaw)
    x=h0+(bound-h0)*rng.uniform(.28,.64)
    edge=(x*sin(yaw)-c)/cos(yaw)
    z=sqrt(max(0.,bound*bound-x*x-edge*edge))
    shift=10**-rng.choice((4,5,6))
    side=(-1,1)[i%2]
    if i<4:
        y=.28*edge
        z=sqrt(max(0.,(bound+side*shift)**2-x*x-y*y))
        name="outer-radial"
    else:
        y=edge+side*shift
        z=.43*z
        name="offset-yaw"
    return _signed(x,y,z,i,phase),name,None


def _signed(x,y,z,i,phase):
    sx=(-1,1)[(i+phase)%2]
    sy=(-1,1)[(i//2+phase//2)%2]
    sz=(-1,1)[(i//3+phase//4)%2]
    return sx*x,sy*y,sz*z


def _joint_tip(physical,i,phase,rng,wrist):
    model=admits(physical)
    S,U,V=map(float,model.half_ranges)
    a,b,c=map(float,model.lengths)
    side=(-1,1)[i%2]
    elbow=(-1,1)[(i//2+phase)%2]
    stop_sign=(-1,1)[(i//2+phase//2)%2]
    q=[stop_sign*rng.uniform(1.,8.), stop_sign*rng.uniform(18.,95.),
       elbow*rng.uniform(133.,155.), stop_sign*rng.uniform(10.,75.),
       elbow*rng.uniform(10.,60.),0.]
    shift=side*10**-rng.choice((4,5,6))
    if not wrist:
        index=1 if i<2 else 2
        contact=(stop_sign*S if i<2 else elbow*(120 if i<4 else 175))
        name="shoulder" if i<2 else "elbow"
        replacement=None
    else:
        index=3 if i<4 else 4
        selected=U if index==3 else V
        replacement=None
        if selected==180:
            replacement=f"J{index+1} covers a turn"
            index=4 if index==3 else 3
            selected=V if index==4 else U
        if selected==180:
            index=2
            selected=120
            if replacement:
                replacement+=" and the other wrist axis covers a turn; used the assembly elbow band"
        name={2:"assembly-elbow",3:"wrist-swivel",4:"wrist-bend"}[index]
        contact=stop_sign*selected
    q[index]=contact+shift
    points,_=solve_chain((a,b,c),q)
    return tuple(points[-1]),name,replacement


def _interior_or_exterior(a,b,c,i,phase,rng):
    high=sqrt(a*a+b*b-a*b)-c
    low=c/sin(13*pi/180)
    x=low+(high-low)*rng.uniform(.25,.55)
    y=(x*sin(13*pi/180)-c)*rng.uniform(.1,.28)
    if i%2:
        # Explicit radial outer controls, with the same XYZ and length convention.
        z=sqrt(max(0.,(high+c*.7)**2-x*x-y*y))
        label="radial-exterior"
    else:
        z=sqrt(max(0.,high*high-x*x-y*y))*rng.uniform(.18,.52)
        label="workspace-interior-probe"
    return _signed(x,y,z,i,phase),label,None


def generate(profiles, excluded, *,seed):
    rng=Random(seed)
    ordered={task_record(row["physical"],(0,0,0))["physical_id"]:canonical(row["physical"])
             for row in profiles}
    if len(ordered)!=108:
        raise ValueError("topology roster must have exactly 108 physical profiles")
    seen=set(excluded)
    answer=[]
    for index,(_,physical) in enumerate(sorted(ordered.items())):
        phase=rng.randrange(8)
        lengths=tuple(float(Q(value)) for value in physical["abc"])
        for stratum in STRATA:
            for sample in range(6):
                for _ in range(8):
                    if stratum==STRATA[0]:
                        raw,feature,replacement=_radial_or_yaw(*lengths,sample,phase,rng)
                    elif stratum in STRATA[1:3]:
                        raw,feature,replacement=_joint_tip(physical,sample,phase,rng,stratum==STRATA[2])
                    else:
                        raw,feature,replacement=_interior_or_exterior(*lengths,sample,phase,rng)
                    tip=rational_tip(raw)
                    task=task_record(physical,tip)
                    if task["task_id"] not in seen:
                        break
                else:
                    raise ValueError("fresh cohort repeated a historical or other fresh task")
                seen.add(task["task_id"])
                answer.append({"profile_ordinal":index,"sample":sample,"stratum":stratum,
                               "feature":feature,"replacement":replacement,
                               "task":task,"tip_octant":["-" if q<0 else "+" if q else "0" for q in vector(tip)]})
    if len(answer)!=2592:
        raise ValueError("wrong fresh challenge denominator")
    return answer
