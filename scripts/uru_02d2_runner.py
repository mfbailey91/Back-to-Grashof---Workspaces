"""Versioned 02D.2 driver. Research outputs always use a fresh directory."""

from __future__ import annotations

import argparse
import dataclasses
import json
import platform
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy
import scipy
from uru_02d1_protocol import BASE, git, read_inventory, sha, source_identity
from uru_02d2_mini import mini_design
from uru_02d2_protocol import (
    METHODS,
    Slot,
    fingerprint,
    freeze_design,
    read,
    reduce_rows,
    slots,
    verify_bank,
    verify_slot,
    write,
)
from uru_02d2_study import run_candidate

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = Path("reference/02D/tools/make_queries.py")
CASES = Path("reference/02D/fixtures/cases.json")
RESEARCH_SCRIPT = Path(__file__).relative_to(ROOT)


def source_contract(kit: Path, reference: Path) -> dict[str, Any]:
    if subprocess.run(["git", "merge-base", "--is-ancestor", BASE, "HEAD"], cwd=ROOT,
                      check=False).returncode:
        raise ValueError("implementation is outside the reviewed 02C ancestry")
    if git(reference, "rev-parse", "HEAD").strip() != BASE or git(reference, "status", "--porcelain").strip():
        raise ValueError("02C reference checkout does not match its clean pin")
    plan = read(kit / "contracts/experiment_02D2.json")
    historical = ROOT / plan["parent"]["release"]
    ref_release = reference / plan["parent"]["base"]["release"]
    verified = {}
    for name, directory, info in (("02D1", historical, plan["parent"]),
                                  ("02C", ref_release, plan["parent"]["base"])):
        values = {f: sha(directory / f) for f in info["release_sha256"]}
        if values != info["release_sha256"] or len(read_inventory(directory)) != info["entries"]:
            raise ValueError(f"changed pinned {name} release")
        verified[name] = values
    kit_rows = read_inventory(kit)
    if len(kit_rows) != 39:
        raise ValueError("changed 02D.2 kit inventory")
    return {
        "implementation": source_identity(ROOT), "parents": verified, "kit": kit_rows,
        "runtime": {"python": sys.version, "platform": platform.platform(),
                    "node": subprocess.check_output(["node", "--version"], text=True).strip(),
                    "numpy": numpy.__version__, "scipy": scipy.__version__},
    }


def numerical_source() -> dict[str, str]:
    names = [
        *sorted((ROOT / "src/grashof_workspace/pointing_families/uru_02d").glob("*.py")),
        ROOT / RESEARCH_SCRIPT,
        *(ROOT / "scripts" / name for name in (
            "uru_02d2_study.py", "uru_02d2_protocol.py", "uru_02d_run.py",
            "uru_02d_reference.cjs", "uru_02d_surface_audit.cjs",
        )),
    ]
    return {name.relative_to(ROOT).as_posix(): sha(name) for name in names}


def pilot_grid(kit: Path) -> tuple[Slot, ...]:
    return slots(kit / "contracts/pilot_slots.csv")


def read_timing(path: Path, arm: str, n: int) -> dict[str, Any]:
    folder = path / arm
    config = read(folder / "config.json")
    lines = [json.loads(line) for line in (folder / "builds.jsonl").read_text().splitlines()]
    rows = [row for row in lines if row["n"] == n]
    if len(rows) != 4 or len(config) != 8 or any(
        row["method"] != "A-refined" or row["phase"] != [0, 0, 0] for row in rows
    ):
        raise ValueError(f"reference timing incomplete for {arm} at {n}")
    measured = [r["buildAndWriteMs"]/1000 for r in rows[1:]]
    return {"arm": arm, "n": n, "warmup_s": rows[0]["buildAndWriteMs"]/1000,
            "times_s": measured, "T_s": statistics.median(measured),
            "peak_bytes": max(r["peak_rss_kib"] for r in rows)*1024,
            "scope": "per-process one worker, parallel development; unmatched host load",
            "build_log_sha256": sha(folder / "builds.jsonl")}


def build_subcommand(args: argparse.Namespace) -> None:
    slot = Slot(args.split, args.method, args.arm, args.n, args.phase, args.times)
    receipt = run_candidate(args.out, slot, args.geometry, args.kit / CASES, args.source,
                            quota=args.quota, ceiling_s=args.ceiling)
    print(json.dumps({"slot": slot.key, "status": receipt["status"],
                      "geometry_status": receipt["geometry_status"], "elapsed_s": receipt["elapsed_s"]}))


