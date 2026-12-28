#!/usr/bin/env python3
"""Post-score checks for recovered preview decisions and archival raster mutations."""
from collections import Counter
from fractions import Fraction
import argparse
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_uru_02f5a_atlas import loss
from uru_02f5b_spatial import bundle_policy, file_hash, read_json, seal, solve, stage_read


def preview(parent, candidate, historical):
    transitions = Counter()
    failures = []
    for legacy in read_json(historical)["profiles"]:
        name = legacy["id"] + "-detail.json"
        old = read_json(parent / "data" / name)
        new = read_json(candidate / "data" / name)
        if not all(legacy[key] == old[key] == new[key] for key in ("abc", "stops")):
            raise ValueError(f"{name}: preview physical profile differs")
        for axis in "xyz":
            native = [Fraction(v, old["denominator"]) for v in old["axes"][axis]]
            if native != list(map(lambda v: Fraction(str(v)), legacy[axis])) or old["axes"][axis] != new["axes"][axis]:
                raise ValueError(f"{name}: preview coordinates differ")
        if any(legacy[key] != old["fields"][key] or legacy[key] != new["fields"][key] for key in ("ideal", "free")):
            raise ValueError(f"{name}: reference differs")
        for i, (prev, p, grade) in enumerate(zip(legacy["finite"], old["fields"]["finite"],
                                                new["fields"]["finite"], strict=True)):
            transitions[prev + p + grade] += 1
            if prev != "O" and prev != grade:
                failures.append((name, i, prev, p, grade))
    before = Counter()
    for transition, count in transitions.items():
        before[transition[:2]] += count
    if before != {"NN": 910276, "YY": 24231, "OO": 12562, "YO": 21, "NO": 265}:
        raise ValueError(f"unexpected historical comparison inventory {before}")
    if failures:
        raise ValueError(f"{len(failures)} lost preview cases. First {failures[0]}")
    return {"aligned": sum(transitions.values()), "recovered": {"YES": transitions["YOY"], "NO": transitions["NON"]},
            "transitions": dict(transitions)}


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True))


def reject(operation, message):
    try:
        operation()
    except ValueError as exc:
        if message in str(exc):
            return str(exc)
        raise
    raise ValueError(f"mutation was admitted, expected {message}")


