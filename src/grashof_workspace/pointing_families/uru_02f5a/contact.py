from __future__ import annotations

"""Deterministic vertical-meridian proposals with all-inverse exclusions."""

from cmath import exp
from fractions import Fraction
from math import acos, atan2, cos, hypot, pi, radians, sin, tau
from sys import float_info

from ..uru_02f._predicate_math import PI_HI
from ..uru_02f.request import digest, encoded
from ..uru_02f1.strict_math import ExactStops, named_member
from ..uru_02f3.directions import heading, patch_conditions, verify_heading
from ..uru_02f3.rays import SCHEMA as SIGNED_SQUARES, parse_ray


SCHEMA = "uru.02f5a.meridian-exclusion.v1"
POLICY = {
    "version": "02F5A.1",
    "meridian": "signed-horizontal-bearing",
    "proposals": "one-interior-midpoint-per-cyclic-gap",
    "event_cap": 128,
    "coincident_radians": 2**-38,
    "rational_grid": 2**30,
}
_EPS = 128 * float_info.epsilon


def _root_angles(v, k):
    """Solve Re(conj(v) u) = k numerically for proposals, including tangencies."""
    radius = abs(v)
    tolerance = _EPS * max(radius, abs(k), 1)
    if radius <= tolerance:
        return ("coincident-equation" if abs(k) <= tolerance else "zero-coefficient", ())
    if abs(k) > radius + tolerance:
        return "outside-unit-circle", ()
    center = atan2(v.imag, v.real)
    if abs(radius - abs(k)) <= tolerance:
        return "tangent", ((center+(pi if k < 0 else 0)) % tau,)
    delta = acos(max(-1, min(1,k/radius)))
    return "two-roots", ((center-delta) % tau, (center+delta) % tau)


def _components(domain, degrees):
    if domain is None:
        return ()
    turn = 360 if degrees else 2*PI_HI
    return tuple(endpoint for lo,hi in domain if hi-lo < turn for endpoint in sorted({lo,hi}))


def _angle(value, degrees):
    return radians(float(value % 360)) if degrees else float(value) % tau


def _world_ray(horizontal_target, bearing, angle):
    x,y = horizontal_target
    scale = POLICY["rational_grid"]
    radial,vertical = round(scale*cos(angle)), round(-scale*sin(angle))
    norm = radial*radial + vertical*vertical
    # Keep the azimuth exact: the two horizontal components share one
    # rational squared factor, even for a rotated fractional target.
    horizontal = x*x+y*y
    fraction = Fraction(bearing*radial*abs(radial),norm)/horizontal
    raw = [fraction*x*abs(x),fraction*y*abs(y),Fraction(vertical*abs(vertical),norm)]
    return parse_ray({"schema":SIGNED_SQUARES,"squares":list(map(str,raw))})[0]


def _distinct_cyclic(roots):
    groups = []
    for angle,source in sorted(roots):
        if not groups or angle-groups[-1][0] > POLICY["coincident_radians"]:
            groups.append((angle, [source]))
        else:
            groups[-1][1].append(source)
    if len(groups)>1 and groups[0][0]+tau-groups[-1][0]<=POLICY["coincident_radians"]:
        _, sources = groups.pop()
        groups[0][1].extend(sources)
    return groups


