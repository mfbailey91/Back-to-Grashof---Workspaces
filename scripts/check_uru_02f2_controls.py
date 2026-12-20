#!/usr/bin/env python3
"""Solve registered static-position controls, then replay and score them separately."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

Row = dict[str, Any]
S1 = {"released", "q4-90", "q4-89"}
REQUIRED_PROFILES = {"released", "q1-45", "q2-90", "q3-15-100", "q4-89", "q5-60",
                     "q4-90", "q1-59", "q1-75"}


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def write_json(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def controls(inputs: Path, quick: bool) -> tuple[list[Row], Row]:
    points = read_json(inputs / "points.json")
    section = read_json(inputs / "w_sections.json")
    profiles = section["profiles"]
    require(len(profiles) == 9 and {p["id"] for p in profiles} == REQUIRED_PROFILES,
            "section profile inventory changed")
    require(len(points) == 17 and len({row["id"] for row in points}) == 17,
            "point request inventory changed")
    require(len(set(section["y"])) == len(set(section["z"])) == 27,
            "section coordinate inventory changed")
    require(section["order"] == "i = yIndex + 27*zIndex" and section["assisted"] is False,
            "section policy or ordering changed")
    if quick:
        points = [row for row in points if row["id"].endswith("-W-contact")]
        require(len(points) == 3, "S1 requires three explicitly registered W pins")
    rows = list(points)
    for profile in profiles:
        name = profile["id"]
        if quick and name not in S1:
            continue
        for z_index, z in enumerate(section["z"]):
            for y_index, y in enumerate(section["y"]):
                i = y_index + 27*z_index
                rows.append({"id": f"{name}/{i}", "abc": section["abc"],
                             "p": [section["x"], y, z], "stops": profile["stops"]})
    require(len(rows) == (2190 if quick else 6578), "unexpected total input population")
    return rows, section


def require(test: bool, reason: str) -> None:
    if not test:
        raise ValueError(reason)


def calculate(item: tuple[Row, bool]) -> Row:
    row, parent = item
    if parent:
        from grashof_workspace.pointing_families.uru_02f1.request import Policy, physical_input
        from grashof_workspace.pointing_families.uru_02f1.solver import decide

        request = physical_input(row)
        return decide(request, policy=Policy(assisted=False))
    from grashof_workspace.pointing_families.uru_02f2.engine import Engine

    return Engine(cache=False).point(row)


def solve(args: argparse.Namespace) -> None:
    rows, _ = controls(args.inputs, args.s1)
    args.output.mkdir()
    with (ProcessPoolExecutor(max_workers=args.workers) as workers,
          (args.output / "candidates.jsonl").open("x", encoding="utf-8") as stream):
        for row, result in zip(rows, workers.map(calculate, ((row, args.parent) for row in rows),
                                                chunksize=16), strict=True):
            stream.write(json.dumps({"id": row["id"], "receipt": result},
                                    allow_nan=False, separators=(",", ":")) + "\n")
    write_json(args.output / "execution.json",
               {"workers": args.workers, "rows": len(rows), "assisted": False,
                "scope": "S1" if args.s1 else "all", "parent": args.parent,
                "decision_cache": "disabled"})


def readback(item: tuple[Row, Row, bool]) -> Row:
    row, receipt, parent = item
    if parent:
        from grashof_workspace.pointing_families.uru_02f1.request import Policy, physical_input
        from grashof_workspace.pointing_families.uru_02f1.verify import reopen

        request = physical_input(row)
        require(receipt["request"]["physical_id"] == request.identity, "wrong physical identity")
        require(receipt["calculation"] == Policy(assisted=False).record(request), "wrong policy")
        actual = reopen(receipt)
        method, state, strict = (actual[key] for key in ("method", "status", "strict_status"))
        result = {"state": state, "strict": strict, "method": method, "receipt": receipt["sha256"]}
        if witness := actual.get("witness"):
            from grashof_workspace.pointing_families.uru_02f1.verify import verify_pose
            verify_pose(request, witness)
        return result
    from grashof_workspace.pointing_families.uru_02f2.engine import reopen_position

    actual = reopen_position(row, receipt)
    return {"state": actual["status"], "strict": actual["strict_status"],
            "method": actual["method"], "receipt": actual["receipt"]["sha256"]}


def score(args: argparse.Namespace) -> None:
    rows, _ = controls(args.inputs, args.s1)
    expected_sections = read_json(args.expected / "w_sections.json")
    expected_points = read_json(args.expected / "points.json")
    require(set(expected_sections) == REQUIRED_PROFILES and all(len(v) == 729 for v in expected_sections.values()),
            "incorrect reference section inventory")
    require(len(expected_points) == 17, "incorrect reference pin inventory")
    records = [json.loads(line) for line in (args.candidates / "candidates.jsonl").read_text().splitlines()]
    require(len(records) == len(rows) and [r["id"] for r in records] == [r["id"] for r in rows],
            "candidate record population, identities or order changed")
    args.output.mkdir()
    differences = []
    totals: dict[str, Counter[str]] = {}
    pin_records = []
    planes = {}
    changed_receipt_count = 0
    rows_by_id = {r["id"]: r for r in rows}
    replay_args = ((row, record["receipt"], args.parent) for row, record in zip(rows, records, strict=True))
    with ProcessPoolExecutor(max_workers=args.workers) as workers:
        for row, actual in zip(rows, workers.map(readback, replay_args, chunksize=16), strict=True):
            name, sep, index = row["id"].partition("/")
            expected = expected_sections[name][int(index)] if sep else expected_points[name]
            if any(actual[key] != expected[key] for key in ("state", "strict", "method")):
                differences.append({"input": row, "actual": actual, "expected": expected})
            if actual["receipt"] != expected["receipt"]:
                changed_receipt_count += 1
            if sep:
                totals.setdefault(name, Counter())
                totals[name][actual["state"] if actual["method"] != "ideal_shell" else "OUTSIDE_IDEAL"] += 1
                planes.setdefault(name, []).append(actual)
            else:
                pin_records.append({"input": row, "checked": actual, "expected": expected})
    require("released" in planes and "q4-89" in planes and "q4-90" in planes, "comparison profiles were not solved")
    shifts = {}
    for name, plane in planes.items():
        groups = {key: [] for key in ("lost", "gained", "retained", "still_excluded",
                                      "outside_ideal", "unresolved")}
        for i, (base, current) in enumerate(zip(planes["released"], plane, strict=True)):
            old, new = base["state"], current["state"]
            if base["method"] == "ideal_shell" and current["method"] == "ideal_shell":
                groups["outside_ideal"].append(i)
            elif old == new == "YES":
                groups["retained"].append(i)
            elif old == new == "NO":
                groups["still_excluded"].append(i)
            elif old == "YES" and new == "NO":
                groups["lost"].append(i)
            elif old == "NO" and new == "YES":
                groups["gained"].append(i)
            else:
                groups["unresolved"].append(i)
        shifts[name] = groups
    special = [(i, rows_by_id[f"q4-89/{i}"]["p"]) for i, (open_, closed) in
               enumerate(zip(planes["q4-90"], planes["q4-89"], strict=True))
               if open_["state"] == "YES" and closed["state"] == "NO"]
    with (args.expected / "w_lost.csv").open(newline="", encoding="utf-8") as source:
        expected_lost = [(int(r["index"]), [float(r[k]) for k in ("x", "y", "z")])
                         for r in csv.DictReader(source)]
    gains = [i for i, (open_, closed) in enumerate(zip(planes["q4-90"], planes["q4-89"], strict=True))
             if open_["state"] == "NO" and closed["state"] == "YES"]
    with (args.output / "w_lost.csv").open("x", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest)
        writer.writerow(("index", "x", "y", "z", "q4_pm90", "q4_pm89"))
        writer.writerows((i, *p, "YES", "NO") for i, p in special)
    write_json(args.output / "interventions.json", shifts)
    write_json(args.output / "point-comparison.json", pin_records)
    write_json(args.output / "discrepancies.json", differences)
    ideal_invariant = len({tuple(v["outside_ideal"]) for v in shifts.values()}) == 1
    matched_parent = not args.parent or changed_receipt_count == 0
    passed = (not differences and matched_parent and special == expected_lost and len(special) == 36
              and not gains and ideal_invariant)
    result = {"gate": "PASS" if passed else "HELD", "parent": args.parent, "rows_checked": len(rows),
              "point_requests": len(pin_records), "profiles": {k: dict(v) for k, v in totals.items()},
              "classification_grade_method_discrepancies": len(differences),
              "archived_receipt_id_differences": changed_receipt_count,
              "w_lost_exact_match": special == expected_lost, "w_loss_count": len(special),
              "w_gained": gains, "ideal_invariant": ideal_invariant}
    write_json(args.output / "summary.json", result)
    print(json.dumps(result, indent=2))
    if not passed:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="stage", required=True)
    for stage in ("solve", "score"):
        cmd = subs.add_parser(stage)
        cmd.add_argument("--inputs", type=Path, required=True)
        cmd.add_argument("--output", type=Path, required=True)
        cmd.add_argument("--workers", type=int, default=4)
        cmd.add_argument("--s1", action="store_true")
        cmd.add_argument("--parent", action="store_true")
        if stage == "score":
            cmd.add_argument("--candidates", type=Path, required=True)
            cmd.add_argument("--expected", type=Path, required=True)
    args = parser.parse_args()
    (solve if args.stage == "solve" else score)(args)


if __name__ == "__main__":
    main()

