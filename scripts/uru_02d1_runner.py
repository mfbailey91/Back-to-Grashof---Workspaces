"""Release and staged replay commands for Work 02D.1."""

from __future__ import annotations

import argparse
import os
import platform
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from run_pointing_work02d import run
from uru_02d1_experiments import PILOT_ARMS, build_slabs, finish_section, time_reference
from uru_02d1_protocol import (
    BASE,
    POLICY,
    as_json,
    gate_results,
    git,
    parents,
    require_identity,
    sha,
    source_identity,
    write,
)

ROOT = Path(__file__).resolve().parents[1]


def ledger(out: Path) -> None:
    with (out / "SHA256SUMS").open("x", encoding="utf-8") as stream:
        for file in sorted(out.rglob("*")):
            if file.is_file() and file != out / "SHA256SUMS":
                stream.write(f"{sha(file)}  {file.relative_to(out)}\n")


def frozen_input(stage: Path, identity: dict[str, Any], parent_identity: dict[str, Any]) -> dict[str, Any]:
    from uru_02d1_protocol import read_inventory

    entries = read_inventory(stage)
    if set(entries) != {str(p.relative_to(stage)) for p in stage.rglob("*")
                        if p.is_file() and p != stage / "SHA256SUMS"}:
        raise ValueError("stage inventory does not cover its actual files")
    receipt: dict[str, Any] = as_json(stage / "manifest.json")
    require_identity(receipt["identity"], identity)
    require_identity(receipt["parents"], parent_identity)
    return receipt


def portable_replay(out: Path, args: argparse.Namespace) -> None:
    parameters = [args.stage, "--reference", '"$REFERENCE"', "--kit", '"$KIT"',
                  "--out", '"$OUTPUT"']
    if args.frozen_source:
        parameters += ["--frozen-source", '"$FROZEN_SOURCE"']
    if args.stage == "d1-slab":
        parameters += ["--method", args.method, "--quota", str(args.quota),
                       "--phase", args.phase, "--arms", *args.arms]
    if args.stage == "d1-timing":
        parameters += ["--arms", *args.arms, "--resolutions", *map(str, args.resolutions)]
    if args.stage in {"d1-report", "freeze", "confirm", "audit"}:
        for name, value in (("sections", '"$SECTIONS"'), ("freeze", '"$FREEZE"'),
                            ("comparison", '"$COMPARISON"'), ("baseline", '"$BASELINE"'),
                            ("confirmation", '"$CONFIRMATION"'), ("audit_receipt", '"$AUDIT_RECEIPT"'),
                            ("timing", '"$TIMING"'), ("deep_b1", '"$DEEP_B1"')):
            if getattr(args, name, None):
                parameters += ["--" + name.replace("_", "-"), value]
        for index, _ in enumerate(args.pilot, start=1):
            parameters += ["--pilot", f'"$PILOT_{index}"']
    argv = " ".join(arg if arg.startswith('"$') else shlex.quote(arg) for arg in parameters)
    (out / "replay.sh").write_text(
        "#!/bin/sh\nset -eu\n"
        '# Set the named input directories and a fresh OUTPUT. Activate the project environment.\n'
        'cd "$REPOSITORY"\n'
        f'PYTHONPATH=src MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 "${{PYTHON:-python3}}" -B '
        f'scripts/run_pointing_work02d.py {argv}\n', encoding="utf-8"
    )


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("d1-sections", "d1-slab", "d1-timing", "d1-report",
                                          "freeze", "confirm", "audit"))
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--frozen-source", type=Path)
    parser.add_argument("--sections", type=Path)
    parser.add_argument("--pilot", type=Path, action="append", default=[])
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--comparison", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--confirmation", type=Path)
    parser.add_argument("--audit-receipt", type=Path)
    parser.add_argument("--timing", type=Path)
    parser.add_argument("--deep-b1", type=Path)
    parser.add_argument("--method", choices=("B1", "C", "C0"), default="B1")
    parser.add_argument("--quota", type=int, default=65536)
    parser.add_argument("--phase", default="centered")
    parser.add_argument("--arms", nargs="+", choices=PILOT_ARMS, default=PILOT_ARMS)
    parser.add_argument("--resolutions", nargs="+", type=int, choices=(52, 76), default=(52,))
    return parser.parse_args()


