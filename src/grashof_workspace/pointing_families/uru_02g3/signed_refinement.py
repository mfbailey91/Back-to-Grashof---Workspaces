"""Negative-sheet diagnostic meshes, with independent physical and triangle interval checks."""
import itertools
from fractions import Fraction as Q

import numpy as np

from ..uru_02f._predicate_math import trig
from ..uru_02f5f import domain, edges, verify_edges
from ..uru_02f5g.scope import ARMS, BASE, admits, profile
from ..uru_02g2 import records
from ..uru_02g2.sections import assets, signed_surface
from ..uru_02g_atlas import signed

# y, z, closed test strip in x, required full-pointing grade, source chart digest
CUTS = {
    "06": (".029868", ".70157272", "-1.01847034", "-1.01845480", "NO",
           "8c3eb48a5f9d5f88be4b7783d70dbf4edb24c6d750c0258106a82d40abb98098"),
    "10": (".08405", ".85755389", "-.631949", "-.631870", "YES",
           "1980f39f4e38a09c408242c74f49bec3da7c37bdbe6ca50f9efa9d70570b4248"),
}
LEVELS = ((2, 48, 20), (4, 96, 40), (8, 144, 80))


def certify(arm):
    """Prove each entire strip using closed shell bounds and strict mixed-band separation."""
    y, z, left, right = map(Q, CUTS[arm][:4])
    grade = CUTS[arm][4]
    lengths = ARMS[arm]
    a, b, c = lengths
    shape = domain.geometry(lengths)
    rmin = domain.exact_root(right**2 + y*y + z*z).lo
    rmax = domain.exact_root(left**2 + y*y + z*z).hi
    if not ((shape.corrected_lower or shape.radial_lower).hi < rmin <= rmax < shape.radial_upper.lo):
        raise ValueError("radial shell does not cover strip")
    # A point outside the wedge is already excluded. For YES require it throughout.
    if grade == "YES":
        cos, sin = trig(Q(13), True)
        K = a*a-b*b
        if (K <= 0 or rmin <= c or -right*sin.lo-y*cos.hi <= c or
                max((s+K/s)/(2*a) for s in (rmin-c, rmax+c)) >= trig(Q(10), True)[0].lo):
            raise ValueError("wedge or simultaneous shoulder loss unresolved")
    pending = [(left, right, 0)]
    leaves = []
    while pending:
        lo, hi, depth = pending.pop()
        span = [hi*hi+y*y+z*z, lo*lo+y*y+z*z]
        packet = edges.produce(lengths, span, height=z, budget=64)
        bound = verify_edges.check(lengths, span, packet)
        if not bound:
            raise ValueError("unverified band")
        lower, upper = (tuple(map(Q, bound[k])) for k in ("L", "U"))
        margin = min(z-lower[1], upper[0]-z) if grade == "NO" else lower[0]-abs(z)
        if margin > 0:
            leaves.append([str(lo), str(hi), str(margin)])
        elif depth >= 12:
            raise ArithmeticError("OPEN band at depth limit")
        else:
            mid = (lo+hi)/2
            pending.extend(((mid, hi, depth+1), (lo, mid, depth+1)))
    return {"y": str(y), "z": str(z), "x": [str(left), str(right)], "grade": grade,
            "subintervals_and_strict_margins": leaves}


def mesh_for(arm, source, level):
    factor, nz, nphi = LEVELS[level-1]
    c = float(ARMS[arm][-1])
    builder = signed.Geometry()
    marks = {k: Q(v["estimate"]) for k, v in source["scope"]["events"].items()}
    counts = {}
    for entry in source["charts"]:
        if entry["name"] == "positive":
            continue
        old = tuple(map(Q, entry["radial_rows"]))
        rows = []
        for lo, hi in itertools.pairwise(old):
            # Re-evaluate mixed and shoulder extrema at every new radius. Shared
            # chart knots are retained exactly, including central joins and births.
            for i in range(factor):
                radius = lo + (hi-lo)*i/factor
                rows.append((float(radius), *signed.row_band(ARMS[arm], arm, radius, entry["mode"], marks)[:4]))
        rows.append((float(old[-1]), *signed.row_band(ARMS[arm], arm, old[-1], entry["mode"], marks)[:4]))
        counts[entry["mode"]] = len(rows)
        signed_surface.sweep(builder, rows, -1, c, nz, nphi, entry["name"], entry["mode"], stable=True)
    return builder.mesh(), counts


