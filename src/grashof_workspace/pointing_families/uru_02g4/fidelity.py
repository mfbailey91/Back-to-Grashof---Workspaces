"""Compare numerical surfaces to checked cuts without promoting them to solids."""
from fractions import Fraction as Q
from itertools import pairwise
from math import sqrt

import numpy as np
from scipy.spatial import cKDTree

from ..uru_02f5d.reconstruct.topology import Mesh, audit
from ..uru_02f5e.contour_study import closest_triangle
from ..uru_02f5e.typical_verify import read_point
from ..uru_02g2 import records, triangles as V
from ..uru_02g2.sections import assets, reach_distance, typical
from ..uru_02g2.surface_checks import audit_layer
from ..uru_02g3 import endpoints, rear_seam
from . import fresh

FORMATS = ("JS", "OBJ")


def wire_paths(directory, name, level):
    key = f"{name}-FL-L{level}"
    return key, {fmt: records.member(directory, f"assets/{key}.{fmt.lower()}") for fmt in FORMATS}


def make_assets(units, output):
    from . import surface

    for _, case, profile, group in units:
        public_regressions = [endpoints.endpoints(row) for row in group]
        for level, mesh in enumerate(surface.levels(profile, public_regressions), 1):
            item = assets.candidate(output, case, "FL", level, mesh)
            print("mesh", item["key"], item["triangles"], flush=True)


def wire_hashes(directory, levels=(1, 2, 3)):
    return {f"{case}-FL-L{level}": {k: records.sha(path) for k, path in wire_paths(directory, case, level)[1].items()}
            for case in endpoints.ROSTER for level in levels}


def read_wires(directory, case, level):
    key, paths = wire_paths(directory, case, level)
    wires = rear_seam.open_wires(paths["JS"], paths["OBJ"], key)
    return key, paths, {name: endpoints.IndexedWire(wire) for name, wire in wires.items()}


def holdout_rows(frozen, case, profile):
    """Use every frozen holdout cut and its archived independently derived roots."""
    rows = []
    for row in frozen["cases"][case]["rows"]:
        p, q = map(V.vector, (row["p"], row["q"]))
        probes = {t: read_point(profile, V.segment_point(p, q, t))[1] for t in (Q(0), Q(1, 2), Q(1))}
        if list(probes.values()) != ["NO", "YES", "NO"]:
            raise ValueError("fixed 02G.3 holdout is detached from its physical task")
        bracket = [tuple(map(Q, interval)) for interval in row["brackets"]]
        rows.append((row, (p, q, probes, bracket)))
    if len(rows) != 60:
        raise ValueError("holdout must preserve all 60 cuts per profile")
    return rows


def measure_fresh(profile, roster, wires):
    oblique_rows, oblique_cuts, seam_rows = [], [], []
    scale = sum(map(Q, profile["abc"]))
    for row in roster["rows"]:
        p, q, probes = fresh.independently_check_probes(profile, row)
        if row["stratum"] == "oblique-rear":
            oblique_rows.append(row)
            oblique_cuts.append((p, q, probes, [tuple(map(Q, interval)) for interval in row["proof"]]))
        else:
            seam_rows.append(measure_seam(profile, row, wires, p, q, probes, scale))
    results, summary = endpoints.score(wires, oblique_rows, oblique_cuts, scale)
    return {"oblique_rear": {"summary": summary, "observations": results},
            "clipped_seam": {"checked": len(seam_rows), "observations": seam_rows,
                             "pass": {fmt: sum(row["formats"][fmt]["pass"] for row in seam_rows) for fmt in FORMATS}}}


def measure_seam(profile, row, wires, p, q, probes, scale):
    partition = typical.edge(typical.bind(profile), p, q, profile)
    marks = {Q(v["t"]): v["grade"] for v in partition["endpoints"]}
    brackets = []
    unresolved = any(grade == "OPEN" for grade in marks.values())
    for event in partition["events"]:
        if event["kind"] != "isolated":
            unresolved = True
            continue
        lo, hi = map(Q, event["range"])
        a, b = marks.get(lo), marks.get(hi)
        if a in ("YES", "NO") and b in ("YES", "NO") and a != b:
            brackets.append((lo, hi))
    length2 = V.dot(V.subtract(q, p), V.subtract(q, p))
    ordered = sorted(brackets)
    cells = [a[0]-b[1] for b, a in pairwise(ordered)]
    if ordered:
        cells.extend((ordered[0][0], 1-ordered[-1][1]))
    formats = {}
    for fmt, wire in wires.items():
        measured = wire.edge(p, q, probes)
        roots = list(map(Q, measured["crossings"]))
        match = not unresolved and len(roots) == len(ordered) and measured["status"] == "OK"
        errors = [max(abs(t-lo), abs(t-hi)) for t, (lo, hi) in zip(roots, ordered)] if match else []
        max_error = max(errors, default=Q(0))
        within_scale = match and max_error**2*length2 <= (scale/4000)**2
        within_width = match and (not cells or 0 < min(cells) and 10*max_error <= min(cells))
        samples = measured["samples"] == [[str(t), v] for t, v in probes.items()]
        formats[fmt] = {"wire": measured, "probe_match": samples, "ordered": match,
                        "within_absolute": within_scale, "within_local_width": within_width,
                        "maximum_endpoint_error_model": float(max_error)*sqrt(float(length2)) if match else None,
                        "pass": within_scale and within_width and samples}
    return {"edge_id": row["edge_id"], "physical_events": partition["events"], "formats": formats}


