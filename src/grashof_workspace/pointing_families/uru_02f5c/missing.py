"""Geometry-led proposals. A proposed ray has no force until strict inverse replay."""
from fractions import Fraction as Q
from functools import reduce
from itertools import product
from math import acos, asin, atan2, cos, gcd, hypot, pi, radians, sin, sqrt

from ..uru_02f.request import digest
from ..uru_02f1.request import calibrated_components
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f3.full import verify_full
from ..uru_02f5b.dispatch import Pointwise
from .disk import disk_coordinates
from .disk_geometry import geometry, margins

SCHEMA = "uru.02f5c.missing-direction.v1"
PRECISIONS = (1000, 10000, 1000000, 1000000000)
MAX_EXACT = 32
DISK_REFINEMENT = 9
GENERAL_GRID = (24, 18)
GENERAL_SEEDS = 6
OFFSETS = tuple((a, b) for a, b in product((-1, 0, 1), repeat=2) if a or b)


def objective(values):
    return max(min(parts) for parts in values.values())


def _coordinates(row, column):
    return tuple(map(float, map(Q, row["bounds"][column])))


def box_points(row):
    a, b = _coordinates(row, 0), _coordinates(row, 1)
    am, bm = (a[0] + a[1]) / 2, (b[0] + b[1]) / 2
    points = list(product((a[0], am, a[1]), (b[0], bm, b[1])))
    for x in (a[0], am, a[1]):
        y = sqrt(max(0., 1-x*x))
        points.extend((x, t) for t in (-y, y) if b[0] <= t <= b[1])
    for y in (b[0], bm, b[1]):
        x = sqrt(max(0., 1-y*y))
        points.extend((t, y) for t in (-x, x) if a[0] <= t <= a[1])
    return [(x, y) for x, y in points if x*x + y*y <= 1 + 2e-16]


def disk_proposals(q, packet):
    model = geometry(q)
    if model is None or packet["outcome"] != "INCOMPLETE":
        return []
    values = {}

    def add(a, b):
        v = margins(model, a, b)
        if v is not None:
            values[a, b] = objective(v)

    for row in packet["unresolved"]:
        for a, b in box_points(row):
            add(a, b)
    best = sorted(values, key=lambda p: (values[p], p))[:6]
    for a, b in best:
        step = 1/64
        for _ in range(DISK_REFINEMENT):
            nearby = [(a, b)]
            for da, db in OFFSETS:
                x, y = a + da*step, b + db*step
                scale = max(1., hypot(x, y))
                p = x/scale, y/scale
                add(*p)
                if p in values:
                    nearby.append(p)
            a, b = min(nearby, key=lambda p: (values[p], p))
            step /= 2
    chosen = sorted(values, key=lambda p: (values[p], p))[:12]
    return [(ray, [a, b, sign]) for a, b in chosen if values[a,b] < 0
            for sign in (1, -1) if (ray := disk_coordinates(q, a, b, sign)) is not None]


