"""Reconstruct and separately qualify the 396 frozen Typical90 full-pointing cuts."""

import itertools
import json
from collections import Counter
from fractions import Fraction as Q
from math import sqrt

import numpy as np

from ..uru_02f5e.registry import physical_id
from ..uru_02f5e.typical_verify import read_point
from ..uru_02g2 import records, triangles
from ..uru_02g2.geometry_readback import edge_rows
from ..uru_02g2.sections import assets
from . import endpoint_mesh, rear_seam, review

ROSTER = {"01-typical90": 135, "02-typical90": 118, "06-typical90": 143}


def inputs(previous, kit):
    pinned = review.open_review(previous, kit)
    records_by_case = records.read(kit / "contracts/atlas_profiles.json")
    rows = [v for v in edge_rows(kit) if v["layer"] == "FL"]
    if Counter(v["case"] for v in rows) != ROSTER or len({v["edge_id"] for v in rows}) != sum(
        ROSTER.values()
    ):
        raise ValueError("incorrect registered cut population")
    for name in ROSTER:
        group = [v for v in rows if v["case"] == name]
        physical = records_by_case[name]["physical"]
        if any(v["physical_id"] != physical_id(physical) for v in group):
            raise ValueError("wrong physical identity")
        yield pinned, name, physical, group


def endpoints(row):
    probes = row["probes"]
    if probes[0]["t"] != "0" or probes[-1]["t"] != "1":
        raise ValueError("incomplete segment")
    return triangles.vector(probes[0]["tip"]), triangles.vector(probes[-1]["tip"])


def generate(previous, kit, directory):
    directory.mkdir(parents=True, exist_ok=False)
    for _, name, physical, group in inputs(previous, kit):
        segments = [endpoints(row) for row in group]
        for level, mesh in enumerate(endpoint_mesh.levels(physical, segments), 1):
            descriptor = assets.candidate(directory, name, "FL", level, mesh)
            print("generated", descriptor["key"], descriptor["triangles"], flush=True)


def physical_cut(profile, row, source):
    """Check sign-changing *physical* events, excluding inactive chart seams."""
    p, q = endpoints(row)
    part = source["affine_partition"]
    if (
        source["physical_id"] != row["physical_id"]
        or source["edge_id"] != row["edge_id"]
        or source["case"] != row["case"]
        or triangles.vector(part["origin"]) != p
        or triangles.vector(part["end"]) != q
        or physical_id(profile) != row["physical_id"]
    ):
        raise ValueError("detached physical bracket")
    marks = [(Q(m["t"]), m["grade"]) for m in part["endpoints"]]
    if (
        marks[0][0] != 0
        or marks[-1][0] != 1
        or any(not a < b for (a, _), (b, _) in itertools.pairwise(marks))
        or any(x not in ("NO", "YES") for _, x in marks)
    ):
        raise ValueError("invalid mark order or unproved physical sign")
    pairs = [(a, b) for (a, x), (b, y) in itertools.pairwise(marks) if x != y]
    if len(pairs) != 2 or pairs[0][1] >= pairs[1][0]:
        raise ValueError("expected two disjoint physical transitions")
    for a, b in pairs:
        matches = [
            e
            for e in part["events"]
            if e["range"] == [str(a), str(b)] and e["kind"] == "isolated" and e["closed"]
        ]
        if not matches or b - a > Q(1, 10**9):
            raise ValueError("unverified transition bracket")
        for t in (a, b):
            if read_point(profile, triangles.segment_point(p, q, t))[1] != dict(marks)[t]:
                raise ValueError("unverified bracket sign")
    probes = {}
    for sample in row["probes"]:
        t = Q(sample["t"])
        point = triangles.segment_point(p, q, t)
        grade = read_point(profile, point)[1]
        if (
            point != triangles.vector(sample["tip"])
            or grade != sample["grade"]
            or grade == "OPEN"
            or t in probes
            or not 0 <= t <= 1
        ):
            raise ValueError("invalid physical probe")
        probes[t] = grade
    return p, q, probes, pairs


