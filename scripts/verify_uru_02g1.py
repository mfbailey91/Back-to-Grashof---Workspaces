#!/usr/bin/env python3
"""Independently reopen 02G.1 stages and the portable release."""
from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from grashof_workspace.pointing_families.uru_02g1.dependencies import DAG, load_context
from grashof_workspace.pointing_families.uru_02g1.handoff import open_parent, pack, verify_archive
from grashof_workspace.pointing_families.uru_02g1.records import encoded, read
from uru_02g1 import ROOT, walk


def verify_run(kit, parent, output, workers, stages, source_receipt=None):
    context = load_context(ROOT, kit, parent, output, output.name, workers, source_receipt=source_receipt)
    checked, errors = walk(context, stages)
    if errors:
        raise ValueError(f"failed independent verification: {errors}")
    return context, checked


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("kit", "parent", "output", "portable", "compare", "receipt"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--stage", choices=(*DAG, "all"), default="all")
    parser.add_argument("--workers", default=4, type=int)
    parser.add_argument("--pack", action="store_true")
    args = parser.parse_args()
    if args.portable:
        with TemporaryDirectory(prefix="URU 02G1 clean portable ") as temporary:
            recovered = Path(temporary)
            manifest = verify_archive(args.portable.resolve(strict=True), recovered)
            parent = open_parent(recovered)
            source = recovered / "source"
            env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (source / "src", source / "scripts"))),
                       PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
            receipt = recovered / "manifest.json"
            command = [sys.executable, str(source / "scripts/verify_uru_02g1.py"),
                       "--kit", str(recovered / "kit"), "--parent", str(parent),
                       "--output", str(recovered / "run"), "--receipt", str(receipt),
                       "--workers", str(args.workers)]
            actual = subprocess.check_output(command, cwd=source, env=env)
            import json
            if json.loads(actual)["scientific_digests"] != manifest["stages"]:
                raise ValueError("portable scientific replay differs from sealed manifest")
            print(actual.decode(), end="")
        return
    if args.kit is None or args.parent is None or args.output is None:
        parser.error("--kit, --parent and --output are required")
    stages = tuple(DAG) if args.stage == "all" else (args.stage,)
    context, checked = verify_run(args.kit, args.parent, args.output, args.workers, stages,
                                  read(args.receipt)["source"] if args.receipt else None)
    hashes = {stage: value["science_sha256"] for stage, value in checked.items()}
    if args.compare:
        _, fresh = verify_run(args.kit, args.parent, args.compare, args.workers, stages)
        if hashes != {stage: value["science_sha256"] for stage, value in fresh.items()}:
            raise ValueError("clean and resumed canonical science differs")
    if args.pack:
        pack(context, checked)
    print(encoded({"verification": "PASS", "scientific_digests": hashes,
                   "point_closure": checked.get("C02", {}).get("science", {}).get("status"),
                   "surface_qualification": checked.get("C06", {}).get("science", {}).get("status"),
                   "continuous_topology": checked.get("C07", {}).get("science", {}).get("status"),
                   "atlas_delivery": checked.get("C08", {}).get("science", {}).get("status"),
                   "clean_resumed_comparison": "PASS" if args.compare else None}).decode(), end="")


if __name__ == "__main__":
    main()
