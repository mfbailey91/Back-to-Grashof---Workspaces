"""Projected mixed obstruction with unequal closed wrist ranges."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I,root,trig
from .domain import dimensions,floor,ratio


P=I.point


def margins(model,t,backward):
    """The planar edge is strict when both actual wrist inequalities hold."""
    t,backward=Q(t),Q(backward)
    _,u,v=model.half_ranges
    _,s4=trig(180-u,True)
    _,s5=trig(180-v,True)
    lateral2=1-t*t-backward*backward
    if lateral2<0:
        raise ValueError("projected coordinates are outside the direction sphere")
    return (P(backward),s5.square()-P(t*t),s4.square().scale(1-t*t)-P(lateral2))


def strict_patch(model,t,backward):
    bounds=margins(model,t,backward)
    if any(bound.hi<=0 for bound in bounds):
        return "OUTSIDE"
    return "INSIDE" if all(bound.lo>0 for bound in bounds) else "OPEN"


def contact_edges(model):
    _,u,v=model.half_ranges
    C4,_=trig(180-u,True)
    C5,T5=trig(180-v,True)
    # These are closure intervals for a nonempty strict patch. At a full
    # wrist turn the original inverse parametrization decides availability.
    if 180 in (u,v):
        return None
    return {"normal": [str(-T5.hi),str(T5.hi)],
            "bend_backward_min":(C4*C5).json(),"bend_backward_max":C5.json()}


def guard(model):
    a,b,c=model.lengths
    S,W4,W5=model.half_ranges
    if 180 in (W4,W5):
        return {"status":"empty-strict-patch"}
    m,M,_,_,h0=dimensions(model.lengths)
    s_lo=max(m.lo,h0.lo-c,floor(model).lo)
    s_hi=M.hi
    cs,sn=trig(Q(175),True)
    _,T=trig(180-W5,True)
    C4,_=trig(180-W4,True)
    radical=(b-c)*sn.lo-c*T.hi
    derivative=P(1)-(P(1)+T*ratio(-cs,sn)).scale(c/b)
    b_angle=trig(Q(66),True)[1]-P(b/a)
    result={"original_root_monotonic_margin":derivative.json(),"positive_inverse_branch_margin":str(radical),
            "acute_gamma_guard":b_angle.json(),"wrist_interval":[str(s_lo),str(s_hi)],
            "both_bend_edges":contact_edges(model)}
    first=(None if derivative.lo>0 else "root-monotonicity") or (
          None if radical>0 else "radical-branch") or (
          None if b_angle.lo>0 and 66+(180-S)+13<90 else "meridional-forward-projection")
    return {"status":"analytic-edge-guards" if first is None else "OPEN",
            "first_failed_guard":first,**result}
