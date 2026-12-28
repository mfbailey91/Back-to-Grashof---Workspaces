"""Closed form for the 06 simultaneous shoulder exclusion."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval, root, trig


ARM_06 = (Q("19/10"), Q("9/10"), Q("1/5"))
P = Interval.point


def divide(top, bottom):
    if bottom.lo <= 0:
        raise ValueError("positive denominator required")
    return top*Interval(1/bottom.hi,1/bottom.lo)


@lru_cache(maxsize=1)
def constants():
    a,b,c = ARM_06
    cosine,sine = trig(Q(10),True)
    turn = cosine.scale(a)-root(P(b*b)-sine.square().scale(a*a))
    return cosine,sine,turn,turn+P(c)


def nonnegative_root(argument):
    if argument.hi<0:
        raise ValueError("geometric square is negative")
    return root(Interval(max(0,argument.lo),argument.hi))


def original_height(radius2, radius, wrist, mode):
    a,b,c=ARM_06
    cosine,sine,_,_=constants()
    cg=divide(wrist.square()+P(a*a-b*b),wrist.scale(2*a))
    sg=nonnegative_root(P(1)-cg.square())
    sin_delta=sine*cg-cosine*sg
    cos_delta=cosine*cg+sine*sg
    if mode=="lower":
        return radius*sin_delta
    u=divide(P(radius2-c*c)-wrist.square(),wrist.scale(2*c))
    lateral=nonnegative_root(P(1)-u.square()).scale(c)
    if mode=="upper":
        # At s10 the shoulder-angle correction is exactly zero.
        return lateral
    return (wrist+u.scale(c))*sin_delta+lateral*cos_delta


def propose_query(lengths, radius2):
    lengths=tuple(map(Q,lengths))
    if lengths!=ARM_06:
        return {"case":"disjoint-shoulders","height":["0","0"]}
    radius2=Q(radius2)
    a,b,c=lengths
    _,_,turn,transition=constants()
    radius=root(P(radius2))
    if radius.lo>=transition.hi:
        return {"case":"past-transition","height":["0","0"]}
    if radius.hi>=transition.lo:
        return {"case":"transition-contact","height":None}
    low=radius-P(c)
    intercept=P(b*(radius2-c*c)-c*(a*a-b*b))
    left=intercept-low.square().scale(b-c)
    right=intercept-turn.square().scale(b-c)
    if left.hi<=0:
        label,wrist="lower",low
    elif right.lo>=0:
        label,wrist="upper",turn
    elif left.lo>0 and right.hi<0:
        label,wrist="stationary",root(intercept.scale(1/(b-c)))
    else:
        return {"case":"stationary-contact","height":None}
    value=original_height(radius2,radius,wrist,label)
    return {"case":label,"wrist":wrist.json(),"height":value.json(),
            "derivative_low":left.json(),"derivative_high":right.json()}
