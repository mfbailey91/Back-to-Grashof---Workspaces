"""Physical-only hidden-from-construction chord controls for Work 02G.4."""
from fractions import Fraction as Q
from itertools import pairwise

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f5e.registry import physical_id
from ..uru_02f5e.typical_verify import read_point
from ..uru_02g2 import records, triangles as V
from ..uru_02g2.sections import typical

DEPTHS = tuple(map(Q, ("1/250000", "1/20000", "1/1250", "1/240", "1/120")))
CODES = (-47, -29, -11, 13, 31, 45)
SPAN = Q(7, 50)


def rear_chord(physical, code, depth, sign, twist):
    """Use a rational orthonormal basis with an azimuthal tangent component."""
    chart = typical.bind(physical)
    a, b, c = chart.lengths
    R = b-c
    bearing = Q(code, 1000)
    co, si = (1-bearing*bearing)/(1+bearing*bearing), 2*bearing/(1+bearing*bearing)
    outward = (-4*co/5, 4*si/5, Q(sign*3, 5))
    meridian = (3*co/5, -3*si/5, Q(sign*4, 5))
    azimuth = (si, co, Q(0))
    tangent = V.add(V.scale(meridian, Q(12, 13)), V.scale(azimuth, twist*Q(5, 13)))
    center = (Q(0), Q(0), sign*a)
    midpoint = V.add(center, V.scale(outward, R*(1-depth)))
    begin = V.add(midpoint, V.scale(tangent, -R*SPAN))
    end = V.add(midpoint, V.scale(tangent, R*SPAN))
    d = V.subtract(end, begin)
    low_at = min(Q(1), max(Q(0), -V.dot(begin, d)/V.dot(d, d)))
    lower2 = V.dot(V.segment_point(begin, end, low_at), V.segment_point(begin, end, low_at))
    upper2 = max(V.dot(begin, begin), V.dot(end, end))
    if not (chart.lower.hi**2 < lower2 and upper2 < chart.outer**2
            and all(x < 0 and sign*z > 0 and (typical.S10.scale(x)+typical.C10.scale(abs(y))).hi < 0
                    for x, y, z in (begin, end))):
        raise ValueError("foreign chart domain on an oblique rear chord")
    spread2 = 2*depth-depth*depth
    if not 0 < spread2 < SPAN**2:
        raise ValueError("oblique probe must bracket a transverse interval")
    parameter = root(I.point(spread2)).scale(1/(2*SPAN))
    marks = [(Q(1, 2)-parameter.hi, Q(1, 2)-parameter.lo),
             (Q(1, 2)+parameter.lo, Q(1, 2)+parameter.hi)]
    return begin, end, {Q(0): "NO", Q(1, 2): "YES", Q(1): "NO"}, marks


def clipped_controls(physical, sign):
    """Measure lines across the rear azimuth join using independent chart events."""
    chart = typical.bind(physical)
    a, b, c = chart.lengths
    radius = b-c
    rows = []
    for normal_height in (Q(1, 4), Q(1, 2), Q(3, 5)):
        radial = root(I.point(1-normal_height**2))
        horizontal = radius*(radial.lo+radial.hi)/2
        azimuth = Q(7, 40)
        # Cross the 10 degree rear/lateral seam in Y. Including X motion
        # makes the envelope comparison depend on clipping, not just on a seam label.
        for offset in (Q(1, 80), Q(1, 160), Q(1, 500)):
            begin = (-horizontal*(1-offset), horizontal*(azimuth-Q(1, 12)),
                     sign*(a+radius*normal_height))
            end = (-horizontal*(1+offset), horizontal*(azimuth+Q(1, 12)),
                   sign*(a+radius*normal_height))
            reference = typical.edge(chart, begin, end, physical)
            events = [v for v in reference["events"] if v["kind"] == "isolated" and v["closed"]]
            initial = {event["event"] for event in events}
            if not initial or not any("rear" in name for name in initial):
                continue
            probes = {t: read_point(physical, V.segment_point(begin, end, t))[1]
                      for t in map(Q, (0, "1/8", "1/4", "1/2", "3/4", "7/8", 1))}
            if "OPEN" not in probes.values():
                rows.append((begin, end, probes, events))
    return rows


def segment_id(profile, p, q):
    ends = sorted([list(map(str, p)), list(map(str, q))])
    return records.digest({"physical_id": physical_id(profile), "task": "full-pointing", "ends": ends})


def json_row(profile, case, stratum, cut):
    p, q, probes, proof = cut
    return {"case": case, "physical_id": physical_id(profile), "stratum": stratum,
            "edge_id": segment_id(profile, p, q), "p": list(map(str, p)), "q": list(map(str, q)),
            "probes": [[str(t), v] for t, v in probes.items()],
            "proof": [[str(a), str(b)] for a, b in proof] if stratum == "oblique-rear" else proof}


def roster(profile, case, frozen_wire_digest, excluded):
    """Pre-register the reader-only roster after serialization and identity checks."""
    out = []
    seen = set(excluded)
    for sign in (-1, 1):
        for code in CODES:
            for depth in DEPTHS:
                twist = -1 if (code > 0) != (sign > 0) else 1
                out.append(json_row(profile, case, "oblique-rear", rear_chord(profile, code, depth, sign, twist)))
        out.extend(json_row(profile, case, "clipped-seam", cut) for cut in clipped_controls(profile, sign))
    for item in out:
        if item["edge_id"] in seen:
            raise ValueError("new roster repeats a prior physical request")
        seen.add(item["edge_id"])
    return {"case": case, "wire_sha256_before_roster": frozen_wire_digest, "rows": out}


def independently_check_probes(profile, row):
    p, q = map(V.vector, (row["p"], row["q"]))
    if row["physical_id"] != physical_id(profile) or segment_id(profile, p, q) != row["edge_id"]:
        raise ValueError("detached fresh physical request")
    params = [(Q(t), grade) for t, grade in row["probes"]]
    if (not all(a < b for (a, _), (b, _) in pairwise(params))
            or any(read_point(profile, V.segment_point(p, q, t))[1] != grade
                   for t, grade in params)):
        raise ValueError("fresh chord physical reference disagrees")
    return p, q, dict(params)
