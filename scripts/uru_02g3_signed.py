"""Regenerate or reopen negative-sheet diagnostic surfaces in a new directory."""
import argparse
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g3.signed_refinement import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--older", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        args.output.mkdir(parents=True, exist_ok=False)
    run(args.older, args.output, args.verify)


if __name__ == "__main__":
    main()
