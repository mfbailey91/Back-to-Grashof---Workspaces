"""Reopen typed cuts using geometry and a separate meridian calculation."""

from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval, trig
from ..uru_02f5e import typical_verify as verify
from ..uru_02g2 import records, triangles
from ..uru_02g2.sections import typical
from .boundary import (
    base_packet,
    clip_enclosed_interval,
    contact_record,
    one,
    physical_atoms,
    summarize_partition,
)


P = Interval.point


def signed_ball(physical, start, finish):
    """Check the whole line domain by convexity and orthogonal projection."""
    found = verify.good_scope(physical)
    if found is None:
        raise ValueError("unsupported Typical90 physical guard")
    (a, b, c), _ = found
    sine, cosine = trig(80, True)
    if start[2] * finish[2] < 0:
        return None
    if any((sine.scale(-x) - cosine.scale(abs(y))).lo <= 0 for x,y,_ in (start,finish)):
        return None
    length2 = sum((p-q)**2 for p,q in zip(start,finish,strict=True))
    d0 = sum(x*x for x in start)
    d1 = sum(x*x for x in finish)
    t = (length2+d0-d1)/(2*length2)
    shortest = d0 - t*t*length2 if 0 < t < 1 else min(d0,d1)
    folded = verify.constants(a,b,c)[0]
    if shortest < (folded+P(c)).square().hi or max(d0,d1) > (a+b-c)**2:
        return None
    sign = -1 if start[2] < 0 or finish[2] < 0 else 1
    center = (0,0,sign*a)
    d0, d1 = (sum((x-o)**2 for x,o in zip(p,center,strict=True)) for p in (start,finish))
    middle = (length2+d0-d1)/(2*length2)
    height2 = d0-middle*middle*length2
    return sign, middle, ((b-c)**2-height2)/length2


def independent_ball(domain):
    sign, center, radius2 = domain
    body = {"method": "rear-quadratic", "sign": sign, "intervals": [], "contacts": [], "unresolved": []}
    if radius2 < 0:
        return body
    if radius2 == 0:
        if 0 <= center <= 1:
            body["contacts"].append(contact_record(one(center), ("rear-cap",)))
        return body
    r = verify.i_sqrt(P(radius2))
    return clip_enclosed_interval(body, (P(center)-r).json(), (P(center)+r).json())


def meridian_band(physical, start, finish):
    """Enclose every point of a short event bracket by the meridian formula."""
    (a,b,c), _ = verify.good_scope(physical)
    x, y, z = (Interval(min(u,v),max(u,v)) for u,v in zip(start, finish, strict=True))
    ay, az = verify.ibs(y), verify.ibs(z)
    h2 = x.square()+ay.square()
    r2 = h2+az.square()
    m, _, _, _, sine, cosine = verify.constants(a,b,c)
    inner = (m+P(c)).square()
    if r2.lo > (a+b-c)**2 or r2.hi < inner.lo:
        return "NO"
    radial = r2.hi <= (a+b-c)**2 and r2.lo >= inner.hi
    omitted = -x*sine-ay*cosine
    if omitted.lo > 0:
        projected = verify.i_sqrt(h2)
        distance2 = P(0)
    elif omitted.hi <= 0:
        projected = verify.positive(-x*cosine+ay*sine)
        distance2 = verify.positive(h2-projected.square())
    else:
        return "OPEN"
    if projected.hi == 0 or distance2.lo >= c*c:
        return "YES" if radial else "OPEN"
    residual = P(b)-verify.i_sqrt(projected.square()+(az-P(a)).square())-verify.i_sqrt(P(c*c)-distance2)
    if residual.lo >= 0:
        return "YES" if radial else "OPEN"
    if residual.hi < 0 and projected.lo > 0 and distance2.hi < c*c:
        return "NO"
    return "OPEN"


def validate_anchors(physical, start, finish, body):
    probes = set()
    for item in body["intervals"]:
        lo, hi = (tuple(map(Q,item[name])) for name in ("start","finish"))
        if lo[1] < hi[0]:
            probes.add(((lo[1]+hi[0])/2,"YES"))
        for bracket in (lo,hi):
            if bracket[0] == bracket[1]:
                probes.add((bracket[0],"YES"))
    for item in body["contacts"]:
        lo, hi = map(Q,item["parameter"])
        if lo == hi:
            probes.add((lo,"YES"))
    for t, expected in probes:
        if verify.read_point(physical, triangles.segment_point(start,finish,t))[1] != expected:
            raise ValueError("closed cut contradicts the independent physical point reader")


def compare(advertised, computed):
    for name in advertised:
        if name in {"intervals","contacts"}:
            left, right = advertised[name], computed[name]
            if len(left) != len(right):
                raise ValueError("detached physical stratum roster")
            for old,new in zip(left,right,strict=True):
                if old.keys() != new.keys():
                    raise ValueError("detached physical stratum fields")
                for key,value in old.items():
                    if key in {"start","finish","parameter"}:
                        a,b = map(Q,value)
                        c,d = map(Q,new[key])
                        if list(map(str,(a,b))) != value or not 0 <= a <= b <= 1 or not 0 <= c <= d <= 1:
                            raise ValueError("invalid stratum endpoint enclosure")
                        # Independently bracketed irrational endpoints need
                        # not use the same rational denominator. Containment
                        # of the finer interval proves the advertised bound.
                        if (not a <= c <= d <= b or b-a > Q(1,10**10)
                                or key == "parameter" and a != b):
                            raise ValueError("detached physical stratum enclosure")
                    elif value != new[key]:
                        raise ValueError("detached physical contact semantics")
        elif advertised[name] != computed[name]:
            raise ValueError(f"detached physical cut field: {name}")


def reopen(physical, packet):
    """Check the sealed identity, every stratum, and independent point anchors."""
    body = records.unseal(packet)
    chart = typical.bind(physical)
    if body.get("physical_id") != chart.physical_id:
        raise ValueError("detached physical cut field: physical_id")
    start, finish = (triangles.vector(body[k]) for k in ("start","finish"))
    if len(start) != 3 or len(finish) != 3 or start == finish:
        raise ValueError("invalid physical XYZ segment")
    domain = signed_ball(physical, start, finish)
    if domain is not None:
        result = independent_ball(domain)
    elif chart.shell == "EMPTY":
        result = {"method":"empty-shell", "intervals":[], "contacts":[], "unresolved":[]}
    else:
        partition = typical.edge(chart, start, finish, physical)
        atoms = physical_atoms(start, finish, partition, lambda p,q: meridian_band(physical,p,q))
        result = {"method":"closed-patch-events", **summarize_partition(partition, atoms)}
    expected = base_packet(chart, start, finish, result)
    if body.keys() != expected.keys():
        raise ValueError("detached physical cut packet fields")
    compare(body, expected)
    validate_anchors(physical, start, finish, body)
    return packet
