"""Compare sampled numerical wires with a serialized and independently read physical cut."""

from fractions import Fraction as Q
from itertools import pairwise
import json
from math import sqrt

from ..uru_02g2 import records, triangles as V
from . import boundary, boundary_reader

FORMATS = ("JS", "OBJ")


def typed_cut(physical, p, q):
    """Execute the production and wire readback without consulting a mesh."""
    p, q = map(V.vector, (p, q))
    candidate = json.loads(records.encoded(boundary.cut(physical, p, q)))
    if V.vector(candidate["start"]) != p or V.vector(candidate["finish"]) != q:
        raise ValueError("readback is detached from the ordered request")
    return boundary_reader.reopen(physical, candidate)


def roots(cut):
    """Read ordered physical crossings, excluding closed request endpoints."""
    return [tuple(map(Q, row[side])) for row in cut["intervals"] for side in ("start", "finish")
            if row[side] not in (["0", "0"], ["1", "1"])]


def grade_at(physical, packet, parameter):
    """Read a grade inside a proved cell or evaluate it independently at a root bracket."""
    t = Q(parameter)
    if not 0 <= t <= 1:
        raise ValueError("probe outside requested segment")
    if any(Q(row["range"][0]) <= t <= Q(row["range"][1]) for row in packet["unresolved"]):
        return "OPEN"
    if any(Q(row["parameter"][0]) == t for row in packet["contacts"]):
        return "YES"
    for row in packet["intervals"]:
        lo, hi = map(Q, row["start"])
        start, end = map(Q, row["finish"])
        if hi <= t <= start:
            return "YES"
        if lo <= t <= end:
            profile, p, q = boundary.bind_segment(physical, packet["start"], packet["finish"])
            return boundary_reader.grade(profile, p, q, t)
    return "NO"


def measure_seam(physical, row, wires, p, q, probes, scale):
    """Measure both wire formats even if the analytical request remains OPEN."""
    problem = None
    try:
        packet = typed_cut(physical, p, q)
    except (ArithmeticError, KeyError, TypeError, ValueError) as error:
        packet = None
        problem = str(error)
    expected = None
    if packet and packet["status"] == "ACCEPT":
        expected = [[str(t), grade_at(physical, packet, t)] for t in probes]
        if any(grade == "OPEN" for _, grade in expected):
            problem = "independent probe unresolved"
        elif expected != [[str(t), value] for t, value in probes.items()]:
            problem = "independent physical probes disagree"
    ordered = roots(packet) if packet and packet["status"] == "ACCEPT" else []
    metric_ready = expected is not None and problem is None
    length2 = V.dot(V.subtract(q, p), V.subtract(q, p))
    cells = [a[0]-b[1] for b, a in pairwise(ordered)]
    if ordered:
        cells.extend((ordered[0][0], 1-ordered[-1][1]))
    formats = {}
    for fmt in FORMATS:
        measured = wires[fmt].edge(p, q, probes)
        observed = list(map(Q, measured["crossings"]))
        aligned = len(observed) == len(ordered) and measured["status"] == "OK"
        match = metric_ready and aligned
        errors = [max(abs(t-lo), abs(t-hi)) for t, (lo, hi) in zip(observed, ordered)] if match else []
        max_error = max(errors, default=Q(0))
        within_scale = match and max_error**2*length2 <= (scale/4000)**2
        within_width = match and (not cells or 0 < min(cells) and 10*max_error <= min(cells))
        samples = metric_ready and measured["samples"] == expected
        formats[fmt] = {"wire": measured, "probe_match": samples, "ordered": match,
                        "within_absolute": within_scale, "within_local_width": within_width,
                        "maximum_endpoint_error_model": float(max_error)*sqrt(float(length2)) if match else None,
                        "pass": within_scale and within_width and samples}
    return {"edge_id": row["edge_id"], "analytical_status": packet["status"] if packet and not problem else "OPEN",
            "analytical_problem": problem, "physical_cut": packet, "formats": formats}
