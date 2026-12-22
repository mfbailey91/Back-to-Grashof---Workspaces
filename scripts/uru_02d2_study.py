"""Build and actually reopen numerical candidates on the fixed URU cases."""

from __future__ import annotations

import math
import resource
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from uru_02d1_protocol import sha
from uru_02d2_protocol import Slot, read, save_cells, write, write_slot
from uru_02d_run import stops, triple

from grashof_workspace.pointing_families.uru_02d.b2 import B2Options, build_b2
from grashof_workspace.pointing_families.uru_02d.cartesian import Box, make_profile
from grashof_workspace.pointing_families.uru_02d.cartesian_pilot import scout
from grashof_workspace.pointing_families.uru_02d.cylindrical import CylindricalSweep
from grashof_workspace.pointing_families.uru_02d.evidence import PointRequest, evaluate_position
from grashof_workspace.pointing_families.uru_02d.solids import Block, export_solid
from grashof_workspace.pointing_families.uru_02d.strips import Arcs, StripCover, _meet

ROOT = Path(__file__).resolve().parents[1]
PHASE_XYZ = {0: (0., 0., 0.), 1: (.5, .5, .5), 2: (0., .5, .5), 3: (.5, .5, .5)}


def peak_bytes() -> int:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(usage if sys.platform == "darwin" else 1024*usage)


def probe_inputs(arm: str, cases: dict[str, Any]) -> list[dict[str, Any]]:
    cuts = cases["regressions"]
    if arm == "10":
        return [{"name": "arm10-pocket", "p": cuts["10-pocket"]["p"], "expected": "IN"}]
    if arm == "09":
        labels = ("arm09-lower", "arm09-gap", "arm09-upper")
        return [{"name": name, "p": p, "expected": expected}
                for name, p, expected in zip(labels, cuts["09-gap"]["points"],
                                             ("IN", "OUT", "IN"), strict=True)]
    if arm == "W":
        ray = cuts["W-reentry"]
        return [{"name": f"w-ray-{r:g}", "p": [r*x for x in ray["unit"]], "expected": expected}
                for r, expected in zip(ray["radii"], ("OUT", "IN", "OUT", "IN", "OUT"), strict=True)]
    return []


def point_referee(arm: str, lengths: tuple, limits: tuple, p: list[float]) -> dict[str, Any]:
    result = evaluate_position(PointRequest(arm, lengths, limits, tuple(p)))
    witness = result["witness"]
    if witness:
        margins = [min(q-bound[0], bound[1]-q)
                   for q, bound in zip(witness["q_deg"], limits, strict=True) if bound is not None]
    else:
        margins = []
    return {
        "position": result["decision"], "scope": "physical source and independent position FK",
        "reason": result["reason"], "exhaustive": result["exhaustive"], "witness": witness,
        "valid_pose": witness is not None,
        "independent_error": witness["independent_residual"] if witness else None,
        "min_margin": min(margins, default=0) if witness else None,
    }


def unshared(arcs: Arcs, inherited: Arcs) -> Arcs:
    result = []
    for a, b in arcs:
        start = a
        for lower, upper in inherited:
            if upper <= start:
                continue
            if lower >= b:
                break
            if start < lower:
                result.append((start, lower))
            start = max(start, upper)
        if start < b:
            result.append((start, b))
    return tuple(result)


def coalesce(cover: StripCover) -> list[Block]:
    """Share inherited interior across siblings without dropping their source nodes."""
    common: dict[int, Arcs] = {}
    for row in reversed(cover.nodes):
        if row.children:
            left, right = row.children
            common[row.node] = _meet(common[left], common[right])
        elif {"CONFLICT", "UNSUPPORTED"}.intersection(row.reasons):
            common[row.node] = ()
        else:
            common[row.node] = row.inner
    blocks = []
    for row in cover.nodes:
        inherited = common[row.parent] if row.parent is not None else ()
        for i, (lo, hi) in enumerate(unshared(common[row.node], inherited)):
            if hi-lo > 128*math.ulp(math.tau):
                blocks.append(Block((row.radius[0], lo, row.height[0]),
                                    (row.radius[1], hi, row.height[1]), f"{row.node}:{i}"))
    return blocks


