#!/usr/bin/env python3
"""Generate and independently reopen the registered URU full-pointing atlas grids."""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator
from grashof_workspace.pointing_families.uru_02f4.bank import (
    finish_registry,
    open_dataset,
    read,
    write,
    write_dataset,
)
from grashof_workspace.pointing_families.uru_02f4.grid import (
    Lattice,
    registered_studies,
)
from grashof_workspace.pointing_families.uru_02f4.history import (
    HistoricalPositions,
    adopted_refinements,
    adopted_section,
)
from grashof_workspace.pointing_families.uru_02f4.parameters import (
    HISTORICAL_SCHEMA,
    tiles,
    verify_parameter_tile,
)

ROOT = Path(__file__).resolve().parents[1]


def job(task):
    name, spec, options = task
    start, cpu = time.perf_counter(), time.process_time()
    lattice = Lattice.create(spec, FullPolicy())
    evaluator = Evaluator(lattice)
    volume = options["volume"]
    historical = None
    original = None
    corrected = None
    source_02f2a = options["source_02f2a"]
    if name == "09-edited-27":
        corrected = adopted_refinements(source_02f2a, lattice)
    if name in {"w-q4-90-section", "w-q4-89-section"}:
        original = adopted_section(source_02f2a, name, lattice)
    if name in options["historical_grid"]:
        historical = HistoricalPositions(volume)
        original = historical.iter_positions(lattice.native)
    kwargs = {"archive": original, "corrected": corrected}
    try:
        if options["verify"]:
            index = open_dataset(options["output"], name, evaluator, **kwargs)
        else:
            index = write_dataset(
                options["output"], name, evaluator, **kwargs, resume=options["resume"]
            )
    finally:
        if historical is not None:
            historical.archive.close()
    elapsed = {
        "wall_seconds": time.perf_counter() - start,
        "cpu_seconds": time.process_time() - cpu,
    }
    return name, index, elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--volume", type=Path, required=True, help="verified 02F.2 Grid Evidence ZIP"
    )
    parser.add_argument(
        "--source-02f2a",
        type=Path,
        required=True,
        help="frozen 02F.2A review directory",
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="new grids output directory"
    )
    parser.add_argument("--names", nargs="+")
    parser.add_argument("--workers", type=int, default=4)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.workers <= 12:
        parser.error("workers must be between one and 12")
    inherited = read(ROOT / "configs/uru_02f2/grids.json")
    registration = registered_studies(inherited)
    requested = args.names if args.names else sorted(registration)
    if len(set(requested)) != len(requested) or set(requested) - set(registration):
        parser.error("unknown or repeated registered grid names")
    run = {k: registration[k] for k in requested}
    options = {**vars(args), "historical_grid": set(inherited)}
    registration_path = args.output / "inputs.json"
    if args.verify or args.resume:
        if encoded(read(registration_path)) != encoded(run):
            raise ValueError("run registration changed")
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        write(registration_path, encoded(run))
    timings, indices = {}, {}
    jobs = [(name, spec, options) for name, spec in run.items()]
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for name, index, elapsed in executor.map(job, jobs):
            indices[name] = index
            timings[name] = elapsed
            print(
                name,
                index["counts"]["full"],
                index["grid"]["total"],
                round(elapsed["wall_seconds"], 2),
                flush=True,
            )
    parameter_tiles = tiles()
    if not all(map(verify_parameter_tile, parameter_tiles)):
        raise ValueError("parameter tiles did not reopen")
    parameter_file = args.output / "parameter-atlas.json"
    if args.verify:
        found = read(args.output / "registry.json")
        body = {key: value for key, value in found.items() if key != "sha256"}
        if found["sha256"] != digest(body) or found["registration_id"] != digest(run):
            raise ValueError("atlas registry proof changed")
        if set(found["datasets"]) != set(indices):
            raise ValueError("registry omits or adds a grid")
        for name, index in indices.items():
            match = found["datasets"][name]
            expected = {
                **index["grid"],
                "path": f"{name}/index.json",
                "sha256": index["sha256"],
                "counts": index["counts"],
                "global": index["global"],
            }
            if encoded(expected) != encoded(match):
                raise ValueError("dataset referenced by the registry changed")
        submitted_tiles = read(parameter_file)
        if encoded(submitted_tiles) != encoded(parameter_tiles):
            box_identity = ("yaw", "finger_ratio", "second_elbow")
            historical = (
                len(submitted_tiles) == len(parameter_tiles)
                and all(old["schema"] == HISTORICAL_SCHEMA and verify_parameter_tile(old)
                        and all(old[name] == new[name] for name in box_identity)
                        for old, new in zip(submitted_tiles, parameter_tiles, strict=True))
            )
            if not historical:
                raise ValueError("published parameter atlas changed")
    else:
        finish_registry(args.output, run, indices)
        write(parameter_file, encoded(parameter_tiles))
        write(
            args.output / "timings.json",
            encoded({"timings": timings, "workers": args.workers}),
        )


if __name__ == "__main__":
    main()
