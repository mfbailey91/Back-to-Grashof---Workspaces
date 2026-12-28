#!/usr/bin/env python3
"""Build or reopen the two calibrated Arm 06 and Arm 10 topology proofs."""
from argparse import ArgumentParser
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g4 import coupled


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--integration", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    inputs = (args.previous.resolve(strict=True), args.integration.resolve(strict=True))
    if any(output.is_relative_to(root) or root.is_relative_to(output) for root in inputs):
        parser.error("the output and earlier evidence roots must be disjoint")
    run = coupled.verify if args.verify else coupled.produce
    summary = run(*inputs, output)
    print(summary["counts"], summary["components"])


if __name__ == "__main__":
    main()
