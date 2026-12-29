"""Algebraic intersections of a verified analytic B-rep with lines and planes."""

import json
from fractions import Fraction as Q
from functools import lru_cache
from itertools import pairwise

from ...uru_02g2 import records
from ...uru_02g2.sections.wire import vector
from ...uru_02g5.isolation import plus, scale
from .arm_support import ARM_KINDS
from .section_algebra import P, roots
from .section_arm import SectionModel, nonnegative, require, square, squared_sum, vector_band

SCHEMA = "uru.02h2.brep-section.v1"
OUTSIDE = "OUTSIDE_REQUEST"
MAX_BUDGET = 8192


def _wire(values):
    return list(map(str, values))


@lru_cache(maxsize=12)
def _validated(data):
    from . import arm02, primitives

    graph = json.loads(data)
    model = graph["model"]
    if model["kind"] in ARM_KINDS:
        arm02.reopen(graph,model["physical"])
    else:
        primitives.reopen(graph)
    return records.digest(graph)


def _vertices_at(graph, coords):
    at = [[str(q),str(q)] for q in coords]
    return sorted(v["id"] for v in graph["vertices"] if v.get("coordinate_box") == at)


def _segment_bounds(p, d):
    return sorted({Q(0),Q(1)} | {-p[i]/d[i] for i in (1,2) if d[i] and 0 < -p[i]/d[i] < 1})


def _primitive_polys(model, p, d):
    kind, parameters = model["kind"], model["parameters"]
    x,y,z = [(P(x),P(v)) for x,v in zip(p,d,strict=True)]
    xy = plus(square(x),square(y))
    r2 = plus(xy,square(z))
    if kind in ("empty", "point-contact"):
        return {}
    if kind in ("sphere", "clipped-sphere"):
        sphere = plus(r2,(P(-Q(parameters["radius"])**2),))
        if kind == "clipped-sphere":
            return {"sphere": sphere,"clip": plus(z,(P(-Q(parameters["height"])),))}
        return {"sphere": sphere}
    if kind == "shell":
        return {key: plus(r2,(P(-Q(parameters[f"{key}_radius"])**2),)) for key in ("inner", "outer")}
    if kind == "ring-torus":
        major, minor = (Q(parameters[key]) for key in ("major_radius","minor_radius"))
        return {"torus": plus(square(plus(r2,(P(major*major-minor*minor),))),scale(xy,-4*major*major))}
    raise ValueError(f"unsupported primitive section {kind!r}")


def _primitive_grade(model, xyz, active=()):
    kind, parameters = model["kind"], model["parameters"]
    if kind == "empty":
        return "NO"
    if kind == "point-contact":
        result = []
        for v,q in zip(xyz,map(Q,parameters["point"]),strict=True):
            result.append("YES" if v == P(q) else "OPEN" if q in v else "NO")
        return require(*result)
    r2 = squared_sum(*xyz)
    if kind in ("sphere","clipped-sphere"):
        s = "YES" if "sphere" in active else nonnegative(P(Q(parameters["radius"])**2)-r2)
        if kind == "clipped-sphere" and "clip" not in active:
            return require(s,nonnegative(P(Q(parameters["height"]))-xyz[2]))
        return s
    if kind == "shell":
        return require("YES" if "inner" in active else nonnegative(r2-P(Q(parameters["inner_radius"])**2)),
                       "YES" if "outer" in active else nonnegative(P(Q(parameters["outer_radius"])**2)-r2))
    if kind == "ring-torus":
        if "torus" in active:
            return "YES"
        major, minor = (Q(parameters[key]) for key in ("major_radius","minor_radius"))
        return nonnegative(squared_sum(*xyz[:2]).scale(4*major*major)
                           -(r2+P(major*major-minor*minor)).square())
    raise ValueError(f"unsupported primitive point {kind!r}")


def _point_parameter(model, p, d):
    target = vector(model["parameters"]["point"])
    axis = next(i for i, v in enumerate(d) if v)
    t = (target[axis]-p[axis])/d[axis]
    if 0 <= t <= 1 and vector_band(p,d,t,t) == tuple(map(P,target)):
        return t
    return None


