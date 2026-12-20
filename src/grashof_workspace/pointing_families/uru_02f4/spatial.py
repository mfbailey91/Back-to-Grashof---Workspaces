"""Directed full-pointing workspace rules for the W5 and Wfree families."""
from __future__ import annotations

import json
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache

from ..uru_02f._predicate_math import Interval as I, trig
from ..uru_02f.request import Profile, Request, digest, encoded
from ..uru_02f1.strict_math import ExactStops

SCHEMA = "uru.02f4.spatial.v1"
CUBE_SCHEMA = "uru.02f4.spatial-cube.v1"
TRANSITION_SCHEMA = "uru.02f4.yaw-transitions.v1"
PROFILE_SCHEMA = "uru.02f4.spatial-profile.v1"
ELBOW_W5 = ((-140,-100),(100,140))
ELBOW_FREE = ((80,140),)


@dataclass(frozen=True, slots=True)
class Domain:
    family: str
    alpha: Q
    c: Q
    sine: I
    cosine: I
    lower: I
    upper: I
    lower_squared: I
    upper_squared: I
    wrist_clear: bool
    empty: bool


def _closed_lifts(domain):
    if domain is None:
        return None
    canonical = []
    for low,high in domain:
        shift = ((low+180)//360)*360
        canonical.append((low-shift,high-shift))
    return tuple(sorted(canonical))


@lru_cache(maxsize=128)
def _domain(lengths, profile_body):
    a,b,finger = lengths
    if a<=0 or a!=b or not 0<finger<a:
        return None
    profile = Profile.reopen(json.loads(profile_body))
    source = ExactStops.read(Request.from_profile((1,1,1),(0,0,0),profile))
    if not source.angle_degrees:
        return None
    yaw,shoulder,elbow,wrist_yaw,wrist_pitch = map(_closed_lifts,source.source)
    if yaw is None or len(yaw)!=1:
        return None
    low,alpha = yaw[0]
    if not (low==-alpha and 0<alpha<90):
        return None
    if elbow==ELBOW_W5 and shoulder==((-170,170),) and wrist_yaw==wrist_pitch==((-165,165),):
        family,upper_angle = "W5",50
    elif elbow==ELBOW_FREE and shoulder is wrist_yaw is wrist_pitch is None:
        family,upper_angle = "Wfree",40
    else:
        return None
    c = finger/a
    cosine,sine = trig(alpha,True)
    lower = trig(Q(70),True)[0].scale(2)+I.point(c)
    upper = trig(Q(upper_angle),True)[0].scale(2)-I.point(c)
    # The inherited two-wrist cap argument: a missed direction has
    # d·(-forearm) > cos²15°. The largest cosine to the forearm bisector
    # available to a simultaneous failure is cos50°.
    wrist_clear = family=="Wfree" or trig(Q(15),True)[0].square().lo>=trig(Q(50),True)[0].hi
    empty = upper.hi<lower.lo or (upper*sine).hi<c
    return Domain(family,alpha,c,sine,cosine,lower,upper,lower.square(),upper.square(),wrist_clear,empty)


def prepare(q):
    """Return the checked profile domain, reused for different target points."""
    return _domain(q.query.exact_lengths,encoded(q.physical_profile.record))


def _absolute_coordinates(q, half_width=Q(0)):
    scale = q.query.exact_lengths[0]
    return tuple(I(max(Q(0),abs(t/scale)-half_width),abs(t/scale)+half_width)
                 for t in q.query.exact_target)


def _radial_band(x,y,z):
    return x.square()+y.square()+z.square()


def _wedge(s,x,y):
    return s.sine*x-s.cosine*y


def _shoulder_covers(s,sheet,xy2,z):
    if s.family=="Wfree":
        return True
    # Positive radius: |q2| <= elev(p) + alpha + 70°. Negative radius:
    # half-turn clearance >= 50° - elev(p) - alpha for both elbows.
    allowed_elevation = (100 if sheet==1 else 40)-s.alpha
    if allowed_elevation>=90:
        return True
    if allowed_elevation<0:
        return False
    co,si = trig(allowed_elevation,True)
    return (co.square()*z.square()).hi <= (si.square()*xy2).lo


def _included(s,x,y,z,sheet):
    radial = _radial_band(x,y,z)
    return (_wedge(s,x,y).lo>=s.c
            and s.lower_squared.hi<=radial.lo<=radial.hi<=s.upper_squared.lo
            and _shoulder_covers(s,sheet,x.square()+y.square(),z)
            and s.wrist_clear)


def _classification(s,x,y,z,sheet):
    if s.empty:
        return "profile-radial-yaw-exclusion"
    if (x.square()+y.square()).hi<=s.c*s.c or _wedge(s,x,y).hi<s.c:
        return "projected-wrist-disk-exclusion"
    radial = _radial_band(x,y,z)
    if radial.hi<s.lower_squared.lo:
        return "inner-elbow-shell-exclusion"
    if radial.lo>s.upper_squared.hi:
        return "outer-elbow-shell-exclusion"
    if _included(s,x,y,z,sheet):
        return "closed-wrist-sphere-contained"
    return "directed-contact-or-shoulder-open"


METHODS = {
    "unsupported-profile": ("OPEN","Spatial rule has no checked domain for this physical profile."),
    "profile-radial-yaw-exclusion": ("NO","No target can satisfy the elbow shell and yaw disk together."),
    "projected-wrist-disk-exclusion": ("NO","The projected disk cannot lie in either admitted signed yaw wedge."),
    "inner-elbow-shell-exclusion": ("NO","The near side of the wrist sphere lies inside the admitted elbow shell."),
    "outer-elbow-shell-exclusion": ("NO","The far side of the wrist sphere lies outside the admitted elbow shell."),
    "closed-wrist-sphere-contained": ("YES","Every tool ray has a legal shoulder and at least one admissible elbow and wrist."),
    "directed-contact-or-shoulder-open": ("OPEN","The directed comparison leaves a contact or shoulder construction unresolved."),
}


def _seal(body):
    return {**body,"sha256":digest(body)}


def _sheet(q):
    return 1 if q.query.exact_target[0]>=0 else -1


def _missing_ray(q,method):
    if method in {"inner-elbow-shell-exclusion","outer-elbow-shell-exclusion"}:
        sign = 1 if method=="inner-elbow-shell-exclusion" else -1
        return [str(sign*t) for t in q.query.exact_target]
    return None


def evaluate(q):
    """Classify a static full sphere, leaving unproved domains and contacts open."""
    domain = prepare(q)
    sheet = _sheet(q)
    method = (_classification(domain,*_absolute_coordinates(q),sheet)
              if domain is not None else "unsupported-profile")
    status,reason = METHODS[method]
    proof = None if domain is None else {"family":domain.family,"alpha":str(domain.alpha),
                                         "sheet":sheet if status=="YES" else None}
    return _seal({"schema":SCHEMA,"physical_id":q.identity,"profile_id":q.physical_profile.key,
                  "status":status,"method":method,"reason":reason,
                  "missing_ray":_missing_ray(q,method),"proof":proof})


def _body(packet, fields, schema):
    body = {k:v for k,v in packet.items() if k!="sha256"}
    if set(body)!=fields or body["schema"]!=schema or digest(body)!=packet["sha256"]:
        raise ValueError("invalid spatial proof packet")
    return body


def verify(q,packet):
    """Check the claimed inequality and source profile without rerunning evaluate."""
    try:
        b = _body(packet,{"schema","physical_id","profile_id","status","method","reason","missing_ray","proof"},SCHEMA)
        if (b["physical_id"]!=q.identity or b["profile_id"]!=q.physical_profile.key
                or (b["status"],b["reason"])!=METHODS[b["method"]]
                or b["missing_ray"]!=_missing_ray(q,b["method"])):
            return False
        s = prepare(q)
        if s is None:
            return b["method"]=="unsupported-profile" and b["proof"] is None
        sheet = _sheet(q)
        expected = {"family":s.family,"alpha":str(s.alpha),"sheet":sheet if b["status"]=="YES" else None}
        if encoded(b["proof"])!=encoded(expected):
            return False
        x,y,z = _absolute_coordinates(q)
        method = b["method"]
        if method=="profile-radial-yaw-exclusion":
            return s.empty
        if s.empty or method=="unsupported-profile":
            return False
        yaw_excluded = (x.square()+y.square()).hi<=s.c*s.c or _wedge(s,x,y).hi<s.c
        if method=="projected-wrist-disk-exclusion":
            return yaw_excluded
        if yaw_excluded:
            return False
        radial = _radial_band(x,y,z)
        if method=="inner-elbow-shell-exclusion":
            return radial.hi<s.lower_squared.lo
        if radial.hi<s.lower_squared.lo:
            return False
        if method=="outer-elbow-shell-exclusion":
            return radial.lo>s.upper_squared.hi
        if radial.lo>s.upper_squared.hi:
            return False
        admitted = _included(s,x,y,z,sheet)
        return (method=="closed-wrist-sphere-contained" if admitted else
                method=="directed-contact-or-shoulder-open")
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False


def _complete_domain(s):
    if s.empty or s.family=="Wfree":
        return True
    allowed_elevation = 40-s.alpha
    if allowed_elevation<0 or not s.wrist_clear:
        return False
    # The wedge gives h >= |x| >= c/sin(alpha), and the shell gives
    # r <= H. Bound cos(elevation)=h/r for the negative-sheet shoulder.
    return (s.upper*s.sine*trig(allowed_elevation,True)[0]).hi<=s.c


def _empty_claim(s):
    if s.empty:
        return True
    if s.upper.lo>=s.lower.hi and (s.upper*s.sine).lo>=s.c:
        return False
    return None


def profile_theorem(q):
    """Certify that the two inequalities characterize the entire scoped profile."""
    s = prepare(q)
    if s is None or not _complete_domain(s):
        return None
    return _seal({"schema":PROFILE_SCHEMA,"profile_id":q.physical_profile.key,
                  "geometry":list(map(str,q.query.exact_lengths)),"family":s.family,
                  "empty":_empty_claim(s),"method":"closed-radial-yaw-characterization"})


def verify_profile_theorem(q,packet):
    try:
        b = _body(packet,{"schema","profile_id","geometry","family","empty","method"},PROFILE_SCHEMA)
        s = prepare(q)
        return (s is not None and b["profile_id"]==q.physical_profile.key and b["family"]==s.family
                and b["geometry"]==list(map(str,q.query.exact_lengths)) and b["empty"] is _empty_claim(s)
                and b["method"]=="closed-radial-yaw-characterization" and _complete_domain(s))
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False


def cube(q,half_width):
    """Prove every point in a closed cube, with half-width in model lengths."""
    s = prepare(q)
    h = Q(half_width)
    if s is None or h<=0 or not _included(s,*_absolute_coordinates(q,h/q.query.exact_lengths[0]),_sheet(q)):
        return None
    return _seal({"schema":CUBE_SCHEMA,"center_id":q.identity,"profile_id":q.physical_profile.key,
                  "half_width":str(h),"status":"YES","family":s.family})


def verify_cube(q,packet):
    try:
        b = _body(packet,{"schema","center_id","profile_id","half_width","status","family"},CUBE_SCHEMA)
        s = prepare(q)
        h = Q(b["half_width"])
        return (s is not None and h>0 and str(h)==b["half_width"] and b["status"]=="YES"
                and b["center_id"]==q.identity and b["profile_id"]==q.physical_profile.key and b["family"]==s.family
                and _included(s,*_absolute_coordinates(q,h/q.query.exact_lengths[0]),_sheet(q)))
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False


def _threshold_bracket(radius,c):
    low,high = Q(0),Q(90)
    for _ in range(40):
        mid = (low+high)/2
        projected = radius*trig(mid,True)[1]
        if projected.hi<c:
            low = mid
        elif projected.lo>c:
            high = mid
        else:
            break
    return [str(low),str(high)]


def transitions(q):
    """Isolate the exact W5 quarter-link onset, which is not a rational pin."""
    s = prepare(q)
    if s is None or s.family!="W5" or s.c!=Q(1,4):
        return None
    return _seal({"schema":TRANSITION_SCHEMA,"profile_id":q.physical_profile.key,
                  "onset":{"expression":"asin(c/H)","degrees":_threshold_bracket(s.upper,s.c),
                           "contacts":[["-H",0,0],["H",0,0]],
                           "H":"2*cos(50 degrees)-1/4","status":"YES"},
                  "unit_pin":{"expression":"asin(1/4)","degrees":_threshold_bracket(I.point(1),s.c),
                              "status":"YES"}})


def _check_bracket(raw,radius,c):
    low,high = map(Q,raw)
    return (raw==[str(low),str(high)] and 13<low<high<15 and high-low<Q(1,10**8)
            and (radius*trig(low,True)[1]).hi<c<(radius*trig(high,True)[1]).lo)


def verify_transitions(q,packet):
    try:
        b = _body(packet,{"schema","profile_id","onset","unit_pin"},TRANSITION_SCHEMA)
        s = prepare(q)
        if s is None or s.family!="W5" or s.c!=Q(1,4) or b["profile_id"]!=q.physical_profile.key:
            return False
        if not s.lower.hi<1<s.upper.lo or not s.wrist_clear:
            return False
        # Bracket checks bound alpha below 15°. At either contact the
        # elevation is zero, giving both shoulder lifts at least 35° of
        # half-turn clearance and sufficient wrist clearance.
        onset,pin = b["onset"],b["unit_pin"]
        return (set(onset)=={"expression","degrees","contacts","H","status"}
                and onset["expression"]=="asin(c/H)" and onset["contacts"]==[["-H",0,0],["H",0,0]]
                and onset["H"]=="2*cos(50 degrees)-1/4" and onset["status"]=="YES"
                and _check_bracket(onset["degrees"],s.upper,s.c)
                and set(pin)=={"expression","degrees","status"} and pin["expression"]=="asin(1/4)"
                and pin["status"]=="YES" and _check_bracket(pin["degrees"],I.point(1),s.c))
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
