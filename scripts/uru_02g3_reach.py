#!/usr/bin/env python3
"""Reconstruct joint-limited positional reach with explicit unresolved cells."""

from argparse import ArgumentParser
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g3.reach_stage import run


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("--previous", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.output.resolve().is_relative_to(args.previous.resolve()):
        raise ValueError("keep 02G.2 immutable")
    result = run(args.previous, args.output, args.verify)
    print("Reach-only replay" if args.verify else "Reach-only reconstruction")
    print(sum(g["edges"] for g in result["line_enclosures"].values()), "enclosed lines")
    for key, value in result["spatial"].items():
        print(key, value["method"], value["cube"]["measure_bounds"])
    print("All numerical reach meshes remain held.")


if __name__ == "__main__":
    main()
