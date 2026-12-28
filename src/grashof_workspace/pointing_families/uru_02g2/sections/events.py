"""Outward event covers for affine edges and spherical strata."""
from fractions import Fraction as Q
from math import isqrt

from ...uru_02f._predicate_math import Interval as I, root
from ...uru_02g1.typical01 import events as poly
from .wire import dot, subtract, vector

P = I.point
TOLERANCE = Q(1,10**10)
DEPTH = 48
BOXES = 4096


def clipped_root(square):
    if square.hi < 0:
        raise ValueError("square root has a negative upper bound")
    if square.lo == square.hi and square.lo >= 0:
        n, d = isqrt(square.lo.numerator), isqrt(square.lo.denominator)
        value = Q(n,d)
        if value**2 == square.lo:
            return P(value)
    return root(I(max(0,square.lo),square.hi))


def enclosure(coefficients, left=Q(0), right=Q(1), *, width=TOLERANCE, depth=DEPTH, budget=BOXES):
    """Prove absent and unique roots where possible, retain unproved contacts."""
    exact = poly.exact_roots(coefficients)
    if exact=="coincident":
        return [{"kind":"coincident","range":[str(left),str(right)]}], 1
    if exact is not None:
        return [{"kind":"exact","range":[str(x),str(x)],"closed":True,"multiplicity":m}
                for x,m in exact if left<=x<=right], 1
    if left>=right or width<=0 or budget<1 or depth<1:
        raise ValueError("invalid event work policy")
    derivative = poly.derivative(coefficients)
    pending = [(left,right,0)]
    events = []
    seen = 0
    while pending and seen<budget:
        lo, hi, level = pending.pop()
        seen += 1
        if poly.sign(poly.evaluate(coefficients,I(lo,hi))):
            continue
        low = poly.sign(poly.evaluate(coefficients,P(lo)))
        high = poly.sign(poly.evaluate(coefficients,P(hi)))
        slope = poly.sign(poly.evaluate(derivative,I(lo,hi)))
        if slope and low==high and low:
            continue
        if slope and low*high==-1:
            # Try two interior points per turn. This also narrows when an
            # exact root sits at the ordinary binary subdivision point.
            for _ in range(depth-level):
                if hi-lo<=width or seen+2>budget:
                    break
                a, b = (2*lo+hi)/3, (lo+2*hi)/3
                left_sign = poly.sign(poly.evaluate(coefficients,P(a)))
                right_sign = poly.sign(poly.evaluate(coefficients,P(b)))
                seen += 2
                if left_sign==low:
                    lo = a
                if right_sign==high:
                    hi = b
                if left_sign==high and right_sign==high:
                    hi = a
                if left_sign==low and right_sign==low:
                    lo = b
                if not left_sign and not right_sign:
                    break
            kind = "isolated" if hi-lo<=width else "isolated-wide"
            events.append({"kind":kind,"range":[str(lo),str(hi)],"signs":[low,high],
                           "slope":slope,"closed":True})
        elif level>=depth or hi-lo<=width:
            events.append({"kind":"unresolved","range":[str(lo),str(hi)],
                           "reason":"touch-or-coefficient-enclosure","signs":[low,high]})
        else:
            mid = (lo+hi)/2
            pending.extend(((mid,hi,level+1),(lo,mid,level+1)))
    events.extend({"kind":"unresolved","range":[str(a),str(b)],"reason":"box-budget"}
                  for a,b,_ in pending)
    return sorted(events,key=lambda value:tuple(map(Q,value["range"]))), seen


def radial_polynomial(start, finish, radius_squared, center=(0,0,0)):
    a = subtract(vector(start),vector(center))
    d = subtract(vector(finish),vector(start))
    return (P(dot(a,a))-radius_squared,P(2*dot(a,d)),P(dot(d,d)))


def edge_cover(start, finish, features, grade):
    """Partition an edge using exact roots and outward boundary brackets."""
    a, b = vector(start), vector(finish)
    events, centers = [], {Q(0),Q(1)}
    for name, coefficients, lo, hi in features:
        result, visits = enclosure(coefficients,lo,hi)
        centers.update((lo,hi))
        for row in result:
            centers.update(map(Q,row["range"]))
            events.append({"event":name,"work":visits,**row})
    events.sort(key=lambda row: (*map(Q,row["range"]),row["event"]))
    uncertain = [(Q(e["range"][0]),Q(e["range"][1])) for e in events
                 if e["kind"] not in ("exact","coincident")]
    ticks = sorted(centers)
    cells=[]
    for x,y in zip(ticks[:-1],ticks[1:],strict=True):
        mid = (x+y)/2
        state = "OPEN" if any(lo < mid < hi for lo,hi in uncertain) else grade(poly.coordinate(a,b,mid))
        cells.append({"range":[str(x),str(y)],"grade":state,
                      "midpoint":list(map(str,poly.coordinate(a,b,mid)))})
    return {"origin":list(map(str,a)),"end":list(map(str,b)),"events":events,"open_cells":cells,
            "endpoints":[{"t":str(x),"grade":grade(poly.coordinate(a,b,x))} for x in ticks]}


def sphere_cut(plane, radius_squared):
    """Closed section of a sphere boundary, including singleton tangency."""
    norm2 = dot(plane.normal,plane.normal)
    center = tuple(x*plane.offset/norm2 for x in plane.normal)
    squared = Q(radius_squared)-plane.offset**2/norm2
    return {"center":list(map(str,center)),"radius_squared":str(max(0,squared)),
            "dimension":1 if squared>0 else 0 if squared==0 else -1}
