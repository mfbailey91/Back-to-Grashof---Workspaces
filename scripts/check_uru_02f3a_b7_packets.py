#!/usr/bin/env python3
"""Replay the authentic B7 evidence and challenge every attached full packet."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

from check_uru_02f3_release import inputs, read, sha, write
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.full import verify_historical_full


REASON = "attached full-pointing proof rejected"
ORIGINAL = Path(__file__).with_name("check_uru_02f3_release.py")


def score_command(args, scorer, output):
    return [sys.executable,"-B",str(scorer),"score","--inputs",str(args.inputs),
            "--expected",str(args.expected),"--candidates",str(args.candidates),"--output",str(output)]


def historical_score(args):
    """Read historical grades in the pinned engine, plus explicit sphere readback."""
    home = args.historical_source.resolve()
    env = {**os.environ,"PYTHONPATH":str(home/"src")}
    raw_output = args.output.with_name("original-"+args.output.name)
    process = subprocess.run(score_command(args,home/"scripts"/ORIGINAL.name,raw_output),cwd=home,
                             env=env,capture_output=True,text=True,timeout=240)
    if process.returncode!=0:
        raise ValueError(f"pinned historical scorer failed: {process.stderr}")
    original = read(raw_output)
    failures = []
    for row, candidate, result in zip(inputs(args.inputs),read(args.candidates/"candidates.json"),
                                      original["results"],strict=True):
        if row["kind"] == "circle" and not verify_historical_full(
                physical_input(row["request"]),candidate["record"]["full"]):
            result["error"] = REASON
            failures.append(row["id"])
    report = {**original,"gate":"HELD" if failures else "PASS","failures":failures}
    write(args.output,report)
    return int(bool(failures))


def write_variant(source, candidates, affected, destination):
    destination.mkdir()
    for item in candidates:
        if item["id"] in affected:
            packet = item["record"]["full"]
            opposite = {"YES":"NO","NO":"YES","OPEN":"YES"}[packet["status"]]
            item["record"]["full"] = {**packet,"status":opposite,"strict_status":opposite,"certificate":None}
    file = destination/"candidates.json"
    write(file,candidates)
    write(destination/"seal.json",{"input_sha256":sha(source),"candidate_sha256":sha(file),"rows":len(candidates)})


def run_matrix(args):
    out = args.output
    out.mkdir()
    circle_ids = tuple(row["id"] for row in inputs(args.inputs) if row["kind"]=="circle")
    if len(circle_ids)!=4:
        raise ValueError("expected four physical circle rows in B7")
    original = args.candidates
    rows = []
    variants = [(),*((i,) for i in circle_ids),circle_ids]
    for index, affected in enumerate(variants):
        label = "authentic" if not affected else f"forged-{index}"
        case = out/label
        case.mkdir()
        candidates = case/"candidates" if affected else original
        if affected:
            write_variant(args.inputs,read(original/"candidates.json"),set(affected),candidates)
        args.candidates = candidates
        scored = case/"score.json"
        if args.historical_source is None:
            command = score_command(args,ORIGINAL,scored)
        else:
            command = [sys.executable,"-B",__file__,"historical-score","--inputs",str(args.inputs),
                       "--expected",str(args.expected),"--candidates",str(candidates),"--output",str(scored),
                       "--historical-source",str(args.historical_source)]
        process = subprocess.run(command,capture_output=True,text=True,timeout=300)
        (case/"process.log").write_text(process.stdout+process.stderr)
        if not scored.exists():
            raise ValueError(f"{label} did not write a score; inspect {case/'process.log'}")
        report = read(scored)
        errors = {row["id"]:row.get("error") for row in report["results"] if "error" in row}
        okay = (report["rows"]==42 and report["failures"]==list(affected)
                and report["gate"]==("HELD" if affected else "PASS")
                and process.returncode==int(bool(affected))
                and errors==dict.fromkeys(affected,REASON))
        rows.append({"variant":label,"field":"record.full" if affected else None,
                     "expected_rejected":list(affected),"observed_rejected":report["failures"],
                     "score_exit":process.returncode,"reasons":errors,"passed":okay})
    check = all(row["passed"] for row in rows)
    write(out/"matrix.json",{"gate":"PASS" if check else "HELD","authentic_rows":42,
                             "scope":"historical" if args.historical_source else "successor","rows":rows})
    return int(not check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation",required=True)
    for operation in ("matrix","historical-score"):
        command = sub.add_parser(operation)
        for name in ("inputs","expected","candidates","output"):
            command.add_argument("--"+name,type=Path,required=True)
        command.add_argument("--historical-source",type=Path,required=operation=="historical-score")
    args = parser.parse_args()
    for name in ("inputs","expected","candidates","output","historical_source"):
        value = getattr(args,name)
        if value is not None:
            setattr(args,name,value.resolve())
    raise SystemExit((run_matrix if args.operation=="matrix" else historical_score)(args))


if __name__=="__main__":
    main()
