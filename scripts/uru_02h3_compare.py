#!/usr/bin/env python3
"""Read sealed B-rep meshes and compare finite sections against Arm 02 controls."""

import argparse
import csv
from bisect import bisect_right
from collections import Counter
from fractions import Fraction as Q
from io import StringIO
from itertools import pairwise, product
from math import isfinite, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2 import triangles as vec
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02h import challenges, comparison
from grashof_workspace.pointing_families.uru_02h.brep import arm02, sections

CASE = "02-typical90"
SCHEMA = "uru.02h3.arm02-section-comparison.v1"
LINE_WINDOWS = (
    ("true-gap", "-99/100", "genuine-gap"),
    ("false-gap-first", "-3927/4000", "false-gap"),
    ("false-gap-nearest", "-9817693/10000000", "false-gap"),
)
FORMATS = ("binary64", "JS", "OBJ")


def line_identity(row):
    r = row["reference"]
    return vec.vector(r["start"]), vec.vector(r["finish"])


def line_roster(rows):
    """Find the named physical experiments in the 02H.1 sealed roster."""
    letters = {1: "p", -1: "n"}
    lookup = {}
    for row in rows["lines"]:
        if "start" not in row["reference"]:
            continue
        key = line_identity(row)
        lookup.setdefault(key, []).append(row)
    selected = []
    for tag, x, archived_group in LINE_WINDOWS:
        for sy, sz, reverse in product((1, -1), (1, -1), (False, True)):
            p = (Q(x), Q(0), sz*Q(8, 5))
            q = (Q(x), sy*Q(3, 10), sz*Q(8, 5))
            if reverse:
                p, q = q, p
            candidates = lookup[(p, q)]
            if (sy, sz, reverse) == (1, 1, False):
                base, = (row for row in candidates if row["group"] == archived_group)
            else:
                base, = (row for row in candidates if row["source"] == "02H.0-registered")
            label = f"{tag}-{letters[sy]}{letters[sz]}" + ("-reverse" if reverse else "")
            selected.append({"tag": label, "family": tag, "physical": base, "direction": [list(map(str, v))
                                                                                         for v in (p, q)]})
    limit, = (row for row in rows["lines"] if row["group"] == "limits"
              and line_identity(row)[0][0] != -1)
    p, q = line_identity(limit)
    selected.append({"tag": "rational-near-tangent", "family": "rational-near-tangent", "physical": limit,
                     "direction": [list(map(str, v)) for v in (p, q)]})
    return selected


def analytical_line(graph, row):
    p, q = row["direction"]
    packet = sections.line(graph, p, q)
    sections.reopen(graph, packet)
    events = packet["events"]
    if packet["status"] != "ACCEPT":
        raise ValueError(f"direction has open analytical authority at {row['tag']}")
    brackets = [event["parameter"] for event in events
                if {event["left"], event["right"]} == comparison.CELLS]
    probes = [["0", events[0]["point"]], ["1", events[-1]["point"]]]
    for left, right in pairwise(events):
        before, after = Q(left["parameter"][1]), Q(right["parameter"][0])
        if before < after and left["right"] == right["left"]:
            probes.append([str((before+after)/2), left["right"]])
    ref = {
        "status": packet["status"], "start": p, "finish": q, "brackets": brackets,
        "probes": sorted(probes, key=lambda item: Q(item[0])),
        "contacts": [events[i]["parameter"] for i in packet["contacts"]],
        "endpoint_contacts": [event["parameter"][0] for event in events
                              if event["request"] and "interior" not in event["request"]
                              and event["point"] == "YES" and event["features"]],
        "two_yes_tangencies": [event["parameter"] for event in events if event["features"]
                               and event["left"] == event["point"] == event["right"] == "YES"],
    }
    direction = vec.subtract(vec.vector(q), vec.vector(p))
    length = sqrt(float(vec.dot(direction, direction)))
    intervals = [[events[s["start"]]["parameter"], events[s["finish"]]["parameter"]]
                 for s in packet["intervals"]]
    gaps = [[str(Q(b[0][0])-Q(a[1][1])), str(Q(b[0][1])-Q(a[1][0]))]
            for a, b in pairwise(intervals)]
    payload = {"brep": packet, "finite_scoring_reference": ref, "line_length_model_units": length,
               "span_count": len(intervals), "gap_parameter_enclosures": gaps,
               "gap_model_unit_estimates": [[float(Q(t))*length for t in band] for band in gaps]}
    return payload