def construct(slot: Slot, lengths: tuple, limits: tuple, quota: int) -> tuple[
    dict[str, Any], list[Block], float | None, dict[str, Any],
]:
    """The constructor has no access to saved targets, fixtures, or expected decisions."""
    profile = make_profile(limits)
    scale = sum(lengths)
    if slot.method == "B2":
        seam = -math.pi + (math.pi/slot.n if slot.phase in {2, 3} else 0)
        offset = .5 if slot.phase in {1, 3} else 0.
        setup = B2Options(radial_shift=offset, height_shift=offset, resolution=slot.n, balance_root=True)
        built = build_b2(CylindricalSweep(lengths, profile), evaluations=quota, seam=seam,
                         options=setup)
        cover = built.cover
        terminals = cover.leaves
        blocks = coalesce(cover)
        data = {"frame": "r_theta_z", "seam": seam, "cells": [asdict(row) for row in terminals],
                "nodes": [asdict(row) for row in cover.nodes]}
        stats = {f.name: getattr(built, f.name) for f in fields(built)
                 if f.name not in {"cover", "options"}}
        stats.update(inner_estimate=cover.estimated_inner, outer_estimate=cover.estimated_outer,
                     conflicts=cover.conflicts, options=asdict(setup), leaves=len(terminals),
                     extracted_blocks=len(blocks),
                     exit_counts=dict(Counter(reason for row in terminals for reason in row.reasons)))
        return data, blocks, seam, stats
    if slot.method in {"C-seeded", "C-unseeded"}:
        built_c = scout(lengths, profile, Box((-scale,)*3, (scale,)*3), cells=quota,
                        joint_boxes=64, fits=3, seed_count=96 if slot.method == "C-seeded" else 0,
                        balanced=slot.method == "C-seeded", grid_step=2.07*scale/slot.n,
                        grid_phase=PHASE_XYZ[slot.phase])
        blocks_c = [Block(row.cell.lower, row.cell.upper, row.cell_id) for row in built_c.leaves
                    if row.result.status == "IN"]
        data_c = {"frame": "base_xyz", "cells": [
            {"id": row.cell_id, "parent": row.parent, "lower": row.cell.lower, "upper": row.cell.upper,
             "status": row.result.status, "result": asdict(row.result)}
            for row in built_c.leaves
        ]}
        stats_c = {f.name: getattr(built_c, f.name) for f in fields(built_c) if f.name != "leaves"}
        stats_c.update(counts=built_c.counts(), inner_estimate=sum(row.cell.volume for row in built_c.leaves
                        if row.result.status == "IN"), outer_estimate=sum(row.cell.volume for row in built_c.leaves
                        if row.result.status != "OUT"))
        return data_c, blocks_c, None, stats_c
    raise ValueError(f"unsupported spatial candidate {slot.method}")


def run_candidate(
    folder: Path, slot: Slot, geometry: Path, case_file: Path, source: str, *,
    quota: int, ceiling_s: float | None,
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    model = read(geometry)
    lengths, limits = triple(model["arms"][slot.arm]), stops(model["five"])
    cells, blocks, seam, stats = construct(slot, lengths, limits, quota)
    save_cells(folder / "cells.json.gz", cells)
    if len(blocks) > 4_000:
        extraction = {"status": "WITHHELD", "reason": "inner cell interfaces exceed the export budget",
                      "blocks": len(blocks), "block_limit": 4_000}
    else:
        extraction = export_solid(folder / "surface.obj", blocks, slot.method,
                                  seam=seam, facets=max(480, 8*slot.n), max_faces=180_000)
    seconds, peak = time.monotonic()-start, peak_bytes()
    # The saved review targets are opened only after construction and serialization.
    probe_rows = probe_inputs(slot.arm, read(case_file))
    probes = [{**p, "referee": point_referee(slot.arm, lengths, limits, p["p"])} for p in probe_rows]
    stats["partition_before_probes_sha256"] = sha(folder / "cells.json.gz")
    stats["quota"] = quota
    stats["fixture_sha256"] = sha(case_file)
    return write_slot(folder, slot, cells, probes, scale=sum(lengths), profile=limits,
                      extraction=extraction, seconds=seconds, peak_bytes=peak,
                      ceiling_s=ceiling_s, source=source, extra=stats)


def run_reference(
    folder: Path, slot: Slot, geometry: Path, reference: Path, ceiling_s: float | None,
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=False)
    model = read(geometry)
    config = [{
        "id": slot.arm, "key": "surface", "lengths": model["arms"][slot.arm],
        "stops": model["five"], "n": slot.n, "phase": PHASE_XYZ[slot.phase], "refined": True,
    }]
    write(folder / "config.json", config)
    start = time.monotonic()
    with (folder / "build.jsonl").open("xb") as log:
        subprocess.run(["node", "--max-old-space-size=4096", str(ROOT / "scripts/uru_02d_reference.cjs"),
                        str(reference), str(folder / "config.json"), str(folder)],
                       check=True, stdout=log)
    elapsed = time.monotonic()-start
    raw = read(folder / "build.jsonl")
    return {
        "slot": asdict(slot), "status": "REFERENCE", "elapsed_s": elapsed,
        "peak_bytes": 1024*raw["peak_rss_kib"], "ceiling_s": ceiling_s,
        "surface_sha256": sha(folder / "surface.obj"), "ledger": raw["ledger"],
        "scope": "pinned 02C reference construction",
    }
