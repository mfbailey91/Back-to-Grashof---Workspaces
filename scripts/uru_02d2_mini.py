"""Analytical mini-design exercising the real extraction and receipt pipeline."""

from pathlib import Path
from typing import Any

from uru_02d1_protocol import sha
from uru_02d2_protocol import (
    Slot,
    canonical,
    freeze_design,
    reduce_rows,
    verify_bank,
    verify_slot,
    write,
    write_slot,
)

from grashof_workspace.pointing_families.uru_02d.solids import Block, MeshReader, export_solid


def mini_design(out: Path, *, bridge: bool = False) -> dict[str, Any]:
    out.mkdir(parents=True)
    slot = Slot("mini", "SYNTHETIC", "test-gap", 2, 0, 4)
    source = "dedicated-analytical-test-design"
    folder = out / slot.key
    folder.mkdir()
    low, high = (Block((0, 0, z), (1, 1, z+1), key)
                 for z, key in ((0, "lower"), (2, "upper")))
    gap = Block((0, 0, 1), (1, 1, 2), "bridged-gap")
    blocks = [low, high]
    probes = [{
        "name": name, "p": (.3, .4, z), "expected": expected,
        "referee": {
            "position": "YES" if expected == "IN" else "NO",
            "valid_pose": expected == "IN", "independent_error": 0,
            "min_margin": .3, "scope": "analytical miniature",
        },
    } for name, z, expected in (("lower", .5, "IN"), ("gap", 1.5, "OUT"), ("upper", 2.5, "IN"))]
    cells = {"frame": "base_xyz", "cells": [
        {"lower": block.lower, "upper": block.upper, "status": "OUT" if block is gap else "IN"}
        for block in (low, gap, high)
    ]}
    extraction = export_solid(folder / "surface.obj", blocks + ([gap] if bridge else []),
                              slot.method)
    write_slot(folder, slot, cells, probes, scale=3, profile="test-only", extraction=extraction,
               seconds=.1, peak_bytes=1000, ceiling_s=1, source=source)
    row = verify_slot(folder, slot, source, probes=probes)
    rules = {"profile": "miniature", "cases_sha256": "analytical-cases",
             "generator_design_sha256": "analytical-generator",
             "bank_arms": ["test-gap"], "bank_counts": {"ball": 3}}
    frozen = freeze_design(source, (slot,), rules, reduce_rows((slot,), (row,)))
    write(out / "freeze.json", frozen)
    if frozen["design"]["eligible"]:
        bank = out / "bank"
        bank.mkdir()
        sequence = [{"id": f"test-gap/ball/{i:05d}", "kind": "ball", "arm": "test-gap", "p": p["p"]}
                    for i, p in enumerate(probes)]
        file = bank / "test-gap.jsonl"
        file.write_bytes(b"".join(map(canonical, sequence)))
        write(bank / "queries.json", {"freeze": frozen["digest"], "split": "confirmation",
                                     "profile": "miniature", "cases_sha256": rules["cases_sha256"],
                                     "design_sha256": rules["generator_design_sha256"], "files": {
                                         file.name: {"sha256": sha(file), "rows": {"ball": 3}},
                                     }})
        verify_bank(bank, frozen, rules)
        mesh = MeshReader(folder / "surface.obj")
        pairs = [{"id": q["id"], "decoded": mesh.lookup(tuple(q["p"])), "expected": p["expected"]}
                 for q, p in zip(sequence, probes, strict=True)]
        write(out / "paired.json", pairs)
        confirmation = "PASS" if all(pair["decoded"] == pair["expected"] for pair in pairs) else "HELD"
    else:
        confirmation = "NOT_ELIGIBLE"
    result = {"design": "SYNTHETIC", "discovery": row["status"], "confirmation": confirmation,
              "research_selection": "INELIGIBLE", "default": "02C"}
    write(out / "decision.json", result)
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>URU miniature comparison</title>"
        f"<h1>Analytical gap control</h1><p>Discovery {row['status']}. "
        f"Confirmation {confirmation}.</p><a href='decision.json'>Decision receipt</a>\n",
        encoding="utf-8",
    )
    return result
