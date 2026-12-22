"""Directed inequalities for the sphere-to-elbow and signed-yaw construction."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I
from ..uru_02f._predicate_math import hull, trig
from ..uru_02f3.rays import sqrt_interval, sqrt_value

ZERO=I.point(0)
ONE=I.point(1)


def div(a,b):
    if b.lo<=0:
        raise ValueError("interval denominator must be positive")
    return a*I(1/b.hi,1/b.lo)


def unit(v):
    # Intersect only quantities with an independent unit-vector interpretation.
    return I(max(Q(-1),v.lo),min(Q(1),v.hi))


@lru_cache(maxsize=512)
def cosine_sine(degrees):
    """Preserve named exact rational half-angle values before directed bounds."""
    co,si=trig(degrees,True)
    if degrees%60==0:
        co=I.point((1,Q(1,2),Q(-1,2),-1,Q(-1,2),Q(1,2))[int(degrees/60)%6])
    if (degrees-90)%60==0:
        si=I.point((1,Q(1,2),Q(-1,2),-1,Q(-1,2),Q(1,2))[int((degrees-90)/60)%6])
    return co,si


@dataclass(frozen=True,slots=True)
class Constants:
    lower_radius: I
    upper_radius: I
    sine: I
    cosine: I
    cap: I
    shoulder_cosine: I

    def profile(self,c):
        inner=self.lower_radius+I.point(c)
        outer=self.upper_radius-I.point(c)
        radial=outer-inner
        yaw=outer*self.sine-I.point(c)
        return inner,outer,radial,yaw


@lru_cache(maxsize=1024)
def constants(domain):
    a,b,_=domain.ordered
    low,high=domain.elbow_band
    cos_high=cosine_sine(high)[0]
    cos_low=cosine_sine(low)[0]
    inner=sqrt_interval(I.point(a*a+b*b)+cos_high.scale(2*a*b))
    outer=sqrt_interval(I.point(a*a+b*b)+cos_low.scale(2*a*b))
    cos,sine=cosine_sine(domain.alpha)
    cap=cosine_sine(180-domain.wrist_yaw)[0]*cosine_sine(180-domain.wrist_pitch)[0]
    limit=cosine_sine(domain.shoulder)[0]
    return Constants(inner,outer,sine,cos,cap,limit)


def _cos_offset(s,link,opposite):
    return unit(div(s.square()+I.point(link*link-opposite*opposite),s.scale(2*link)))


def offset_range(link,opposite,near,far):
    """Enclose both endpoints and the sole interior stationary radius."""
    endpoints=[_cos_offset(s,link,opposite) for s in (near,far)]
    stationary=link*link-opposite*opposite
    if stationary>0:
        turning=sqrt_value(stationary)
        if turning.hi>=near.lo and turning.lo<=far.hi:
            # At s=sqrt(stationary), f(s)=s/link. A broad overlap
            # only enlarges the range, so a false contact cannot pass.
            endpoints.append(unit(turning.scale(1/link)))
    return hull(endpoints)


def _cos_sin_add(c0,s0,c1,s1):
    return unit(c0*c1-s0*s1),unit(s0*c1+c0*s1)


def _shoulder(tilt,offset,limit,sheet):
    # Shoulder angles are measured on the circle. On the positive sheet
    # both solutions lie within tilt+gamma_max of the zero lift. On the
    # negative sheet the zero-lift distance is at most tilt+pi-gamma_min.
    extreme=offset.lo if sheet==1 else -offset.hi
    cosine,sine=_cos_sin_add(*tilt,I.point(extreme),sqrt_value(1-extreme*extreme))
    return cosine-limit,sine


def _two_elbows(domain,cst,near,far,tilt,sheet):
    a,b,_=domain.ordered
    shoulder=offset_range(a,b,near,far)
    forearm=offset_range(b,a,near,far)
    shoulder_margin,angle_guard=_shoulder(tilt,shoulder,cst.shoulder_cosine,sheet)
    wrist=cst.cap-I.point(max(abs(forearm.lo),abs(forearm.hi)))
    # tilt<pi/2 and each offset<=pi. Nonnegative sine therefore
    # verifies the angle sum has not passed pi, where cosine reverses.
    shoulder_ok=domain.shoulder==180 or (angle_guard.lo>=0 and shoulder_margin.lo>=0)
    wrist_ok=wrist.lo>=0
    return shoulder,forearm,shoulder_margin,angle_guard,wrist,shoulder_ok,wrist_ok


def _tilt(near_cos,near_sin,spread_sin):
    return _cos_sin_add(near_cos,near_sin,sqrt_interval(ONE-spread_sin.square()),spread_sin)


def tip_bounds(domain,target):
    cst=constants(domain)
    _,_,c=domain.ordered
    x,y,z=target
    r=sqrt_value(x*x+y*y+z*z)
    xy=sqrt_value(x*x+y*y)
    inner,outer,gap,apex=cst.profile(c)
    yaw=cst.sine.scale(abs(x))-cst.cosine.scale(abs(y))-I.point(c)
    low,high=r-inner,outer-r
    proof={"shell_inner":inner.json(),"shell_outer":outer.json(),"radial_gap":gap.json(),
           "profile_yaw_margin":apex.json(),"yaw_margin":yaw.json(),
           "inner_margin":low.json(),"outer_margin":high.json()}
    necessary_excluded={"profile-shell-empty":gap.hi<0,"profile-yaw-empty":apex.hi<0,
                        "yaw-wedge-excluded":yaw.hi<0,
                        "inner-shell-excluded":r.lo>c and low.hi<0,
                        "outer-shell-excluded":high.hi<0}
    necessary_included=yaw.lo>=0 and min(low.lo,high.lo)>=0
    finite=False
    # The geometry guarantees r and xy exceed c on the admitted wedge.
    # A directed root can still overlap c at the fixed working precision.
    if necessary_included and not domain.free_axes and min(r.lo,xy.lo)>c:
        tilt=_tilt(unit(div(xy,r)),unit(div(I.point(abs(z)),r)),unit(div(I.point(c),r)))
        sheet=1 if x>=0 else -1
        gamma,beta,margin,guard,wrist,shoulder_ok,wrist_ok=_two_elbows(
            domain,cst,r-I.point(c),r+I.point(c),tilt,sheet)
        proof.update(sheet=sheet,shoulder_offset_cosine=gamma.json(),forearm_offset_cosine=beta.json(),
                     tilt_cosine=tilt[0].json(),shoulder_cosine_margin=margin.json(),
                     shoulder_angle_sine=guard.json(),wrist_cap_margin=wrist.json(),
                     shoulder_admitted=shoulder_ok,wrist_admitted=wrist_ok)
        finite=shoulder_ok and wrist_ok
    return proof,necessary_excluded,necessary_included,finite


def profile_bounds(domain):
    cst=constants(domain)
    _,_,c=domain.ordered
    inner,outer,radial,yaw=cst.profile(c)
    # H and sin(alpha) are positive here. The threshold product and
    # quotient are monotone in M and sin(alpha), so move the endpoints
    # together instead of charging a dependency penalty.
    m,M,s=cst.lower_radius,cst.upper_radius,cst.sine
    radial_cap=(M-m).scale(Q(1,2))
    yaw_cap=I(M.lo*s.lo/(1+s.lo),M.hi*s.hi/(1+s.hi))
    threshold=I(min(radial_cap.lo,yaw_cap.lo),min(radial_cap.hi,yaw_cap.hi))
    proof={"shell_inner":inner.json(),"shell_outer":outer.json(),"radial_gap":radial.json(),
           "profile_yaw_margin":yaw.json(),"finger_threshold":threshold.json()}
    nonempty=min(radial.lo,yaw.lo)>=0
    complete=domain.free_axes
    if nonempty and not complete and m.lo>0:
        # h>=c/sin(alpha), r<=H, and arcsin(c/r)<=alpha.
        # This gives one uniform elevation+spread bound on either sheet.
        elevation_cos=unit(div(I.point(c),outer*cst.sine)).lo
        tilt=_cos_sin_add(I.point(elevation_cos),sqrt_value(1-elevation_cos**2),
                         cst.cosine,cst.sine)
        sheets={}
        for sign in (1,-1):
            _,_,margin,guard,wrist,shoulder_ok,wrist_ok=_two_elbows(
                domain,cst,m,M,tilt,sign)
            sheets[str(sign)]={"shoulder_margin":margin.json(),"angle_guard":guard.json(),
                               "wrist_cap_margin":wrist.json(),
                               "admitted":tilt[0].lo>0 and shoulder_ok and wrist_ok}
        proof["uniform_sheets"]=sheets
        complete=all(s["admitted"] for s in sheets.values())
    return proof,(radial.hi<0 or yaw.hi<0),nonempty,complete


def find_axial_witness(domain):
    """Choose exact normalized candidates from the directed necessary interval."""
    cst=constants(domain)
    c=domain.ordered[2]
    inner,outer,_,_=cst.profile(c)
    low=max(inner.hi,div(I.point(c),cst.sine).hi)
    high=outer.lo
    if low>high:
        return None
    for fraction in (Q(1,2),Q(1,4),Q(3,4),Q(0),Q(1)):
        radius=low+(high-low)*fraction
        for sign in (1,-1):
            target=(sign*radius,Q(0),Q(0))
            proof,_,_,finite=tip_bounds(domain,target)
            if finite:
                return {"normalized_target":[str(v) for v in target],"proof":proof}
    return None
