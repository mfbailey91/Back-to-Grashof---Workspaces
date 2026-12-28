"""Active physical strata of a line through the Typical90 primitive union."""

from dataclasses import dataclass
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I
from ..uru_02g2 import triangles as V
from . import isolation as poly
from . import patches

P = I.point
WRITER_WIDTH = Q(1, 2**46)
READER_WIDTH = Q(1, 2**62)


@dataclass(frozen=True)
class Event:
    lo: Q
    hi: Q
    roots: tuple

    @property
    def names(self):
        return sorted(set(root.event for root in self.roots))


def primitives(profile,p,q,left,right,*,reader):
    """Derive event polynomials on a fixed Y and Z orthant."""
    C,S = patches.rear_angles()
    a,b,c = profile.lengths
    x,y,z = tuple((P(v),P(w-v)) for v,w in zip(p,q,strict=True))
    middle = V.segment_point(p,q,(left+right)/2)
    if middle[1]<0:
        y = poly.scale(y,-1)
    if middle[2]<0:
        z = poly.scale(z,-1)
    h = poly.plus(poly.scale(x,-C),poly.scale(y,S))
    d = poly.plus(poly.scale(x,S),poly.scale(y,C))
    dz = poly.plus(z,(P(-a),))
    horizontal = poly.plus(poly.product(x,x),poly.product(y,y))
    r2 = poly.plus(horizontal,poly.product(z,z))
    meridian = poly.plus(horizontal,poly.product(dz,dz))
    u = poly.scale(poly.plus((P(b*b+c*c),),poly.scale(meridian,-1)),Q(1,2*b))
    features = {
        "radial-inner":poly.plus(r2,(-profile.inner.square(),)),
        "radial-outer":poly.plus(r2,(P(-profile.outer**2),)),
        "forward":h,"signed-yaw":d,"low-join":u,
        "rear-cap":poly.plus(meridian,(P(-(b-c)**2),)),
        "low-lateral":poly.plus(d,(P(-c),)),
    }
    if reader:
        if p[2]==q[2] and abs(p[2])==a:
            # The +2bh circle factor is positive on the active h>=0
            # chart. Its roots on h<0 cannot change membership there.
            features["middle-lateral"] = poly.plus(
                poly.plus(meridian,poly.scale(h,-2*b)),(P(b*b-c*c),))
        else:
            s = poly.plus(meridian,(P(b*b-c*c),))
            rho2 = poly.plus(meridian,poly.scale(poly.product(d,d),-1))
            features["middle-lateral"] = poly.plus(poly.product(s,s),poly.scale(rho2,-4*b*b))
    else:
        features["middle-lateral"] = poly.plus(poly.plus(poly.product(d,d),poly.product(u,u)),(P(-c*c),))
    return features


def all_events(profile, p, q, *, reader):
    cuts = {Q(0),Q(1)}
    named = []
    for i,name in ((1,"y-sign"),(2,"z-reflection")):
        if p[i]!=q[i]:
            t = -p[i]/(q[i]-p[i])
            if 0<t<1:
                cuts.add(t)
                named.append(poly.Root(name,t,t,True))
    roots,work = list(named), 0
    ordered = sorted(cuts)
    for left,right in zip(ordered[:-1],ordered[1:],strict=True):
        for name,vector in primitives(profile,p,q,left,right,reader=reader).items():
            found,visits = poly.isolate(name,vector,left,right,READER_WIDTH if reader else WRITER_WIDTH)
            roots.extend(found)
            work+=visits
    groups = []
    for root in sorted(set(roots),key=lambda r:(r.lo,r.hi,r.event)):
        if groups and root.lo<=groups[-1].hi:
            last = groups.pop()
            groups.append(Event(last.lo,max(last.hi,root.hi),last.roots+(root,)))
        else:
            groups.append(Event(root.lo,root.hi,(root,)))
    return groups,work


def interval_box(start, finish):
    return [I(min(x,y),max(x,y)) for x,y in zip(start,finish,strict=True)]