def primitive(ray, precision):
    components = tuple(round(v*precision) for v in ray)
    scale = reduce(gcd, components, 0)
    return tuple(v//scale for v in components) if scale else None


def _score(components, value):
    if components is None:
        return pi
    return max(min(value + turn*2*pi - lo, hi - value - turn*2*pi)
               for lo, hi in components
               for turn in {round(((lo+hi)/2 - value)/(2*pi)),
                            round(((lo+hi)/2 - value)/(2*pi))-1,
                            round(((lo+hi)/2 - value)/(2*pi))+1})


class GeneralGeometry:
    """Untrusted numerical inverse ranking for literal, asymmetric lifted domains."""
    def __init__(self, q):
        self.a, self.b, self.c = map(float, q.query.exact_lengths)
        self.p = tuple(map(float, q.query.exact_target))
        convert = (lambda value: radians(float(value))) if q.physical_profile.record["units"] == "degrees" else float
        self.stops = tuple(None if joints is None else tuple((convert(row[0]), convert(row[1])) for row in joints)
                           for joints in calibrated_components(q))

    def margin(self, ray):
        dx,dy,dz = ray
        x,y,z = tuple(value-self.c*axis for value,axis in zip(self.p,ray,strict=True))
        h = hypot(x,y)
        rho2 = h*h+z*z
        if min(self.a,self.b) <= 0 or h < 1e-14:
            return 0.
        t = (rho2-self.a*self.a-self.b*self.b)/(2*self.a*self.b)
        if abs(t)>1:
            return 1-abs(t)
        yaw = atan2(y,x)
        best = -10.
        for q1, radial in ((yaw,h),(yaw+pi,-h)):
            first = _score(self.stops[0],q1)
            sx,sy = cos(q1)*dx+sin(q1)*dy, -sin(q1)*dx+cos(q1)*dy
            for q3 in (acos(t),-acos(t)):
                q2 = -atan2(z,radial)-atan2(self.b*sin(q3),self.a+self.b*cos(q3))
                body = min(first,_score(self.stops[1],q2),_score(self.stops[2],q3))
                pitch = q2+q3
                fx, fz = cos(pitch)*sx-sin(pitch)*dz, sin(pitch)*sx+cos(pitch)*dz
                q4,q5 = atan2(sy,fx), -asin(max(-1.,min(1.,fz)))
                if hypot(fx,sy) < 1e-13:
                    best=max(best,min(body,_score(self.stops[4],q5)))
                for wrist1,wrist2 in ((q4,q5),(q4+pi,pi-q5)):
                    best=max(best,min(body,_score(self.stops[3],wrist1),_score(self.stops[4],wrist2)))
        return best


def general_proposals(q):
    model = GeneralGeometry(q)
    n,m = GENERAL_GRID

    def ray(a,b):
        return cos(a)*cos(b),sin(a)*cos(b),sin(b)

    def point(a,b):
        b = min(pi/2, max(-pi/2,b))
        r = ray(a,b)
        return model.margin(r),a,b,r

    candidates = sorted(point(2*pi*i/n,pi*j/m-pi/2) for i in range(n) for j in range(m+1))
    refined = []
    for observation in candidates[:GENERAL_SEEDS]:
        for k in range(9):
            _,a,b,_ = observation
            step = pi/((m//2)*2**k)
            observation = min(observation, *(point(a+u*step,b+v*step) for u,v in OFFSETS))
        refined.append(observation)
    return [row[-1] for row in sorted(refined+candidates[:GENERAL_SEEDS]) if row[0]<0]


def search(q, disk, *, exhaustive_general=False):
    record = {"schema":SCHEMA,"method":"direction-disk-autonomous","physical_id":q.identity,
              "disk":disk["sha256"],"strict_status":"OPEN","ray":None,"proof":None,
              "source":None,"location":None,"failure":"no verified blocked direction",
              "attempts":0,"policy":{"precisions":list(PRECISIONS),"exact_rounds":MAX_EXACT,
                                     "disk_refinement":DISK_REFINEMENT,"general_grid":list(GENERAL_GRID),
                                     "general_seeds":GENERAL_SEEDS}}
    if disk["strict_status"]=="YES":
        record["failure"]="positive disk coverage already available"
        return {**record,"sha256":digest(record)}
    seen=set()

    def try_rays(rays, source):
        for precision in PRECISIONS:
            for ray, location in rays:
                vector=primitive(ray,precision)
                if not vector or vector in seen or record["attempts"]>=MAX_EXACT:
                    continue
                seen.add(vector)
                record["attempts"]+=1
                proof=heading(q,list(vector))
                if proof["strict_status"]=="NO":
                    if not verify_heading(q,list(vector),proof):
                        raise ValueError("independent exact inverse did not verify a proposed exclusion")
                    return {"strict_status":"NO","ray":list(vector),"proof":proof,"source":source,
                            "location":location,"failure":None}
        return None

    answer = try_rays(disk_proposals(q,disk),"disk-geometry")
    if answer is None:
        inherited = Pointwise().calculate_full(q)
        if not verify_full(q,inherited):
            raise ValueError("inherited automatic proof failed")
        if inherited["strict_status"] == "NO":
            ray = inherited["missing_ray"]
            proof = heading(q,ray) if ray is not None else None
            if proof is not None and proof["strict_status"] == "NO" and verify_heading(q,ray,proof):
                answer = {"strict_status":"NO","ray":ray,"proof":proof,"source":"inherited-direction",
                          "location":None,"failure":None}
            else:
                answer = {"strict_status":"NO","ray":None,"proof":inherited,"source":"inherited-obstruction",
                          "location":None,"failure":None}
        elif inherited["strict_status"] == "YES":
            answer = {"strict_status":"YES","ray":None,"proof":inherited,"source":"inherited-positive",
                      "location":None,"failure":None}
        elif exhaustive_general or record["attempts"]<MAX_EXACT:
            answer = try_rays([(r,None) for r in general_proposals(q)],"lifted-inverse-geometry")
    if answer is not None:
        record.update(answer)
    return {**record,"sha256":digest(record)}


def verify(q, disk, packet):
    if (not isinstance(packet,dict) or packet.get("schema")!=SCHEMA or packet["physical_id"]!=q.identity
            or disk["physical_id"]!=q.identity or packet["disk"]!=disk["sha256"]
            or packet.get("sha256")!=digest({k:v for k,v in packet.items() if k!="sha256"})):
        return False
    grade, ray, proof, source = (packet[k] for k in ("strict_status","ray","proof","source"))
    if grade=="OPEN":
        return ray is None and proof is None and source is None
    if disk["strict_status"]=="YES":
        return False
    if source in {"inherited-positive","inherited-obstruction"}:
        return (ray is None and grade==("YES" if source=="inherited-positive" else "NO")
                and proof["strict_status"]==grade and verify_full(q,proof))
    return (grade=="NO" and source in {"disk-geometry","inherited-direction","lifted-inverse-geometry"}
            and ray is not None and proof["strict_status"]=="NO" and verify_heading(q,ray,proof))