def _primitive_locations(model,p,d,budget):
    candidates, coincident = [], []
    for name, polynomial in _primitive_polys(model,p,d).items():
        if all(value == P(0) for value in polynomial):
            coincident.append(name)
        for root in roots(name,polynomial,Q(0),Q(1),budget):
            grade = _primitive_grade(model,vector_band(p,d,root.lo,root.hi),(name,))
            if grade != "NO":
                candidates.append((root,grade,[name]))
    if model["kind"] == "point-contact" and (t := _point_parameter(model,p,d)) is not None:
        from ...uru_02g5.isolation import Root

        candidates.append((Root("point",t,t,True),"YES",[]))
    return candidates, coincident


def _cluster(positions, roots_):
    anchors = set(positions)
    extras = [(t,t,None) for t in anchors]
    candidates = [(root.lo,root.hi,(root,grade,ids)) for root,grade,ids in roots_]
    grouped = []
    for lo,hi,item in sorted(extras+candidates,key=lambda v:(v[0],v[1])):
        if grouped and lo <= grouped[-1][1]:
            old, right, contents = grouped[-1]
            # Non-singleton root boxes may meet a rational panel boundary.
            # Retain the anchor even when the root order remains unknown.
            if not (lo == right and lo in anchors and (old != right or lo != hi)):
                if item is not None:
                    contents.append(item)
                grouped[-1] = (old,max(right,hi),contents)
                continue
        grouped.append((lo,hi,[] if item is None else [item]))
    return grouped


def _event(band, marks, left, right, grade, p, d, arm):
    lo, hi, items = band
    exact = lo == hi
    certified = items and all(root.unique and ownership == "YES" for root,ownership,_ in items)
    # Coinciding signed copies of an exact rational event share an ID.
    # Nonidentical overlapping enclosures are kept open rather than welded.
    isolated = len(items) == 1 and items[0][0].unique
    known_point = certified and (exact or isolated)
    point = "YES" if known_point else (grade(lo,hi) if exact or not items else "OPEN")
    known = items if known_point else []
    enclosure = "EXACT" if exact else "ISOLATED" if isolated else "UNRESOLVED"
    chosen = {root.event for root,_,_ in known}
    supports = {sid for _,_,ids in known for sid in ids}
    if "outer" in supports and any(s.startswith("rear-") for s in supports) and exact:
        chosen.update(("radial-outer","rear-cap","middle-lateral"))
    reflected = [name for i,name in ((1,"y"),(2,"z")) if arm and d[i] and exact and p[i]+d[i]*lo == 0]
    return {
        "parameter": _wire((lo,hi)), "location": enclosure, "dimension": 0,
        "left": left, "point": point, "right": right, "features": sorted(chosen),
        "supports": sorted(supports), "reflections": reflected,
        "request": [name for t,name in marks if exact and t == lo],
        "unresolved_carriers": sorted({r.event for r,_,_ in items}) if not known_point and point != "NO" else [],
    }


def _strata(events):
    spans, contacts, unresolved = [], [], []
    start = None

    def hold(bounds):
        lo,hi = map(Q,bounds)
        if unresolved and lo <= Q(unresolved[-1][1]):
            unresolved[-1][1] = str(max(hi,Q(unresolved[-1][1])))
        else:
            unresolved.append(_wire((lo,hi)))
    for j, e in enumerate(events):
        left, point, right = (e[key] for key in ("left","point","right"))
        if point == "OPEN" or e["unresolved_carriers"]:
            hold(e["parameter"])
        if right == "OPEN" and j+1 < len(events):
            hold([e["parameter"][1],events[j+1]["parameter"][0]])
        if left == "YES" and (right != "YES" or point != "YES"):
            spans.append({"start": start, "finish": j, "dimension": 1,
                          "start_closed": events[start]["point"] == "YES", "finish_closed": point == "YES"})
            start = None
        if right == "YES" and (left != "YES" or point != "YES"):
            start = j
        if point == "YES" and left in ("NO",OUTSIDE) and right in ("NO",OUTSIDE):
            contacts.append(j)
    return spans,contacts,unresolved


def _reverse(events):
    def reflect(wire):
        lo,hi = map(Q,wire)
        return _wire((1-hi,1-lo))

    names = {"start":"finish","finish":"start"}
    return [{**e,"parameter": reflect(e["parameter"]), "left":e["right"], "right":e["left"],
             "request":[names[r] for r in reversed(e["request"])]} for e in reversed(events)]


def _body(graph, request, kind):
    model = graph["model"]
    return {"schema":SCHEMA,"kind":kind,"physical_id":model["physical_id"],
            "frame":model["frame"],"units":model["units"],"task":model["task"],
            "boundary_sha256":_validated(records.encoded(graph)),"request":request,
            "request_id":records.digest([model["physical_id"],kind,request])}


