#!/usr/bin/env python3
"""Build, reopen and freeze the final boundary mesh transfer before the holdout."""

import argparse
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, tessellation

CASES = ("01-typical90", "02-typical90", "06-typical90")
POLICY = "pole-relative-graded-rim.v1"


def parent_receipt(path):
    handoff = records.read(path)
    if (handoff["stage"], handoff["branch"]) != ("02H.3", "codex/pointing-02h-3"):
        raise ValueError("02H.4 requires the signed Arm 02 boundary-mesh scope")
    for item in handoff["evidence"]:
        if records.sha(records.member(path.parent, item["path"])) != item["sha256"]:
            raise ValueError(f"detached 02H.3 evidence {item['path']}")
    return records.sha(path)


def physical_graph(path):
    raw = records.unseal(records.read(path))
    graph = raw["graph"]
    arm02.reopen(graph, raw["physical"])
    return graph


def candidate_path(output, case, level):
    return output / f"results/{case}/L{level}/candidate.json"


def write(path, value):
    with path.open("xb") as stream:
        stream.write(records.encoded(value))


def build(output, graph, case, level):
    path = candidate_path(output, case, level)
    path.parent.mkdir(parents=True, exist_ok=True)
    packet = tessellation.build(graph, level, grade_poles=True)
    write(path, packet)
    return packet


def verify(output, graph, case, level):
    path = candidate_path(output, case, level)
    packet = records.read(path)
    tessellation.reopen(graph, packet)
    if records.encoded(packet) != records.encoded(tessellation.build(graph, level, grade_poles=True)):
        raise ValueError("mesh changes on clean replay with the frozen grading policy")
    return packet


def freeze(output, parent_hash, h1, source, challenge_source):
    body = {"stage": "02H.4", "schema": "uru.02h4.candidate-freeze.v1",
            "parent_sha256":parent_hash, "selector":POLICY, "source_commit":source,
            "challenge_source_sha256":records.sha(challenge_source),
            "historic_candidates_sha256":records.sha(h1 / "results/candidates.json"),
            "historic_roster_sha256":records.sha(h1 / "requests/comparison.json"),
            "candidates":[]}
    for case in CASES:
        model_path = records.member(output, f"results/graphs/{case}.json")
        graph = physical_graph(model_path)
        for level in (1, 2, 3):
            candidate = candidate_path(output, case, level)
            hold = candidate.with_name("hold.json")
            if not candidate.exists() and hold.exists():
                record = records.read(hold)
                if (record["status"],record["case"],record["level"]) != ("PARTIAL",case,level) or not record["reason"]:
                    raise ValueError("invalid hold scope")
                body["candidates"].append({"case":case,"level":level,"status":"PARTIAL","physical_id":graph["model"]["physical_id"],
                                           "hold":hold.relative_to(output).as_posix(),"hold_sha256":records.sha(hold)})
                continue
            wire_path = candidate.parent / "wires/wire.json"
            wire = records.unseal(records.read(wire_path))
            if wire["candidate_file_sha256"] != records.sha(candidate) or wire["physical_id"] != graph["model"]["physical_id"]:
                raise ValueError("wire seal detached from its candidate")
            body["candidates"].append({
                "case":case,"level":level,"status":"SEALED","physical_id":graph["model"]["physical_id"],
                "graph":model_path.relative_to(output).as_posix(),"graph_sha256":records.sha(model_path),
                "candidate":candidate.relative_to(output).as_posix(),"candidate_sha256":records.sha(candidate),
                "wire":wire_path.relative_to(output).as_posix(),"wire_sha256":records.sha(wire_path),
            })
    return records.sealed(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build","verify","freeze"))
    parser.add_argument("--stage", choices=("02H.4",), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--case", choices=CASES)
    parser.add_argument("--level", type=int, choices=(1,2,3))
    parser.add_argument("--historical-run", type=Path)
    parser.add_argument("--source-commit")
    parser.add_argument("--challenge-source", type=Path)
    args = parser.parse_args()
    parent_hash = parent_receipt(args.parent_receipt)
    if args.operation == "freeze":
        if not (args.historical_run and args.source_commit and args.challenge_source and args.receipt):
            parser.error("freeze needs historical run, source commit, challenge source and receipt")
        packet = freeze(args.output, parent_hash, args.historical_run, args.source_commit, args.challenge_source)
        write(args.receipt, packet)
        print(json.dumps({"candidate_freeze_sha256":packet["sha256"],"candidates":len(packet["candidates"])}))
        return
    if args.case is None or args.level is None:
        parser.error("build and verify need case and level")
    graph = physical_graph(args.output / f"results/graphs/{args.case}.json")
    operation = build if args.operation == "build" else verify
    candidate = operation(args.output, graph, args.case, args.level)
    summary = {"stage":args.stage,"case":args.case,"level":args.level,"selector":POLICY,
               "candidate_sha256":records.sha(candidate_path(args.output,args.case,args.level)),
               "checks":candidate["metrics"]}
    if args.receipt:
        write(args.receipt, summary)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