def intervals(mesh, y, z):
    """Oriented, exact x intersections on binary vertices. Fail closed on ambiguous cuts."""
    if not len(mesh.faces) or not np.all(mesh.vertices[:, 0] < 0):
        raise ValueError("expected a negative-sheet mesh")
    hits = []
    for first in range(0, len(mesh.faces), 65536):
        tri = np.asarray(mesh.vertices[mesh.faces[first:first+65536]], dtype=float)
        keep = np.ones(len(tri), bool)
        for j, q in ((1, y), (2, z)):
            keep &= ((tri[:, :, j].min(axis=1) <= np.nextafter(float(q), np.inf)) &
                     (tri[:, :, j].max(axis=1) >= np.nextafter(float(q), -np.inf)))
        for face in tri[keep]:
            a, b, c = (tuple(map(Q, v)) for v in face)
            e, f = (tuple(i-j for i, j in zip(h, a)) for h in (b, c))
            det = e[1]*f[2]-e[2]*f[1]
            if not det:
                raise ArithmeticError("degenerate projected cut")
            u = ((y-a[1])*f[2]-(z-a[2])*f[1])/det
            v = (e[1]*(z-a[2])-e[2]*(y-a[1]))/det
            if min(u, v, 1-u-v) < 0:
                continue
            if min(u, v, 1-u-v) == 0:
                raise ArithmeticError("vertex or edge contact needs separate treatment")
            hits.append((a[0]+u*e[0]+v*f[0], 1 if det > 0 else -1))
    hits.sort()
    if ([i for _, i in hits] != [-1, 1]*(len(hits)//2) or
            any(a[0] >= b[0] for a, b in itertools.pairwise(hits))):
        raise ValueError("ambiguous material winding")
    return [(a[0], b[0]) for a, b in zip(hits[::2], hits[1::2])]


def agrees(segments, control):
    a, b = map(Q, control["x"])
    if control["grade"] == "NO":
        return all(r < a or l > b for l, r in segments)
    return any(l < a and r > b for l, r in segments)


def run(older, out, verify):
    results = {}
    for arm in CUTS:
        case = arm + "-narrow"
        file = older / "stages/02G.1/levels" / case / (case + "-FL-L3.json")
        model = admits(profile(ARMS[arm], BASE))
        if records.sha(file) != CUTS[arm][-1] or records.read(file)["physical_id"] != model.identity:
            raise ValueError("wrong profile, chart or parent")
        source = records.read(file)["evidence"]
        control = certify(arm)
        levels = []
        for level in range(1, len(LEVELS)+1):
            mesh, counts = mesh_for(arm, source, level)
            key = f"{case}-negative-FL-L{level}"
            desc = {"level": level, "key": key, "mesh": f"assets/{key}.js", "obj": f"assets/{key}.obj",
                        "triangles": len(mesh.faces)}
            if not verify:
                assets.candidate(out, case+"-negative", "FL", level, mesh)
            js, obj = assets.readback(out, desc, "FL")
            if (not np.array_equal(js.vertices, mesh.vertices.astype("<f4")) or
                    not np.array_equal(js.faces, mesh.faces) or len(js.points)):
                raise ValueError("wire does not reproduce physical rows")
            y, z = Q(control["y"]), Q(control["z"])
            observations = {}
            for zcut in (z, -z):
                # Coordinates and triangles of both decoded formats were compared
                # exactly. Read each again to retain individual membership checks.
                spans = [intervals(m, y, zcut) for m in (js, obj)]
                if spans[0] != spans[1]:
                    raise ValueError("cut differs between formats")
                observations[str(zcut)] = {"matches_strip": agrees(spans[0], control),
                                            "x_intervals": [list(map(str, v)) for v in spans[0]]}
            print(case, level, {k: v["matches_strip"] for k, v in observations.items()}, flush=True)
            levels.append(dict(**desc, radial_rows=counts, cuts=observations,
                               hashes={k: records.sha(out/desc[k]) for k in ("mesh", "obj")}))
        results[case] = {"physical_id": model.identity, "control": control, "levels": levels,
                             "final_strip_pass": all(r["matches_strip"] for r in levels[-1]["cuts"].values()),
                             "solid_export": False, "whole_surface": "PARTIAL"}
    data = records.sealed({"schema": "uru.02g3.negative-strips.v1", "cases": results})
    path = out/"strips.json"
    if verify:
        if path.read_bytes() != records.encoded(data):
            raise ValueError("strip readback changed")
    else:
        records.write(path, data)
    return data