def line(graph, start, finish, *, root_budget=MAX_BUDGET):
    """Bind directed cut events and their outward enclosures to the analytic boundary."""
    if type(root_budget) is not int or not 0 <= root_budget <= MAX_BUDGET:
        raise ValueError("invalid section root budget")
    p,q = vector(start),vector(finish)
    if p == q:
        raise ValueError("line request requires distinct exact endpoints")
    a,b = sorted((p,q))
    d = tuple(y-x for x,y in zip(a,b,strict=True))
    model = graph["model"]
    arm = SectionModel.arm(model["physical"]) if model["kind"] in ARM_KINDS else None
    marks = [(Q(0),"start"),(Q(1),"finish")]
    if root_budget == 0:
        events = [_event((t,t,[]),marks,left,right,lambda *_:"OPEN",a,d,arm)
                  for t,left,right in ((Q(0),OUTSIDE,"OPEN"),(Q(1),"OPEN",OUTSIDE))]
        coincident = []
    else:
        positions = _segment_bounds(a,d) if arm else [Q(0),Q(1)]
        if arm:
            def grade(lo, hi):
                return arm.grade(vector_band(a,d,lo,hi))

            candidates, coincident = arm.locations(a,d,positions,root_budget), []
        else:
            def grade(lo, hi):
                return _primitive_grade(model,vector_band(a,d,lo,hi))

            candidates, coincident = _primitive_locations(model,a,d,root_budget)
        groups = _cluster(positions,candidates)
        cells = [OUTSIDE]
        for left,right in pairwise(groups):
            lo,hi = left[1],right[0]
            mid = (lo+hi)/2
            cells.append(grade(mid,mid) if lo < hi else "OPEN")
        cells.append(OUTSIDE)
        events = [_event(row,marks,cells[j],cells[j+1],grade,a,d,arm) for j,row in enumerate(groups)]
        # Keep true events and reflection bookkeeping. Remove dormant carrier
        # roots only when the independently evaluated section grade is uniform.
        events = [e for e in events if (e["request"] or e["features"] or e["reflections"]
                                      or e["unresolved_carriers"]
                                      or not e["left"] == e["point"] == e["right"])]
    if a != p:
        events = _reverse(events)
    for event in events:
        lo,hi = map(Q,event["parameter"])
        if event["point"] == "YES" and coincident:
            for field in ("features", "supports"):
                event[field] = sorted(set(event[field]) | set(coincident))
        if model["kind"] == "clipped-sphere" and {"clip", "sphere"} <= set(event["supports"]):
            event["graph_edges"] = ["trim-circle"]
        if lo == hi and event["point"] == "YES":
            coords = tuple(x+lo*(y-x) for x,y in zip(p,q,strict=True))
            event["graph_vertices"] = _vertices_at(graph,coords)
        else:
            event["graph_vertices"] = []
    spans,contacts,unresolved = _strata(events)
    known = {item["id"] for item in graph["supports"]}
    if any(set(e["supports"])-known for e in events):
        raise ValueError("section carrier is detached from the B-rep support ledger")
    request = {"start": _wire(p),"finish":_wire(q),"root_budget":root_budget}
    return records.sealed({**_body(graph,request,"line"),"events":events,
                           "intervals":spans,"contacts":contacts,"unresolved":unresolved,
                           "status":"PARTIAL" if unresolved else "ACCEPT",
                           "coincident_carriers":sorted(coincident) if spans or contacts else []})


def plane(graph, normal, offset):
    """Canonical plane basis and exact, trim-aware analytic section description."""
    from .section_plane import restriction

    request, result = restriction(graph, normal, offset)
    body = _body(graph,request,"plane")
    if result["arrangement"]["kind"] == "point":
        result["arrangement"]["graph_vertices"] = _vertices_at(graph,result["arrangement"]["xyz"])
    return records.sealed({**body,**result})


def reopen(graph, packet):
    """Recompute the section from the physical carriers before reading any result grade."""
    expected = records.unseal(packet)
    request = expected["request"]
    if expected["kind"] == "line":
        actual = line(graph,**request)
    elif expected["kind"] == "plane":
        actual = plane(graph,request["normal"],request["offset"])
    else:
        raise ValueError("unknown B-rep section request")
    if records.encoded(packet) != records.encoded(actual):
        raise ValueError("B-rep section disagrees with its reopened analytic carriers")
    return packet
