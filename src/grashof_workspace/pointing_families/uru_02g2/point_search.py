"""Locate candidate missing headings from simultaneous near-active stop events.

The parameterization is a numerical locator. Only a strict exact inverse
readback can decide a heading. Contact flags produced here are diagnostic.
"""
from math import acos, asin, atan2, cos, hypot, pi, sin, sqrt

from ..uru_02f.request import digest, encoded
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5c.missing import GeneralGeometry, _score, primitive
from ..uru_02f5f.scope import vector

SCHEMA = "uru.02g2.contact-heading-search.v1"
GRID = tuple(i / 16 for i in range(-16, 17))
SWIVELS = tuple(i / 8 for i in range(-8, 9))
BISECTIONS = 24
MAX_VERIFY = 12


class _Locator:
    def __init__(self, model, tip):
        self.q = model.query(tip)
        self.geometry = GeneralGeometry(self.q)
        self.a, self.b, self.c = map(float, model.lengths)
        self.x, self.y, z = map(float, tip)
        self.z = abs(z)
        self.sign_z = -1 if z < 0 else 1
        self.azimuth = atan2(self.y, self.x)
        self.radius2 = self.x**2 + self.y**2 + z**2
        self.arm2 = self.a**2 + self.b**2
        self.diff2 = self.a**2 - self.b**2
        elbow = self.geometry.stops[2][-1]
        self.limits = tuple(self.arm2 + 2*self.a*self.b*cos(e) for e in elbow[::-1])
        _, swivel, bend = model.half_ranges
        self.swivel_gap, self.bend_gap = ((180-float(w))*pi/180 for w in (swivel, bend))

    def component(self, bend, swivel):
        """Satisfy the fixed tip in the near-reversed forearm coordinates."""
        a,b,c = self.a, self.b, self.c
        xi, psi = bend*self.bend_gap, swivel*self.swivel_gap
        backward, transverse, lateral = cos(xi)*cos(psi), sin(xi), cos(xi)*sin(psi)

        def radial(s2):
            s = sqrt(s2)
            cos_beta = (s2-self.diff2)/(2*b*s)
            transverse_arm = sqrt(max(0., 1-cos_beta*cos_beta))*s
            return s2+c*c+2*c*(-backward*cos_beta*s+transverse*transverse_arm)

        left,right = self.limits
        if not radial(left) <= self.radius2 <= radial(right):
            return None
        for _ in range(44):
            s2 = (left+right)/2
            if radial(s2)<self.radius2:
                left=s2
            else:
                right=s2
        s = sqrt((left+right)/2)
        beta = (s*s-self.diff2)/(2*b*s)
        if abs(beta) >= 1:
            return None
        gamma = sqrt(1-beta*beta)
        radial_heading = -backward*beta+transverse*gamma
        lift_heading = backward*gamma+transverse*beta
        horizontal_projection = s+c*radial_heading
        vertical_projection = c*lift_heading
        length = hypot(horizontal_projection, vertical_projection)
        if self.z >= length:
            return None
        wrist_pitch = asin(self.z/length)-atan2(vertical_projection, horizontal_projection)
        base = self.azimuth-atan2(c*lateral, horizontal_projection*cos(wrist_pitch)
                                 -vertical_projection*sin(wrist_pitch))
        radial_xy = radial_heading*cos(wrist_pitch)-lift_heading*sin(wrist_pitch)
        return (radial_xy*cos(base)-lateral*sin(base), radial_xy*sin(base)+lateral*cos(base),
                self.sign_z*(radial_heading*sin(wrist_pitch)+lift_heading*cos(wrist_pitch)))

    def stop_events(self, ray):
        """Read all numerical inverse representations near active stops."""
        g=self.geometry
        dx,dy,dz=ray
        x,y,z=(p-self.c*d for p,d in zip(g.p,ray,strict=True))
        h=hypot(x,y)
        elbow_cosine=(h*h+z*z-self.arm2)/(2*self.a*self.b)
        if abs(elbow_cosine)>=1 or h<=1e-14:
            return None
        azimuth=atan2(y,x)
        values=[]
        for q1,radial in ((azimuth,h),(azimuth+pi,-h)):
            yaw=_score(g.stops[0],q1)
            lx,ly=cos(q1)*dx+sin(q1)*dy,-sin(q1)*dx+cos(q1)*dy
            for q3 in (acos(elbow_cosine),-acos(elbow_cosine)):
                q2=-atan2(z,radial)-atan2(self.b*sin(q3),self.a+self.b*cos(q3))
                shoulder=_score(g.stops[1],q2)
                elbow=_score(g.stops[2],q3)
                pitch=q2+q3
                fx,fz=cos(pitch)*lx-sin(pitch)*dz,sin(pitch)*lx+cos(pitch)*dz
                if hypot(fx,ly)<=1e-13:
                    return None
                q4,q5=atan2(ly,fx),-asin(max(-1.,min(1.,fz)))
                values.extend((yaw,shoulder,elbow,_score(g.stops[3],q4),_score(g.stops[4],q5),
                               _score(g.stops[3],q4+pi),_score(g.stops[4],pi-q5)))
        return values


