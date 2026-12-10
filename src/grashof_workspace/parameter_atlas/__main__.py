"""Export planar atlas data for a fixed arm."""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from .planar import SCHEMA_VERSION, classify_planar, fixed_arm_trajectory

CONTROLS = (
    ("grashof_incomplete_terminal", (1.0, 3.0, 2.0, 2.5)),
    ("grashof_full_terminal", (2.0, 3.0, 1.0, 2.5)),
    ("origin", (1.2, 1.0, 0.6, 0.0)),
    ("change_point", (2.0, 2.0, 1.0, 3.0)),
    ("assembly_boundary", (1.0, 1.0, 1.0, 3.0)),
    ("non_assemblable", (1.0, 1.0, 1.0, 4.0)),
    ("zero_width_component", (3.0, 2.0, 2.0, 3.0)),
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export-planar", help="write trajectory JSON and CSV")
    export.add_argument("--lengths", type=float, nargs=3, metavar=("L1", "L2", "L3"), required=True)
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--samples", type=int, default=101, help="uniform radial sample count")
    export.add_argument("--length-unit", default="input length units")
    args = parser.parse_args(argv)

    l1, l2, l3 = args.lengths
    try:
        trajectory = fixed_arm_trajectory(l1, l2, l3, samples=args.samples)
    except ValueError as exc:
        export.error(str(exc))

    args.output.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "length_unit": args.length_unit,
        "arm": {"l1": l1, "l2": l2, "l3": l3},
        **asdict(trajectory),
        "controls": {name: asdict(classify_planar(*values)) for name, values in CONTROLS},
    }
    (args.output / "trajectory.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    with (args.output / "trajectory.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            (
                "l1",
                "l2",
                "l3",
                "r",
                "length_unit",
                "t",
                "x1",
                "x2",
                "x3",
                "x4",
                "u",
                "v",
                "w",
                "assembly_class",
                "grashof_class",
                "terminal_coverage",
                "continuous_nonsingular_traversal",
            )
        )
        for sample in trajectory.samples:
            point = sample.point
            writer.writerow(
                (
                    l1,
                    l2,
                    l3,
                    point.r,
                    args.length_unit,
                    sample.t,
                    *point.normalized,
                    *point.contrasts,
                    point.assembly_class,
                    point.grashof_class,
                    point.terminal_coverage,
                    str(point.continuous_nonsingular_traversal).lower(),
                )
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