def interval_diagnostic(raw, length):
    """Recover observed positive-length spans only from a decisive wire partition."""
    if raw is None:
        return {"status": "UNAVAILABLE", "spans": None, "interior_gaps": None}
    roots = list(map(Q, raw["crossings"]))
    closure = raw.get("boundary_status", raw["status"])
    if (closure != "OK" or raw["coplanar_candidates"]
            or not all(a < b for a, b in pairwise([Q(0), *roots, Q(1)]))):
        return {"status": "OPEN", "spans": None, "interior_gaps": None}
    candidates = set()
    for t, grade in raw["samples"]:
        t = Q(t)
        if grade not in comparison.CELLS or t in roots:
            continue
        candidates.add((grade == "YES") != bool(bisect_right(roots, t) % 2))
    if len(candidates) != 1:
        return {"status": "OPEN", "spans": None, "interior_gaps": None}
    initial, = candidates
    ends = [Q(0), *roots, Q(1)]
    spans = [(a, b) for i, (a, b) in enumerate(pairwise(ends)) if initial != bool(i % 2)]
    gaps = [b[0] - a[1] for a, b in pairwise(spans)]
    neighborhoods = ["YES" if initial else "NO", "YES" if initial != bool(len(roots) % 2) else "NO"]
    point_hits = {Q(t) for t in raw["endpoint_hits"]}
    typed = "two_yes_tangencies" in raw
    return {
        "status": "OBSERVED", "span_count": len(spans), "spans": [list(map(str, v)) for v in spans],
        "span_width_model_unit_estimates": [length*float(b-a) for a, b in spans],
        "interior_gaps": list(map(str, gaps)), "gap_width_model_unit_estimates": [length*float(w) for w in gaps],
        "endpoint_neighbor_grades": neighborhoods,
        "endpoint_point_grades": ["YES" if i in point_hits else grade for i, grade in enumerate(neighborhoods)],
        "physical_endpoint_hits": raw["endpoint_hits"], "isolated_contacts": raw["contacts"] if typed else None,
        "legacy_untyped_contacts": raw["contacts"] if not typed else None,
        "internal_touches": raw.get("two_yes_tangencies"),
    }


def measure_line(mesh, index, reference, scale):
    ref = reference["finite_scoring_reference"]
    raw = comparison.observe_line(index, mesh, ref)
    if index is not None and raw["boundary_status"] == "OK":
        p, q = vec.vector(ref["start"]), vec.vector(ref["finish"])
        breaks = [Q(0), *map(Q, raw["crossings"]), Q(1)]
        # Additional observed cells prevent a thin gap between reference
        # probes from disappearing in the descriptive interval ledger.
        for start, end in pairwise(breaks):
            length = end - start
            for t in (start+length/2, start+length/3, start+2*length/3):
                observed = index.membership(vec.segment_point(p, q, t))
                if observed in comparison.CELLS:
                    raw["samples"].append([str(t), observed])
                    break
    return {"score": comparison.line_grade(ref, raw, scale), "wire": raw,
            "intervals": interval_diagnostic(raw, reference["line_length_model_units"])}


def crossing_snapshot(index, body, reference, observation):
    ref = reference["finite_scoring_reference"]
    if not observation["wire"]["crossings"] or observation["score"]["grade"] == "PASS":
        return None
    p, q = vec.vector(ref["start"]), vec.vector(ref["finish"])
    hits, coplanar = index.intersections(p, q)
    snapshots = []
    for t in map(Q, observation["wire"]["crossings"]):
        triangles = []
        for hit in hits[t]:
            i = hit["face"]
            vertices = tuple(map(int, index.faces[i]))
            triangles.append({"triangle": i, "face": body["triangle_faces"][i], "uv": body["triangle_uv"][i],
                              "vertices": [list(map(str, index.vertex(v))) for v in vertices],
                              "vertex_ancestry": [body["vertex_ancestry"][v] for v in vertices],
                              "triangle_orientation_in_cut": hit["orientation"]})
        snapshots.append({"parameter": str(t), "xyz": list(map(str, vec.segment_point(p, q, t))),
                          "triangles": triangles})
    return {"request": [ref["start"], ref["finish"]], "analytical_root_brackets": ref["brackets"],
            "analytic_span_count": reference["span_count"], "observed_roots": snapshots,
            "coplanar_candidates": coplanar}


