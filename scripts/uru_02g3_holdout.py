"""Fresh non-training cuts through the closed Typical90 rear sphere patches."""
import argparse
from fractions import Fraction as Q
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I
from grashof_workspace.pointing_families.uru_02f._predicate_math import root
from grashof_workspace.pointing_families.uru_02f5e.typical_verify import read_point
from grashof_workspace.pointing_families.uru_02g2 import records, triangles
from grashof_workspace.pointing_families.uru_02g2.sections import typical
from grashof_workspace.pointing_families.uru_02g3 import endpoints, rear_seam

DEPTHS = tuple(map(Q, ("0.00001", "0.0001", "0.001", "0.003", "0.008")))


def chord(physical, az, depth, sign):
    chart = typical.bind(physical)
    a, b, c = chart.lengths
    R = b-c
    L = Q(7, 50)
    # In the meridian of this azimuth, offset the spherical tangent inward.
    # Unit normal (4/5,3/5) is perpendicular to (-3/5,4/5).
    co, si = (1-az**2)/(1+az**2), 2*az/(1+az**2)

    def vertex(t):
        h = R*(4*(1-depth)-3*t)/5
        return -co*h, si*h, sign*(a+R*(3*(1-depth)+4*t)/5)

    p, q = vertex(-L), vertex(L)
    # Over this chord the radius squared grows strictly, since L*R < 4a/5.
    if not (L*R < 4*a/5 and chart.lower.hi**2 < sum(v*v for v in p)
            and sum(v*v for v in q) < chart.outer**2):
        raise ValueError("chord leaves the radial shell")
    for x, y, _ in (p, q):
        if x >= 0 or (typical.S10.scale(x)+typical.C10.scale(abs(y))).hi >= 0:
            raise ValueError("outside the rear-only cell")
    delta = root(I.point(2*depth-depth**2)).scale(1/(2*L))
    marks = [(Q(1, 2)-delta.hi, Q(1, 2)-delta.lo), (Q(1, 2)+delta.lo, Q(1, 2)+delta.hi)]
    probes = {Q(0): "NO", Q(1, 2): "YES", Q(1): "NO"}
    for t, grade in probes.items():
        if read_point(physical, triangles.segment_point(p, q, t))[1] != grade:
            raise ValueError("fresh chord disagrees with physical reader")
    return p, q, probes, marks


def run(previous, kit, directory):
    data = {}
    for _, name, physical, training in endpoints.inputs(previous, kit):
        key = name+"-FL-L3"
        paths = [directory/"assets"/(key+"."+ext) for ext in ("js", "obj")]
        wires = {k: endpoints.IndexedWire(m) for k, m in rear_seam.open_wires(*paths, key).items()}
        prior = {frozenset(endpoints.endpoints(row)) for row in training}
        cuts, jobs = [], []
        for sign in [-1, 1]:
            for az in [Q(i, 1000) for i in (-71, -41, -17, 17, 41, 71)]:
                for depth in DEPTHS:
                    p, q, probes, marks = chord(physical, az, depth, sign)
                    if frozenset((p, q)) in prior:
                        raise ValueError("duplicate chord")
                    prior.add(frozenset((p, q)))
                    cuts.append((p, q, probes, marks))
                    jobs.append({"case": name, "edge_id": f"{sign}:{az}:{depth}",
                                 "physical_id": training[0]["physical_id"]})
        rows, summary = endpoints.score(wires, jobs, cuts, sum(typical.bind(physical).lengths))
        for row, (p, q, _, _) in zip(rows, cuts, strict=True):
            row["p"], row["q"] = list(map(str, p)), list(map(str, q))
        data[name] = {"wires": [records.sha(path) for path in paths], "summary": summary, "rows": rows}
        print(name, {fmt: [item[k] for k in ("probes_pass", "ordered_pair", "within_width", "pass")]
                     for fmt, item in summary.items()}, flush=True)
        triangles.TriangleMesh.vertex.cache_clear()
    return records.sealed({"schema": "uru.02g3.fresh-chord.v1", "cases": data, "solid_export": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("previous", "kit", "directory", "output"):
        parser.add_argument("--"+option, type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    product = run(args.previous, args.kit, args.directory)
    if args.verify:
        if records.encoded(product) != args.output.read_bytes():
            raise ValueError("fresh measurements changed")
    else:
        with args.output.open("xb") as stream:
            stream.write(records.encoded(product))
