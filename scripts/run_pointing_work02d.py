"""Run a Work 02D baseline, section review, or pilot in a fresh directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LAB = Path("docs/paper/interactive/pointing_lab")
PIN = "7224bb72973600aa3d7a95a44724583a48551c7e"
RELEASE = Path("results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative")


def dump(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(command: list[str], cwd: Path, log: Path) -> dict[str, Any]:
    env = {**os.environ, "PYTHONPATH": str(cwd / "src"), "MPLBACKEND": "Agg",
           "PYTHONDONTWRITEBYTECODE": "1"}
    start = time.monotonic()
    with log.open("xb") as stream:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=stream,
                                stderr=subprocess.STDOUT, check=False)
    return {"command": shlex.join(command), "cwd": str(cwd), "exit": result.returncode,
            "elapsed_s": time.monotonic() - start, "log": log.name}


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def baseline(reference: Path, kit: Path, output: Path) -> dict[str, Any]:
    py, lab, archive = sys.executable, reference / LAB, reference / RELEASE
    reference_inputs = str(archive / "review/reference-kit")
    focused = ["tests/test_uru_02c_position.py", "tests/test_pointing_limited_a_position.py",
               "tests/test_uru_02b_contract.py", "tests/test_uru_02b_review_corrections.py",
               "tests/test_pointing_work02c_release.py"]
    checks = {
        "preflight": [py, "-B", str(kit / "tools/preflight.py"), "--repo", str(reference),
                      "--extended"],
        "w-probe": ["node", str(kit / "tools/probe_w.cjs"), str(reference)],
        "python-ledger": [py, "-B", "tests/replay_uru_02c_bounds.py", reference_inputs,
                          "--output", str(output / "replayed-python.json")],
        "js-ledger": ["node", "tests/check_uru_02c_ledger.cjs", reference_inputs],
        "full-challenge": ["node", "tests/check_uru_02c_full.cjs", str(lab)],
        "selected-tests": [py, "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=",
                           "-q", *focused],
        "browser": ["node", str(lab / "check_uru_02c_browser.cjs"), str(archive / "explorer")],
        "imports": [py, "-B", "-c", ("import sys, numpy, scipy; "
                    "import grashof_workspace.pointing_families.limited_a_position as p; "
                    "print(sys.executable, sys.version, numpy.__version__, scipy.__version__, "
                    "p.__file__, sep='\\n')")],
    }
    return {"checks": {name: run(command, reference, output / (name + ".log"))
                       for name, command in checks.items()},
            "reference_build_manifest_sha256": digest(archive / "manifest.json"),
            "historical_selected_tests": 446,
            "preflight_kit_inventory_sha256": digest(kit / "SHA256SUMS")}


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] in {
        "d1-sections", "d1-slab", "d1-timing", "d1-report", "freeze", "confirm", "audit",
    }:
        from uru_02d1_runner import main as next_stage
        next_stage()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("baseline", "sections", "pilot", "report"))
    parser.add_argument("--reference", type=Path, required=True, help="Pinned clean 02C checkout")
    parser.add_argument("--kit", type=Path, required=True, help="Extracted 02D handoff directory")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, help="Baseline run directory for this experiment")
    parser.add_argument("--sections", type=Path, help="Section run directory for the review")
    parser.add_argument("--pilot", type=Path, help="Pilot run directory for the review")
    args = parser.parse_args()
    ref, kit, out = args.reference.resolve(), args.kit.resolve(), args.out.resolve()
    head, status = git(ref, "rev-parse", "HEAD"), git(ref, "status", "--porcelain=v1")
    if head != PIN or status:
        parser.error("reference must be a clean checkout of the pinned 02C commit")
    if out.is_relative_to(ref) or out.is_relative_to(kit):
        parser.error("output must be outside the frozen reference and kit")
    if args.stage != "baseline" and not args.baseline:
        parser.error("--baseline is required for development and review runs")
    prior = {}
    for key in ("baseline", "sections", "pilot"):
        source = getattr(args, key)
        if source is not None:
            manifest_path = source.resolve() / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            if manifest["stage"] != key or manifest["base"] != PIN:
                parser.error(f"invalid {key} input")
            for relative, expected in manifest["outputs"].items():
                if digest(manifest_path.parent / relative) != expected:
                    parser.error(f"changed {key} output {relative}")
            prior[key] = {"path": str(manifest_path.parent), "sha256": digest(manifest_path)}
    out.mkdir(parents=True, exist_ok=False)
    if args.stage == "baseline":
        result = baseline(ref, kit, out)
    else:
        from uru_02d_run import pilot, report, sections
        result = {"sections": sections, "pilot": pilot, "report": report}[args.stage](
            ref, kit, out, prior
        )
    sources = sorted((ROOT / "src/grashof_workspace/pointing_families/uru_02d").glob("*.py"))
    sources += sorted((ROOT / "scripts").glob("*02d*"))
    sources += sorted((ROOT / LAB).glob("*02d*"))
    browser_env = {name: os.environ[name] for name in
                   ("PA_POINTING_CHROME", "PA_POINTING_PLAYWRIGHT", "NODE_PATH")
                   if name in os.environ}
    command = shlex.join(["env", "PYTHONPATH=src", "MPLBACKEND=Agg",
                          *(f"{key}={value}" for key, value in browser_env.items()),
                          sys.executable, "-B", *sys.argv])
    (out / "reproduce.sh").write_text("#!/bin/sh\nset -eu\n"
                                      f"cd {shlex.quote(str(ROOT))}\n"
                                      "# Use a new --out directory for a replay.\n"
                                      f"{command}\n")
    manifest = {
        "schema": "uru-02d-run-v1", "stage": args.stage, "base": head, "reference_status": status,
        "branch": git(ROOT, "branch", "--show-current"), "platform": platform.platform(),
        "python": sys.version, "node": subprocess.check_output(["node", "--version"],
                                                               text=True).strip(),
        "environment": {"PYTHONPATH": "src", "MPLBACKEND": "Agg", **browser_env},
        "inputs": prior, "kit_fixture": digest(kit / "fixtures/cases.json"),
        "source_sha256": {str(path.relative_to(ROOT)): digest(path) for path in sources},
        "outputs": {str(path.relative_to(out)): digest(path)
                    for path in sorted(out.rglob("*")) if path.is_file()},
        **result,
    }
    dump(out / "manifest.json", manifest)
    (out / "SHA256SUMS").write_text("".join(
        f"{digest(path)}  {path.relative_to(out)}\n"
        for path in sorted(out.rglob("*")) if path.is_file()
    ))
    print(out / "manifest.json")
    if args.stage == "baseline" and any(c["exit"] for c in result["checks"].values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
