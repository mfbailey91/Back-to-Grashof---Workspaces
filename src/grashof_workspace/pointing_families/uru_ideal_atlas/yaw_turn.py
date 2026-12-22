"""Constant-diagonal yaw turns for the unrestricted pinned URU."""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from .arm import _sincos
from .model import Angles, Lift, Number, Query
from .motion import MotionEvent, Path, axis_path


@dataclass(frozen=True, slots=True)
class YawTurn:
    status: str
    diagonal: float | None
    interval: tuple[float,float] | None
    diagonal2_exact: Fraction | None
    reason: str


def shape(query:Query) -> tuple[Fraction,Fraction,Fraction,Fraction]:
    a,b,c=query.exact_lengths
    return abs(a-b)**2,(a+b)**2,query.z2_exact,c*c-query.r2_exact


def classify_yaw_turn(query:Query, diagonal:Number | None=None) -> YawTurn:
    if not query.reachable:
        return YawTurn("NOT_APPLICABLE",None,None,None,"The pinned point is unreachable.")
    m2,M2,z2,l2=shape(query)
    if l2<0:
        return YawTurn("NO",None,None,None,"The wrist cannot supply the lateral offset at worst yaw.")
    center=z2+l2
    radicand=4*z2*l2
    nominal=min(max(center,m2),M2)
    if (nominal-center)**2>radicand:
        return YawTurn("NO",None,None,None,"At worst yaw the two projected diagonal intervals are disjoint.")
    R2=nominal if diagonal is None else Fraction(str(diagonal))**2
    if diagonal is not None and Fraction(str(diagonal))<0:
        raise ValueError("a diagonal is nonnegative")
    if not m2<=R2<=M2 or (R2-center)**2>radicand:
        raise ValueError("chosen diagonal lies outside the exact worst-yaw intersection")
    length_scale=sum(query.exact_lengths)
    scale2=length_scale**2
    g,ell=math.sqrt(float(z2/scale2)),math.sqrt(float(l2/scale2))
    low=max(math.sqrt(float(m2/scale2)),abs(g-ell))
    high=min(math.sqrt(float(M2/scale2)),g+ell)
    R=math.sqrt(float(R2/scale2))
    return YawTurn("YES",R,(min(low,R),max(high,R)),R2,
                   "One diagonal lies in the worst-yaw interval and stays feasible at every yaw.")


def sign(f:Fraction) -> int:
    return int(f>0)-int(f<0)


def radical_difference_sign(left:Fraction,right_sign:int,right_squared:Fraction) -> int:
    if not right_squared or not right_sign:
        return sign(left)
    if not left or sign(left)!=right_sign:
        return -right_sign
    return sign(left)*(sign(left*left-right_squared))


