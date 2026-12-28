"""Typed, closed Typical90 full-pointing strata in shoulder coordinates."""

from dataclasses import asdict, dataclass
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval
from ..uru_02g2 import records, triangles
from ..uru_02g2.sections import typical
from ..uru_02g2.sections.events import clipped_root


SCHEMA = "uru.02g4.analytic-cut.v1"
TASK = "full-pointing"
FRAME = "shoulder-xyz"
UNITS = "model"
P = Interval.point


@dataclass(frozen=True)
class RadialSphere:
    name: str
    radius_enclosure: tuple[str, str]
    equation: str
    domain: str = "admitted azimuth and height"
    kind: str = "radial-sphere"


@dataclass(frozen=True)
class RearCap:
    sign: int
    center: tuple[str, str, str]
    radius: str
    domain: str = "radial shell, signed height, closed omitted yaw sector"
    kind: str = "rear-cap"


@dataclass(frozen=True)
class LateralTransition:
    sign: int
    y_side: int
    equation: str
    domain: str = "radial shell, signed height, forward projection and d >= 0"
    kind: str = "lateral-transition"


@dataclass(frozen=True)
class SharedSeam:
    name: str
    sign: int
    y_side: int
    equation: str
    domain: str
    kind: str = "shared-seam"


def describe(physical):
    chart = typical.bind(physical)
    a, b, c = chart.lengths
    radial = (
        RadialSphere(
            "inner",
            tuple(chart.lower.json()),
            "r=sqrt(a*a+b*b-a*b*sqrt(2))+c",
        ),
        RadialSphere("outer", (str(chart.outer), str(chart.outer)), "r=a+b-c"),
    )
    rear = tuple(RearCap(sign, ("0", "0", str(sign * a)), str(b-c)) for sign in (-1, 1))
    lateral = tuple(
        LateralTransition(sign, side, "d*d+max(0,u)**2=c*c")
        for sign in (-1, 1) for side in (-1, 1)
    )
    seams = tuple(
        SharedSeam(name, sign, side, equation, domain)
        for sign in (-1, 1) for side in (-1, 1)
        for name, equation, domain in (
            ("lateral-bend", "u=0", "on lateral transition"),
            ("rear-lateral", "u=c; d=0", "rear-cap edge in radial shell"),
        )
    )
    identity = {"physical_id":chart.physical_id, "frame":FRAME, "units":UNITS, "task":TASK, "closed":True}
    return {
        **identity,
        "ordered_lengths": [str(a), str(b), str(c)],
        "literal_stops_deg": chart.guards["literal_stops"],
        "radial_shell": chart.shell,
        "definitions": {
            "r": "sqrt(x*x+y*y+z*z)",
            "d": "sin(10 deg)*x+cos(10 deg)*abs(y)",
            "u": "(a/b)*(abs(z)-(r*r+a*a-b*b-c*c)/(2*a))",
            "forward_projection": "-cos(10 deg)*x+sin(10 deg)*abs(y)",
        },
        "patches": [] if chart.shell == "EMPTY" else [
            {**identity, **asdict(value)} for value in (*radial, *rear, *lateral, *seams)
        ],
    }


def one(value):
    return str(value), str(value)


def span_record(left, right, enter, leave):
    return {
        "start": list(left),
        "finish": list(right),
        "start_features": list(enter),
        "finish_features": list(leave),
        "closed": True,
        "dimension": 1,
    }


def contact_record(parameter, features):
    return {"parameter": list(parameter), "features": list(features), "closed": True, "dimension": 0}


def ordered_values(bounds):
    return tuple(map(Q, bounds))


def norms_squared(start, finish):
    """The extrema of the exact segment radius squared."""
    v = triangles.subtract(finish, start)
    d2, d1 = triangles.dot(v, v), triangles.dot(start, v)
    point = triangles.segment_point(start, finish, min(1, max(0, -d1 / d2)))
    return triangles.dot(point, point), max(triangles.dot(start, start), triangles.dot(finish, finish))