def rear_distances(profile, wires):
    """Measure both directions on the rear sphere patch. No global distance is inferred."""
    a, b, c = map(float, map(Q, profile["abc"]))
    radius = b-c
    accepted = []
    for sign in (-1, 1):
        center = np.array((0., 0., sign*a))
        for slope in (-.08, -.04, 0., .04, .08):
            for height in (.20, .37, .55, .69):
                direction = np.array((-1., slope, sign*height))
                normal = direction/np.linalg.norm(direction)
                inner = center + radius*(1-1e-5)*normal
                outer = center + radius*(1+1e-5)*normal
                if [read_point(profile, V.vector(map(float, p)))[1] for p in (inner, outer)] == ["YES", "NO"]:
                    accepted.append(center+radius*normal)
    if not accepted:
        raise ValueError("no sampled physical points on the chosen rear-cap chart")
    sample = np.asarray(accepted)
    results = {}
    for fmt, mesh in wires.items():
        faces = mesh.xyz[mesh.faces]
        center = faces.mean(axis=1)
        outer_bound = np.linalg.norm(faces-center[:, None, :], axis=2).max()
        tree, vertex_tree = cKDTree(center), cKDTree(mesh.xyz)
        upper = vertex_tree.query(sample)[0]
        toward_mesh = [closest_triangle(point, faces[tree.query_ball_point(point, distance+outer_bound+1e-12)])
                       for point, distance in zip(sample, upper, strict=True)]
        radial = center.copy()
        radial[:, 2] -= np.sign(center[:, 2])*a
        norms = np.linalg.norm(radial, axis=1)
        selected = np.flatnonzero((radial[:, 0] < -.65*radius) & (np.abs(radial[:, 1]) < .06*radius)
                                  & (np.abs(norms-radius) < .01*radius)
                                  & (np.abs(radial[:, 2]) < .65*radius))
        if len(selected) == 0:
            raise ValueError("no numerical face samples near the analytic rear cap")
        indices = selected[np.linspace(0, len(selected)-1, min(len(selected), 80), dtype=int)]
        toward_analytic = []
        for i in indices:
            anchor = np.array((0., 0., np.sign(center[i, 2])*a))
            normal = radial[i]/norms[i]
            p, q = (V.vector(map(float, anchor+radius*guard*normal)) for guard in (1-1e-5, 1+1e-5))
            if (read_point(profile, p)[1], read_point(profile, q)[1]) == ("YES", "NO"):
                toward_analytic.append(float(abs(norms[i]-radius)))
        results[fmt] = {"analytic_to_wire": toward_mesh, "wire_to_analytic": toward_analytic,
                        "maximum_model_distance": max(toward_mesh+toward_analytic)}
    return {"scope": "sampled points on the rear-cap patch only", "formats": results}


def containment(profile, rows, wires):
    """Compare positive wire probes with an independent positional predicate."""
    chart = reach_distance.admit(profile)
    observed = []
    for row in rows:
        p, q, probes = fresh.independently_check_probes(profile, row)
        for t, full in probes.items():
            if full == "OPEN":
                continue
            tip = V.segment_point(p, q, t)
            reach = reach_distance.evaluate(chart, profile, tip)["grade"]
            wire = {fmt: mesh.membership(tip) for fmt, mesh in wires.items()}
            observed.append({"edge_id": row["edge_id"], "t": str(t), "tip": list(map(str, tip)),
                             "physical_reach": reach, "physical_full": full, "mesh": wire})
    return {"scope": "finite shared physical queries", "observed": observed,
            "conflicts": sum(row["physical_reach"] == "NO" and "YES" in row["mesh"].values() for row in observed),
            "unresolved": sum(row["physical_reach"] == "OPEN" and "YES" in row["mesh"].values() for row in observed)}


def section_and_shape(profile, path, case, level):
    key, paths = wire_paths(path, case, level)
    wires = rear_seam.open_wires(paths["JS"], paths["OBJ"], key)
    shape = {k: audit(Mesh(w.xyz, w.faces, w.points)) for k, w in wires.items()}
    cuts = audit_layer(case, "FL", profile, paths["JS"], paths["OBJ"], key)
    return {"shape": shape, "cuts_and_volume": cuts}
