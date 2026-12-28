"""Work 02D.1 fixed-height comparisons and target-blind slab experiments."""

from __future__ import annotations

import math
import resource
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

from uru_02d1_protocol import PARENT_02D, as_json, write
from uru_02d_run import build_a, stops, triple

from grashof_workspace.pointing_families.uru_02d.cartesian import Box, make_profile
from grashof_workspace.pointing_families.uru_02d.cartesian_pilot import scout
from grashof_workspace.pointing_families.uru_02d.cylindrical import CylindricalSweep
from grashof_workspace.pointing_families.uru_02d.evidence import (
    PointRequest,
    evaluate_position,
    validate_witness,
)
from grashof_workspace.pointing_families.uru_02d.strips import adaptive_tiles, uniform_strips

PILOT_ARMS = ("10", "09", "W", "06", "02")
SECTION_PHASES = ((1024, 0, -math.pi), (2048, 0, -math.pi), (2048, .5, -math.pi),
                  (2048, 0, -math.pi + math.pi / 52))
PILOT_QUOTAS = {"B1": (65_536, 262_144), "C": (160, 640)}


def fixtures(root: Path) -> dict[str, Any]:
    data: dict[str, Any] = as_json(root / PARENT_02D / "input-cases.json")
    return data


def finish_section(root: Path, out: Path) -> dict[str, Any]:
    fixture = fixtures(root)
    five = stops(fixture["five"])
    lengths = triple(fixture["arms"]["10"])
    point = triple(fixture["regressions"]["10-pocket"]["p"])
    model = CylindricalSweep(lengths, make_profile(five))
    arc_storage = out / "arcs"
    arc_storage.mkdir()
    runs = []
    for n, shift, seam in SECTION_PHASES:
        start = time.monotonic()
        result = uniform_strips(model, point[2], divisions=n, radial_shift=shift, seam=seam)
        # The prototype never receives radius or azimuth of the review point.
        vote = result.lookup(point)
        sample = result.replay(model, point) if vote == "IN" else None
        witness = validate_witness(PointRequest("10", lengths, five, point), sample.source_angles
                                   ) if sample is not None else None
        elapsed = time.monotonic() - start
        file = f"rows-{n}-{float(shift)}-{seam:.4f}.json"
        write(arc_storage / file, [
            [*tile.radius, tile.inner, tile.outer, tile.evaluations] for tile in result.leaves
        ])
        write(out / file.replace("rows-", "source-"), asdict(result))
        runs.append({"divisions": n, "shift": shift, "seam": seam, "evidence": file,
                     "decision": vote, "witness": witness, "evaluations": result.evaluations,
                     "inner_area": result.estimated_inner, "outer_area": result.estimated_outer,
                     "open_area": result.estimated_outer - result.estimated_inner,
                     "elapsed_s": elapsed, "conflicts": result.conflicts})
    # Revisit the two crossing controls using the actual physical 3D cuts.
    gap = fixture["regressions"]["09-gap"]["points"]
    x, y, z = gap[0]
    gap_sweep = CylindricalSweep(triple(fixture["arms"]["09"]), make_profile(five))
    gap_trace = gap_sweep.trace((z, gap[-1][2]), radius_at_zero=math.hypot(x, y),
                                height_at_zero=0, radial_slope=0, vertical_slope=1,
                                azimuth=math.atan2(y, x))
    w = fixture["regressions"]["W-reentry"]
    l_w = triple(fixture["arms"]["W"])
    unit = triple(w["unit"])
    w_sweep = CylindricalSweep(l_w, make_profile(five))
    w_trace = w_sweep.trace((0, sum(l_w)), radius_at_zero=0, height_at_zero=0,
                            radial_slope=math.hypot(*unit[:2]), vertical_slope=unit[2],
                            azimuth=math.atan2(unit[1], unit[0]))
    write(out / "cuts.json", {"arm09": asdict(gap_trace), "W": asdict(w_trace)})
    return {"runs": runs, "scope": "fixed-height numerical discovery",
            "arm09_brackets": len(gap_trace.transitions), "W_brackets": len(w_trace.transitions),
            "controls_pass": runs[0]["decision"] == "OPEN"
            and all(row["decision"] == "IN" and row["witness"] and not row["conflicts"]
                    and row["evaluations"] <= 150_000 and row["open_area"] <= .015
                    for row in runs[1:])
            and len(gap_trace.transitions) == 2 and len(w_trace.transitions) == 4}