def assess(p, q, probes, brackets, measurement, scale):
    """Use exact rational bounds. Keep the along-line budget separate from Hausdorff distance."""
    crossing = list(map(Q, measurement["crossings"]))
    clean = (
        measurement["status"] == "OK"
        and not measurement["contacts"]
        and not measurement["coplanar_candidates"]
        and not measurement["endpoint_hits"]
        and len(crossing) == 2
        and 0 < crossing[0] < crossing[1] < 1
    )
    samples = measurement["samples"] == [[str(t), g] for t, g in probes.items()]
    result = {
        "wire": measurement,
        "probes_pass": samples,
        "ordered_pair": clean,
        "within_width": False,
        "within_scale": False,
        "pass": False,
    }
    if not clean:
        return result
    width = brackets[1][0] - brackets[0][1]
    if width <= 0:
        raise ValueError("unisolated physical interval")
    length2 = sum((a - b) ** 2 for a, b in zip(p, q, strict=True))
    errors = [max(abs(t - a), abs(t - b)) for t, (a, b) in zip(crossing, brackets, strict=True)]
    error = max(errors)
    within_width = 10 * error <= width
    within_scale = error**2 * length2 <= (scale / 4000) ** 2
    result.update(
        endpoint_error_parameter_upper=list(map(str, errors)),
        width_parameter_lower=str(width),
        relative_error_upper=float(error / width),
        distance_model_upper_estimate=float(error) * sqrt(float(length2)),
        within_width=within_width,
        within_scale=within_scale,
        **{"pass": samples and within_width and within_scale},
    )
    return result


class IndexedWire(triangles.TriangleMesh):
    """Use the existing triangle line test on blocks, then individual faces.

    Each block encloses every constituent triangle. This optimization does
    not replace the exact rational intersections or oriented ray membership.
    """

    def __init__(self, wire):
        from types import SimpleNamespace

        self.__dict__.update(wire.__dict__)
        self.stride = 64
        ids = np.arange(0, len(self.faces), self.stride)
        self.bound = np.asarray([np.max(np.abs(self.xyz))])
        self.boxes = SimpleNamespace(
            faces=ids,
            xyz=self.bound,
            lower=np.minimum.reduceat(self.lower, ids, axis=0),
            upper=np.maximum.reduceat(self.upper, ids, axis=0),
        )

    def line_candidates(self, p, q):
        from types import SimpleNamespace

        select = triangles.TriangleMesh.line_candidates
        blocks = select(self.boxes, p, q)
        ids = (blocks[:, None] * self.stride + np.arange(self.stride)).ravel()
        ids = ids[ids < len(self.faces)]
        subgroup = SimpleNamespace(
            faces=ids, xyz=self.bound, lower=self.lower[ids], upper=self.upper[ids]
        )
        return ids[select(subgroup, p, q)]


def score(wires, group, cuts, scale):
    observations = []
    for row, (p, q, probes, brackets) in zip(group, cuts, strict=True):
        row_scores = {
            fmt: assess(p, q, probes, brackets, mesh.edge(p, q, tuple(probes)), scale)
            for fmt, mesh in wires.items()
        }
        observations.append(
            {
                "case": row["case"],
                "edge_id": row["edge_id"],
                "physical_id": row["physical_id"],
                "brackets": [[str(a), str(b)] for a, b in brackets],
                **row_scores,
            }
        )
    summary = {}
    for fmt in wires:
        values = [v[fmt] for v in observations]
        counts = {
            k: sum(v[k] for v in values)
            for k in ("probes_pass", "ordered_pair", "within_width", "within_scale", "pass")
        }
        summary[fmt] = {
            **counts,
            "edges": len(values),
            "worst_relative_upper": max(
                (v["relative_error_upper"] for v in values if v["ordered_pair"]), default=None
            ),
            "worst_distance_model_upper_estimate": max(
                (v["distance_model_upper_estimate"] for v in values if v["ordered_pair"]),
                default=None,
            ),
        }
    return observations, summary


def level_score(directory, name, number, group, cuts, scale):
    key = f"{name}-FL-L{number}"
    js, obj = (records.member(directory, f"assets/{key}.{suffix}") for suffix in ("js", "obj"))
    wires = rear_seam.open_wires(js, obj, key)
    mesh = wires["JS"]
    wire_tri = mesh.xyz[mesh.faces]
    normals = np.cross(wire_tri[:, 1] - wire_tri[:, 0], wire_tri[:, 2] - wire_tri[:, 0])
    if np.any(np.all(normals == 0, axis=1)):
        raise ValueError("degenerate wire triangle")
    try:
        rows, summary = score({k: IndexedWire(v) for k, v in wires.items()}, group, cuts, scale)
    finally:
        triangles.TriangleMesh.vertex.cache_clear()
    return {
        "key": key,
        "triangles": len(mesh.faces),
        "js_sha256": records.sha(js),
        "obj_sha256": records.sha(obj),
        "summary": summary,
        "observations": rows,
    }