def main() -> None:
    args = parse()
    ref, kit, out = args.reference.resolve(), args.kit.resolve(), args.out.resolve()
    if git(ref, "rev-parse", "HEAD").strip() != BASE or git(ref, "status", "--porcelain").strip():
        raise ValueError("02C reference checkout does not match its clean pin")
    if out.is_relative_to(ref) or out.is_relative_to(kit):
        raise ValueError("choose a fresh output outside the immutable inputs")
    parent_identity = parents(ROOT, ref, kit)
    identity = source_identity(ROOT)
    if identity["git_base"] != BASE:
        raise ValueError("implementation must descend from the reviewed 02C base during this sprint")
    sections = (frozen_input(args.sections.resolve(), identity, parent_identity)
                if args.sections else {})
    pilots = [frozen_input(path.resolve(), identity, parent_identity) for path in args.pilot]
    if sections and sections["stage"] != "d1-sections":
        raise ValueError("expected a fixed-height section receipt")
    if any(pilot["stage"] != "d1-slab" for pilot in pilots):
        raise ValueError("expected a blind slab receipt")
    keys = [(pilot["result"]["method"], pilot["result"]["phase"], pilot["result"]["quota"])
            for pilot in pilots]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate pilot setting")
    candidates = {method: {} for method in ("B1", "C")}
    for method in candidates:
        observed = [p["result"] for p in pilots if p["result"]["method"] == method]
        if observed:
            candidates[method] = {
                "blind_neighborhood": any(r["blind_neighborhood"] for r in observed),
                "qualifying_solid": all(r["qualifying_solid"] for r in observed),
                "phase_controls_pass": all(r["phase_controls_pass"] for r in observed),
                "independent_witnesses": all(r["independent_witnesses"] for r in observed),
            }
    freeze = frozen_input(args.freeze.resolve(), identity, parent_identity) if args.freeze else {}
    if args.stage in {"confirm", "audit"} and freeze.get("stage") != "freeze":
        raise ValueError("this stage requires a verified freeze")
    if args.stage == "d1-report":
        if not (sections and pilots and args.baseline and args.frozen_source
                and args.confirmation and args.audit_receipt and freeze.get("stage") == "freeze"):
            raise ValueError("review expects baseline, sections, pilots, freeze, confirmation and audit")
        if (freeze["sections_sha256"] != sha(args.sections / "manifest.json")
                or freeze["pilot_sha256"] != [sha(path / "manifest.json") for path in args.pilot]):
            raise ValueError("review inputs do not bind the freeze")
        freeze_hash = sha(args.freeze / "manifest.json")
        for stage, folder in (("confirm", args.confirmation), ("audit", args.audit_receipt)):
            receipt = frozen_input(folder.resolve(), identity, parent_identity)
            if receipt.get("stage") != stage or receipt.get("freeze_sha256") != freeze_hash:
                raise ValueError(f"{stage} receipt does not bind the freeze")
        if args.timing:
            timing = frozen_input(args.timing.resolve(), identity, parent_identity)
            if timing.get("stage") != "d1-timing":
                raise ValueError("review expects a timing-stage receipt")
    out.mkdir(parents=True, exist_ok=False)
    result: dict[str, Any] = {}
    checked: dict[str, Any] = {}
    if args.stage == "d1-sections":
        if not args.frozen_source:
            raise ValueError("section audit needs the verified and frozen 02D source path")
        result = finish_section(ROOT, out)
        checked["strips"] = run(["node", str(kit / "tools/audit_strips.cjs"),
                                 str(args.frozen_source.resolve()), str(out / "arcs")],
                                ROOT, out / "strip-audit.json")
        audit = as_json(out / "strip-audit.json") if not checked["strips"]["exit"] else []
        result["controls_pass"] = (result["controls_pass"] and len(audit) == 4
                                   and all(row["contradictions"] == 0 for row in audit))
    elif args.stage == "d1-slab":
        result = build_slabs(ROOT, out, args.method, tuple(args.arms), args.quota, args.phase)
    elif args.stage == "d1-timing":
        result = time_reference(ROOT, ref, out, tuple(args.arms), tuple(args.resolutions))
    elif args.stage == "d1-report":
        from uru_02d1_report import build_review

        result = build_review(ROOT, ref, kit, out, args, sections["result"], candidates)
    elif args.stage == "freeze":
        if not sections or not pilots:
            raise ValueError("freeze expects development sections and blind slab receipts")
        result = {"gates": gate_results(sections["result"], candidates, {}),
                  "settings": [p["result"] for p in pilots],
                  "eligible": bool(gate_results(sections["result"], candidates, {})["G2"]["methods"])}
    elif args.stage == "confirm":
        if not freeze["result"]["eligible"]:
            result = {"status": "NOT_ELIGIBLE", "reason": "frozen discovery gate is held"}
        else:
            generator = ROOT / "results/pointing_program/02d_uru/2026-12-17_work02d_review/input-kit/tools/make_queries.py"
            checked["queries"] = run([sys.executable, str(generator), "--out", str(out / "queries"),
                                      "--freeze", sha(args.freeze / "manifest.json")],
                                     ROOT, out / "queries.log")
            result = {"status": "QUERY_BANK_READY" if not checked["queries"]["exit"] else "BLOCKED"}
    elif args.stage == "audit":
        comparison = (frozen_input(args.comparison.resolve(), identity, parent_identity)
                      if args.comparison else {})
        if comparison and comparison.get("freeze_sha256") != sha(args.freeze / "manifest.json"):
            raise ValueError("comparison does not bind the frozen manifest")
        result = {"gates": gate_results(sections.get("result", {}), candidates,
                                        comparison.get("result", {})),
                  "status": "AUDITED" if comparison else "NO_MATCHED_COMPARISON"}
    require_identity(identity, source_identity(ROOT))
    portable_replay(out, args)
    write(out / "manifest.json", {
        "schema": "uru-02d1-stage-v1", "stage": args.stage, "identity": identity,
        "parents": parent_identity, "numerical_policy": POLICY, "result": result, "checks": checked,
        "host": {"platform": platform.platform(), "machine": platform.machine(),
                 "python": sys.version, "node": subprocess.check_output(["node", "--version"],
                                                                        text=True).strip(),
                 "browser_environment_keys": [key for key in ("PA_POINTING_CHROME", "NODE_PATH")
                                              if key in os.environ]},
        "sections_sha256": sha(args.sections / "manifest.json") if args.sections else None,
        "pilot_sha256": [sha(path / "manifest.json") for path in args.pilot],
        "freeze_sha256": sha(args.freeze / "manifest.json") if args.freeze else None,
    })
    ledger(out)
    print(out / "manifest.json")
