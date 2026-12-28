"""Independently reconstruct and validate closed Typical90 cut strata."""

from fractions import Fraction as Q

from ..uru_02g2 import records, triangles as V
from . import boundary, patches, partition


def independent_rear(profile,p,q):
    if p[2]*q[2]<0:
        return None
    cos,sin = patches.rear_angles()
    if any((cos.scale(abs(y))+sin.scale(x)).hi>=0 for x,y,_ in (p,q)):
        return None
    length2 = sum((a-b)**2 for a,b in zip(p,q,strict=True))
    q0,q1 = sum(a*a for a in p),sum(b*b for b in q)
    closest = (length2+q0-q1)/(2*length2)
    minimum = q0-closest**2*length2 if 0<closest<1 else min(q0,q1)
    if minimum<profile.inner.square().hi or max(q0,q1)>profile.outer**2:
        return None
    z0 = -profile.a if min(p[2],q[2])<0 else profile.a
    start2,end2 = (x*x+y*y+(z-z0)**2 for x,y,z in (p,q))
    t = (length2+start2-end2)/(2*length2)
    distance2 = start2-t*t*length2
    return t, ((profile.b-profile.c)**2-distance2)/length2


def rear_sections(t, depth):
    """Intersect a separately derived meridian chord with the exact request."""
    if depth < 0 or (t < 0 and t*t > depth) or (t > 1 and (1-t)**2 > depth):
        return [], [], []
    feature = ["rear-cap"]
    if depth == 0:
        return [], [((t,t),feature)], []
    left_inside = t*t <= depth
    right_inside = (1-t)**2 <= depth
    if t < 0 and t*t == depth:
        return [], [((Q(0),Q(0)),["rear-cap","segment-end"])], []
    if t > 1 and (1-t)**2 == depth:
        return [], [((Q(1),Q(1)),["rear-cap","segment-end"])], []
    spread = patches.clipped_sqrt(patches.P(depth))
    start = (Q(0),Q(0)) if left_inside else (max(Q(0),t-spread.hi),t-spread.lo)
    finish = (Q(1),Q(1)) if right_inside else (t+spread.lo,min(Q(1),t+spread.hi))
    if start[1] >= finish[0]:
        return [], [], [{"range": ["0", "1"], "reason": "unseparated clipped rear roots"}]
    return [(start,finish,["segment-end"] if left_inside else feature,
             ["segment-end"] if right_inside else feature)], [], []


def parse_bracket(data):
    if not isinstance(data,list) or len(data)!=2:
        raise ValueError("detached endpoint enclosure")
    lo,hi = map(Q,data)
    if data!=list(map(str,(lo,hi))) or not 0<=lo<=hi<=1 or hi-lo>Q(1,10**10):
        raise ValueError("endpoint enclosure outside [0,1] or precision budget")
    return lo,hi


def parse(packet):
    prior = None
    items = packet["intervals"]
    for row in items:
        if (set(row)!={"start","finish","start_features","finish_features","closed","dimension"}
                or row["closed"] is not True or type(row["dimension"]) is not int or row["dimension"]!=1):
            raise ValueError("invalid closed interval semantics")
        lo,hi = parse_bracket(row["start"])
        start,end = parse_bracket(row["finish"])
        if hi>=start or prior is not None and prior>=lo:
            raise ValueError("overlapping or zero-width positive strata")
        prior=end
    previous=-1
    for row in packet["contacts"]:
        if (set(row)!={"parameter","features","closed","dimension"} or row["closed"] is not True
                or type(row["dimension"]) is not int or row["dimension"]!=0):
            raise ValueError("invalid closed contact semantics")
        lo,hi = parse_bracket(row["parameter"])
        if lo!=hi or lo<=previous:
            raise ValueError("unseparated or duplicated singleton")
        if any(parse_bracket(span["start"])[0]<=lo<=parse_bracket(span["finish"])[1] for span in items):
            raise ValueError("singleton overlaps positive interval")
        previous=lo


def shape(profile,p,q):
    if profile.shell=="EMPTY":
        return "empty-shell",[],[],[],0
    rear = independent_rear(profile,p,q)
    if rear is not None:
        return "rear-quadratic",*rear_sections(*rear),1
    return "clipped-primitives",*primitive_sections(profile,p,q)


def primitive_sections(profile,p,q):
    """Independently reconstruct the union and stratum count from signed events."""
    events, work = partition.all_events(profile,p,q,reader=True)
    separators = [(Q(0),Q(0),["segment-end"],True)]
    pending = []
    for event in events:
        lo, hi = event.lo,event.hi
        unique = len(event.roots)==1 and event.roots[0].unique
        if lo==hi and lo in (0,1):
            names = sorted(set(event.names+["segment-end"]))
            if lo==0:
                separators[0] = (lo,hi,names,True)
            else:
                separators.append((lo,hi,names,True))
            continue
        separators.append((lo,hi,event.names,unique))
    if separators[-1][1]!=1:
        separators.append((Q(1),Q(1),["segment-end"],True))
    elif separators[-1][0]!=1:
        separators.append((Q(1),Q(1),["segment-end"],True))

    cells = ["NO"]
    for left,right in zip(separators,separators[1:]):
        lo,hi = left[1],right[0]
        if lo==hi:
            cells.append(None)
            continue
        observed = grade(profile,p,q,(lo+hi)/2)
        cells.append(observed)
        if observed=="OPEN":
            pending.append({"range":list(map(str,(lo,hi))),"reason":"unresolved meridian cell"})
    cells.append("NO")

    spans, contacts = [], []
    opened = None
    for i,(lo,hi,names,unique) in enumerate(separators):
        left,right = cells[i:i+2]
        exact = lo==hi
        if exact:
            located = grade(profile,p,q,lo)
        else:
            p0,p1 = (V.segment_point(p,q,t) for t in (lo,hi))
            located = partition.grade_band(profile,p0,p1,reader=True)
        if exact and lo in (0,1) and (left=="YES" or right=="YES"):
            names = ["segment-end"]
        if left==right=="YES" and (exact or unique or located=="YES"):
            continue
        if (exact or unique) and (left,right) in (("NO","YES"),("YES","NO")):
            if right=="YES":
                opened = ((lo,hi),names)
            elif opened is not None:
                spans.append((opened[0],(lo,hi),opened[1],names))
                opened = None
            continue
        if left==right=="NO" and located=="NO":
            continue
        if exact and left==right=="NO" and located=="YES":
            contacts.append(((lo,hi),names))
            continue
        if left=="YES" and opened is not None:
            spans.append((opened[0],(lo,lo),opened[1],names))
            opened = None
        pending.append({"range":list(map(str,(lo,hi))),"reason":"unseparated meridian event"})
        if right=="YES":
            opened = ((hi,hi),names)
    return spans,contacts,pending,work