def yaw_path(query: Query, diagonal:Number | None=None, *, elbow_sign:int=1) -> Path | None:
    if elbow_sign not in {-1,1}:
        raise ValueError("elbow branch is +1 or -1")
    planned=classify_yaw_turn(query,diagonal)
    if planned.status!="YES":
        return None
    R2=planned.diagonal2_exact
    R=planned.diagonal
    assert R2 is not None and R is not None
    a_ex,b_ex,c_ex=query.exact_lengths
    L2=sum(query.exact_lengths)**2
    center=(R2+query.rho2_exact-c_ex**2)/2
    min_rad=R2*query.z2_exact-center**2
    if min_rad<0:
        raise ValueError("diagonal violates worst-yaw enclosure")
    gamma_cos=(R2-a_ex**2-b_ex**2)/(2*a_ex*b_ex)
    gamma_sin2=1-gamma_cos**2
    gamma=elbow_sign*math.atan2(math.sqrt(float(gamma_sin2)),float(gamma_cos))
    gamma_sin=elbow_sign*math.sqrt(float(gamma_sin2))
    proximal_phase=math.atan2(query.b*gamma_sin,query.a+query.b*float(gamma_cos))
    zzero=not query.z2_exact
    if not query.r2_exact:
        G=complex(0.,-query.z)
        if not R2:
            W=0j
            shoulder=0.
        elif zzero:
            W=complex(R,0.)
            shoulder=-proximal_phase
        else:
            # The selected circle intersection keeps the certified R and
            # signed elbow even when every axial yaw is feasible.
            W=complex(float(center/L2),math.sqrt(float(min_rad/L2**2)))*G/abs(G)**2
            shoulder=math.atan2(W.imag,W.real)-proximal_phase
        s1,c1=_sincos(shoulder+gamma)
        terminal=(G-W)*complex(c1,-s1)
        wrist_yaw=math.pi if terminal.real<0. else 0.
        wrist_pitch=math.atan2(terminal.imag,abs(terminal.real))
        free=(1,2) if not R2 else (1,)
        start=Lift((query.theta or 0.,shoulder,gamma,wrist_yaw,wrist_pitch),
                   "axial-yaw","selected-diagonal",free)
        return axis_path(query,start,1)
    if R2==0:
        aligned_sign=(0,0) if zzero else (-1,-1) if query.z>0 else (1,1)
    else:
        left=(center-R2)*(b_ex+a_ex*gamma_cos)
        right_squared=a_ex**2*gamma_sin2*(R2*query.rho2_exact-center**2)
        aligned_sign=(
            radical_difference_sign(left,elbow_sign,right_squared),
            radical_difference_sign(left,-elbow_sign if zzero else elbow_sign,right_squared),
        )
    q4_winding=((aligned_sign[1] or 1)-(aligned_sign[0] or 1))//2
    theta=query.theta or 0.
    base=math.pi/2
    rad0=float(min_rad/L2**2)
    C=float(center/L2)
    # The positive-root branch only coalesces at H=0. A fold is a chart
    # event; the physical rank at this event is not assumed.
    event_cuts:list[float]=[]
    events:list[MotionEvent]=[]
    holds:list[tuple[float,float,float,int]]=[]
    offset=0.
    for aligned,idx,direction in ((math.pi,1,1),(math.tau,0,-1)):
        if aligned_sign[idx]==0:
            t=aligned-base+offset
            holds.append((t,t+1.,aligned,direction))
            event_cuts.extend((t,t+1.))
            events.append(MotionEvent(t,"dwell","Wrist pole. Yaw is fixed while wrist yaw connects its two limits.",
                                      (4,),t+1.))
            offset+=1.
    # Near transverse yaw the ground changes from z-dominated to
    # horizontal-dominated on the scale |z|/r. Include that scale before
    # adaptive replay, even when the radicand stays strictly positive.
    if not zzero and R2:
        width=abs(query.z)/query.r
        for folded in (base,base+math.pi,base+math.tau):
            t=folded-base+sum(right-left for left,right,aligned,_ in holds if aligned<folded)
            if not min_rad:
                event_cuts.append(t)
                events.append(MotionEvent(t,"chart_contact","Projected shoulder circle intersections coincide."))
            for side in (-1,1):
                for multiplier in (.25,.5,1.,2.,4.,8.):
                    distance=multiplier*width
                    anchor_parameter=t+side*distance
                    if distance<math.pi/4 and 0<anchor_parameter<math.tau+offset:
                        event_cuts.append(anchor_parameter)
    events.sort(key=lambda event:event.parameter)

    def point(u:float, pole_yaw:float|None=None) -> Angles:
        sine,cosine=_sincos(u)
        H,J=query.r*cosine,-query.r*sine
        G=complex(H,-query.z)
        if not R2:
            W=0j
            shoulder=-math.pi/2
        elif zzero:
            W=complex(0.,R)
            shoulder=math.pi/2-proximal_phase
        else:
            g2=H*H+query.z*query.z
            disc=math.sqrt(rad0+(R*H)**2)
            W=complex(C,disc)*G/g2
            shoulder=math.atan2(W.imag,W.real)-proximal_phase
        s1,c1=_sincos(shoulder+gamma)
        term=(G-W)*complex(c1,-s1)
        if pole_yaw is not None:
            return theta+u,shoulder,gamma,pole_yaw,math.copysign(math.pi/2,term.imag)
        X=term.real
        if not sine:
            expected=aligned_sign[int(cosine<0)]
            if expected:
                X=math.copysign(abs(X),expected)
        return theta+u,shoulder,gamma,math.atan2(J,X),math.atan2(term.imag,math.hypot(X,J))

    def at(parameter:float) -> Angles:
        delay=0.
        for start,end,aligned,orientation in holds:
            if start<=parameter<=end:
                return point(aligned,orientation*math.pi*(parameter-start-.5))
            if parameter>end:
                delay+=end-start
        return point(base+parameter-delay)

    return Path(1,at,(1,0,0,q4_winding,0),"C-yaw-diagonal",
                dwell=bool(holds),parameter_end=math.tau+offset,
                breakpoints=tuple(sorted(set(event_cuts))),events=tuple(events))
