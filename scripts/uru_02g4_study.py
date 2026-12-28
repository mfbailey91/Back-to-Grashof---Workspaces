#!/usr/bin/env python3
"""Build or independently reopen the local URU 02G.4 analytical and surface study."""
from argparse import ArgumentParser
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g2 import dependencies, records
from grashof_workspace.pointing_families.uru_02g4 import study

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = ArgumentParser(description=__doc__)
    for option in ("previous", "integration", "kit", "brief", "output"):
        parser.add_argument("--"+option, type=Path, required=True)
    parser.add_argument("--stage", choices=("analytical", "surface"), required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    readers = (args.previous, args.integration, args.kit, args.brief)
    output = args.output.resolve()
    if any(output.is_relative_to(path.resolve()) or path.resolve().is_relative_to(output)
           for path in (ROOT, *readers)):
        parser.error("output must be separate from all source and input directories")
    if not args.verify and dependencies.git(ROOT, "branch", "--show-current") != study.BRANCH:
        parser.error("build from the dedicated 02G.4 branch")
    bound = study.open_study(*(path.resolve(strict=True) for path in readers))
    if not args.verify:
        output.mkdir(parents=True, exist_ok=False)
    source = {"source": dependencies.git(ROOT, "rev-parse", "HEAD"), "baseline": study.BASE,
              "kit_ledger": dependencies.KIT_LEDGER, "review_ledger": study.BRIEF_LEDGER,
              "inputs": bound.hashes, "method": records.digest(dependencies.source_code(ROOT))}
    if args.verify and records.unseal(records.read(output / "manifest.json"))["identity"] != source:
        raise ValueError("source or reviewed inputs changed since the run")
    if args.stage == "analytical":
        science = study.analytical_study(bound, output, not args.verify)
    else:
        result = study.surface_study(bound, output, not args.verify)
        study.records_wire(output / "surface-measurements.json", records.sealed(result), not args.verify)
        science = {"qualification": result["qualification"], "tested_profiles": len(result["cases"]),
                   "surface_measurements_sha256": records.sha(output / "surface-measurements.json")}
    manifest = records.sealed({"identity": source, "stage": args.stage,
                               "science": science, "files": records.inventory(output, exclude=("manifest.json",))})
    study.records_wire(output / "manifest.json", manifest, not args.verify)
    print(science)


if __name__ == "__main__":
    main()