def evaluate(previous, kit, directory):
    cases = {}
    for pinned, name, profile, group in inputs(previous, kit):
        events = [
            json.loads(s)
            for s in pinned.member("D05", "event_brackets.jsonl").read_text().splitlines()
        ]
        source = {v["edge_id"]: v for v in events}
        if len(source) != 396 or len(events) != 396:
            raise ValueError("event inventory changed")
        cuts = [physical_cut(profile, row, source[row["edge_id"]]) for row in group]
        scale = sum(map(Q, profile["abc"]))
        cases[name] = []
        for number in range(1, len(endpoint_mesh.ROUNDS) + 1):
            result = level_score(directory, name, number, group, cuts, scale)
            cases[name].append(result)
            print(name, number, result["summary"]["JS"], flush=True)
    return {
        "schema": "uru.02g3.endpoint-audit.v1",
        "scope": "finite registered cuts only",
        "geometry": "PARTIAL",
        "engineering_export": False,
        "refinement_rounds": list(endpoint_mesh.ROUNDS),
        "cases": cases,
    }


def prior_witnesses(pinned, name, profile, group, cuts):
    """Derive fresh test tips from the pinned D08 error gaps, without reading review files."""
    cases = {}
    for fmt in ("JS", "OBJ"):
        path = pinned.member("D08", f"edges_{fmt.lower()}.jsonl")
        rows = {
            x["edge_id"]: x
            for x in map(json.loads, path.read_text().splitlines())
            if x["case"] == name and x["layer"] == "FL"
        }
        if set(rows) != {r["edge_id"] for r in group}:
            raise ValueError("unregistered D08 cuts")
        widths = []
        for row, (p, q, probes, pairs) in zip(group, cuts, strict=True):
            prior = rows[row["edge_id"]]
            if prior["physical_id"] != row["physical_id"] or prior["status"] != "OK":
                raise ValueError("old cut scope mismatch")
            prev = list(map(Q, prior["crossings"]))
            bounds = [max(a - t, t - b, 0) for (a, b), t in zip(pairs, prev, strict=True)]
            if max(bounds) * 10 <= pairs[1][1] - pairs[0][0]:
                continue
            j = bounds.index(max(bounds))
            t = (sum(pairs[j]) / 2 + prev[j]) / 2
            point = triangles.segment_point(p, q, t)
            grade = read_point(profile, point)[1]
            outside = probes[Q(0)]
            inside = "NO" if outside == "YES" else "YES"
            implied = inside if prev[0] < t < prev[1] else outside
            if grade not in {"YES", "NO"} or implied == grade:
                raise ValueError("old width discrepancy failed physical witness")
            widths.append(
                {
                    "edge_id": row["edge_id"],
                    "physical": grade,
                    "prior_wire": implied,
                    "prior_probes_pass": prior["samples"]
                    == [[str(t), v] for t, v in probes.items()],
                    "tip": list(map(str, point)),
                }
            )
        cases[fmt] = widths
    return cases


def regression(previous, kit, directory):
    from ..uru_02f5d.reconstruct.topology import Mesh, audit

    by_case = {}
    for pinned, name, profile, group in inputs(previous, kit):
        source = {
            e["edge_id"]: e
            for e in map(
                json.loads, pinned.member("D05", "event_brackets.jsonl").read_text().splitlines()
            )
        }
        cuts = [physical_cut(profile, row, source[row["edge_id"]]) for row in group]
        controls = prior_witnesses(pinned, name, profile, group, cuts)
        key = f"{name}-FL-L{len(endpoint_mesh.ROUNDS)}"
        wires = rear_seam.open_wires(
            records.member(directory, f"assets/{key}.js"),
            records.member(directory, f"assets/{key}.obj"),
            key,
        )
        for fmt, wire in wires.items():
            # Deliberately use the unaccelerated reference reader here.
            for row in controls[fmt]:
                row["observed"] = wire.membership(triangles.vector(row["tip"]))
                row["recovered"] = row["observed"] == row["physical"]
            triangles.TriangleMesh.vertex.cache_clear()
        base = wires["JS"]
        by_case[name] = {
            "controls": controls,
            "triangulation": audit(Mesh(base.xyz, base.faces, base.points)),
        }
    for fmt in ("JS", "OBJ"):
        population = [v for x in by_case.values() for v in x["controls"][fmt]]
        if len(population) != 17 or sum(r["prior_probes_pass"] for r in population) != 15:
            raise ValueError("changed prior witness inventory")
    return by_case