def load_candidate(directory, boundary, physical):
    path = records.member(directory, "candidate.json")
    wire_path = records.member(directory, "wires/wire.json")
    candidate = records.unseal(records.read(path))
    packet = records.read(wire_path)
    wire = records.unseal(packet)
    if (candidate["boundary_sha256"], candidate["physical_id"]) != (boundary, physical):
        raise ValueError("mesh candidate detached from its admitted analytical graph")
    if wire["candidate_file_sha256"] != records.sha(path):
        raise ValueError("candidate changed after wire sealing")
    if (wire["boundary_sha256"], wire["physical_id"], wire["coordinate_transform"]) != (
        boundary, physical, {"scale": ["1", "1", "1"], "offset": ["0", "0", "0"]},
    ):
        raise ValueError("unexpected physical wire binding or model-coordinate transform")
    descriptor = wire["wire"]
    js = records.member(wire_path.parent, descriptor["mesh"])
    obj = records.member(wire_path.parent, descriptor["obj"])
    if {"JS": records.sha(js), "OBJ": records.sha(obj)} != wire["format_sha256"]:
        raise ValueError("wire changed after sealing")
    xyz = np.asarray(candidate["vertices"], dtype=float)
    faces = np.asarray(candidate["triangles"], dtype=np.int64)
    source = vec.TriangleMesh(xyz, faces, np.empty((0, 3)))
    meshes = {"binary64": source, "JS": vec.wire_mesh(js, descriptor["key"]), "OBJ": vec.obj_mesh(obj, "FL")}
    if meshes["OBJ"] is None or any(not np.array_equal(v.faces, faces) for v in meshes.values()):
        raise ValueError("source and wire incidence are not identical")
    return candidate, wire, packet["sha256"], meshes


def geometry_grade(verification, item, wire):
    status = {}
    for fmt in ("source", "JS", "OBJ"):
        stem = f"L{item['level']}-wires-{fmt}"
        full = (verification/f"{stem}-full.json").is_file()
        filename = f"{stem}-full.json" if full else f"{stem}.json"
        packet = records.read(records.member(verification, filename))
        body = records.unseal(packet)
        keys = ("boundary_sha256", "candidate_file_sha256", "physical_id", "format_sha256")
        if (body["level"] != item["level"] or any(body[k] != wire[k] for k in keys)
                or body["records"].keys() != {fmt}):
            raise ValueError("mesh geometry audit binds different candidate bytes")
        read = body["records"][fmt]
        if (read["exact_geometry"]["checked_faces"] != len(item["triangles"])
                or (full and read["pair_budget"] is not None)):
            raise ValueError("geometry audit has another triangle count")
        status[fmt] = {"name": filename, "sha256": packet["sha256"], "status": read["status"]}
    overall = next(level for level in ("REJECT", "PARTIAL", "ACCEPT")
                   if any(v["status"] == level for v in status.values()))
    return overall, status


def axial_pole_bounds(mesh):
    """Compare the actual stored vertical extrema with the exact pole heights."""
    rows = []
    outer = Q(13, 5)
    for sign in (-1, 1):
        values = sign*mesh.xyz[:, 2]
        candidates = np.flatnonzero(values == values.max())
        high = max(sign*mesh.vertex(int(i))[2] for i in candidates)
        pole_vertices = [int(i) for i in candidates if sign*mesh.vertex(int(i))[2] == high]
        rows.append({
            "z_sign": sign, "physical_plane_at": str(sign*outer), "stored_signed_extreme": str(high),
            "signed_delta_model_units": str(high-outer), "extreme_vertices": pole_vertices,
            "relationship": "SHORT_OF_PLANE" if high < outer else "BEYOND_PLANE" if high > outer else "EXACT",
        })
    return rows


def historical_plane_roster(graph, roster):
    annotated = []
    for row in roster["planes"]:
        if row["source"] != "02G.5-plane-roster":
            continue
        meta = row["plane"]
        plane = Plane.create(meta["normal"], meta["offset"])
        if plane.wire() != meta:
            raise ValueError("sealed ordered section basis differs from readback")
        exact = sections.plane(graph, meta["normal"], meta["offset"])
        sections.reopen(graph, exact)
        annotated.append({"request": row, "analytical_section": exact})
    if len(annotated) != 33 or sum(row["request"]["historical_reference_present"] for row in annotated) != 20:
        raise ValueError("historical section denominator changed")
    return annotated


