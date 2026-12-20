"""Independent reopened-surface and matched physical-query comparison."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
from uru_02d1_protocol import sha
from uru_02d2_protocol import canonical, read, sample_surface, verify_bank, write
from uru_02d2_study import point_referee
from uru_02d_run import stops, triple

from grashof_workspace.pointing_families.uru_02d.evidence import PointRequest, validate_witness
from grashof_workspace.pointing_families.uru_02d.solids import MeshReader


def replay_reference(arm: str, lengths: tuple, limits: tuple, row: dict[str, Any], point: tuple) -> str:
    if row["kind"] in {"fk_uniform", "fk_stop"}:
        q = tuple(map(math.radians, row["q_deg"]))
        if validate_witness(PointRequest(arm, lengths, limits, point), q):
            return "YES"
    return point_referee(arm, lengths, limits, list(point))["position"]


def physical_queries(row: dict[str, Any]) -> Iterable[tuple[str, tuple]]:
    if row["kind"] != "rings":
        yield row["id"], tuple(row["p"])
        return
    for k in range(row["count"]):
        theta = math.radians(row["phase_deg"] + 360*k/row["count"])
        yield f"{row['id']}/{k:03d}", (row["r"]*math.cos(theta), row["r"]*math.sin(theta), row["z"])


def stratum(votes: Iterable[dict[str, Any]]) -> dict[str, Any]:
    result = {key: 0 for key in ("tested", "verified_yes", "verified_no", "reference_unknown",
                                "mesh_ambiguous", "conservative_miss", "conservative_inclusion")}
    for q in votes:
        result["tested"] += 1
        if q["candidate"] == "AMBIGUOUS":
            result["mesh_ambiguous"] += 1
        if q["reference"] == "YES":
            result["verified_yes"] += 1
            result["conservative_miss"] += q["candidate"] != "IN"
        elif q["reference"] == "NO":
            result["verified_no"] += 1
            result["conservative_inclusion"] += q["candidate"] != "OUT"
        else:
            result["reference_unknown"] += 1
    return result


def changes(votes: list[str], labels: tuple[str, str]) -> list[tuple[int, str]]:
    return [(i, "enter" if right == labels[0] else "exit")
            for i, (left, right) in enumerate(zip(votes[-1:] + votes[:-1], votes, strict=True))
            if left != right and left in labels and right in labels]


def ring_comparison(votes: list[dict[str, Any]], radius: float) -> dict[str, Any]:
    a = changes([row["reference"] for row in votes], ("YES", "NO"))
    b = changes([row["candidate"] for row in votes], ("IN", "OUT"))
    ordered = [[], []]
    for sense in ("enter", "exit"):
        r = [i for i, s in a if sense == s]
        c = [i for i, s in b if sense == s]
        # Select a common cyclic ordering before matching so a seam cannot change a score.
        if r and c and len(r) == len(c):
            n = len(votes)
            pairs = min(([(i, j) for i, j in zip(r, c[k:]+c[:k], strict=True)] for k in range(len(c))),
                        key=lambda x: sum(min(abs(i-j), n-abs(i-j)) for i, j in x))
            ordered[0].extend(2*radius*math.sin(math.pi*min(abs(i-j), n-abs(i-j))/n) for i,j in pairs)
        else:
            ordered[1].append((len(r),len(c)))
    return {"reference_crossings": a, "candidate_crossings": b,
            "unmatched_reference": sum(x for x, _ in ordered[1]),
            "unmatched_candidate": sum(y for _, y in ordered[1]),
            "sampled_displacements": ordered[0],
            "unresolved_samples": sum(row["reference"] == "UNKNOWN" or row["candidate"] == "AMBIGUOUS"
                                      for row in votes),
            "refinement": "sampled crossings; subgrid refinement has not been validated"}


def surface_scores(mesh: MeshReader, arm: str, lengths: tuple, limits: tuple) -> dict[str, Any]:
    cache: dict[tuple[float, ...], str] = {}

    def vote(point: np.ndarray) -> str:
        p = tuple(map(float, point))
        if p not in cache:
            cache[p] = point_referee(arm, lengths, limits, list(p))["position"]
        return cache[p]

    vertex = [vote(p) for p in mesh.vertices]
    edge = {}
    areas = np.linalg.norm(mesh.normals, axis=1)/2
    flagged = pending = 0.
    flagged_faces = edge_affected = 0
    groups: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for status in vertex:
        groups["vertex"][status] += 1
    edge_tally: set[tuple] = set()
    for area, triangle in zip(areas, mesh.triangles, strict=True):
        decisions = [vote(p) for p in triangle]
        midpoints = []
        for i, j in ((0,1), (1,2), (2,0)):
            key = tuple(sorted((tuple(triangle[i]),tuple(triangle[j]))))
            if key not in edge:
                edge[key] = vote((triangle[i]+triangle[j])/2)
            midpoints.append(edge[key])
            if key not in edge_tally:
                groups["unique_edge_midpoint"][edge[key]] += 1
                edge_tally.add(key)
        edge_affected += "NO" in midpoints
        decisions.extend(midpoints)
        for weight, label in [((1/3,1/3,1/3), "centroid"), ((.6,.2,.2),"barycentric"),
                              ((.2,.6,.2),"barycentric"), ((.2,.2,.6),"barycentric")]:
            status = vote(np.asarray(weight) @ triangle)
            decisions.append(status)
            groups[label][status] += 1
        if "NO" in decisions:
            flagged += float(area)
            flagged_faces += 1
        elif set(decisions) - {"YES"}:
            pending += float(area)
    for p in sample_surface(mesh, 20_000, 20261217):
        groups["area_uniform"][vote(p)] += 1
    total = float(areas.sum())
    return {"area": total, "flagged_area": flagged, "flagged_fraction": flagged/total,
            "flagged_faces": flagged_faces, "unresolved_area": pending,
            "edge_affected_faces": edge_affected,
            "counts": {label: dict(raw) for label, raw in groups.items()}}


def compare(args: argparse.Namespace) -> None:
    frozen = read(args.freeze)
    bank = verify_bank(args.bank, frozen, frozen["design"]["settings"])
    if not frozen["design"]["eligible"]:
        raise ValueError("no eligible research method")
    mesh = MeshReader(args.mesh)
    if mesh.method != "A-refined" and mesh.method not in frozen["design"]["eligible"]:
        raise ValueError("foreign or unqualified method")
    if not mesh.valid or args.arm + ".jsonl" not in bank["files"]:
        raise ValueError("surface not usable or absent physical query book")
    cases = read(args.cases)
    lengths, limits = triple(cases["arms"][args.arm]), stops(cases["five"])
    if sha(args.cases) != frozen["design"]["settings"]["cases_sha256"]:
        raise ValueError("wrong confirmation cases")
    args.out.mkdir(parents=True, exist_ok=False)
    collections: dict[str, list] = defaultdict(list)
    rings = []
    with (args.out / "paired.jsonl").open("xb") as paired:
        for line in (args.bank / f"{args.arm}.jsonl").read_text().splitlines():
            row = json.loads(line)
            votes = []
            for key, point in physical_queries(row):
                expected = replay_reference(args.arm, lengths, limits, row, point)
                if expected not in {"YES", "NO"}:
                    expected = "UNKNOWN"
                result = {"id": key, "kind": row["kind"], "p": point,
                          "reference": expected, "candidate": mesh.lookup(point)}
                votes.append(result)
                paired.write(canonical(result))
            collections[row["kind"]].extend(votes)
            if row["kind"] == "rings":
                rings.append({"id": row["id"], **ring_comparison(votes, row["r"])})
    summary = {"method": mesh.method, "arm": args.arm, "freeze": frozen["digest"],
               "surface_sha256": sha(args.mesh), "paired_sha256": sha(args.out / "paired.jsonl"),
               "strata": {key: stratum(rows) for key, rows in collections.items()},
               "rings": rings, "surface": surface_scores(mesh, args.arm, lengths, limits)}
    write(args.out / "comparison.json", summary)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("freeze", "bank", "cases", "mesh", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--arm", required=True)
    compare(p.parse_args())


if __name__ == "__main__":
    main()
