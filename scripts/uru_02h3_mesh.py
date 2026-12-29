#!/usr/bin/env python3
"""Build and independently reopen a sealed 02H.3 source tessellation."""

import argparse
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, tessellation


def read_baseline(handoff_path, graph_path):
    handoff = records.read(handoff_path)
    if (handoff["stage"], handoff["decision"], handoff["branch"]) != (
        "02H.2A", "READY_FOR_02H.3", "codex/pointing-02h-2a",
    ):
        raise ValueError("Arm 02 boundary-driven construction requires the corrective handoff")
    for entry in handoff["evidence"]:
        if records.sha(records.member(handoff_path.parent, entry["path"])) != entry["sha256"]:
            raise ValueError(f"unverified corrective evidence {entry['path']}")
    packet = records.read(graph_path)
    if packet["sha256"] != handoff["historical_boundary_sha256"]:
        raise ValueError("historical analytical boundary changed")
    graph = records.unseal(packet)["graph"]
    arm02.reopen(graph, graph["model"]["physical"])
    return graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build", "verify"))
    parser.add_argument("--stage", choices=("02H.3",), required=True)
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--level", type=int, choices=(1, 2, 3), required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    graph = read_baseline(args.parent_receipt, args.graph)
    if args.operation == "build":
        packet = tessellation.build(graph, args.level)
        with args.candidate.open("xb") as stream:
            stream.write(records.encoded(packet))
        metrics = packet["metrics"]
    else:
        packet = records.read(args.candidate)
        if packet["level"] != args.level:
            raise ValueError("candidate level changed")
        metrics = tessellation.reopen(graph, packet)["metrics"]
        if records.encoded(packet) != records.encoded(tessellation.build(graph, args.level)):
            raise ValueError("clean analytical reconstruction differs from the sealed source")
    result = {"stage":args.stage,"level":args.level,"source_sha256":records.sha(args.candidate),
              "boundary_sha256":packet["boundary_sha256"],"graph_readback":metrics}
    if args.receipt:
        with args.receipt.open("xb") as stream:
            stream.write(records.encoded(result))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