def mutate(stage, candidate, parent, comparator, run, out):
    out.mkdir()
    result = {}
    small_dir = out / "partial"
    small_dir.mkdir()
    stage_record, _, jobs = stage_read(stage)
    residuals = [job for job in jobs if job["baseline"] == "O"]
    # Invalid compatibility policy must fail before any new work is submitted.
    altered = bundle_policy(small_dir, stage_record, "b4", False, residuals, 1)
    altered.pop("sha256")
    altered["fallback"]["depth"] = 6
    write(small_dir / "policy.json", seal(altered))
    result["M20"] = reject(lambda: solve(stage, small_dir, "b4", False, 1, 1, True), "different roster, policy or implementation")
    bad_stage = out / "dropped-destination"
    shutil.copytree(stage, bad_stage)
    rows = read_json(bad_stage / "physical-roster.json")
    row = next(row for row in rows if len(row["destinations"]) > 1)
    lost = row["destinations"].pop()
    write(bad_stage / "physical-roster.json", rows)
    record = read_json(bad_stage / "manifest.json")
    record.pop("sha256")
    record["roster"] = file_hash(bad_stage / "physical-roster.json")
    write(bad_stage / "manifest.json", seal(record))
    result["M19"] = {"rejected": reject(lambda: stage_read(bad_stage), "destinations or distinct physical queue changed"),
                     "destination": lost}
    from uru_02f5b_spatial import read_chunk, shard_paths, validate_chunk
    target, marker = shard_paths(run, 0)
    partial, partial_marker = shard_paths(small_dir, 0)
    with target.open("rb") as src, partial.open("wb") as dest:
        dest.write(src.read(20))
    if partial_marker.exists():
        raise ValueError("interrupted packet unexpectedly entered accepted shard ledger")
    try:
        read_chunk(partial)
    except (EOFError, gzip.BadGzipFile):
        pass
    else:
        raise ValueError("truncated compressed packet was read")
    shutil.copyfile(marker, partial_marker)
    mutation = reject(lambda: validate_chunk(small_dir, 0, residuals[:144],
                                               read_json(run / "policy.json")), "proof bytes")
    logical = out / "resume-with-partial"
    logical.mkdir()
    policy = read_json(run / "policy.json")
    os.link(run / "policy.json", logical / "policy.json")
    last = (len(residuals) - 1) // policy["shard_size"]
    for index in range(last):
        for source in shard_paths(run, index):
            os.link(source, logical / source.name)
    actual, _ = shard_paths(run, last)
    interrupted, _ = shard_paths(logical, last)
    with actual.open("rb") as src, interrupted.open("wb") as dest:
        dest.write(src.read(20))
    solve(stage, logical, "b4", False, 4, policy["shard_size"], True)
    old_rows, _ = validate_chunk(run, last, residuals[last * policy["shard_size"]:], policy)
    new_rows, _ = validate_chunk(logical, last, residuals[last * policy["shard_size"]:], policy)
    if not interrupted.with_suffix(".partial").is_file() or [r["packet"] for r in old_rows] != [r["packet"] for r in new_rows]:
        raise ValueError("resumed shard did not replicate the accepted packets")
    result["M21"] = {"rejected": mutation, "recovered": len(new_rows), "retained_partial": True}
    wrong = out / "same-totals"
    (wrong / "data").mkdir(parents=True)
    for path in (candidate / "data").glob("*.json"):
        if path.name != "P047-detail.json":
            (wrong / "data" / path.name).symlink_to(path)
    specimen = read_json(candidate / "data/P047-detail.json")
    field = list(specimen["fields"]["finite"])
    correct, transferred = 69953, field.index("O")
    if field[correct] != "Y":
        raise ValueError("expected established P047 axial YES control")
    field[correct], field[transferred] = field[transferred], field[correct]
    specimen["fields"]["finite"] = "".join(field)
    write(wrong / "data/P047-detail.json", specimen)
    proc = subprocess.run([sys.executable, str(comparator), "--parent", str(parent), "--candidate", str(wrong)],
                          text=True, capture_output=True, check=False)
    (out / "M18.log").write_text(proc.stdout + proc.stderr)
    if proc.returncode == 0 or "69953" not in proc.stdout or "Spatial regression" not in proc.stderr:
        raise ValueError("same-total mutation did not fail by center")
    result["M18"] = {"lost": correct, "transferred": transferred}
    if loss("Y", "O") != "?" or loss("Y", "N") != "L" or loss("Y", "Y") != "K":
        raise ValueError("loss truth table confuses verified NO with uncertainty")
    center = read_json(candidate / "data/P047-detail.json")
    field = center["fields"]
    checked = sum(1 for f, g, mask in zip(field["free"], field["finite"], field["free_loss"], strict=True)
                  if f == "Y" and g == "O" and mask == "?")
    if checked != sum(f == "Y" and g == "O" for f, g in zip(field["free"], field["finite"], strict=True)):
        raise ValueError("published comparison promoted an OPEN point")
    from verify_uru_02f5b_release import verify_derived_masks

    verify_derived_masks(field, center["id"])
    selected = next(i for i, (f, g) in enumerate(zip(field["free"], field["finite"], strict=True))
                    if f == "Y" and g == "O")
    invalid = {**field, "free_loss": field["free_loss"][:selected] + "L" + field["free_loss"][selected+1:]}
    result["M22"] = {"finite_open_with_free_yes_as_unknown": checked, "test_index": selected,
                     "rejected": reject(lambda: verify_derived_masks(invalid, center["id"]),
                                        "loss mask does not preserve OPEN")}
    write(out / "results.json", result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "candidate", "preview", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("stage", "comparator", "run", "mutations"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    write(args.output, preview(args.parent, args.candidate, args.preview))
    if args.mutations:
        mutate(args.stage, args.candidate, args.parent, args.comparator, args.run, args.mutations)


if __name__ == "__main__":
    main()
