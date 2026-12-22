"""Directed checks for the long forearm obstruction and the equal-link yaw wedges."""
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import digest
from .scope import centered

P=I.point
WRIST=((-165,165),)
W5_ELBOW=((-140,-100),(100,140))


def cos(angle):
    return trig(Q(angle),True)[0]


def sin(angle):
    return trig(Q(angle),True)[1]


def _divide(x,y):
    if y.lo<=0:
        raise ValueError("expected positive scalar")
    return x*I(1/y.hi,1/y.lo)


def geometry(q):
    model=centered(q)
    if model is None:
        return None
    a,b,c=model.lengths
    yaw,shoulder,elbow,w4,w5=model.components
    if w4!=WRIST or w5!=WRIST:
        return None
    if P(a/b).hi<sin(15).lo:
        return "long-forearm",model,None
    if ((a,b,c)==(1,1,Q(1,4)) and shoulder==((-170,170),) and elbow==W5_ELBOW
            and len(yaw)==1 and 13<=yaw[0][1]<=15):
        return "W5",model,yaw[0][1]
    return None


@lru_cache(maxsize=4)
def w5_constants():
    c=P(Q(1,4))
    radius=cos(50).scale(2)-c
    hmin=_divide(c,sin(15))
    margins={"inner_shell":hmin-c-cos(70).scale(2),
             "tip_elevation_below_25":hmin-radius*cos(25),
             "wrist_deflection_below_15":hmin*sin(15)-c}
    # At the maximum yaw, r can equal hmin. Deflection can be 15°.
    if not (margins["inner_shell"].lo>0 and margins["tip_elevation_below_25"].lo>0):
        raise ValueError("unsupported equal-link clearance")
    return radius,margins


def w5_state(q,yaw):
    radius,margins=w5_constants()
    c=Q(1,4)
    x,y,z=q.query.exact_target
    margin=sin(yaw).scale(abs(x))-cos(yaw).scale(abs(y))-P(c)
    outer=radius.square()-P(x*x+y*y+z*z)
    if margin.hi<0 or outer.hi<0:
        grade="NO"
    elif margin.lo>=0 and outer.lo>=0:
        grade="YES"
    else:
        return None
    return grade,{"window":"both signed yaw sheets","outer":outer.json(),"yaw":margin.json(),
                  "clearances":{k:v.json() for k,v in margins.items()},
                  "radius":radius.json(),"terminal_inward_critical_sine":_divide(P(c),radius).json(),
                  "equality":"closed stop and shell, interval contact falls back"}


def classify(q):
    scope=geometry(q)
    if scope is None:
        return None
    family,model,yaw=scope
    if family=="long-forearm":
        a,b,_=model.lengths
        grade="NO"
        tip=q.query.exact_target
        proof={"ratio":str(a/b),"strict_clearance":(sin(15)-P(a/b)).json(),
               "wrist":"principal half-turn, alternate bend strictly past 165 degrees",
               "target_direction":"-p" if any(tip) else "+X at zero tip"}
    else:
        result=w5_state(q,yaw)
        if result is None:
            return None
        grade,proof=result
    payload={"schema":"uru.02f5d.family.v1","family":family,"grade":grade,"physical_id":q.identity,
             "profile":model.profile_id,"ordered_lengths":list(map(str,model.lengths)),
             "yaw":str(yaw) if yaw is not None else None,"proof":proof}
    return {**payload,"sha256":digest(payload)}


def verify(q,packet):
    """Reconstruct the exact guards, then compare using half-angle/chord bounds."""
    if packet.get("physical_id")!=q.identity:
        return False
    if packet!=classify(q):
        return False
    if packet["family"]=="long-forearm":
        a,b,c=q.query.exact_lengths
        return c>0 and (P(b*b)*(P(1)-cos(30)).scale(Q(1,2))-P(a*a)).lo>0
    yaw=Q(packet["yaw"])
    x,y,z=q.query.exact_target
    c=Q(1,4)
    half_algebra=P(2)+cos(100).scale(2)
    length=root(half_algebra)-P(c)
    allowed=(P(abs(x))*sin(yaw)-P(abs(y))*cos(yaw)-P(c),
             length.square()-P(x*x+y*y+z*z))
    return any(v.hi<0 for v in allowed) if packet["grade"]=="NO" else all(v.lo>=0 for v in allowed)


def w5_domain(yaw):
    yaw=Q(yaw)
    if not 13<=yaw<=15:
        return None
    r,clearances=w5_constants()
    exclusion=r*sin(yaw)-P(Q(1,4))
    return {"status":"EMPTY" if exclusion.hi<0 else "NONEMPTY" if exclusion.lo>=0 else "OPEN",
            "physical_scope":{"abc":["1","1","1/4"],"yaw":str(yaw),"elbow":[100,140],"shoulder":170,"wrist":165},
            "radius":r.json(),"radius_display":float((r.lo+r.hi)/2),
            "wedge_clearance":exclusion.json(),
            "axial_width":(r-_divide(P(Q(1,4)),sin(yaw))).json(),
            "closed_contact":"sin(yaw)=c/R makes exactly two axial tips, by simultaneous bound equality",
            "guards":{k:v.json() for k,v in clearances.items()}}
