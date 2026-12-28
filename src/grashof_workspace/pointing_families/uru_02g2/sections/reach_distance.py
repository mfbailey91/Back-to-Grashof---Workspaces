"""Independent distance lower envelope for the admitted Typical90 reach task."""
from dataclasses import dataclass
from fractions import Fraction as Q

from ...uru_02f._predicate_math import Interval as I, trig
from ...uru_02f5e import typical_verify
from ...uru_02f5e.registry import physical_id
from .events import P,clipped_root
from .wire import dot,subtract,vector

SIN10,COS10=trig(Q(10),True)[1],trig(Q(10),True)[0]
YES,NO,OPEN="YES","NO","OPEN"


def positive(value):
    return I(max(0,value.lo),max(0,value.hi))


def nonnegative(value):
    return YES if value.lo>=0 else NO if value.hi<0 else OPEN


def abs_i(value):
    return I(max(0,value.lo,-value.hi),max(abs(value.lo),abs(value.hi)))


@dataclass(frozen=True,slots=True)
class ReachChart:
    physical_id: str
    lengths: tuple
    floor: I
    join_h: I
    join_z: I


def admit(profile):
    scope=typical_verify.good_scope(profile)
    if scope is None:
        raise ValueError("reach chart is outside the calibrated Typical90 physical scope")
    abc,_=scope
    a,b,c=abc
    fold=clipped_root(P(2))
    floor=clipped_root(P(a*a+b*b)-fold.scale(a*b))
    join_h=fold.scale(b/2)
    return ReachChart(physical_id(profile),abc,floor,join_h,P(a)-join_h)


def distance(chart,p):
    a,b,c=chart.lengths
    x,y,z=vector(p)
    t=abs(z)
    h2=P(x*x+y*y)
    r2=h2+P(t*t)
    radius=clipped_root(r2)
    horizontal=clipped_root(h2)
    cap2=h2+P((t-a)**2)
    cap_radius=clipped_root(cap2)
    max_radius=P(a+b)

    excess=positive(-SIN10.scale(x)-COS10.scale(abs(y)))
    side_radius=clipped_root(positive(r2-excess.square()))
    side_gap=positive(chart.floor-side_radius)+positive(side_radius-max_radius)
    axis_gap=positive(chart.floor-P(t))+positive(P(t)-max_radius)

    cap_guards=(nonnegative(r2-chart.floor.square()),nonnegative(P(b*b)-cap2))
    cap_status=NO if NO in cap_guards else YES if cap_guards==(YES,YES) else OPEN
    rows={
        "yaw-side-and-radial-clip":(YES,excess.square()+side_gap.square()),
        "polar-interior":(cap_status,P(0)),
        "side-cap-join":(YES,(horizontal-chart.join_h).square()+(P(t)-chart.join_z).square()),
        "polar-axis-clip":(YES,h2+axis_gap.square()),
        "inner-arc":(nonnegative(chart.floor.scale(t)-chart.join_z*radius),abs_i(radius-chart.floor).square()),
        "outer-polar-arc":(nonnegative(P(b*(t-a))+chart.join_h*cap_radius),abs_i(cap_radius-P(b)).square()),
    }
    bounds=I(min(v.lo for valid,v in rows.values() if valid!=NO),
             min(v.hi for valid,v in rows.values() if valid==YES))
    return bounds,rows


def evaluate(chart,profile,p):
    if physical_id(profile)!=chart.physical_id:
        raise ValueError("reach query is detached from the six-stop model")
    bounds,features=distance(chart,p)
    c=chart.lengths[-1]
    grade=nonnegative(P(c*c)-bounds)
    return {"physical_id":chart.physical_id,"tip":list(map(str,map(Q,p))),"task":"reach",
            "distance_squared":bounds.json(),"grade":grade,
            "features":{name:{"eligible":valid,"distance_squared":value.json()}
                         for name,(valid,value) in features.items()}}


def cover(chart,origin,finish,*,depth=24,boxes=2048):
    """Certify cells by the 1-Lipschitz distance to the closed wrist region."""
    begin,end=vector(origin),vector(finish)
    direction=subtract(end,begin)
    length=clipped_root(P(dot(direction,direction)))
    c=chart.lengths[-1]
    cells=[]
    stack=[(Q(0),Q(1),0)]
    seen=0
    while stack and seen<boxes:
        lo,hi,level=stack.pop()
        seen+=1
        mid=(lo+hi)/2
        p=tuple(a+mid*b for a,b in zip(begin,direction,strict=True))
        d2,_=distance(chart,p)
        d=clipped_root(d2)
        radius=length.hi*(hi-lo)/2
        low=max(0,d.lo-radius)
        high=d.hi+radius
        result=YES if high<=c else NO if low>c else OPEN
        if result!=OPEN or level>=depth:
            cells.append({"range":[str(lo),str(hi)],"grade":result,
                          "distance_enclosure":[str(low),str(high)],"stop":"bound" if result!=OPEN else "depth"})
        else:
            stack.extend(((mid,hi,level+1),(lo,mid,level+1)))
    cells.extend({"range":[str(lo),str(hi)],"grade":OPEN,"stop":"budget"} for lo,hi,_ in stack)
    cells.sort(key=lambda row:Q(row["range"][0]))
    return {"p0":list(map(str,begin)),"p1":list(map(str,end)),"cells":cells,
            "visited":seen,"depth":depth,"box_budget":boxes}