def build_slabs(root: Path, out: Path, method: str, arms: tuple[str, ...],
                quota: int, phase: str) -> dict[str, Any]:
    fixture = fixtures(root)
    five = stops(fixture["five"])
    if phase not in {"centered", "alternate-seam", "half-shifted", "x-aligned"}:
        raise ValueError("unknown pilot phase")
    if method == "B1" and phase not in {"centered", "alternate-seam"}:
        raise ValueError("B1 uses its separate angular-seam phases")
    if method == "C" and phase not in {"centered", "half-shifted", "x-aligned"}:
        raise ValueError("C uses the Cartesian phases")
    records = []
    completed = []
    # Build and serialize every arm before loading the review coordinates.
    for arm in arms:
        lengths = triple(fixture["arms"][arm])
        scale = sum(lengths)
        profile = make_profile(five)
        log = out / f"{arm}-{method}-cells.json"
        began = time.monotonic()
        if method == "B1":
            solver = CylindricalSweep(lengths, profile)
            seam = -math.pi if phase == "centered" else -math.pi + math.pi / 52
            cover = adaptive_tiles(solver, (0, scale), (-scale, scale), max_evaluations=quota,
                                   angular_budget=96, seam=seam)
            write(log, asdict(cover))
            summary = {"evaluations": cover.evaluations, "inner_estimate": cover.estimated_inner,
                       "outer_estimate": cover.estimated_outer, "conflicts": cover.conflicts,
                       "reasons": dict(Counter(reason for tile in cover.leaves
                                               for reason in tile.reasons))}
        else:
            phase_offset = {"centered": (0, 0, 0), "half-shifted": (.5, .5, .5),
                            "x-aligned": (0, .5, .5)}[phase]
            h = 2 * 1.035 * scale / 52
            extent = 1.035 * scale + (h if any(phase_offset) else 0.0)
            box = Box(triple(-extent + h*d for d in phase_offset),
                      triple(extent + h*d for d in phase_offset))
            seed_count = 224 if method == "C" else 0
            solver = None
            cover = scout(lengths, profile, box, cells=quota, joint_boxes=64,
                          fits=2 if seed_count else 0, seed_count=seed_count)
            write(log, asdict(cover))
            summary = {"evaluations": cover.evaluated, "seeds": cover.seeds,
                       "inverse_attempts": cover.fits, "inverse_guard_exits": cover.fit_failures,
                       "joint_boxes": cover.joint_boxes,
                       "unresolved_joint_boxes": cover.unresolved_joint_boxes,
                       "states": cover.counts(),
                       "inner_estimate": math.fsum(x.cell.volume for x in cover.leaves
                                                   if x.result.status == "IN"),
                       "outer_estimate": math.fsum(x.cell.volume for x in cover.leaves
                                                   if x.result.status != "OUT")}
        summary.update({"arm": arm, "elapsed_s": time.monotonic() - began, "source_cells": log.name,
                        "peak_rss_native": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        "method": method, "phase": phase, "quota": quota,
                        "surface": "UNAVAILABLE",
                        "surface_reason": "open cells and uncertified boundary extraction",
                        "formal_volume": "OPEN"})
        records.append(summary)
        completed.append((cover, solver, lengths))
    regressions = fixture["regressions"]
    for item, (cover, solver, lengths) in zip(records, completed, strict=True):
        arm = item["arm"]
        if arm == "10":
            points = [triple(regressions["10-pocket"]["p"])]
        elif arm == "09":
            points = list(map(triple, regressions["09-gap"]["points"]))
        elif arm == "W":
            ray = regressions["W-reentry"]
            points = [triple(r * v for v in ray["unit"]) for r in ray["radii"]]
        else:
            continue
        item["controls"] = []
        for point in points:
            verdict = cover.lookup(point)
            evidence: dict[str, Any] = {"point": point, "decision": verdict,
                                        "positive_neighborhood": False}
            if solver is not None:
                tile = cover.tile_at(point)
                evidence["tile"] = asdict(tile) if tile else None
                if verdict == "IN" and tile is not None:
                    witness = cover.replay(solver, point)
                    evidence["witness"] = validate_witness(
                        PointRequest(arm, lengths, five, point), witness.source_angles,
                    ) if witness else None
                    radius = math.hypot(*point[:2])
                    seam = cover.formal_outer.azimuth[0]
                    angle = (math.atan2(point[1], point[0]) - seam) % math.tau + seam
                    evidence["positive_neighborhood"] = (
                        tile.radius[0] < radius < tile.radius[1]
                        and tile.height[0] < point[2] < tile.height[1]
                        and any(lo < angle < hi for lo, hi in tile.inner)
                        and evidence["witness"] is not None
                    )
            else:
                cells = [leaf for leaf in cover.leaves if leaf.cell.contains(point)]
                evidence["cells"] = [asdict(leaf) for leaf in cells]
                if verdict == "IN" and any(all(lo < p < hi for lo, p, hi in
                                               zip(leaf.cell.lower, point, leaf.cell.upper, strict=True))
                                           for leaf in cells):
                    reference = evaluate_position(PointRequest(arm, lengths, five, point))
                    evidence["witness"] = reference["witness"]
                    evidence["positive_neighborhood"] = reference["decision"] == "YES"
            item["controls"].append(evidence)
    expected = {"10": ["IN"], "09": ["IN", "OUT", "IN"],
                "W": ["OUT", "IN", "OUT", "IN", "OUT"]}
    actual = {item["arm"]: [row["decision"] for row in item.get("controls", [])]
              for item in records if item["arm"] in expected}
    found = [row for item in records for row in item.get("controls", [])
             if row["decision"] == "IN"]
    return {"runs": records, "method": method, "phase": phase, "quota": quota,
            "blind_neighborhood": any(
                item["arm"] == "10" and item.get("controls")
                and item["controls"][0]["positive_neighborhood"]
                for item in records
            ),
            "qualifying_solid": any(item["surface"] == "QUALIFIED" for item in records),
            "phase_controls_pass": actual == expected,
            "independent_witnesses": bool(found) and all(row.get("witness") for row in found)}


def time_reference(root: Path, reference: Path, out: Path, arms: tuple[str, ...],
                   resolutions: tuple[int, ...]) -> dict[str, Any]:
    fixture = fixtures(root)
    configs = [{"id": arm, "lengths": fixture["arms"][arm], "stops": fixture["five"],
                "n": n, "refined": True, "phase": [0, 0, 0], "key": f"{arm}-{n}-build-{repeat}"}
               for arm in arms for n in resolutions for repeat in range(4)]
    raw = build_a(reference, out, configs)
    groups = []
    for arm in arms:
        for n in resolutions:
            rows = [row for row in raw if row["id"] == arm and row["n"] == n]
            durations = [row["buildAndWriteMs"] / 1000 for row in rows[1:]]
            groups.append({"arm": arm, "n": n, "warmup_s": rows[0]["buildAndWriteMs"] / 1000,
                           "timed_s": durations, "T_s": sorted(durations)[1],
                           "4T_s": 4 * sorted(durations)[1]})
    return {"scope": "centered A-refined calibration", "groups": groups}