def grade_band(profile, start, finish, *, reader):
    """Certify a common physical grade on all possible piecewise branches."""
    a,b,c = profile.lengths
    x,y,z = interval_box(start,finish)
    C,S = patches.rear_angles()
    Y = I(max(0,y.lo,-y.hi),max(y.hi,-y.lo))
    Z = I(max(0,z.lo,-z.hi),max(z.hi,-z.lo))
    r2 = x.square()+Y.square()+Z.square()
    radial_inner = profile.inner.square()
    if r2.lo > profile.outer**2 or r2.hi<radial_inner.lo:
        return "NO"
    radial = radial_inner.hi <= r2.lo and r2.hi <= profile.outer**2
    h,d = -C*x+S*Y, S*x+C*Y
    dz = Z-P(a)
    u = (P(b*b+c*c) - x.square()-Y.square()-dz.square()).scale(Q(1,2*b))
    if h.hi<=0 or u.lo>=c:
        return "YES" if radial else "OPEN"
    branches = []
    if h.lo<=0:
        branches.append("YES")
    if d.lo<=0:
        # Omitted yaw branch. Uses independent rear-sphere distance.
        branches.append("YES" if u.lo>=c else "NO" if u.hi<c else "OPEN")
    if d.hi>=0:
        lateral = I(max(0,d.lo),d.hi)
        if lateral.lo>=c or u.lo>=c:
            branches.append("YES")
        elif reader:
            d2 = I(lateral.lo,min(c,lateral.hi)).square()
            v = patches.clipped_sqrt(h.square()+dz.square())
            margin = P(b)-v-patches.clipped_sqrt(P(c*c)-d2)
            branches.append("YES" if margin.lo>=0 else "NO" if margin.hi<0 and lateral.hi<c else "OPEN")
        else:
            value = lateral.square()+I(max(0,u.lo),max(0,u.hi)).square()-P(c*c)
            branches.append("YES" if value.lo>=0 else "NO" if value.hi<0 else "OPEN")
    if all(g=="YES" for g in branches) and radial:
        return "YES"
    if all(g=="NO" for g in branches):
        return "NO"
    return "OPEN"


def closed_intervals(profile,p,q,*,reader):
    groups,work = all_events(profile,p,q,reader=reader)
    intervals,contacts,pending = [],[],[]
    if profile.shell=="EMPTY":
        return intervals,contacts,pending,0
    coord = lambda t:V.segment_point(p,q,t)

    def grade(t):
        return patches.classify(profile,coord(t),reader=reader)

    states = []
    t = Q(0)
    for event in groups:
        states.append(grade((t+event.lo)/2) if t<event.lo else None)
        t = event.hi
    states.append(grade((t+1)/2) if t<1 else None)

    def addr(lo,hi,reason):
        pending.append({"range":[str(lo),str(hi)],"reason":reason})

    positive = ((Q(0),Q(0)), ["segment-end"]) if states[0]=="YES" else None
    for i,event in enumerate(groups):
        lo,hi = event.lo,event.hi
        left,right = states[i],states[i+1]
        names = event.names
        sole_root = len(event.roots)==1 and event.roots[0].unique
        exact = lo==hi
        band = grade(lo) if exact else grade_band(profile,coord(lo),coord(hi),reader=reader)
        if left=="OPEN":
            addr(groups[i-1].hi if i else Q(0),lo,"unresolved physical cell")
        if left==right=="YES" and (band=="YES" or sole_root or exact):
            # With one possible boundary point and two positive cells,
            # closedness retains it without splitting the legal span.
            continue
        if ((left=="NO" and right=="YES") or (left=="YES" and right=="NO")) and (sole_root or exact):
            if left=="YES":
                if positive is not None:
                    intervals.append((positive[0],(lo,hi),positive[1],names))
                    positive=None
            else:
                positive=((lo,hi),names)
            continue
        if exact:
            if left=="YES" and positive is not None and right!="YES":
                intervals.append((positive[0],(lo,hi),positive[1],names))
                positive=None
            elif right=="YES" and positive is None:
                positive=((lo,hi),names)
            elif left!="YES" and right!="YES" and band=="YES":
                contacts.append(((lo,hi),names))
            elif band=="OPEN":
                addr(lo,hi,"unseparated exact event")
        elif left==right=="NO" and band=="NO":
            continue
        elif left is None and right=="YES" and grade(lo)=="YES" and band=="YES":
            positive=((Q(0),Q(0)),["segment-end"])
        elif right is None and left=="YES" and grade(hi)=="YES" and band=="YES":
            continue
        elif band=="YES" and left==right=="YES":
            continue
        else:
            # A multiple, overlapping or uncharted event cannot be promoted
            # by the producer merely assigning it the desired transition.
            if left=="YES" and positive is not None:
                intervals.append((positive[0],(lo,lo),positive[1],names))
                positive=None
            addr(lo,hi,"unseparated or clipped primitive event")
            if right=="YES":
                positive=((hi,hi),names)
    if states[-1]=="OPEN":
        addr(groups[-1].hi if groups else Q(0),Q(1),"unresolved physical cell")
    if positive is not None:
        intervals.append((positive[0],(Q(1),Q(1)),positive[1],["segment-end"]))
    if grade(0)=="YES" and not (intervals and intervals[0][0][0]==0) and not any(t[0][0]==0 for t in contacts):
        contacts.insert(0,((Q(0),Q(0)),["segment-end"]))
    if grade(1)=="YES" and not (intervals and intervals[-1][1][-1]==1) and not any(t[0][-1]==1 for t in contacts):
        contacts.append(((Q(1),Q(1)),["segment-end"]))
    return intervals,contacts,pending,work
