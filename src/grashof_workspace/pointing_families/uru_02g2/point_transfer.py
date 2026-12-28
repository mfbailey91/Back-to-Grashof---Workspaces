"""Transfer a same-tip auxiliary disk after excluding the removed shoulder arc."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f5f.scope import canonical, vector
from ..uru_02f5g import disk_cover
from ..uru_02f5g.scope import admits
from ..uru_02g1.points import seal, stops_include
from ..uru_02g1.transfer import BUDGET, DEPTH

from .point_binding import task_record
from .point_evidence import verify_disk

SCHEMA = "uru.02g2.asymmetric-tangent-cone.v1"


def _auxiliary(target):
    """Bind both exact auxiliary models and the only removed shoulder arc."""
    try:
        raw = target["stops_deg"][1]
        lo, hi = map(Q, raw)
        narrower, wider = sorted((-lo, hi))
        if not 160 <= narrower < wider <= 180:
            return None
        side = 1 if hi < -lo else -1
        models = []
        for width in (narrower, wider):
            stops = list(target["stops_deg"])
            stops[1] = [str(-width), str(width)]
            models.append(admits({**target,"stops_deg":stops}))
        if not stops_include(target, models[0].physical) or not stops_include(models[1].physical,target):
            return None
        return models, (side, narrower, wider)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return None


def tangent_margin(model, tip, arc):
    side, _, wide = arc
    a,b,c=model.lengths
    x,y,z=tip
    z *= side
    r2=x*x+y*y+z*z
    if not a>b>0 or z<=c or r2<=c*c:
        return None
    # The wrist lies in the cone with axis p and half-angle asin(c/|p|).
    lower = (root(I.point(r2-c*c)).scale(z)-root(I.point(x*x+y*y)).scale(c)).scale(1/r2)
    if lower.lo<=0 or lower.hi>1:
        return None
    cosine,sine=trig(180-wide,True)
    arc_limit=cosine.scale(b/a)-root(I.point(1-(b/a)**2))*sine
    return {"wrist_sine":lower.json(),"shoulder_threshold":arc_limit.json(),
            "strict_margin_lower":str(lower.lo-arc_limit.hi)}


def independent_arc(model, tip, arc):
    """Read the cone boundary through spherical angle addition."""
    side, narrow, wide=arc
    a,b,c=model.lengths
    h2=tip[0]**2+tip[1]**2
    z=side*tip[2]
    r2=h2+z*z
    if not (160<=narrow<wide<=180 and a>b>0 and z>c and r2>c*c):
        return False
    r=root(I.point(r2))
    inverse = I(1/r.hi, 1/r.lo)
    sh=I.point(z)*inverse
    ch=root(I.point(h2))*inverse
    sa=I.point(c)*inverse
    ca=root(I.point(r2-c*c))*inverse
    lo=(sh*ca-ch*sa).lo
    if not 0<lo<=1:
        return False
    ce,se=trig(180-wide,True)
    if lo>=ce.hi:
        # theta and asin(b/a) are acute. theta + eta is at least a right angle.
        return True
    cosine_lower=root(I.point(1-lo*lo)).lo
    return lo*ce.lo+cosine_lower*se.lo>b/a


def _record(physical, tip):
    location=vector(tip)
    subject=task_record(physical,location)
    prepared=_auxiliary(subject["physical"])
    return subject,location,prepared


def _attempt(model, tip, relation, bound, disk):
    return {"auxiliary":model.identity,"relation":relation,"bound":bound,"disk":disk}


def produce(physical, tip):
    subject,tip,prepared=_record(physical,tip)
    attempts=[]
    if prepared is not None:
        (inside,outside),arc=prepared
        subset=disk_cover.propose(inside,tip,budget=BUDGET,max_depth=DEPTH)
        attempts.append(_attempt(inside,tip,"closed-subset",None,subset))
        if subset["grade"]!="YES":
            bound=tangent_margin(outside,tip,arc)
            allowed=bound is not None and Q(bound["strict_margin_lower"])>0
            witness=disk_cover.propose(outside,tip,budget=BUDGET,max_depth=DEPTH) if allowed else None
            attempts.append(_attempt(outside,tip,"tangent-cone-added-arc-exclusion",bound,witness))
    grade="YES" if attempts and (attempts[-1]["disk"] or {}).get("grade")=="YES" else "OPEN"
    body={"schema":SCHEMA,"task":subject,"grade":grade,"attempts":attempts,
          "scope":"supported-one-sided-shoulder" if prepared is not None else "unsupported-shoulder-scope"}
    return seal(body)


def verify(physical, tip, packet):
    try:
        subject,tip,prepared=_record(physical,tip)
        if (set(packet)!={"schema","task","grade","attempts","scope","sha256"} or packet["schema"]!=SCHEMA
                or packet["task"]!=subject or packet!=seal({k:v for k,v in packet.items() if k!="sha256"})):
            return False
        attempts=packet["attempts"]
        if prepared is None:
            return packet["scope"]=="unsupported-shoulder-scope" and packet["grade"]=="OPEN" and attempts==[]
        if packet["scope"]!="supported-one-sided-shoulder" or len(attempts) not in (1,2):
            return False
        (inside,outside),arc=prepared
        initial=attempts[0]["disk"]
        if (attempts[0]!=_attempt(inside,tip,"closed-subset",None,initial)
                or not verify_disk(inside,tip,initial,budget=BUDGET,depth=DEPTH)):
            return False
        if initial["grade"]=="YES":
            return len(attempts)==1 and packet["grade"]=="YES"
        if len(attempts)!=2:
            return False
        final=attempts[1]["disk"]
        bound=tangent_margin(outside,tip,arc)
        if attempts[1]!=_attempt(outside,tip,"tangent-cone-added-arc-exclusion",bound,final):
            return False
        if bound is None or Q(bound["strict_margin_lower"])<=0:
            return final is None and packet["grade"]=="OPEN"
        return (final is not None and independent_arc(outside,tip,arc)
                and verify_disk(outside,tip,final,budget=BUDGET,depth=DEPTH)
                and final["grade"]==packet["grade"])
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
