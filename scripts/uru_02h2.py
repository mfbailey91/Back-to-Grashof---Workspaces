#!/usr/bin/env python3
"""Build and reopen the 02H.2 analytical boundary graphs in separate processes."""

import argparse
import csv
import json
from fractions import Fraction as Q
from math import dist
from pathlib import Path
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep.coverage import certify
from grashof_workspace.pointing_families.uru_02h.brep.inspection import exposure_controls

STAGE = "02H.2"
BASE = "08eb3944d528e82f03cd5b872cca7b05fcec2282"
PILOT_ID = "06162d96c477df6b62af0a4c4fa2253c90207598eab3e56467b27cf04cabb3c2"


def pin_parent(path):
    parent = records.read(path)
    if (parent["stage"], parent["head_commit"], parent["branch"]) != (
        "02H.1", BASE, "codex/pointing-02h-1"
    ):
        raise ValueError("02H.2 requires the reviewed 08eb394 predecessor")
    for item in parent["evidence"]:
        if records.sha(records.member(path.parent, item["path"])) != item["sha256"]:
            raise ValueError(f"detached predecessor evidence: {item['path']}")
    return records.sha(path)


def pilot(model_path):
    row = records.read(model_path)["02-typical90"]
    physical = make_profile(row["ordered_lengths"], row["literal_stops_deg"])
    if physical_id(physical) != row["physical_id"] or row["physical_id"] != PILOT_ID:
        raise ValueError("pilot differs from the calibrated Arm 02 physical card")
    return physical


def primitive_inventory():
    return {
        "sphere": {"radius": "2"},
        "shell": {"inner_radius": "1", "outer_radius": "2"},
        "clipped-sphere": {"radius": "5", "height": "3"},
        "ring-torus": {"ordered_lengths": ("4", "2", "1")},
        "empty": {},
        "point-contact": {"point": (0, 0, 0)},
    }


def read_primitive(path, binding):
    from grashof_workspace.pointing_families.uru_02h.brep import primitives

    packet = records.read(path)
    saved = records.unseal(packet)
    if saved.keys() != {"stage", "phase", "parent", "graphs"} or (
        saved["stage"], saved["phase"], saved["parent"]
    ) != (STAGE, "primitives", binding):
        raise ValueError("detached primitive graph record")
    if saved["graphs"].keys() != primitive_inventory().keys():
        raise ValueError("primitive construction inventory is incomplete")
    results = {}
    for key, params in primitive_inventory().items():
        graph = saved["graphs"][key]
        if records.encoded(graph["model"]) != records.encoded(primitives.build(key, **params)["model"]):
            raise ValueError(f"primitive {key} differs from its exact requested parameters")
        results[key] = primitives.reopen(graph)
    return {"stage": STAGE, "phase": "primitives", "parent": binding,
            "graph_sha256": packet["sha256"], "checks": results}


def reopen_trims(graph):
    """Replay the global curve, ordered coedge, and lifted local curve."""
    from grashof_workspace.pointing_families.uru_02h.brep import arm02

    samples = [Q(0), Q(1, 4), Q(1, 2), Q(3, 4), Q(1)]
    rows = []
    for face in graph["faces"]:
        for loop in face["loops"]:
            for use in loop:
                name = use["edge"]
                direction = use["direction"]
                for s in samples:
                    t = s if direction == 1 else 1-s
                    global_xyz = arm02.edge_point(graph, name, float(t))
                    uv = arm02.pcurve_point(graph, face["id"], name, float(t))
                    local_xyz = arm02.face_point(graph, face["id"], uv)
                    error = dist(global_xyz, local_xyz)
                    if not error <= 2e-12:
                        raise ValueError(f"parametric trim mismatch on {face['id']} / {name}")
                    rows.append({
                        "face": face["id"], "edge": name, "traversal_direction": direction,
                        "traversal_parameter": str(s), "canonical_parameter": str(t),
                        "xyz": list(global_xyz), "uv": list(uv), "model_error": error,
                    })
    if not rows:
        raise ValueError("the Arm 02 receipt requires real shared-edge traversals")
    return rows


def ledger(folder, graph):
    for domain in ("vertices", "edges", "faces", "shells", "strata"):
        rows = graph[domain]
        with (folder / f"{domain}.csv").open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("id", "record"))
            writer.writerows((row["id"], records.encoded(row).decode().strip()) for row in rows)


def read_arm(path, binding, physical):
    from grashof_workspace.pointing_families.uru_02h.brep import arm02

    packet = records.read(path)
    saved = records.unseal(packet)
    if saved.keys() != {"stage", "phase", "parent", "physical", "graph", "coverage"} or (
        saved["stage"], saved["phase"], saved["parent"]
    ) != (STAGE, "arm", binding):
        raise ValueError("detached Arm 02 graph record")
    if records.encoded(saved["physical"]) != records.encoded(physical):
        raise ValueError("detached physical card in Arm 02 graph")
    if records.encoded(saved["coverage"]) != records.encoded(certify(physical)):
        raise ValueError("global analytical trims differ from their independent guard")
    graph = saved["graph"]
    checks = arm02.reopen(graph, physical)
    trims = reopen_trims(graph)
    return {
        "stage": STAGE, "phase": "arm", "parent": binding, "graph_sha256": packet["sha256"],
        "checks": checks, "sided_controls": exposure_controls(physical),
        "parameter_readback": {
            "evidence_type": "finite numerical curve agreement",
            "rows": trims, "max_model_error": max(row["model_error"] for row in trims),
        },
    }