def pilot_subcommand(args: argparse.Namespace) -> None:
    if set(args.methods) - set(METHODS):
        raise ValueError("only research candidate methods are accepted")
    args.out.mkdir(parents=True, exist_ok=False)
    provisional = args.out / "provisional"
    provisional.mkdir()
    contract = numerical_source()
    source = fingerprint(contract)
    design = read(args.kit / CASES)
    geometry = args.out / "construction-input.json"
    write(geometry, {name: design[name] for name in ("arms", "five")})
    write(args.out / "source.json", {"digest": source, "files": contract})
    wanted = [slot for slot in pilot_grid(args.kit)
              if slot.arm == args.arm and slot.method in args.methods]
    statuses = []
    for slot in wanted:
        timing = read_timing(args.timing, slot.arm, slot.n)
        ceiling = timing["T_s"] * slot.ceiling_T
        # Fixed exploratory throughputs reserve time for extraction. A build can still overrun.
        quota = (int(min(145_000, max(10_000, ceiling*4600))) if slot.method == "B2"
                 else int(min(136, max(12, ceiling*7))))
        log = args.out / (slot.key + ".log")
        command = [
            sys.executable, "-B", str(ROOT / RESEARCH_SCRIPT), "slot",
            "--kit", str(args.kit), "--geometry", str(geometry), "--out", str(provisional / slot.key),
            "--source", source, "--split", slot.split, "--method", slot.method, "--arm", slot.arm,
            "--n", str(slot.n), "--phase", str(slot.phase), "--times", str(slot.ceiling_T),
            "--quota", str(quota), "--ceiling", str(ceiling),
        ]
        with log.open("xb") as stream:
            try:
                process = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=False,
                                         timeout=min(55, max(16, ceiling*1.4+8)))
                exit_code: int | None = process.returncode
            except subprocess.TimeoutExpired:
                exit_code = None
        audit = provisional / slot.key / "audit.json"
        if exit_code == 0 and audit.is_file():
            record = read(audit)
            status = {"status": record["status"], "geometry_status": record["geometry_status"],
                      "elapsed_s": record["elapsed_s"], "peak_bytes": record["peak_bytes"],
                      "reason": "unmatched load or required controls unresolved",
                      "audit_sha256": sha(audit)}
        else:
            status = {"status": "HELD", "geometry_status": "UNAVAILABLE",
                      "reason": "worker overran timeout" if exit_code is None else "candidate build failed",
                      "log_sha256": sha(log)}
        statuses.append({"slot": dataclasses.asdict(slot), "source": source, "quota": quota,
                         "ceiling_s": ceiling, **status})
        with (args.out / "pilot.jsonl").open("ab") as output:
            output.write((json.dumps(statuses[-1], sort_keys=True) + "\n").encode())
        print(slot.key, status["status"], flush=True)
    write(args.out / "pilot-summary.json", {"status": "DEVELOPMENT", "source": source, "slots": statuses,
                                           "timing": "separate single-worker processes on shared host",
                                           "matched_host_load": False})


def write_replay(out: Path) -> None:
    (out / "replay.sh").write_text(
        '#!/bin/sh\nset -eu\ncd "$REPOSITORY"\n'
        'export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg\n'
        'exec "${PYTHON:-python3}" -B scripts/uru_02d2_runner.py "$@"\n', encoding="utf-8",
    )


def confirmation(args: argparse.Namespace) -> None:
    frozen = read(args.freeze / "design.json")
    actual = source_contract(args.kit, args.reference)
    if fingerprint(actual) != frozen["design"]["source"]:
        raise ValueError("changed source before confirmation")
    if fingerprint(frozen["design"]) != frozen["digest"]:
        raise ValueError("changed frozen settings")
    args.out.mkdir(parents=True, exist_ok=False)
    if not frozen["design"]["eligible"]:
        write(args.out / "decision.json", {"status": "NOT_ELIGIBLE",
              "reason": "no method passed construction, export, audit and phase selection"})
        return
    bank = args.out / "bank"
    subprocess.run([sys.executable, "-B", str(args.kit / GENERATOR), "--out", str(bank),
                    "--freeze", frozen["digest"]], check=True)
    data = verify_bank(bank, frozen, frozen["design"]["settings"])
    write(args.out / "decision.json", {"status": "BANK_READY", "files": data["files"]})


