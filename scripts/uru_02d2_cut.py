"""Export a labeled diagnostic window from an already completed blind partition."""

from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import pairwise
from math import atan2, hypot, tau
from pathlib import Path
from time import monotonic

from uru_02d2_protocol import Slot, normalize_angle, read, read_cells, write_slot
from uru_02d2_study import peak_bytes, point_referee, probe_inputs
from uru_02d_run import stops, triple

from grashof_workspace.pointing_families.uru_02d.solids import Block, export_solid


def column(
    leaves: list[dict], radial: tuple[float, float], angular: tuple[float, float], guard: float,
) -> list[Block]:
    """Keep a z interval only when its entire guarded cross-section is covered."""
    lo, hi = radial[0]-guard, radial[1]+guard
    yaw_low, yaw_high = angular
    events = defaultdict(list)
    bounds = {}
    for tile in leaves:
        a, b = tile["radius"]
        if b <= lo or hi <= a or set(tile["reasons"]).intersection(("UNSUPPORTED", "CONFLICT")):
            continue
        if not any(l <= yaw_low and yaw_high <= h for l, h in tile["inner"]):
            continue
        node = tile["node"]
        bounds[node] = (max(lo, a), min(hi, b))
        left, right = tile["height"]
        events[left].append((True, node))
        events[right].append((False, node))
    active = set()
    bands = []
    for start, end in pairwise(sorted(events)):
        for add, node in events[start]:
            if add:
                active.add(node)
            else:
                active.remove(node)
        advance = lo
        for a, b in sorted(bounds[n] for n in active):
            if a > advance:
                break
            advance = max(advance, b)
        if advance >= hi:
            if bands and bands[-1][1] == start:
                previous, _, sources = bands.pop()
                bands.append((previous, end, sources | active))
            else:
                bands.append((start, end, active.copy()))
    return [Block((radial[0], yaw_low, start), (radial[1], yaw_high, end),
                  "window:" + ",".join(map(str, sorted(sources)))) for start, end, sources in bands]


def clip(
    leaves: list[dict], radial: tuple[float, float], angular: tuple[float, float],
) -> list[Block]:
    blocks = []
    for tile in leaves:
        if set(tile["reasons"]).intersection(("UNSUPPORTED", "CONFLICT")):
            continue
        rlo, rhi = max(radial[0], tile["radius"][0]), min(radial[1], tile["radius"][1])
        if rlo >= rhi:
            continue
        zlo, zhi = tile["height"]
        for i, (lo, hi) in enumerate(tile["inner"]):
            tlo, thi = max(lo, angular[0]), min(hi, angular[1])
            if thi - tlo > 1e-13:
                blocks.append(Block((rlo, tlo, zlo), (rhi, thi, zhi), f"window:{tile['node']}:{i}"))
    return blocks


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--arm", choices=("09", "10", "W"), required=True)
    for key in ("partition", "cases", "out"):
        cli.add_argument("--" + key, type=Path, required=True)
    cli.add_argument("--source", required=True)
    args = cli.parse_args()
    elapsed = monotonic()
    # Read the already sealed partition first. The review coordinates select the displayed window.
    cells = read_cells(args.partition)
    cases = read(args.cases)
    lengths, limits = triple(cases["arms"][args.arm]), stops(cases["five"])
    scale = sum(lengths)
    measures = probe_inputs(args.arm, cases)
    x, y, _ = measures[0]["p"]
    radius = hypot(x, y)
    seam = cells["seam"]
    centre = normalize_angle(atan2(y,x), seam)
    drawing_angle = (centre-.0005, centre+.0005)
    if drawing_angle[0] < seam or drawing_angle[1] > seam + tau:
        raise ValueError("a review window across the seam requires a separate split")
    if args.arm == "W":
        radial = (0., scale)
        blocks = clip(cells["cells"], radial, drawing_angle)
    else:
        radial = (radius-.0001*scale, radius+.0001*scale)
        blocks = column(cells["cells"], radial, drawing_angle, scale*1e-7)
    folder = args.out
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "cells.json.gz").hardlink_to(args.partition)
    extraction = export_solid(folder / "surface.obj", blocks, "B2", seam=seam, facets=960)
    scope = "clipped cut window of completed blind partition"
    extraction.update({"boundary_role": scope, "window_radial": radial, "window_yaw": drawing_angle,
                       "cut_window_only": True})
    probes = [{**m, "referee": point_referee(args.arm, lengths, limits, m["p"])} for m in measures]
    result = write_slot(folder, Slot("diagnostic-cut", "B2", args.arm, 52, 0, 4),
                        cells, probes, scale=scale, profile=limits, extraction=extraction,
                        seconds=monotonic()-elapsed, peak_bytes=peak_bytes(), ceiling_s=None,
                        source=args.source, extra={"geometry_scope": scope})
    print(result["geometry_status"], result["mesh"],
          [(q["partition"], q["mesh"]) for q in result["probes"]])


if __name__ == "__main__":
    main()
