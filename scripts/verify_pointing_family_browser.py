"""Validate browser FK captures against the independent Python source chain."""

import argparse
import json
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.source import fk


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("poses", type=Path)
    parser.add_argument(
        "--families", nargs="+", choices=("A", "B", "C", "D", "F", "G"),
        default=["B", "C", "D"], help="Expected set of families in the capture",
    )
    args = parser.parse_args()
    rows = json.loads(args.poses.read_text(encoding="utf-8"))
    if not rows or {row["family"] for row in rows} != set(args.families):
        raise ValueError(f"Expected browser captures for {', '.join(args.families)}")
    max_position, max_direction, max_length = 0., 0., 0.
    for row in rows:
        lengths = tuple(row["lengths"])
        pose = fk(row["family"], lengths, row["q"])
        position = float(np.linalg.norm(pose.position - row["p"]))
        direction = float(np.linalg.norm(pose.direction - row["d"]))
        span = np.linalg.norm(np.diff(pose.centers, axis=0), axis=1)
        length = float(np.max(np.abs(span - lengths)))
        if position > 1e-8 or direction > 1e-8 or length > 5e-14:
            raise ValueError(f"Invalid rendered pose {row['label']}: {position}, {direction}, {length}")
        max_position = max(max_position, position)
        max_direction = max(max_direction, direction)
        max_length = max(max_length, length)
    print(f"Verified {len(rows)} poses, max position {max_position:.3g}, "
          f"direction {max_direction:.3g}, length {max_length:.3g}")


if __name__ == "__main__":
    main()
