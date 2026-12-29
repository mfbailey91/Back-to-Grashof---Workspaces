"""Versioned analytical sections with exact request orientation and physical events.

The two passes isolate the projected and unsquared-meridian arrangements,
respectively. They share wire semantics and the calibrated mechanism, while
the reader recomputes the branches and decides cell grades on its own.
"""

from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import pairwise

from ..uru_02f._predicate_math import Interval as I
from ..uru_02g2 import records
from ..uru_02g2 import triangles as V
from ..uru_02g5 import boundary, boundary_reader, isolation, partition, patches
from .sections_equator import near_tangent

SCHEMA = "uru.02h.section.v1"
DEFAULT_BUDGET = isolation.MAX_BOXES
OUTSIDE = "OUTSIDE_REQUEST"
_REFLECTIONS = ((1, "y-sign"), (2, "z-reflection"))
_FEATURES = {"radial-inner", "radial-outer", "rear-cap", "middle-lateral", "low-lateral"}


@dataclass(frozen=True)
class Location:
    lo: Q
    hi: Q
    roots: tuple[isolation.Root, ...]
    reflections: tuple[str, ...] = ()

    @property
    def unique(self):
        return self.lo == self.hi or (
            len(self.roots) == 1 and self.roots[0].unique and not self.reflections
        )


def _reflection_cuts(p, q):
    reflection = {Q(0): [], Q(1): []}
    for i, name in _REFLECTIONS:
        if p[i] != q[i]:
            position = -p[i] / (q[i] - p[i])
            if 0 <= position <= 1:
                reflection.setdefault(position, []).append(name)
    return reflection


def _places(profile, p, q, budget, *, reader):
    """Split at exact reflection parameters before isolating signed polynomials."""
    reflection = _reflection_cuts(p, q)
    roots = set()
    width = partition.READER_WIDTH if reader else partition.WRITER_WIDTH
    if profile.shell != "EMPTY":
        for lo, hi in pairwise(sorted(reflection)):
            for name, polynomial in partition.primitives(profile, p, q, lo, hi, reader=reader).items():
                if name == "middle-lateral" and p[:2] == q[:2] == (0, 0):
                    # On the z-axis h = d = 0, so membership is radial.
                    # The only active middle root has u = c. The exact
                    # rear-cap equation already supplies that shared join.
                    continue
                found, _ = isolation.isolate(name, polynomial, lo, hi, width, budget=budget)
                roots.update(found)

    candidates = [Location(r.lo, r.hi, (r,)) for r in roots]
    candidates.extend(Location(t, t, (), tuple(names)) for t, names in reflection.items())
    result = []
    for location in sorted(candidates, key=lambda item: (item.lo, item.hi, item.reflections,
                                                         tuple(r.event for r in item.roots))):
        if result and location.lo <= result[-1].hi:
            # Outer bounds may overlap. Keep every root identity so that a
            # clustered enclosure cannot be promoted as a single crossing.
            prev = result.pop()
            location = Location(prev.lo, max(prev.hi, location.hi), prev.roots + location.roots,
                                tuple(sorted(set(prev.reflections + location.reflections))))
        result.append(location)
    return result


def _absolute(bound):
    return I(max(0, bound.lo, -bound.hi), max(bound.hi, -bound.lo))


