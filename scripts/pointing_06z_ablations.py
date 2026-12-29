#!/usr/bin/env python3
"""Reopen angular-resolution and J1 comparisons on preregistered pilot cells."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from time import perf_counter

from grashof_workspace.pointing_families.lwr06k import benchmark06z as bench
from grashof_workspace.pointing_families.lwr06k import free, grounded, prefixes
from grashof_workspace.pointing_families.uru_02g2 import records

GRIDS = ((100,"primary"),(200,"primary"),(400,"primary"),(200,"quarter-x"),(200,"cyclic"))


def _row(args):
    c,task,center,size,rotation = args
    d_grid = tuple(bench.spiral(size,rotation))
    t0 = perf_counter()
    center_mm = center["center_mm"]
    free_counts = Counter()
    fixed_counts = Counter()
    prefix_counts = Counter()
    digest_input = []
    for d in d_grid:
        point = bench.surface_tip(center_mm,d,task)
        adjusted = free.solve(point,d,tool_mm=c,first_only=True)["grade"]
        free_counts[adjusted] += 1
        if size==200 and rotation=="primary":
            fixed = grounded.solve(point,d,tool_mm=c)["grade"]
            nested = prefixes.compare_prefixes(point,d,tool_mm=c,levels=3)["grade"]
            fixed_counts[fixed] += 1
            prefix_counts[nested] += 1
            if "YES" in (fixed,nested) and adjusted=="NO":
                raise ValueError("paired fixed-prefix witness conflicts with released-J1 exclusion")
        digest_input.append([str(v) for v in d])
    recipe = {"tool_mm":c,"task":task,"voxel":center,"size":size,"rotation":rotation,
              "rays_sha256":records.digest(digest_input)}
    evidence = {"free":dict(free_counts),"fixed":dict(fixed_counts) or None,
                "nested_lower":dict(prefix_counts) or None}
    return {**recipe,**evidence},perf_counter()-t0


def run(lead, workers):
    out = []
    for tool,task in product(bench.OFFSETS_MM,bench.REPLICATES):
        for center in lead["tools"][str(tool)]["grid"]:
            if center["index"]==0:
                out.extend((tool,task,center,size,rotation) for size,rotation in GRIDS)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows,times = map(list,zip(*pool.map(_row,out,chunksize=1),strict=True))
    return records.sealed({
        "schema":"pointing.06z.angular-ablations.v1","requests_sha256":lead["sha256"],
        "rows":rows,"scope":"The same selected centers are paired by tool, task and grid.",
        "swept_full_lower":"No stopped fixed-prefix continuum proof was admitted in the pilot.",
        "angular_scope":"Sample counts preserve OPEN. The continuous area bounds are in the primary science receipt.",
    }),times


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("build","verify"))
    parser.add_argument("--requests",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    args = parser.parse_args()
    source = records.read(args.requests)
    if source != bench.roster():
        raise ValueError("ablation input roster differs")
    receipt,times = run(source,args.workers)
    if args.operation=="verify":
        if receipt != records.read(args.output):
            raise ValueError("fresh angular ablation differs")
    else:
        with args.output.open("xb") as sink:
            sink.write(records.encoded(receipt))
    print(records.encoded({"rows":len(receipt["rows"]),"sha256":receipt["sha256"],
                           "sampled_requests":sum(row["size"] for row in receipt["rows"]),
                           "worker_seconds":sum(times)}).decode().strip())


if __name__ == "__main__":
    main()