def measure_planes(mesh, roster, scale):
    measured = []
    for row in roster:
        request = row["request"]
        plane = Plane.create(request["plane"]["normal"], request["plane"]["offset"])
        if not request["historical_reference_present"]:
            measured.append({"request_id": request["request_id"], "status": "REFERENCE_UNAVAILABLE",
                             "analytical_status": row["analytical_section"]["status"], "measurement": None})
            continue
        measure = comparison.observe_plane(mesh, plane, request["reference"], scale)
        independent = request["independent_reference"]
        if independent and independent["status"] == "MEASURED":
            measure["against_independent_quadrature"] = comparison.area_grade(
                measure["observed_area_model2"], independent, scale,
            )
        measured.append({"request_id": request["request_id"], "status": "OBSERVED",
                         "analytical_status": row["analytical_section"]["status"], "measurement": measure})
    return measured


def measure_b(directory, verification, boundary, physical, line_refs, plane_refs, scale):
    item, wire, envelope, meshes = load_candidate(directory, boundary, physical)
    geometry, audited = geometry_grade(verification, item, wire)
    measurements = {}
    for fmt in FORMATS:
        mesh = meshes[fmt]
        index = comparison.index_wire(mesh)
        lines = {k: measure_line(mesh, index, r, scale) for k, r in line_refs.items()}
        for kind, _, _ in LINE_WINDOWS:
            k = kind+"-pp"
            snap = crossing_snapshot(index, item, line_refs[k], lines[k])
            if snap:
                lines[k]["counterexample"] = snap
        planes = measure_planes(mesh, plane_refs, scale)
        area = comparison.area_summary(row["measurement"] for row in planes if row["measurement"])
        measurements[fmt] = {"lines": lines, "planes": planes, "twenty_plane_historical_area": area,
                             "exact_pole_height_comparisons": axial_pole_bounds(mesh)}
        vec.TriangleMesh.vertex.cache_clear()
    return {"id": f"B-L{item['level']}", "method": "B", "variant": "B-rep", "level": item["level"],
            "triangles": len(item["triangles"]), "candidate_file_sha256": wire["candidate_file_sha256"],
            "format_sha256": wire["format_sha256"], "wire_envelope_sha256": envelope,
            "target_model_unit": item["target_model_unit"], "geometric_status": geometry,
            "geometry_receipts": audited, "measurements": measurements}


def historical_rows(h1, corrected, chosen, line_refs):
    scores = h1/"results/comparison"
    summary = records.unseal(records.read(records.member(scores, "summary.json")))
    comparison_name = "results/timing-comparison.json"
    comparison_path = records.member(corrected, comparison_name)
    handoff = records.read(records.member(corrected, "handoff.json"))
    recorded, = (item["sha256"] for item in handoff["evidence"] if item["path"] == comparison_name)
    if records.sha(comparison_path) != recorded:
        raise ValueError("corrected baseline geometry audit differs from its handoff")
    audited = records.read(comparison_path)
    audit_map = {(r["method"], r["variant"], r["level"]):r["geometric_status"] for r in audited["rows"] if r["case"] == CASE}
    results = []
    for card in summary["observations"]:
        if card["case"] != CASE:
            continue
        path = records.member(scores, card["id"]+".json")
        packet = records.read(path)
        saved = records.unseal(packet)
        if packet["sha256"] != card["sha256"] or saved["candidate"]["triangles"] != card["triangles"]:
            raise ValueError("historical observations differ from their common score receipt")
        revised = records.unseal(records.read(records.member(corrected, f"results/scores-v2/{card['id']}.json")))
        if revised["historical_sha256"] != packet["sha256"]:
            raise ValueError("corrective overlay binds another historical score")
        formats = {}
        for fmt, body in saved["formats"].items():
            indexed = {(r["request_id"], r["source"], r["group"], r["historical_id"]):r for r in body["lines"]}
            changed = {r["request_id"]:r for r in revised["formats"][fmt]["changed_verdicts"]}
            lines = {}
            for row in chosen:
                r = row["physical"]
                physical_key = tuple(r[k] for k in ("request_id", "source", "group", "historical_id"))
                value = indexed[physical_key]
                correction = changed.get(r["request_id"])
                if correction:
                    wire, score = correction["wire"], correction["after"]
                else:
                    wire, score = value["wire"], value["score"]
                lines[row["tag"]] = {"wire": wire, "score": score,
                                     "intervals": interval_diagnostic(wire, line_refs[row["tag"]]["line_length_model_units"])}
            formats[fmt] = {"lines": lines, "twenty_plane_historical_area": body["historical_area"],
                            "wire_sha256": body["wire_sha256"]}
        results.append({**{k:card[k] for k in ("id", "level", "method", "variant", "triangles")},
                        "geometric_status": audit_map[(card["method"], card["variant"], card["level"])],
                        "construction_status": card["status"], "historical_score_sha256": packet["sha256"],
                        "measurements": formats})
    return results, records.sha(comparison_path)