def _owned_features(profile, p0, p1, names, *, excluded):
    """Map carrier roots to their owning clipped physical strata.

    Inactive polynomial roots, reflection planes and request cuts have no
    physical owner. The rear and middle supports join at d=0,u=c, and the
    middle and low supports join at d=c,u=0. At an exact singleton evaluate
    equality of those join quantities without any event-merging tolerance.
    """
    if excluded or not names:
        return [], False
    x, y, z = partition.interval_box(p0, p1)
    y, z = _absolute(y), _absolute(z)
    C, S = patches.rear_angles()
    a, b, c = profile.lengths
    h, d = -C * x + S * y, S * x + C * y
    u = (I.point(b*b + c*c) - x.square() - y.square() - (z - I.point(a)).square()).scale(Q(1, 2*b))
    result = names & {"radial-inner", "radial-outer"}
    guards = {
        "rear-cap": ((h, 0), (-d, 0)),
        "middle-lateral": ((h, 0), (d, 0), (u, 0), (-u, -c)),
        "low-lateral": ((h, 0), (d, 0), (-u, 0)),
    }
    uncertain = False
    for name, bounds in guards.items():
        if name not in names or any(value.hi < lower for value, lower in bounds):
            continue
        if all(value.lo >= lower for value, lower in bounds):
            result.add(name)
        else:
            uncertain = True
    if p0 == p1 and d == I.point(0) and u == I.point(c) and "rear-cap" in result:
        result.update(("middle-lateral", "rear-join"))
    if p0 == p1 and d == I.point(c) and u == I.point(0) and "low-lateral" in result:
        result.update(("middle-lateral", "low-join"))
    return sorted(result), uncertain


def _wire(bounds):
    return [str(value) for value in bounds]


def _event(location, left, point, right, features):
    lo, hi = location.lo, location.hi
    return {
        "parameter": _wire((lo, hi)),
        "location": "EXACT" if lo == hi else "ISOLATED" if location.unique else "UNRESOLVED",
        "dimension": 0,
        "features": features,
        "reflections": list(location.reflections),
        "request": "start" if lo == hi == 0 else "end" if lo == hi == 1 else "interior",
        "left": left, "point": point, "right": right,
    }


def _event_grade(location, left, right, band, features):
    if location.lo == location.hi or band != "OPEN":
        return band
    if location.unique and features and "YES" in (left, right):
        # A single separated potential event with a legal one-sided cell
        # belongs to the closed region. This also preserves tangencies.
        return "YES"
    return "OPEN"


def _polar_plane(profile, p, q, *, reader):
    """At |z| = outer, the radial inequality forces x = y = 0."""
    cuts = _reflection_cuts(p, q)
    direction = V.subtract(q[:2], p[:2])
    if reader:
        # Independently minimize squared distance to the axis.
        t = -V.dot(p[:2], direction) / V.dot(direction, direction)
    else:
        axis = 0 if direction[0] else 1
        t = -p[axis] / direction[axis]
    pole = (Q(0), Q(0), p[2])
    if 0 <= t <= 1 and V.segment_point(p, q, t) == pole:
        cuts.setdefault(t, [])
    events = []
    for position, reflections in sorted(cuts.items()):
        point = V.segment_point(p, q, position)
        grade = patches.classify(profile, point, reader=reader)
        # The pole also has h = d = 0 and u = c, the closed rear/middle join.
        features = ["middle-lateral", "radial-outer", "rear-cap", "rear-join"] if point == pole else []
        events.append(_event(Location(position, position, (), tuple(reflections)),
                             OUTSIDE if position == 0 else "NO", grade,
                             OUTSIDE if position == 1 else "NO", features))
    return events


def _needs_hold(locations):
    # A box touching a request end cannot stand in for that exact end.
    # Pending boxes may cover whole cells, even when grade_band is YES.
    return (locations[0].hi != 0 or locations[-1].lo != 1 or
            any(root.reason == "root-box budget" for cut in locations for root in cut.roots))


