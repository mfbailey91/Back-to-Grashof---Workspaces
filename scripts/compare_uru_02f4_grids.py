#!/usr/bin/env python3
"""Score sealed candidate center identities against the separately frozen oracle."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.strict_math import ExactStops

from grashof_workspace.pointing_families.uru_02f3.inner_alignment import reopen_position
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator, FULL_STATES
from grashof_workspace.pointing_families.uru_02f4.bank import CSV_FIELDS, csv_row, open_dataset
from grashof_workspace.pointing_families.uru_02f4.history import (
    HistoricalPositions, adopted_refinements, adopted_section, validate_archived_fields,
)
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice, registered_studies
from score_uru_02f4_oracle import axis

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_bytes())


def sealed(packet):
    body = {key: value for key, value in packet.items() if key != "sha256"}
    return packet["sha256"] == digest(body)


@lru_cache(maxsize=1)
def physical_registrations():
    """Get the shipped physical roster independently of candidate files."""
    return registered_studies(read(ROOT / "configs/uru_02f2/grids.json"))


@dataclass
class GridAudit:
    lattice: Lattice
    observed: int = 0
    csv_count: int = 0
    errors: list[str] = field(default_factory=list)

    def disagree(self, explanation):
        if explanation not in self.errors:
            self.errors.append(explanation)


def _checked_position(root, name, lattice, grid_id, row):
    position = row["limited_position"]
    if row["full"]["status"] == "FULL" and position["strict_status"] == "NO":
        raise ValueError("strict position exclusion contradicts the FULL point")
    source = position["source"]
    if source in {"frozen-02F2-position", "frozen-02F2A-matched-section"}:
        validate_archived_fields(name, grid_id, position)
    if source != "checked-position":
        return
    ref = position["evidence_id"]
    if not isinstance(ref,str) or len(ref)!=64 or any(c not in "0123456789abcdef" for c in ref):
        raise ValueError("invalid position sidecar identity")
    receipt = read(root / "proofs" / f"{ref}.json")
    if receipt.get("kind") != "position" or digest(receipt) != ref:
        raise ValueError("different position sidecar")
    checked = reopen_position(lattice.physical(row["index"]), receipt["proof"])
    for name in ("status","strict_status","method","pose_status"):
        if checked[name] != row["limited_position"][name]:
            raise ValueError("position row does not reflect its sidecar")
    if checked["request_id"] != row["request_id"]:
        raise ValueError("position sidecar belongs to another center")


def rows(root, name, audit=None):
    dataset = root / name
    registry = read(root / "registry.json")
    index = read(dataset / "index.json")
    lattice = audit.lattice if audit is not None else Lattice.create(physical_registrations()[name])
    report = audit if audit is not None else GridAudit(lattice)
    model = Evaluator(lattice)
    candidate = registry["datasets"][name]
    if (
        not sealed(registry)
        or not sealed(index)
        or candidate["sha256"] != index["sha256"]
    ):
        raise ValueError(f"unsealed atlas grid {name}")
    joined = {**index["grid"], "path": f"{name}/index.json", "sha256": index["sha256"],
              "counts": index["counts"], "global": index["global"]}
    if encoded(candidate) != encoded(joined):
        report.disagree("registry entry differs from candidate grid")
    if encoded(index["grid"]) != encoded(model.grid) or encoded(index["global"]) != encoded(model.global_proof):
        report.disagree("registered geometry, profile, axes, policy or theorem differs")
    counts = {
        "full": Counter({status: 0 for status in FULL_STATES}),
        "position": Counter(),
        "methods": Counter(),
        "by_ideal_full": {grade: Counter({status: 0 for status in FULL_STATES})
                          for grade in ("NO","FULL")},
    }
    width = lattice.metadata()["n"] ** 2 if lattice.registration["axis"] == "volume" else min(2048,lattice.total)
    expected_paths = {f"chunks/{start:06d}.json" for start in range(0,lattice.total,width)}
    actual_paths = {item["path"] for item in index["shards"]}
    if actual_paths != expected_paths or actual_paths != {
        file.relative_to(dataset).as_posix() for file in (dataset/"chunks").glob("*.json")
    }:
        report.disagree("chunk inventory differs from independent registration")

    with gzip.open(dataset/"centers.csv.gz","rt",newline="",encoding="utf-8") as stream:
        data = csv.reader(stream)
        if next(data,None) != list(CSV_FIELDS):
            report.disagree("CSV columns differ")
        for item in index["shards"]:
            first=report.observed
            relative = f"chunks/{first:06d}.json"
            if item["path"] != relative or item["start"] != first:
                raise ValueError("wrong atlas chunk order")
            packet = read(dataset / relative)
            if (
                not sealed(packet)
                or packet["start"] != first
                or packet["sha256"] != item["sha256"]
                or len(packet["rows"]) != item["count"]
                or packet["grid_id"] != index["grid"]["id"]
            ):
                raise ValueError("wrong sealed atlas chunk")
            if item["count"] != min(width,lattice.total-first):
                report.disagree("chunk row count differs from independent registration")
            for row in packet["rows"]:
                row_index = report.observed
                report.observed += 1
                if row_index >= lattice.total or row["index"] != row_index:
                    report.disagree("misplaced or duplicate atlas index")
                else:
                    point=lattice.coordinate(row_index)
                    if encoded(row["p"]) != encoded(point) or row["request_id"] != lattice.query(row_index).identity:
                        report.disagree("center coordinate or physical request differs")
                full, pos = row["full"], row["limited_position"]
                counts["full"][full["status"]] += 1
                counts["position"][pos["status"]] += 1
                counts["methods"][full["method"]] += 1
                counts["by_ideal_full"][row["ideal"]["full"]][full["status"]] += 1
                try:
                    _checked_position(root,name,lattice,model.grid["source_grid_id"],row)
                except (ArithmeticError, FileNotFoundError, KeyError, TypeError, ValueError) as error:
                    report.disagree(f"invalid position evidence: {error}")
                csv_entry = next(data,None)
                if csv_entry is not None:
                    report.csv_count += 1
                if csv_entry != ["" if v is None else str(v) for v in csv_row(row)]:
                    report.disagree("CSV row differs from center evidence")
                yield row
        report.csv_count += sum(1 for _ in data)

    if (report.observed != lattice.total or index["grid"]["total"] != lattice.total
            or candidate["total"] != lattice.total or report.csv_count != lattice.total):
        report.disagree("atlas denominator differs from independent registration")
    if encoded(counts) != encoded(index["counts"]):
        report.disagree("recorded grade counts differ from observed rows")
    if audit is None and report.errors:
        raise ValueError(f"{name}: {', '.join(report.errors)}")


@lru_cache(maxsize=4)
def _native_axis(n):
    return axis(n, True)


def coordinates(n, index):
    centers = _native_axis(n)
    return tuple(centers[(index // n**k) % n] for k in range(3))


def expected_rows(root, score):
    results = {}
    prior = {}
    for key, expected in score.items():
        if key == "local":
            name = "w5-14-local"
            denominator = expected["n"] ** 2
            planned_full, planned_open = expected["full"], expected["open"]
            center = lambda i: (
                Fraction(1031, 1000) + Fraction(i % 121, 20000),
                -Fraction(3, 1000) + Fraction(i // 121, 20000),
                Fraction(),
            )
        else:
            family, size, state = key.split("-")
            n = int(size)
            name = f"{family.lower()}-{state}-{n}"
            denominator = expected["denominator"]
            planned_full, planned_open = (
                expected["binary64_full"],
                expected["binary64_open"],
            )
            center = lambda i, size=n: coordinates(size, i)
        lattice=Lattice.create(physical_registrations()[name])
        audit=GridAudit(lattice)
        if lattice.total != denominator:
            audit.disagree("oracle denominator differs from independent registration")
        actual_full, actual_open, problems = [], [], []
        for row in rows(root, name, audit):
            identity = row["index"]
            if tuple(map(Fraction, row["p"])) != center(identity):
                problems.append(identity)
            status = row["full"]["status"]
            if status == "FULL":
                actual_full.append(identity)
            elif status == "OPEN":
                actual_open.append(identity)
            elif status != "NO":
                problems.append(identity)
        outcome = {
            "denominator": denominator,
            "position_scope": "unverified-historical-position; full mask scoring only",
            "expected_denominator": lattice.total,
            "observed_denominator": audit.observed,
            "csv_denominator": audit.csv_count,
            "integrity_errors": audit.errors,
            "full": actual_full,
            "open": actual_open,
            "problem_indices": problems,
            "accepted": actual_full == planned_full
            and actual_open == planned_open
            and not problems and not audit.errors,
        }
        if key != "local":
            prior[(family, n, int(state))] = set(actual_full)
            if n == 27 and family == "W5" and state == "15":
                outcome["full_centers"] = [
                    [str(v) for v in coordinates(n, i)] for i in actual_full
                ]
        results[name] = outcome
    for (family, n, alpha), wanted in sorted(prior.items()):
        if alpha < 15:
            older = prior.get((family, n, alpha + 1))
            if older is None:
                continue
            expected = score[f"{family}-{n}-{alpha}"]
            result = results[f"{family.lower()}-{alpha}-{n}"]
            result["lost"], result["gained"] = (
                sorted(older - wanted),
                sorted(wanted - older),
            )
            result["accepted"] &= (
                result["lost"] == expected["lost"]
                and result["gained"] == expected["gained"]
            )
    return results


def _subset(base, tightened):
    earlier = physical_input({**base, "p": [0, 0, 0]})
    later = physical_input({**tightened, "p": [0, 0, 0]})
    bound, next_bound = ExactStops.read(earlier), ExactStops.read(later)
    if (
        earlier.query.exact_lengths != later.query.exact_lengths
        or bound.angle_degrees != next_bound.angle_degrees
    ):
        return False
    return all(
        parent is None
        or child is not None
        and all(any(p <= lo <= hi <= q for p, q in parent) for lo, hi in child)
        for parent, child in zip(bound.source, next_bound.source, strict=True)
    )


EDIT_REGISTRATIONS = (
    ("09-edited-27", "09-released-27"),
    ("10-released-27", "10-edited-27"),
    ("W-released-27", "W-edited-27"),
    ("W-released-41", "W-edited-41"),
    ("w-q4-90-section", "w-q4-89-section"),
)


def reopen_edit_positions(root, volume, source_02f2a):
    """Require complete archive-backed position replay before issuing position claims."""
    with HistoricalPositions(volume) as history:
        for name in sorted({name for edit in EDIT_REGISTRATIONS for name in edit}):
            lattice = Lattice.create(physical_registrations()[name])
            original = (adopted_section(source_02f2a,name,lattice)
                        if name.startswith("w-q4-") else history.iter_positions(lattice.native))
            checked = adopted_refinements(source_02f2a,lattice) if name == "09-edited-27" else None
            open_dataset(root,name,Evaluator(lattice),archive=original,corrected=checked)


def _before_after(row, grid):
    return {"grid":grid, "request_id":row["request_id"], "position":row["limited_position"],
            "full":row["full"]}


def paired_edits(root, *, volume=None, source_02f2a=None):
    if (volume is None) != (source_02f2a is None):
        raise ValueError("position replay requires both frozen sources")
    archive_reopened = volume is not None
    if archive_reopened:
        reopen_edit_positions(root, volume, source_02f2a)
    available = read(root / "registry.json")["datasets"]
    out = {}
    for original, edited in EDIT_REGISTRATIONS:
        parent, child = available[original], available[edited]
        if not _subset(parent["input"], child["input"]):
            raise ValueError("comparison is not a nested physical tightening")
        full_change, position_change = Counter(), Counter()
        strict, numerical, full_loss, conflict = [], [], [], []
        remaining_reachable_open = 0
        stop_edit = [{"joint":i, "before":left, "after":right}
                     for i,(left,right) in enumerate(zip(parent["input"]["stops"],child["input"]["stops"],strict=True),1)
                     if encoded(left)!=encoded(right)]
        for a, b in zip(rows(root, original), rows(root, edited), strict=True):
            if a["index"] != b["index"] or encoded(a["p"]) != encoded(b["p"]):
                raise ValueError("profile comparison changed its literal centers")
            a_pos, b_pos = a["limited_position"], b["limited_position"]
            a_full, b_full = a["full"]["status"], b["full"]["status"]
            full_change[f"{a_full} to {b_full}"] += 1
            position_change[f"{a_pos['status']} to {b_pos['status']}"] += 1
            if archive_reopened and b_pos["status"] == "YES" and b_pos["strict_status"] == "OPEN":
                remaining_reachable_open += 1
            if archive_reopened and a_pos["status"] == "YES" and b_pos["strict_status"] == "NO":
                record = {"index":a["index"], "p":a["p"], "stop_edit":stop_edit,
                          "before":_before_after(a,original), "after":_before_after(b,edited)}
                if a_pos["strict_status"] == "YES":
                    strict.append(record)
                elif a_pos["strict_status"] == "OPEN" and a_pos["pose_status"] == "VERIFIED_NUMERIC":
                    numerical.append(record)
            if (a_full,b_full)==("FULL","NO"):
                full_loss.append(a["index"])
            if (
                (a_full, b_full) == ("NO", "FULL")
                or a_pos["strict_status"] == "NO"
                and b_pos["status"] == "YES"
            ):
                conflict.append(a["index"])
        out[f"{original} to {edited}"] = {
            "full": full_change,
            "position": position_change,
            "position_scope":"complete archive-backed replay" if archive_reopened else "unverified-historical-position",
            "strict_position_losses":strict, "numerical_only_position_losses":numerical,
            "position_yes_strict_open_after":remaining_reachable_open if archive_reopened else None,
            "full_pointing_loss_indices":full_loss,
            "conflict_indices": conflict,
        }
    return out


def write_losses(path, paired):
    fields=("tightening","kind","index","x","y","z","stops","before_grid","after_grid",
            "before_request","after_request","before_position","after_position","before_strict","after_strict",
            "before_pose","after_pose","before_position_receipt","after_position_receipt",
            "before_full","after_full","before_full_receipt","after_full_receipt")
    with path.open("x",newline="",encoding="utf-8") as stream:
        writer=csv.writer(stream)
        writer.writerow(fields)
        for name,result in paired.items():
            for field,kind in (("strict_position_losses","strict"),("numerical_only_position_losses","numerical-only")):
                for row in result[field]:
                    before,after=row["before"],row["after"]
                    p,q=before["position"],after["position"]
                    u,v=before["full"],after["full"]
                    writer.writerow((name,kind,row["index"],*row["p"],encoded(row["stop_edit"]).decode(),
                                    before["grid"],after["grid"],before["request_id"],after["request_id"],
                                    p["status"],q["status"],p["strict_status"],q["strict_status"],
                                    p["pose_status"],q["pose_status"],p["evidence_id"],q["evidence_id"],
                                    u["status"],v["status"],u["evidence_id"],v["evidence_id"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--volume",type=Path)
    parser.add_argument("--source-02f2a",type=Path)
    parser.add_argument("--position-losses",type=Path)
    args = parser.parse_args()
    if bool(args.volume) != bool(args.source_02f2a):
        parser.error("--volume and --source-02f2a must be supplied together")
    if args.position_losses and not args.volume:
        parser.error("position loss CSV requires authenticated historical archives")
    official=physical_registrations()
    registry=read(args.candidate/"registry.json")
    if (encoded(read(args.candidate/"inputs.json")) != encoded(official)
            or registry["registration_id"] != digest(official) or registry["datasets"].keys() != official.keys()):
        raise ValueError("candidate registration differs from the independent physical roster")
    oracle=read(args.expected)
    keys={"local"} | {f"{family}-{n}-{angle}" for family in ("W5","Wfree")
                      for n in (27,41) for angle in (13,14,15)}
    if oracle.keys()!=keys:
        raise ValueError("oracle does not contain all thirteen independent scopes")
    controls = expected_rows(args.candidate, oracle)
    nested = paired_edits(args.candidate, volume=args.volume, source_02f2a=args.source_02f2a)
    if args.position_losses:
        write_losses(args.position_losses,nested)
    passed = all(row["accepted"] for row in controls.values()) and not any(
        row["conflict_indices"] for row in nested.values()
    )
    with args.output.open("xb") as stream:
        stream.write(
            encoded(
                {
                    "passed": passed,
                    "independent_oracle": controls,
                    "nested_comparisons": nested,
                }
            )
        )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