def convergence_rows(experiments, tags):
    for row in experiments:
        for fmt, measured in row["measurements"].items():
            for tag in tags:
                line = measured["lines"][tag]
                partition = line["intervals"]
                gaps = partition.get("gap_width_model_unit_estimates")
                yield {
                    "candidate": row["id"], "method": row["method"], "variant": row["variant"],
                    "level": row["level"], "triangles": row["triangles"], "format": fmt, "cut": tag,
                    "status": partition["status"], "spans": partition.get("span_count"),
                    "interior_gap_total_model_units": sum(gaps) if gaps is not None else None,
                    "grade": line["score"]["grade"], "geometry": row.get("geometric_status"),
                }


def csv_bytes(rows):
    with StringIO(newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        return stream.getvalue().encode()


def figure(path, rows, truths):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.lines import Line2D

    palette = {"B": "#007a72", "C": "#aa5c34", "C1": "#735395", "V": "#456f91"}
    markers = {"binary64": "o", "JS": "s", "OBJ": "^"}
    captions = {
        "true-gap-pp": "True gap\nx = −0.99",
        "false-gap-first-pp": "Connected cut\nx = −0.98175",
        "false-gap-nearest-pp": "Connected near onset\nx = −0.9817693",
    }
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.7), sharex=True, layout="constrained")
    fig.suptitle("Arm 02 Typical90 lateral sections", color="#153244", fontsize=17, fontweight="bold")
    for panel, (tag, caption) in zip(axes, captions.items(), strict=True):
        panel.set_title(caption, loc="left", color="#264757", fontweight="bold")
        panel.axhline(truths[tag], color="#162c38", linewidth=1.0, linestyle="--", zorder=1)
        for method in ("V", "C", "C1", "B"):
            observed = [r for r in rows if r["method"] == method and r["cut"] == tag
                        and r["interior_gap_total_model_units"] is not None]
            for fmt in FORMATS:
                format_rows = [r for r in observed if r["format"] == fmt]
                if not format_rows:
                    continue
                for r in format_rows:
                    if not isfinite(r["interior_gap_total_model_units"]):
                        raise ValueError("nonfinite mesh convergence result")
                panel.scatter([r["triangles"] for r in format_rows],
                              [r["interior_gap_total_model_units"] for r in format_rows],
                              color=palette[method], marker=markers[fmt], s=33 if method == "B" else 16,
                              alpha=.85 if method == "B" else .32, zorder=3 if method == "B" else 2)
                if method == "B":
                    format_rows.sort(key=lambda r: r["level"])
                    panel.plot([r["triangles"] for r in format_rows],
                               [r["interior_gap_total_model_units"] for r in format_rows],
                               color=palette[method], linewidth=.8, alpha=.45, zorder=2)
        panel.set_xscale("log")
        if tag != "true-gap-pp":
            panel.set_yscale("symlog", linthresh=1e-5)
        panel.set_xlabel("Triangles")
        panel.grid(alpha=.17)
    axes[0].set_ylabel("Total interior gap width (model units)")
    handles = [Line2D([], [], marker="o", color=color, linestyle="", label=label)
               for label, color in palette.items()]
    handles.append(Line2D([], [], color="#162c38", linestyle="--", label="Exact reference"))
    handles.extend(Line2D([], [], marker=marker, color="#536473", linestyle="", label=fmt)
                   for fmt, marker in markers.items())
    fig.legend(handles=handles, frameon=False, loc="outside lower center", ncol=len(handles))
    fig.savefig(path, dpi=170)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    for flag in ("parent", "corrected", "h1", "verification", "output"):
        parser.add_argument(f"--{flag}", required=True, type=Path)
    parser.add_argument("--candidates", nargs="+", required=True, type=Path)
    args = parser.parse_args()

    graph_path = records.member(args.parent, "results/arm/graph.json")
    parent = records.read(graph_path)
    parent_graph = records.unseal(parent)
    graph, physical = parent_graph["graph"], parent_graph["physical"]
    arm02.reopen(graph, physical)
    sealed = records.read(records.member(args.h1, "requests/comparison.json"))
    roster = records.unseal(sealed)["cases"][CASE]
    requests = line_roster(roster)
    for row in requests:
        if challenges.segment_key(roster["physical_id"], *row["direction"]) != row["physical"]["request_id"]:
            raise ValueError("comparison cut identity differs from the sealed roster")
    line_refs = {r["tag"]: analytical_line(graph, r) for r in requests}
    planes = historical_plane_roster(graph, roster)
    scale = sum(map(Q, physical["abc"]))
    baseline, audit = historical_rows(args.h1, args.corrected, requests, line_refs)
    active = []
    for directory in args.candidates:
        result = measure_b(directory, args.verification, records.digest(graph), roster["physical_id"],
                           line_refs, planes, scale)
        active.append(result)
        print(f"Compared {result['id']} across source, JS and literal OBJ.", flush=True)
    models = sorted(active, key=lambda row: row["level"])
    if len({row["level"] for row in models}) != len(models):
        raise ValueError("duplicate B-rep candidate level")
    focus = [tag+"-pp" for tag, _, _ in LINE_WINDOWS]
    rows = list(convergence_rows(baseline+models, focus))
    size_pairs = {}
    for item in models:
        size_pairs[item["id"]] = {}
        for method in ("V", "C", "C1"):
            pool = [record for record in baseline if record["method"] == method]
            nearest = min(pool, key=lambda old: (abs(item["triangles"]-old["triangles"]), old["id"]))
            size_pairs[item["id"]][method] = {"closest": nearest["id"],
                "triangle_ratio": min(item["triangles"], nearest["triangles"])/max(item["triangles"], nearest["triangles"]),
                "same_level": [old["id"] for old in pool if item["level"] == old["level"]]}
    packet = records.sealed({
        "schema": SCHEMA, "parent_envelope_sha256": parent["sha256"], "roster_sha256": sealed["sha256"],
        "corrective_geometry_audit_sha256": audit, "line_requests": requests, "analytical_lines": line_refs,
        "plane_requests": planes, "baseline": baseline, "boundary_meshes": models, "matching": size_pairs,
        "controls": {"physical_lines": len(line_refs), "historical_area_requests": 20,
                     "unscored_historical_and_oblique_requests": 13,
                     "convergence_observations": Counter(x["status"] for x in rows)},
        "authority": "Analytical B-rep determines physical sections. Mesh observations independently describe each wire.",
    })
    score_path = args.output/"section-comparison.json"
    plot_path = args.output/"arm02-lateral-convergence.png"
    truth = {tag: sum(sum(pair)/2 for pair in line_refs[tag]["gap_model_unit_estimates"]) for tag in focus}
    csv_path = args.output/"convergence.csv"
    if args.action == "verify":
        if records.encoded(records.read(score_path)) != records.encoded(packet):
            raise ValueError("finite section comparison changed on readback")
        if csv_path.read_bytes() != csv_bytes(rows):
            raise ValueError("plot data changed after comparison")
        with TemporaryDirectory() as tmp:
            plot = Path(tmp)/plot_path.name
            figure(plot, rows, truth)
            if plot_path.read_bytes() != plot.read_bytes():
                raise ValueError("convergence plot differs from its reopened section data")
    else:
        args.output.mkdir()
        with score_path.open("xb") as stream:
            stream.write(records.encoded(packet))
        with csv_path.open("xb") as stream:
            stream.write(csv_bytes(rows))
        figure(plot_path, rows, truth)
    print(f'{args.action} checked {len(models)} B-rep levels, {len(line_refs)} line controls and {len(planes)} section planes.')


if __name__ == "__main__":
    main()