def _ordinary(profile, p, q, budget, *, reader):
    if profile.shell == "NONEMPTY" and p[2] == q[2] and abs(p[2]) == profile.outer:
        return _polar_plane(profile, p, q, reader=reader)
    locations = _places(profile, p, q, budget, reader=reader)
    # The independent forms can exhaust different budgets or separate a
    # near-endpoint root at different widths. On |z| = a the reader also
    # omits the inactive circle factor, so its own roots alone cannot
    # detect every writer box touching an endpoint.
    w = partition.WRITER_WIDTH
    equator = p[2] == q[2] and abs(p[2]) == profile.a
    check_both = budget < DEFAULT_BUDGET or equator or any(
        0 < cut.lo <= w or 1 - w <= cut.hi < 1 for cut in locations
    )
    if _needs_hold(locations) or (check_both and _needs_hold(_places(profile, p, q, budget, reader=not reader))):
        return [_event(Location(t, t, (), tuple(names)),
                       OUTSIDE if t == 0 else "OPEN", "OPEN", OUTSIDE if t == 1 else "OPEN", [])
                for t, names in sorted(_reflection_cuts(p, q).items())]
    cells = [OUTSIDE]
    for left, right in pairwise(locations):
        assert left.hi < right.lo
        middle = V.segment_point(p, q, (left.hi + right.lo) / 2)
        cells.append(patches.classify(profile, middle, reader=reader))
    cells.append(OUTSIDE)

    events = []
    for i, location in enumerate(locations):
        lo, hi = location.lo, location.hi
        p0, p1 = V.segment_point(p, q, lo), V.segment_point(p, q, hi)
        left, right = cells[i:i+2]
        band = (patches.classify(profile, p0, reader=reader) if lo == hi else
                partition.grade_band(profile, p0, p1, reader=reader))
        names = {root.event for root in location.roots if root.unique} & _FEATURES
        features, guarded = _owned_features(profile, p0, p1, names, excluded=band == "NO")
        point = _event_grade(location, left, right, band, features)
        if guarded or (features and not location.unique):
            # Overlap alone cannot prove two roots coincide. Keep the
            # unresolved enclosure instead of assigning an active feature.
            point, features = "OPEN", []
        event = _event(location, left, point, right, features)
        if event["request"] != "interior" or features or location.reflections or not left == right == point:
            events.append(event)
    return events


def _rear(profile, p, q, scope, *, reader):
    if reader:
        center, delta = scope
    else:
        direction = V.subtract(q, p)
        anchor = V.subtract(p, (0, 0, scope * profile.a))
        length2 = V.dot(direction, direction)
        cross_term = V.dot(anchor, direction)
        residual = V.dot(anchor, anchor) - (profile.b - profile.c)**2
        center = -cross_term / length2
        delta = (cross_term**2 - length2 * residual) / length2**2

    cuts = {Q(0): Location(Q(0), Q(0), ()), Q(1): Location(Q(1), Q(1), ())}
    for i, name in _REFLECTIONS:
        if p[i] != q[i]:
            t = -p[i] / (q[i] - p[i])
            if 0 <= t <= 1:
                old = cuts.get(t, Location(t, t, ()))
                cuts[t] = Location(t, t, (), tuple(sorted((*old.reflections, name))))
    if delta >= 0:
        spread = patches.clipped_sqrt(I.point(delta))
        for bound in {I.point(center) - spread, I.point(center) + spread}:
            if bound.hi < 0 or bound.lo > 1:
                continue
            if not 0 <= bound.lo <= bound.hi <= 1:
                return _ordinary(profile, p, q, DEFAULT_BUDGET, reader=reader)
            for t in cuts:
                if bound.lo <= t <= bound.hi and bound != I.point(t):
                    return _ordinary(profile, p, q, DEFAULT_BUDGET, reader=reader)
            root = isolation.Root("rear-cap", bound.lo, bound.hi, True)
            old = cuts.get(bound.lo)
            cuts[bound.lo] = Location(bound.lo, bound.hi, (root,), old.reflections if old else ())
    locations = sorted(cuts.values(), key=lambda item: item.lo)
    if any(left.hi >= right.lo for left, right in pairwise(locations)):
        return _ordinary(profile, p, q, DEFAULT_BUDGET, reader=reader)
    cells = [OUTSIDE, *("YES" if ((left.hi + right.lo)/2 - center)**2 <= delta else "NO"
                         for left, right in pairwise(locations)), OUTSIDE]
    return [_event(location, cells[i], "YES" if location.roots or (location.lo - center)**2 <= delta else "NO",
                   cells[i+1], ["rear-cap"] if location.roots else [])
            for i, location in enumerate(locations)]


