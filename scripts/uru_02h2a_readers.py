#!/usr/bin/env python3
"""Replay the frozen section requests with the original and restored readers."""

import argparse
from pathlib import Path

from uru_02h_sections import load_inputs, read_rows

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h import sections

ARCHIVE_ID = "1dcb03ca87d507218db64b002835c03ca6b66fbd2879cb9ce720089d03b58dca"
PHYSICAL_REQUEST = "e42544080679cbc863184637924ebe5ab3be5a316d295fafe7b9523d5788a298"
SUPPLEMENT = {"post-seal", "02G.5-review-failure"}


def requests(kit, h0, h1):
    models = kit / "inputs/treatment_models.json"
    source = {
        "registered": kit / "inputs/cut_roster.json",
        "review": h0 / "requests/sections-review.json",
        "limits": h0 / "requests/sections-limits.json",
    }
    for group, path in source.items():
        physical, roster = load_inputs(models, path)
        for row in roster:
            yield group, row, physical[row["physical_id"]]
    by_case = records.read(models)
    comparison = records.unseal(records.read(h1 / "requests/comparison.json"))
    match, = [row for row in comparison["cases"]["02-typical90"]["lines"]
              if row.get("historical_id") == ARCHIVE_ID]
    if match["request_id"] != PHYSICAL_REQUEST:
        raise ValueError("the archived near-tangent request lost its physical identity")
    for case, rosters in comparison["cases"].items():
        for row in rosters["lines"]:
            source_group = row["source"]
            if source_group not in SUPPLEMENT:
                continue
            request = {k: row["reference"][k] for k in ("start", "finish")}
            request.update(request_id=row["request_id"], physical_id=by_case[case]["physical_id"])
            yield source_group, request, physical[request["physical_id"]]


def build(kit, h0, h1, path):
    with path.open("xb") as stream:
        for group, request, physical in requests(kit, h0, h1):
            packet = sections.cut(physical, request["start"], request["finish"],
                                  root_budget=request.get("root_budget", sections.DEFAULT_BUDGET))
            sections.reopen(physical, packet)
            stream.write(records.encoded({"group": group, "request_id": request["request_id"], "packet": packet}))


def compare(before, after, review):
    corrected = {
        (group, row["request_id"]): row["packet"]
        for group in ("registered", "review", "limits")
        for row in read_rows(review / f"{group}.jsonl")
    }
    counts, changed = {}, []
    matched_review = 0
    seen = set()
    for past, now in zip(read_rows(before), read_rows(after), strict=True):
        key = (past["group"], past["request_id"])
        if key in seen or key != (now["group"], now["request_id"]):
            raise ValueError("detached or duplicate section request")
        seen.add(key)
        a, b = past["packet"], now["packet"]
        counts[key[0]] = counts.get(key[0], 0) + 1
        if any(a[k] != b[k] for k in ("start", "finish", "root_budget", "physical_id")):
            raise ValueError("section physical input changed across replays")
        if key in corrected:
            if corrected[key] != b:
                raise ValueError(f"restored reader differs from the corrected review at {key}")
            matched_review += 1
        if a != b:
            changed.append({"archive_id": key[1], "physical_request_id": PHYSICAL_REQUEST if key[1] == ARCHIVE_ID else None,
                            "group": key[0], "before_status": a["status"], "after_status": b["status"],
                            "before_intervals": a["intervals"], "after_intervals": b["intervals"],
                            "before_sha256": a["sha256"], "after_sha256": b["sha256"]})
        if a["root_budget"] == 0 and (a != b or b["status"] != "PARTIAL" or not b["unresolved"]):
            raise ValueError("the deliberate zero-budget cut must stay unresolved")
    expected = {"registered": 892, "review": 12, "limits": 2, "post-seal": 144, "02G.5-review-failure": 2}
    if counts != expected or matched_review != len(corrected):
        raise ValueError(f"wrong replay populations {counts}")
    [change] = changed
    [span] = change["after_intervals"]
    if ((change["archive_id"], change["before_status"], change["after_status"])
            != (ARCHIVE_ID, "PARTIAL", "ACCEPT") or not (span["start_closed"] and span["finish_closed"])):
        raise ValueError("the near-tangent request did not close as one span")
    return {"packets": len(seen), "unchanged": len(seen)-len(changed), "cohorts": counts, "matched_review": matched_review,
            "change": change, "before_sha256": records.sha(before), "after_sha256": records.sha(after)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    generate = commands.add_parser("build")
    for arg in ("kit", "h0", "h1", "output"):
        generate.add_argument(f"--{arg}", required=True, type=Path)
    inspect = commands.add_parser("compare")
    for arg in ("before", "after", "review", "output"):
        inspect.add_argument(f"--{arg}", required=True, type=Path)
    args = parser.parse_args()
    if args.operation == "build":
        build(args.kit, args.h0, args.h1, args.output)
    else:
        with args.output.open("xb") as stream:
            stream.write(records.encoded(compare(args.before, args.after, args.review)))


if __name__ == "__main__":
    main()