def freeze(args: argparse.Namespace) -> None:
    contract = source_contract(args.kit, args.reference)
    actual_source = fingerprint(contract)
    design = read(args.kit / "reference/02D/experiment.json")
    expected = tuple(slot for slot in pilot_grid(args.kit) if slot.method in METHODS)
    numerics = fingerprint(numerical_source())
    seen = set()
    audited = []
    for folder in args.pilot:
        report = read(folder / "pilot-summary.json")
        receipt = read(folder / "source.json")
        if fingerprint(receipt["files"]) != receipt["digest"] or report["source"] != receipt["digest"]:
            raise ValueError("invalid pilot source manifest")
        for status in report["slots"]:
            slot = Slot(**status["slot"])
            if slot not in expected or slot in seen:
                raise ValueError("duplicate or unexpected slot")
            seen.add(slot)
            data = folder / "provisional" / slot.key
            if status["source"] != receipt["digest"]:
                raise ValueError("slot does not bind its pilot source")
            if status.get("audit_sha256"):
                if sha(data / "audit.json") != status["audit_sha256"]:
                    raise ValueError("changed source-bound audit")
                checked = verify_slot(data, slot, receipt["digest"])
                if receipt["digest"] != numerics:
                    checked.update(status="HELD", selection_reason="development source snapshot")
                elif report.get("matched_host_load") is not True:
                    checked.update(status="HELD", selection_reason="unmatched host load")
                audited.append(checked)
            else:
                audited.append(status)
    requirements = reduce_rows(expected, audited)
    frozen = freeze_design(actual_source, expected, {
        "cases_sha256": sha(args.kit / CASES), "generator_sha256": sha(args.kit / GENERATOR),
        "generator_design_sha256": sha(args.kit / "reference/02D/experiment.json"),
        "profile": "five", "bank_arms": design["confirmation"],
        "bank_counts": {key: design["queries_per_arm"]["confirmation"][key]
                        for key in ("fk_uniform", "fk_stop", "ball", "rings")},
        "phase_contract_sha256": sha(args.kit / "contracts/experiment_02D2.json"),
        "numerical_source": numerics, "timing": "unmatched development",
    }, requirements)
    args.out.mkdir(parents=True, exist_ok=False)
    write(args.out / "source.json", contract)
    write(args.out / "design.json", frozen)
    write(args.out / "eligibility.json", requirements)
    write(args.out / "reopened-checks.json", [{
        "slot": row["slot"], "status": row["status"],
        "selection_reason": row.get("selection_reason", row.get("reason")),
    } for row in audited])
    write_replay(args.out)


def parser() -> argparse.Namespace:
    cli = argparse.ArgumentParser(description=__doc__)
    stages = cli.add_subparsers(dest="stage", required=True)

    def stage(name: str, kit: bool = True) -> argparse.ArgumentParser:
        app = stages.add_parser(name)
        app.add_argument("--out", type=Path, required=True)
        if kit:
            app.add_argument("--kit", type=Path, required=True)
        return app

    mini = stage("mini", False)
    mini.add_argument("--bridge", action="store_true")
    build = stage("slot")
    build.add_argument("--geometry", type=Path, required=True)
    for name in ("source", "arm", "method"):
        build.add_argument("--" + name, required=True)
    for name in ("n", "phase", "times", "quota"):
        build.add_argument("--" + name, type=int, required=True)
    build.add_argument("--ceiling", type=float)
    build.add_argument("--split", default="development")
    pilot = stage("pilot")
    pilot.add_argument("--timing", type=Path, required=True)
    pilot.add_argument("--arm", required=True)
    pilot.add_argument("--methods", nargs="+", default=list(METHODS))
    lock = stage("freeze")
    lock.add_argument("--reference", type=Path, required=True)
    lock.add_argument("--pilot", type=Path, action="append", default=[])
    confirm = stage("confirm")
    confirm.add_argument("--reference", type=Path, required=True)
    confirm.add_argument("--freeze", type=Path, required=True)
    return cli.parse_args()


def main() -> None:
    args = parser()
    args.out = args.out.resolve()
    if args.stage == "mini":
        print(mini_design(args.out, bridge=args.bridge))
    else:
        args.kit = args.kit.resolve()
        if args.out.is_relative_to(args.kit):
            raise ValueError("output would alter the immutable kit")
        handler = {"slot": build_subcommand, "pilot": pilot_subcommand,
                   "freeze": freeze, "confirm": confirmation}[args.stage]
        handler(args)


if __name__ == "__main__":
    main()