def _arrange(profile, p, q, budget, *, reader):
    if budget == 0:
        return "root-budget", [
            _event(Location(Q(t), Q(t), ()), left, "OPEN", right, [])
            for t, left, right in ((0, OUTSIDE, "OPEN"), (1, "OPEN", OUTSIDE))
        ]
    if profile.shell == "NONEMPTY" and budget == DEFAULT_BUDGET:
        roots = near_tangent(profile, p, q, reader=reader)
        if roots is not None:
            cuts = _reflection_cuts(p, q)
            events = [_event(Location(Q(0), Q(0), (), tuple(cuts[0])), OUTSIDE, "YES", "YES", [])]
            for i, bound in enumerate(roots):
                root = isolation.Root("middle-lateral", bound.lo, bound.hi, True)
                events.append(_event(Location(bound.lo, bound.hi, (root,)),
                                     "NO" if i else "YES", "YES", "YES" if i else "NO", [root.event]))
            events.append(_event(Location(Q(1), Q(1), (), tuple(cuts[1])), "YES", "YES", OUTSIDE, []))
            return "equatorial-circle", events
        scope = (boundary_reader.independent_rear(profile, p, q) if reader
                 else boundary.rear_scope(profile, p, q))
        if scope is not None:
            return "rear-quadratic", _rear(profile, p, q, scope, reader=reader)
    return "clipped-primitives", _ordinary(profile, p, q, budget, reader=reader)


def _strata(events):
    intervals, contacts, outstanding = [], [], []

    def hold(lo, hi):
        if outstanding and lo <= outstanding[-1][1]:
            outstanding[-1] = (outstanding[-1][0], max(outstanding[-1][1], hi))
        else:
            outstanding.append((lo, hi))

    start = None
    for index, event in enumerate(events):
        lo, hi = map(Q, event["parameter"])
        point = event["point"]
        if point == "OPEN":
            hold(lo, hi)
        if event["right"] == "OPEN":
            hold(hi, Q(events[index+1]["parameter"][0]))
        join_left = event["left"] == "YES"
        join_right = event["right"] == "YES"
        if join_left and (not join_right or point != "YES"):
            intervals.append({"start": start, "finish": index, "dimension": 1,
                              "start_closed": events[start]["point"] == "YES", "finish_closed": point == "YES"})
            start = None
        if join_right and (not join_left or point != "YES"):
            start = index
        if point == "YES" and not join_left and not join_right:
            contacts.append(index)
    return intervals, contacts, [_wire(bounds) for bounds in outstanding]


def _payload(profile, p, q, root_budget, method, events):
    intervals, contacts, outstanding = _strata(events)
    return {
        "schema": SCHEMA, "physical_id": profile.identity, "start": _wire(p), "finish": _wire(q),
        "task": patches.TASK, "frame": patches.FRAME, "units": patches.UNITS,
        "status": "PARTIAL" if outstanding else "ACCEPT", "root_budget": root_budget, "method": method,
        "events": events, "intervals": intervals, "contacts": contacts, "unresolved": outstanding,
    }


def _reverse_payload(body):
    def reflected(bounds):
        lo, hi = map(Q, bounds)
        return _wire((1 - hi, 1 - lo))

    ends = {"start": "end", "end": "start", "interior": "interior"}
    events = [{**event, "parameter": reflected(event["parameter"]), "request": ends[event["request"]],
               "left": event["right"], "right": event["left"]} for event in reversed(body["events"])]
    count = len(events) - 1
    intervals = [{**span, "start": count - span["finish"], "finish": count - span["start"],
                  "start_closed": span["finish_closed"], "finish_closed": span["start_closed"]}
                 for span in reversed(body["intervals"])]
    return {**body, "start": body["finish"], "finish": body["start"], "events": events,
            "intervals": intervals, "contacts": [count - i for i in reversed(body["contacts"])],
            "unresolved": [reflected(bounds) for bounds in reversed(body["unresolved"])]}


def reversed_packet(packet):
    """Return the directed representation under t -> 1 - t."""
    return records.sealed(_reverse_payload(records.unseal(packet)))


