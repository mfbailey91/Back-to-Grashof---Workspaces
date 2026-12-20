#!/usr/bin/env python3
"""Reopen the 02F.5B ZIP and verify the native atlas and its V2 browser assets."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import partial
from io import BytesIO
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from PIL import Image

from build_uru_02f5a_atlas import FEATURED, W_STOPS, javascript_bytes, loss, profile_row
from build_uru_02f5a_lab import GUIDE, WireBank, import_atlas_replay
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from publish_uru_02f5b_atlas import SCHEMA, attach_stories, domain_overlay, get_sources, points, verify_native
from uru_02f5b_spatial import checked_seal, read_json, reject_duplicates
from verify_uru_02f5a_release import safe_manifest

RESEARCH = "lab/uru_02f5b/"
ATLAS = RESEARCH + "atlas/"
FIGURES = {"xy": "xy", "xz": "xz", "parameters": "parameters", "P047-domain": "p047-domain"}
REQUIRED = (
    "index.html", "lab/index.html", "lab/v3.css", RESEARCH + "research-replay.js",
    *(RESEARCH + f"figures/{name}.png" for name in FIGURES.values()),
    *(RESEARCH + f"{name}.json" for name in GUIDE),
    *(ATLAS + name for name in ("index.html", "atlas.css", "model.js", "visual.js", "atlas.js",
                                "atlas-data.js", "manifest.json", "atlas-replay.json", "stories.json")),
)
PROFILES = {*(f"P{i:03d}" for i in range(1, 190)), "W5-13", "W5-14", "W5-15"}
STORIES = {
    *(f"A{i:02d}" for i in range(1, 7)), "B01", "P046-swap", "P154-swap",
    "P001-PX", "P046-PY", "P046-NY", "P047-PX", "P155-PX", "P155-NZ", "P158-NZ",
    "P161-NZ", "P163-PX", "W5-13 | 1", "W5-14 | 1", "W5-15 | 1", "W5-15 | -1",
    "W5-14 | 517/500", "boundary-0.360", "boundary-0.364", "boundary-0.370",
    "P047-coupled", "P155-reversed", "P047-west-axial", "P047-east-axial",
    "C04-transverse", "C09-transverse",
    *(f"{name}-boundary" for name in ("V01", "V02", "V09", "V10")),
}


def json_member(archive, name):
    return json.loads(archive.read(name), object_pairs_hook=reject_duplicates)


def browser_shard(archive, path, expression, expected):
    if archive.read(path) != javascript_bytes(expression, expected):
        raise ValueError(f"browser registration differs from verified JSON: {path}")


def verify_derived_masks(fields, label):
    for reference in ("ideal", "free"):
        expected = "".join(loss(free, finite) for free, finite in
                           zip(fields[reference], fields["finite"], strict=True))
        if fields[reference + "_loss"] != expected:
            raise ValueError(f"loss mask does not preserve OPEN: {label}/{reference}")
    if fields["position_implied"] != "".join("Y" if value == "Y" else "U" for value in fields["finite"]):
        raise ValueError(f"pointing-derived position is not justified: {label}")


def verify_grid(archive, profile, window, spec, ledger, stories, projection):
    name = profile["id"] + "-" + window
    if (spec["id"], spec["json"], spec["script"]) != (name, f"data/{name}.json", f"data/{name}.js"):
        raise ValueError(f"wrong semantic voxel registration: {name}")
    for kind in ("json", "script"):
        if ATLAS + spec[kind] not in ledger:
            raise ValueError(f"required voxel shard absent: {ATLAS + spec[kind]}")
    grid = json_member(archive, ATLAS + spec["json"])
    observed = digest({key: value for key, value in grid.items() if key != "proof"})
    if observed != grid["proof"] or observed != spec["proof"] or spec["stats"] != grid["stats"]:
        raise ValueError(f"voxel and atlas proof registrations differ: {name}")
    if (grid["id"], grid["profile"], grid["window"], grid["grid_id"]) != (
            name, profile["id"], window, spec["grid_id"]):
        raise ValueError(f"voxel physical identity differs: {name}")
    if any(grid[key] != profile[key] for key in ("abc", "stops")):
        raise ValueError(f"voxel mechanism differs: {name}")
    centers = math.prod(len(grid["axes"][axis]) for axis in grid["order"])
    fields = grid["fields"]
    expected = {"ideal", "free", "finite", "finite_5a", "finite_b4", "position",
                "reason", "ideal_loss", "free_loss", "position_implied"}
    if set(fields) != expected or len(set(grid["order"])) != 3 or grid["stats"]["centers"] != centers:
        raise ValueError(f"voxel field or coordinate roster changed: {name}")
    if (any(len(value) != centers for value in fields.values())
            or grid["stats"]["count"] != {key: Counter(value) for key, value in fields.items()}):
        raise ValueError(f"voxel field lengths or exact counts changed: {name}")
    verify_derived_masks(fields, name)
    expression = ('window.uru5bAtlasGrids??={}; window.uru5bAtlasGrids['+json.dumps(name)+']=').encode()
    browser_shard(archive, ATLAS + spec["script"], expression, grid)
    if projection is not None:
        admitted = read_json(projection / spec["json"])
        if encoded(attach_stories(admitted, stories)) != encoded(grid):
            raise ValueError(f"browser voxel registration differs from the scientific projection: {name}")
    return centers


def decode_wire(fragments, fields):
    return {key: json.loads(fragments[index]) for key, index in fields.items()}


def verify_lab_replay(archive, ledger, proof_bank):
    prefix = b"globalThis.uru02f5bReplay="
    globals_bytes = archive.read(RESEARCH + "research-replay.js")
    if not globals_bytes.startswith(prefix) or not globals_bytes.endswith(b";\n"):
        raise ValueError("Pointing Lab replay script is malformed")
    payload, marker, assets = globals_bytes[len(prefix):-2].partition(b";\nglobalThis.uru02f5bAssets=")
    if not marker:
        raise ValueError("Pointing Lab replay script omitted the figure inventory")
    bindings = json.loads(payload, object_pairs_hook=reject_duplicates)
    assets = json.loads(assets, object_pairs_hook=reject_duplicates)
    if set(assets) != set(GUIDE):
        raise ValueError("Pointing Lab figure guide inventory differs")
    for figure, file in FIGURES.items():
        member = RESEARCH + f"figures/{file}.png"
        with Image.open(BytesIO(archive.read(member))) as image:
            if image.format != "PNG" or min(image.size) < 1:
                raise ValueError(f"required figure is not a nonempty PNG: {member}")
            image.verify()
        for guide in GUIDE:
            item = assets[guide][figure]
            if "lab/" + item["href"] != member or item["sha256"] != ledger[member]:
                raise ValueError(f"Pointing Lab figure reference differs: {guide}/{figure}")
    for guide in GUIDE:
        if "lab/" + assets[guide]["evidence"] != RESEARCH + f"{guide}.json":
            raise ValueError(f"Pointing Lab guide evidence differs: {guide}")
    indexed = {encoded(entry["request"]): entry for entry in bindings["points"]}
    if len(indexed) != len(bindings["points"]):
        raise ValueError("duplicate Pointing Lab replay input")
    canonical_bank = WireBank()
    fragments = bindings["fragments"]
    for packet in proof_bank:
        actual = indexed.get(encoded(packet["request"]))
        if actual is None:
            raise ValueError("Pointing Lab replay omitted an admitted atlas request")
        expected = canonical_bank.packet(packet)
        for key in ("record", "bare"):
            lhs = actual[key]
            rhs = expected[key]
            if (lhs is None) != (rhs is None):
                raise ValueError("Pointing Lab point packet retention differs")
            if rhs is not None and ([decode_wire(fragments, fields) for fields in lhs] !=
                                    [decode_wire(canonical_bank.fragments, fields) for fields in rhs]):
                raise ValueError("Pointing Lab point packet differs from the admitted atlas proof")
        if decode_wire(fragments, actual["circles"]) != decode_wire(canonical_bank.fragments, expected["circles"]):
            raise ValueError("Pointing Lab circles differ from the admitted atlas proof")
        for key in set(expected) - {"record", "bare", "circles"}:
            if actual[key] != expected[key]:
                raise ValueError(f"Pointing Lab packet field differs: {key}")


def verify_registered_sources(index, directories):
    physical, accepted, parent_theorems, long_band = directories
    auth, campaigns, boundary = get_sources(physical, accepted, parent_theorems, long_band)
    if index["verified_campaign"] != auth["sha256"] or encoded(index["boundary"]) != encoded(boundary):
        raise ValueError("published grades or cuts differ from the admitted readback")
    inherited = physical / "inherited"
    registered = read_json(inherited / "profiles.json")
    registered.extend({"id": f"W5-{yaw}", "abc": ["1", "1", "1/4"], "stops": [[-yaw, yaw], *W_STOPS]}
                      for yaw in (13, 14, 15))
    stories = index["stories"]
    authored = {key: (request, rays) for key, request, rays in points(registered, physical)}
    for story in stories:
        key = story["id"]
        request, rays = authored[key]
        if {k: v for k, v in story["input"].items() if k != "heading"} != request:
            raise ValueError(f"{key}: published story uses a different physical mechanism or tip")
        choices = {encoded(item["input"]["heading"]) for item in story["choices"]
                   if "heading" in item["input"]}
        if not {encoded(ray) for ray in rays}.issubset(choices):
            raise ValueError(f"{key}: published story omitted a required selected direction")
    tips = {r["id"]: r["p"] for r in read_json(inherited / "tips.json")}
    observations = {}
    for row in campaigns["5a"]:
        if row["condition"] == "finite":
            observations.setdefault(row["profile"], []).append({**row, "xyz": tips[row["id"]]})
    catalogue = {p["id"]: p for p in index["profiles"]}
    for profile in registered:
        key = profile["id"]
        expected = profile_row(profile, observations.get(key, []), stories)
        expected.pop("grids")
        overlay = domain_overlay(profile)
        if overlay is not None:
            expected["spatial_domain"] = overlay
        actual = {k: v for k, v in catalogue[key].items() if k != "grids"}
        if encoded(expected) != encoded(actual):
            raise ValueError(f"{key}: published profile differs from the admitted mechanism and observations")


def verify_archive(path, projection=None, sources=None):
    with zipfile.ZipFile(path) as archive:
        ledger = safe_manifest(archive)
        for name in REQUIRED:
            if name not in ledger:
                raise ValueError(f"required offline asset absent: {name}")
        index = json_member(archive, ATLAS + "manifest.json")
        if index["schema"] != SCHEMA or index["sha256"] != digest(
                {key: value for key, value in index.items() if key != "sha256"}):
            raise ValueError("native workspace publication seal differs")
        if projection is not None:
            admitted = read_json(projection / "manifest.json")
            if not checked_seal(admitted) or index["projection"] != admitted["sha256"]:
                raise ValueError("published atlas did not use the admitted science projection")
        profiles = {row["id"]: row for row in index["profiles"]}
        if (set(profiles) != PROFILES or len(profiles) != len(index["profiles"])
                or index["registered_profile_count"] != 189 or index["sampled_profiles"] != 9
                or {name for name, row in profiles.items() if row["grids"]} != set(FEATURED)):
            raise ValueError("required prebuilt profile roster differs")
        stories = json_member(archive, ATLAS + "stories.json")
        if (stories != index["stories"] or len(stories) != len(STORIES)
                or {story["id"] for story in stories} != STORIES):
            raise ValueError("required native story roster differs")
        if sources is not None:
            verify_registered_sources(index, sources)
        count = centers = 0
        for name in FEATURED:
            profile = profiles[name]
            expected = {"detail", "overview", "lens"} if name == "W5-14" else {"detail", "overview"}
            if profile["grids"].keys() != expected:
                raise ValueError(f"required voxel window roster differs: {name}")
            for window, spec in profile["grids"].items():
                centers += verify_grid(archive, profile, window, spec, ledger, stories, projection)
                count += 1
        if count != 19 or centers != 1_862_211:
            raise ValueError("required registered voxel inventory differs")
        boundary = index["boundary"]
        traced = [cell for cell in boundary["cells"] if cell["cuts"]]
        counts = (len(traced), sum(len(cell["cuts"]) for cell in traced))
        if (counts != (30, 994) or counts != (boundary["traced"], boundary["cuts"])
                or any(cell["status"] != "MIXED" for cell in traced)
                or len(boundary["benchmark"]["disappearing_cuts"]) != 2):
            raise ValueError("required verified parameter boundaries differ")
        browser_shard(archive, ATLAS + "atlas-data.js", b"window.uru5bAtlasIndex=", index)
        replay_member = ATLAS + "atlas-replay.json"
        if index["replay"] != ledger[replay_member]:
            raise ValueError("native story replay digest differs")
        replay = archive.read(replay_member)
        proof_bank = json.loads(replay, object_pairs_hook=reject_duplicates)
        verify_native(stories, proof_bank)
        with TemporaryDirectory(prefix="uru-02f5b-replay-") as work:
            file = Path(work) / "atlas-replay.json"
            file.write_bytes(replay)
            import_atlas_replay(file, engine_type=partial(Pointwise, coupled=True))
        verify_lab_replay(archive, ledger, proof_bank)
    return {"gate": "PASS", "members": len(ledger), "voxel_windows": count, "centers": centers,
            "profile_index": 189, "stories": len(stories), "native_packets": len(proof_bank),
            "traced_cells": counts[0], "boundary_cuts": counts[1], "figures": len(FIGURES)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--projection", type=Path)
    parser.add_argument("--physical", type=Path)
    parser.add_argument("--authorized", type=Path)
    parser.add_argument("--parent-theorems", type=Path)
    parser.add_argument("--long-band", type=Path)
    args = parser.parse_args()
    sources = (args.physical, args.authorized, args.parent_theorems, args.long_band)
    if any(sources) and not all(sources):
        parser.error("full source readback requires all four source options")
    try:
        print(json.dumps(verify_archive(args.archive, args.projection, sources if all(sources) else None),
                         sort_keys=True))
    except (KeyError, ValueError, IndexError, TypeError, OSError, zipfile.BadZipFile) as failure:
        parser.exit(1, f"REJECTED: {failure}\n")


if __name__ == "__main__":
    main()