def enclosed(observed, expected):
    return observed[0]<=expected[0]<=expected[1]<=observed[1]


def grade(profile,p,q,t):
    return patches.classify(profile,V.segment_point(p,q,t),reader=True)


def validate_endpoint(profile,p,q,declared,expected,entering):
    if expected in ((0,0),(1,1)):
        if declared!=expected or grade(profile,p,q,expected[0])!="YES":
            raise ValueError("detached closed segment endpoint")
        return
    if enclosed(declared,expected):
        return
    if max(declared[0],expected[0])>min(declared[1],expected[1]):
        raise ValueError("advertised endpoint excludes independent root")
    # For a different algebraic enclosure, independent opposite signs
    # inside the wider certified root cell can also establish containment.
    a,b = declared
    wanted = ("NO","YES") if entering else ("YES","NO")
    if (grade(profile,p,q,a),grade(profile,p,q,b))!=wanted:
        raise ValueError("advertised endpoint lacks independently enclosed crossing")


def reopen(physical,packet):
    body = records.unseal(packet)
    expected_keys = {"schema","physical_id","start","finish","task","frame","units","method","status",
                     "work","intervals","contacts","unresolved"}
    if set(body)!=expected_keys or body["schema"]!=boundary.SCHEMA:
        raise ValueError("wrong analytical cut packet schema")
    profile,p,q = boundary.bind_segment(physical,body["start"],body["finish"])
    if (body["physical_id"]!=profile.identity or body["task"]!=patches.TASK or body["frame"]!=patches.FRAME
            or body["units"]!=patches.UNITS or body["start"]!=list(map(str,p)) or body["finish"]!=list(map(str,q))):
        raise ValueError("detached exact cut identity")
    if type(body["work"]) is not int or body["work"]<0:
        raise ValueError("invalid proof work record")
    parse(body)
    method,intervals,contacts,unresolved,_ = shape(profile,p,q)
    if method!=body["method"] or (body["status"]=="ACCEPT")!=(not unresolved and not body["unresolved"]):
        raise ValueError("independent physical cut status differs")
    if len(body["intervals"])!=len(intervals) or len(body["contacts"])!=len(contacts):
        raise ValueError("independent physical stratum count differs")
    occupied = []
    for span,(s,f,e,l) in zip(body["intervals"],intervals,strict=True):
        start,finish = parse_bracket(span["start"]),parse_bracket(span["finish"])
        validate_endpoint(profile,p,q,start,s,True)
        validate_endpoint(profile,p,q,finish,f,False)
        if grade(profile,p,q,(start[1]+finish[0])/2)!="YES":
            raise ValueError("missing independently legal interval anchor")
        occupied.append((start[0],finish[1]))
        if span["start_features"] != e or span["finish_features"] != l:
            raise ValueError("detached primitive feature labels")
    for row,(t,features) in zip(body["contacts"],contacts,strict=True):
        if (parse_bracket(row["parameter"])!=t or row["features"]!=features
                or grade(profile,p,q,t[0])!="YES"):
            raise ValueError("independent closed contact differs")
        occupied.append(t)
    if not unresolved:
        prior = Q(0)
        for lo,hi in [*sorted(occupied),(Q(1),Q(1))]:
            if prior<lo and grade(profile,p,q,(prior+lo)/2)!="NO":
                raise ValueError("missing independently excluded adjoining cell")
            prior = hi
        for t in (Q(0), Q(1)):
            covered = any(lo<=t<=hi for lo,hi in occupied)
            if grade(profile,p,q,t) != ("YES" if covered else "NO"):
                raise ValueError("independent request bound grade differs")
    # OPEN remains explicit. No acceptance from a producer-only feature label.
    if body["status"]=="PARTIAL":
        actual = body["unresolved"]
        for row in actual:
            if set(row)!={"range","reason"} or not isinstance(row["reason"],str) or not row["reason"]:
                raise ValueError("partial cut lacks directed unresolved ranges")
            lo,hi = map(Q,row["range"])
            if not 0<=lo<=hi<=1 or row["range"]!=list(map(str,(lo,hi))):
                raise ValueError("invalid directed unresolved range")
        if any(not any(enclosed(tuple(map(Q,row["range"])),tuple(map(Q,ref["range"]))) for row in actual)
               for ref in unresolved):
            raise ValueError("detached unresolved range")
    elif body["status"]!="ACCEPT" or body["unresolved"]:
        raise ValueError("invalid cut status")
    return packet