def _require_budget(budget):
    if type(budget) is not int or not 0 <= budget <= DEFAULT_BUDGET:
        raise ValueError("invalid section root budget")


def cut(physical, start, finish, *, root_budget=DEFAULT_BUDGET):
    """Create a sealed section receipt in the requested orientation."""
    _require_budget(root_budget)
    profile, p, q = boundary.bind_segment(physical, start, finish)
    first, last = sorted((p, q))
    method, events = _arrange(profile, first, last, root_budget, reader=False)
    body = _payload(profile, first, last, root_budget, method, events)
    return records.sealed(body if first == p else _reverse_payload(body))


def _same(left, right):
    # Canonical JSON keeps e.g. integers and booleans distinct.
    return records.encoded(left) == records.encoded(right)


def _reopen_event(profile, p, q, declared, expected):
    if set(declared) != set(expected):
        raise ValueError("invalid section event fields")
    lo, hi = map(Q, declared["parameter"])
    if declared["parameter"] != _wire((lo, hi)) or not 0 <= lo <= hi <= 1:
        raise ValueError("invalid section parameter enclosure")
    if declared["location"] == "ISOLATED" and hi - lo > partition.WRITER_WIDTH:
        raise ValueError("widened section event enclosure")
    a, b = map(Q, expected["parameter"])
    if not _same({**declared, "parameter": None}, {**expected, "parameter": None}):
        raise ValueError("detached section event, branch incidence or grade")
    if lo <= a <= b <= hi:
        if declared["location"] == "EXACT" and lo != hi:
            raise ValueError("exact event requires a singleton parameter")
        return
    if hi < a or lo > b or declared["location"] != "ISOLATED":
        raise ValueError("section enclosure misses independent event")
    transition = (declared["left"], declared["right"])
    if transition not in (("YES", "NO"), ("NO", "YES")):
        raise ValueError("independent contact is not contained")
    if tuple(patches.classify(profile, V.segment_point(p, q, t), reader=True) for t in (lo, hi)) != transition:
        raise ValueError("section enclosure lacks opposing physical grades")


def reopen(physical, packet):
    """Verify the directed record against separately graded meridian events."""
    body = records.unseal(packet)
    try:
        budget = body["root_budget"]
        _require_budget(budget)
        profile, p, q = boundary.bind_segment(physical, body["start"], body["finish"])
        first, last = sorted((p, q))
        method, events = _arrange(profile, first, last, budget, reader=True)
        expected = _payload(profile, first, last, budget, method, events)
        if p != first:
            expected = _reverse_payload(expected)
        # The writer's interval endpoints are indexed by its physical events.
        # Verify the appropriate event roles before interpreting those indices.
        if not _same({k: v for k, v in body.items() if k not in ("events", "unresolved")},
                     {k: v for k, v in expected.items() if k not in ("events", "unresolved")}):
            raise ValueError("detached section identity or physical strata")
        if len(body["events"]) != len(expected["events"]):
            raise ValueError("independent physical event count differs")
        for a, b in zip(body["events"], expected["events"], strict=True):
            _reopen_event(profile, p, q, a, b)
        if any(Q(left["parameter"][1]) >= Q(right["parameter"][0])
               for left, right in pairwise(body["events"])):
            raise ValueError("overlapping section event enclosures")
        if not _same(body["unresolved"], _strata(body["events"])[2]):
            raise ValueError("detached unresolved range")
        for outside in expected["unresolved"]:
            a, b = map(Q, outside)
            if not any(lo <= a <= b <= hi for lo, hi in (map(Q, item) for item in body["unresolved"])):
                raise ValueError("uncovered independent unresolved range")
        # After the separate physical reconstruction, bind the exact wire
        # representation so that a resealed edit to any enclosure is rejected,
        # including one that still happens to contain the exact same root.
        authored = cut(physical, p, q, root_budget=budget)
        if not _same(packet, authored):
            raise ValueError("section packet differs from its canonical projection")
    except (KeyError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("invalid section packet") from exc
    return packet
