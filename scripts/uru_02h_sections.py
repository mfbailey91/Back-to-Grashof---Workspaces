#!/usr/bin/env python3
"""Produce section receipts from physical inputs and independently replay them."""

import argparse
import json
import os
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
from tempfile import NamedTemporaryFile

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g1.records import unique_object
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g5 import boundary_reader
from grashof_workspace.pointing_families.uru_02h import sections


def load_inputs(model_path, requests_path):
    models = {}
    for model in records.read(model_path).values():
        physical = make_profile(tuple(map(Q, model["ordered_lengths"])),
                                tuple(tuple(map(Q, row)) for row in model["literal_stops_deg"]))
        if physical_id(physical) != model["physical_id"] or model["physical_id"] in models:
            raise ValueError("detached or duplicate physical model")
        models[model["physical_id"]] = physical
    requests = records.read(requests_path)
    identities = [row["request_id"] for row in requests]
    if not identities or len(set(identities)) != len(identities):
        raise ValueError("invalid section request roster")
    return models, requests


def build(path, models, requests):
    with NamedTemporaryFile(dir=path.parent, prefix=path.name + ".attempt-", delete=False) as attempt:
        for request in requests:
            packet = sections.cut(models[request["physical_id"]], request["start"], request["finish"],
                                  root_budget=request.get("root_budget", sections.DEFAULT_BUDGET))
            attempt.write(records.encoded({"request_id": request["request_id"], "packet": packet}))
        attempt.flush()
        os.link(attempt.name, path)
    Path(attempt.name).unlink()


def read_rows(path):
    def reject_constant(value):
        raise ValueError(f"invalid nonfinite constant {value}")

    with path.open() as stream:
        yield from (json.loads(line, object_pairs_hook=unique_object,
                               parse_constant=reject_constant) for line in stream)


def same_strata(new, old):
    """Compare two verified decompositions in the same exact request parameter."""
    events = new["events"]

    def overlap(a, b):
        lo, hi = map(Q, a)
        left, right = map(Q, b)
        return max(lo, left) <= min(hi, right)

    if (new["status"] != old["status"]
            or len(new["intervals"]) != len(old["intervals"])
            or len(new["contacts"]) != len(old["contacts"])):
        return False
    return (
        all(span["start_closed"] and span["finish_closed"]
            and overlap(events[span["start"]]["parameter"], reference["start"])
            and overlap(events[span["finish"]]["parameter"], reference["finish"])
            for span, reference in zip(new["intervals"], old["intervals"], strict=True))
        and all(overlap(events[i]["parameter"], reference["parameter"])
                for i, reference in zip(new["contacts"], old["contacts"], strict=True))
    )


def verify(path, models, requests, reference, check_reversal):
    summary = Counter()
    reference = tuple(read_rows(reference)) if reference else None
    if reference is not None and [row["request_id"] for row in reference] != [r["request_id"] for r in requests]:
        raise ValueError("historical section request roster differs")
    for i, (request, row) in enumerate(zip(requests, read_rows(path), strict=True)):
        request_id = request["request_id"]
        body = row["packet"]
        if set(row) != {"request_id", "packet"} or row["request_id"] != request_id:
            raise ValueError("detached or missing section request ID")
        for key in ("physical_id", "start", "finish"):
            if request[key] != body[key]:
                raise ValueError(f"section request {request_id} differs in {key}")
        requested_budget = request.get("root_budget", sections.DEFAULT_BUDGET)
        if type(requested_budget) is not int or body["root_budget"] != requested_budget:
            raise ValueError("section differs from frozen request root budget")
        physical = models[request["physical_id"]]
        sections.reopen(physical, body)
        summary["reopened"] += 1
        summary[body["status"]] += 1
        summary["physical_events"] += sum(bool(e["features"]) for e in body["events"])
        summary["unresolved_events"] += sum(e["location"] == "UNRESOLVED" for e in body["events"])
        if reference is not None:
            old = reference[i]["packet"]
            boundary_reader.reopen(physical, old)
            if any(body[key] != old[key] for key in ("physical_id", "start", "finish")) or not same_strata(body, old):
                raise ValueError(f"historical section differs at {request_id}")
            summary["reference_matches"] += 1
        if check_reversal:
            reversed_body = sections.reversed_packet(body)
            sections.reopen(physical, reversed_body)
            forward_body = sections.reversed_packet(reversed_body)
            if forward_body != body:
                raise ValueError(f"section orientation is not involutive at {request_id}")
            summary["reversed_reopened"] += 1
    return dict(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("build", "verify"))
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--packets", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--reversal", action="store_true")
    args = parser.parse_args()
    if args.operation == "build" and (args.baseline is not None or args.reversal):
        parser.error("comparison options are for independent verification")
    models, requests = load_inputs(args.models, args.requests)
    if args.operation == "build":
        build(args.packets, models, requests)
    else:
        print(json.dumps(verify(args.packets, models, requests, args.baseline, args.reversal), sort_keys=True))


if __name__ == "__main__":
    main()