def proposals(model, tip):
    """Bracket stop crossings along bounded wrist-angle fibers."""
    locator = _Locator(model, tip)
    points, events = [], []
    for swivel in SWIVELS:
        rays = [locator.component(bend, swivel) for bend in GRID]
        margins = [None if ray is None else locator.stop_events(ray) for ray in rays]
        candidates = set(GRID)
        for i, (left,right) in enumerate(zip(margins[:-1], margins[1:],strict=True)):
            if left is None or right is None:
                continue
            for branch, (gl,gr) in enumerate(zip(left,right,strict=True)):
                if gl==gr==0:
                    continue
                if gl*gr>0:
                    continue
                lo,hi=GRID[i],GRID[i+1]
                g0=gl
                for _ in range(BISECTIONS):
                    t=(lo+hi)/2
                    direction=locator.component(t,swivel)
                    checked=None if direction is None else locator.stop_events(direction)
                    if checked is None:
                        break
                    value=checked[branch]
                    if g0*value<=0:
                        hi=t
                    else:
                        lo,g0=t,value
                events.append({"swivel":swivel,"stop_channel":branch,"bracket":[lo,hi]})
                candidates.update((lo,hi,(lo+hi)/2))
        ordered=sorted(candidates)
        candidates.update((lo+hi)/2 for lo,hi in zip(ordered[:-1],ordered[1:],strict=True))
        for bend in sorted(candidates):
            r=locator.component(bend,swivel)
            if r is not None:
                points.append((locator.geometry.margin(r),bend,swivel,r))
    return sorted(points), events


def find(model, tip):
    tip=vector(tip)
    body = {"schema":SCHEMA,"request":model.key(tip),"physical_id":model.identity,
            "policy":{"bend_grid":len(GRID),"swivel_grid":len(SWIVELS),"bisections":BISECTIONS,"exact_limit":MAX_VERIFY},
            "grade":"OPEN","ray":None,"proof":None,"brackets":[],"attempted":[],"winner":None}
    if tip[0]<0 and model.half_ranges[1]<180 and model.half_ranges[2]<180:
        cases, brackets=proposals(model,tip)
        body["brackets"]=brackets
        q=model.query(tip)
        for margin,bend,swivel,r in cases[:MAX_VERIFY]:
            if margin>=0:
                break
            ray=list(primitive(r,10**11))
            packet=heading(q,ray)
            body["attempted"].append({"ray":ray,"grade":packet["strict_status"]})
            if packet["strict_status"]=="NO" and verify_heading(q,ray,packet):
                body.update(grade="NO",ray=ray,proof=packet,winner={"bend":bend,"swivel":swivel,
                            "numerical_margin_rad":margin})
                break
    return {**body,"sha256":digest(body)}


def verify(model, tip, packet):
    """Reopen the strict exclusion. A failed search needs deterministic replay."""
    try:
        tip=vector(tip)
        if (packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})
                or packet["request"]!=model.key(tip) or packet["physical_id"]!=model.identity
                or packet["schema"]!=SCHEMA):
            return False
        if packet["grade"]=="NO":
            return (packet["proof"]["strict_status"]=="NO"
                    and verify_heading(model.query(tip),packet["ray"],packet["proof"])
                    and encoded(packet)==encoded(find(model,tip)))
        return packet["grade"]=="OPEN" and packet==find(model,tip)
    except (ArithmeticError, AttributeError, IndexError, KeyError, TypeError, ValueError):
        return False