def stage_directory(output, phase):
    target = output / "results" / phase
    if target.exists():
        raise FileExistsError(target)
    attempt = Path(mkdtemp(prefix=f"{phase}-attempt-", dir=target.parent))
    return attempt, target


def build_primitives(output, binding):
    from grashof_workspace.pointing_families.uru_02h.brep import primitives

    attempt, target = stage_directory(output, "primitives")
    payload = {"stage": STAGE, "phase": "primitives", "parent": binding,
               "graphs": {kind: primitives.build(kind, **params)
                          for kind, params in primitive_inventory().items()}}
    records.write(attempt / "graph.json", records.sealed(payload))
    result = read_primitive(attempt / "graph.json", binding)
    attempt.rename(target)
    return result


def build_arm(output, binding, physical):
    from grashof_workspace.pointing_families.uru_02h.brep import arm02

    prior = read_primitive(records.member(output, "results/primitives/graph.json"), binding)
    proof = records.read(records.member(output, "verification/primitives-reopened.json"))
    if records.encoded(prior) != records.encoded(proof):
        raise ValueError("the primitive gate must independently reopen before the Arm 02 build")
    attempt, target = stage_directory(output, "arm")
    graph = arm02.build(physical)
    payload = {"stage": STAGE, "phase": "arm", "parent": binding, "physical": physical,
               "graph": graph, "coverage": certify(physical)}
    records.write(attempt / "graph.json", records.sealed(payload))
    ledger(attempt, graph)
    result = read_arm(attempt / "graph.json", binding, physical)
    attempt.rename(target)
    return result


def package(output, archive_path):
    paths = ["REPORT.md", "LOCAL_REPLAY.md", "handoff.json", "claims.csv",
             "results/primitives/graph.json", "results/arm/graph.json",
             "requests/cut-controls.json", "verification/stage-decisions.json", "results/sections/archived-lines.json",
             "verification/primitives-final-reopened.json", "verification/arm-final-reopened.json",
             "verification/cut-controls-reopened.json", "verification/archived-cut-summary.json"]
    for evidence in records.read(records.member(output, "handoff.json"))["evidence"]:
        artifact = records.member(output, evidence["path"])
        if records.sha(artifact) != evidence["sha256"]:
            raise ValueError(f"changed handoff evidence: {evidence['path']}")
        paths.append(evidence["path"])
    paths.extend(p.relative_to(output).as_posix() for p in sorted((output / "results/arm").glob("*.csv")))
    for directory in ("results/cut-controls", "figures"):
        paths.extend(p.relative_to(output).as_posix() for p in sorted((output / directory).glob("*")) if p.is_file())
    paths = sorted(set(paths))
    with ZipFile(archive_path, "x") as archive:
        for name in paths:
            blob = records.member(output, name).read_bytes()
            archive.writestr(ZipInfo(name), blob, compress_type=ZIP_DEFLATED)
    with ZipFile(archive_path) as archive:
        if archive.namelist() != paths or any(archive.read(name) != (output / name).read_bytes() for name in paths):
            raise ValueError("analytical handoff package changed on readback")
    return {"files": len(paths), "sha256": records.sha(archive_path)}


def emit(result, receipt):
    if receipt:
        with receipt.open("xb") as stream:
            stream.write(records.encoded(result))
    scoped = {key: val for key, val in result.items() if key in ("stage", "phase", "graph_sha256", "archive")}
    print(json.dumps(scoped, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify", "resume", "package"))
    parser.add_argument("--stage", required=True, choices=(STAGE,))
    parser.add_argument("--phase", choices=("primitives", "arm"), required=True)
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    binding = pin_parent(args.parent_receipt)
    build = args.action == "build" or (
        args.action == "resume" and not (args.output / "results" / args.phase).exists()
    )
    if args.action == "package" and (args.archive is None or args.phase != "arm"):
        parser.error("package requires --phase arm and --archive")
    if args.phase == "primitives":
        result = (build_primitives(args.output, binding) if build else
                  read_primitive(records.member(args.output, "results/primitives/graph.json"), binding))
    else:
        physical = pilot(args.models)
        result = (build_arm(args.output, binding, physical) if build else
                  read_arm(records.member(args.output, "results/arm/graph.json"), binding, physical))
    if args.action == "package":
        result["archive"] = package(args.output, args.archive)
    emit(result, args.receipt)


if __name__ == "__main__":
    main()