def rear_chart_scope(chart, start, finish):
    # The omitted sector is convex. The closed radial lower boundary
    # requires the true segment minimum, not the two endpoint radii.
    if start[2] * finish[2] < 0:
        return None
    if any((typical.S10.scale(x) + typical.C10.scale(abs(y))).hi >= 0 for x, y, _ in (start, finish)):
        return None
    lower, upper = norms_squared(start, finish)
    if lower < chart.lower.square().hi or upper > chart.outer**2:
        return None
    return -1 if min(start[2], finish[2]) < 0 else 1


def rear_cut(chart, start, finish, sign):
    a, b, c = chart.lengths
    origin = triangles.subtract(start, (0, 0, sign*a))
    v = triangles.subtract(finish, start)
    qa = triangles.dot(v, v)
    qb = triangles.dot(origin, v)
    qc = triangles.dot(origin, origin) - (b-c)**2
    discrim = qb*qb - qa*qc
    data = {"method": "rear-quadratic", "sign": sign, "intervals": [], "contacts": [], "unresolved": []}
    if discrim < 0:
        return data
    if discrim == 0:
        t = -qb/qa
        if 0 <= t <= 1:
            data["contacts"].append(contact_record(one(t), ("rear-cap",)))
        return data

    root = clipped_root(P(discrim/(qa*qa)))
    lo = (P(-qb/qa)-root).json()
    hi = (P(-qb/qa)+root).json()
    return clip_enclosed_interval(data, lo, hi)


def clip_enclosed_interval(data, lo, hi):
    x, u, v, y = map(Q, (*lo, *hi))
    if u == 1 or v == 0:
        # If a rational query endpoint is the root, exact arithmetic in
        # clipped_root makes the endpoint singleton unambiguous.
        if x == u == 1 or v == y == 0:
            data["contacts"].append(contact_record(one(1 if u == 1 else 0), ("rear-cap", "segment-end")))
            return data
    if y < 0 or x > 1:
        return data
    if x <= 1 <= u or v <= 0 <= y or u >= v:
        data["unresolved"].append({"range": ["0", "1"], "reason": "unseparated rear endpoint brackets"})
        return data
    enter, leave = ("rear-cap",), ("rear-cap",)
    if u < 0:
        lo, enter = one(0), ("segment-end",)
    if v > 1:
        hi, leave = one(1), ("segment-end",)
    data["intervals"].append(span_record(lo, hi, enter, leave))
    return data


def closed_band_grade(chart, start, finish):
    a, b, c = chart.lengths
    x, y, z = (Interval(min(u,v), max(u,v)) for u,v in zip(start, finish, strict=True))
    az = typical.typical_verify.ibs(z)
    ay = typical.typical_verify.ibs(y)
    r2 = Interval(*norms_squared(start, finish))
    if r2.lo > chart.outer**2 or r2.hi < chart.lower.square().lo:
        return "NO"
    radial = r2.hi <= chart.outer**2 and r2.lo >= chart.lower.square().hi
    u = (az - (r2 + P(a*a-b*b-c*c)).scale(Q(1,2)/a)).scale(a/b)
    forward = -x*typical.C10+ay*typical.S10
    if forward.hi <= 0 or u.lo >= c:
        return "YES" if radial else "OPEN"
    d = x*typical.S10+ay*typical.C10
    squared = d.square()+typical.typical_verify.positive(u).square()-P(c*c)
    if d.lo > 0 and squared.lo >= 0:
        return "YES" if radial else "OPEN"
    if forward.lo > 0 and u.hi < c and (d.hi < 0 or squared.hi < 0):
        return "NO"
    return "OPEN"