def proposals(q):
    """Build contact equations from dimensions and calibrated stop endpoints only."""
    exact = q.query.exact_lengths
    if any(length<=0 for length in exact):
        return None
    scale=sum(exact)
    a,b,c=map(float,(v/scale for v in exact))
    target=tuple(v/scale for v in q.query.exact_target)
    # Far outside the length bound, the previous exact solver can decide
    # without converting an arbitrarily large authored target to binary64.
    if max(map(abs,target))>2:
        return None
    x,y,z=map(float,target)
    horizontal=hypot(x,y)
    if horizontal<=_EPS or c<=_EPS or min(a,b)<=_EPS:
        return None
    bearing = 1 if x>0 or (x==0 and y>0) else -1
    stops=ExactStops.read(q)
    domains,degrees=stops.source,stops.angle_degrees
    shoulders,elbows,pitches=(_components(domains[j],degrees) for j in (1,2,4))
    # Keep each authored endpoint and its provenance even when different lifts
    # produce a coincident event. The verifier checks all exact inverse lifts.
    # Finite stop components can vary independently, so cap this proposal path
    # and let profiles with unusually large inventories use the original solver.
    if 2*(len(shoulders)+len(elbows)+2*len(pitches)+6)+5 > POLICY["event_cap"]:
        return None
    equations=[]
    roots=[]
    skipped=[]
    def equation(kind, yaw_sign, endpoint, form, v, k):
        result, angles = _root_angles(v,k)
        world = [((pi-angle) if yaw_sign==-1 else angle)%tau for angle in angles]
        index=len(equations)
        equations.append({"joint":kind,"yaw_sheet":yaw_sign,"endpoint":endpoint,
                          "wrist_yaw_degrees":form,"outcome":result,"roots":world})
        roots.extend((angle,index) for angle in world)
    # The world bearing h stays fixed. The wrist bearing can flip when its
    # horizontal projection crosses zero, so enumerate each yaw representation.
    equation("yaw-axis",0,None,None,1+0j,bearing*horizontal/c)
    horizontal_target=target[:2]
    for yaw_sign in (1,-1):
        target=complex(yaw_sign*bearing*horizontal,-z)
        for endpoint in shoulders:
            v=target-a*exp(1j*_angle(endpoint,degrees))
            equation("shoulder",yaw_sign,str(endpoint),None,v,(abs(v)**2+c*c-b*b)/(2*c))
        folds=(0,180) if degrees else (0,pi)
        for endpoint in (*elbows,*folds):
            elbow=_angle(endpoint,degrees)
            d2=a*a+b*b+2*a*b*cos(elbow)
            equation("elbow",yaw_sign,str(endpoint),None,target,(abs(target)**2+c*c-d2)/(2*c))
        # At a regular meridian heading the horizontal tool projection in the
        # local wrist basis has yaw 0 or 180 degrees. Both planar forms have
        # distinct orientations for the same physical pitch endpoint.
        for form in (0,180):
            if named_member(form,domains[3],degrees) is False:
                skipped.append({"joint":"wrist-pitch","yaw_sheet":yaw_sign,
                                "wrist_yaw_degrees":form,"reason":"wrist-yaw-form-excluded"})
                continue
            for endpoint in pitches:
                pitch=_angle(endpoint,degrees)
                pitch=pitch if form==0 else pi-pitch
                link=c+b*exp(-1j*pitch)
                equation("wrist-pitch",yaw_sign,str(endpoint),form,
                         target*link.conjugate(),(abs(target)**2+abs(link)**2-a*a)/2)
        # Poles are physically possible for free wrist yaw. Their surrounding
        # gaps must remain separate even when just one planar form is legal.
        for pole in (-pi/2,pi/2):
            link=c+b*exp(-1j*pole)
            equation("wrist-pole",yaw_sign,str(round(pole*180/pi)),None,
                     target*link.conjugate(),(abs(target)**2+abs(link)**2-a*a)/2)
    for angle in (0,pi/2,pi,3*pi/2):
        equation_index=len(equations)
        equations.append({"joint":"meridian-axis","yaw_sheet":None,"endpoint":None,
                          "wrist_yaw_degrees":None,"outcome":"axis-split","roots":[angle]})
        roots.append((angle,equation_index))
    groups=_distinct_cyclic(roots)
    gaps=[]
    seen=set()
    for index,(start, before) in enumerate(groups):
        end,after=groups[(index+1)%len(groups)]
        if end<=start:
            end+=tau
        if end-start<=4/POLICY["rational_grid"]:
            skipped.append({"reason":"gap-below-proposal-resolution","from":start,"to":end})
            continue
        spec=_world_ray(horizontal_target,bearing,(start+end)/2)
        key=encoded(spec)
        if key in seen:
            continue
        seen.add(key)
        gaps.append({"from":start,"to":end,"from_events":before,"to_events":after,"ray":spec})
    return {"equations":equations,"gaps":gaps,"skipped":skipped}


def find(q):
    """Return the first proposed ray with a verified strict all-branch exclusion."""
    trace=proposals(q)
    if trace is None:
        return None
    for index, candidate in enumerate(trace["gaps"]):
        ray,bounds,shown=parse_ray(candidate["ray"])
        # Avoid realizing legal poses during a no-heading search. This is the
        # directed branch checker used by heading(), including singular cases.
        if patch_conditions(q,bounds)["kind"]!="EXCLUDED":
            continue
        checked=heading(q,ray)
        if checked["strict_status"]!="NO" or not verify_heading(q,ray,checked):
            raise ValueError("meridian exclusion did not reopen")
        packet={"schema":SCHEMA,"status":"NO","strict_status":"NO","physical_id":q.identity,
                "policy":dict(POLICY),"trace":trace,"candidate":index,"missing_ray":ray,
                "missing_direction":list(shown),"heading":checked}
        return {**packet,"sha256":digest(packet)}
    return None


def verify(q, packet):
    """Reopen the exact exclusion without running the discovery classifier.

    Reconstruct the numerical contact schedule only to bind proposal
    provenance. The independent inverse reader checks all analytic
    inequalities and branches for the exact selected ray.
    """
    try:
        trace=proposals(q)
        if trace is None:
            return False
        index=packet["candidate"]
        if type(index) is not int or not 0<=index<len(trace["gaps"]):
            return False
        ray,_,shown=parse_ray(trace["gaps"][index]["ray"])
        checked=packet["heading"]
        if checked["strict_status"]!="NO" or not verify_heading(q,ray,checked):
            return False
        body={"schema":SCHEMA,"status":"NO","strict_status":"NO","physical_id":q.identity,
              "policy":POLICY,"trace":trace,"candidate":index,"missing_ray":ray,
              "missing_direction":list(shown),"heading":checked}
        return encoded(packet)==encoded({**body,"sha256":digest(body)})
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