def physical_atoms(start, finish, partition, band_grade):
    atoms = []
    cells = partition["open_cells"]
    for index, cell in enumerate(cells):
        lo, hi = ordered_values(cell["range"])
        if cell["grade"] != "OPEN":
            atoms.append((lo, hi, cell["grade"], ()))
            continue
        candidates = [event for event in partition["events"]
                      if event["kind"] not in {"exact", "coincident"}
                      and (bounds := ordered_values(event["range"]))[0] < hi and bounds[1] > lo]
        left = cells[index-1]["grade"] if index else "OPEN"
        right = cells[index+1]["grade"] if index+1 < len(cells) else "OPEN"
        if (len(candidates) == 1 and candidates[0]["kind"] == "isolated"
                and candidates[0]["range"] == cell["range"] and left != "OPEN" and right != "OPEN"):
            features = (candidates[0]["event"],)
            if left != right:
                atoms.append((lo, hi, left + "-" + right, features))
                continue
            if left == "YES":
                # No other root occurs here. The adjacent admitted
                # subintervals contain their shared limit by closedness.
                atoms.append((lo, hi, "YES", features))
                continue
        band = band_grade(triangles.segment_point(start, finish, lo), triangles.segment_point(start, finish, hi))
        atoms.append((lo, hi, band, ()))
    return atoms


def summarize_partition(partition, atoms):
    intervals, contacts, unresolved = [], [], []
    pending = None
    marks = {Q(p["t"]): p["grade"] for p in partition["endpoints"]}
    points = {Q(0), Q(1)}
    for lo, hi, state, features in atoms:
        points.update((lo, hi))
        if state == "NO-YES":
            pending = (tuple(map(str,(lo,hi))), features)
        elif state == "YES-NO":
            if pending is None:
                raise ValueError("unbound admitted side of physical transition")
            intervals.append(span_record(pending[0], tuple(map(str,(lo,hi))), pending[1], features))
            pending = None
        elif state == "YES" and pending is None:
            pending = (one(lo), ("segment-end",) if lo == 0 else boundary_features(partition, lo))
        elif state != "YES":
            if pending is not None:
                intervals.append(span_record(pending[0], one(lo), pending[1], boundary_features(partition, lo)))
                pending = None
            if state == "OPEN":
                unresolved.append({"range": [str(lo),str(hi)], "reason": "unresolved boundary neighborhood"})
    if pending is not None:
        intervals.append(span_record(pending[0], one(1), pending[1], ("segment-end",)))
    possibly_covered = [(Q(s["start"][0]),Q(s["finish"][1])) for s in intervals]
    for t in sorted(points):
        if any(a <= t <= b for a,b in possibly_covered):
            continue
        if marks[t] == "YES":
            contacts.append(contact_record(one(t), boundary_features(partition, t)))
        elif marks[t] == "OPEN":
            unresolved.append({"range": list(one(t)), "reason": "unresolved exact contact"})
    return {"intervals": intervals, "contacts": contacts, "unresolved": unresolved}


def boundary_features(partition, t):
    names = {event["event"] for event in partition["events"]
             if event["kind"] != "coincident" and Q(event["range"][0]) <= t <= Q(event["range"][1])}
    return tuple(sorted(names))


def base_packet(chart, start, finish, result):
    return {
        "schema": SCHEMA,
        "physical_id": chart.physical_id,
        "task": TASK,
        "frame": FRAME,
        "units": UNITS,
        "start": list(map(str,start)),
        "finish": list(map(str,finish)),
        "status": "PARTIAL" if result["unresolved"] else "ACCEPT",
        **result,
    }


def cut(physical, start, finish):
    """Read a closed finite line section without consulting display polygons."""
    chart = typical.bind(physical)
    start, finish = map(triangles.vector, (start, finish))
    if len(start) != 3 or len(finish) != 3 or start == finish:
        raise ValueError("expected a nondegenerate shoulder XYZ segment")
    sign = rear_chart_scope(chart, start, finish)
    if sign is not None:
        result = rear_cut(chart, start, finish, sign)
    elif chart.shell == "EMPTY":
        result = {"method": "empty-shell", "intervals": [], "contacts": [], "unresolved": []}
    else:
        partition = typical.edge(chart, start, finish, physical)
        atoms = physical_atoms(start, finish, partition, lambda a,b: closed_band_grade(chart,a,b))
        result = {"method": "closed-patch-events", **summarize_partition(partition, atoms)}
    return records.sealed(base_packet(chart, start, finish, result))
