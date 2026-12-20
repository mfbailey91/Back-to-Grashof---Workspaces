#!/usr/bin/env python3
"""Challenge 02F.5B publication readback with mutations of real evidence."""
from __future__ import annotations

import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from build_uru_02f5a_atlas import javascript_bytes, profile_row
from check_uru_02f5b_directions import physical_rows
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from publish_uru_02f5b_atlas import verify_native
from uru_02f5b_spatial import read_json, seal, write
from verify_uru_02f5a_release import safe_manifest
from verify_uru_02f5b_inputs import canonical, rows, same_campaign, theory
from verify_uru_02f5b_release import ATLAS, RESEARCH, verify_archive


def reject(receipts, mutation, change, expected, action):
    try:
        action()
    except (ValueError, KeyError) as error:
        observed = str(error)
        if expected not in observed:
            raise ValueError(f"{mutation}: unexpected refusal: {observed}") from error
        receipts.append({"id": mutation, "change": change, "status": "PASS", "observed": observed})
        print(mutation, change, observed, flush=True)
    else:
        raise ValueError(f"{mutation}: publication accepted {change}")


def claim_campaign(out, original, replacement):
    out.mkdir()
    shutil.copyfile(original / "summary.json", out / "summary.json")
    with gzip.open(out / "reconstructed.json.gz", "wb") as stream:
        stream.write(encoded(replacement))


def campaign_controls(args, receipts):
    claimed = args.parent_release / "evidence/scoring"
    trusted = args.trusted / "regrade"
    same_campaign(claimed, trusted)
    original = rows(claimed / "reconstructed.json.gz")
    mutated = deepcopy(original)
    altered = next(r for r in mutated["5a"] if r["id"] == "P046-PX" and r["condition"] == "finite")
    if altered["closure"] != "YES" or altered["native"] != "YES":
        raise ValueError("M01: authorized affirmative control missing")
    altered["closure"] = altered["native"] = "NO"
    result = args.out / "M01-point-result"
    claim_campaign(result, claimed, mutated)
    atlas = args.parent_release / "viewer/lab/uru_02f5a/atlas"
    index = read_json(atlas / "manifest.json")
    profile = next(row for row in index["profiles"] if row["id"] == altered["profile"])
    profiles = read_json(args.physical / "inherited/profiles.json")
    source = next(row for row in profiles if row["id"] == altered["profile"])
    tips = {r["id"]: r for r in read_json(args.physical / "inherited/tips.json")}
    observations = [{**row, "xyz": tips[row["id"]]["p"]} for row in mutated["5a"]
                    if row["profile"] == profile["id"] and row["condition"] == "finite"]
    changed = profile_row(source, observations, index["stories"])
    if profile["observed"] == changed["observed"]:
        raise ValueError("M01: forged grade did not change the regenerated profile")
    changed["grids"] = profile["grids"]
    profile.update(changed)
    index = seal({k: v for k, v in index.items() if k != "sha256"})
    write(result / "manifest.json", index)
    (result / "atlas-data.js").write_bytes(javascript_bytes(b"window.uru5aAtlasIndex=", index))
    reject(receipts, "M01", "changed accepted finite grade and rebuilt the browser index", "P046-PX/closure",
           lambda: same_campaign(result, trusted))

    for change, replaced, expected in (
            ("reverse stream", original["5a-reverse"], "/P001-PX/"),
            ("duplicate row", [*original["5a"][:1], *original["5a"]], "2269 entries"),
            ("drop row", original["5a"][1:], "2267 entries")):
        result = args.out / ("M02-" + change.replace(" ", "-"))
        claim_campaign(result, claimed, {**original, "5a": replaced})
        reject(receipts, "M02", change, expected, lambda: same_campaign(result, trusted))

    pair = ("P158-NZ", "P161-NZ")
    profiles = {row["id"]: row for row in profiles}
    left, right = (tips[k] for k in pair)
    if left["p"] != right["p"] or profiles[left["profile"]]["stops"] == profiles[right["profile"]]["stops"]:
        raise ValueError("M08: no same-tip different-stops control")
    swapped = deepcopy(original)
    first, second = (next(r for r in swapped["5a"] if r["id"] == name and r["condition"] == "finite")
                     for name in pair)
    if first["closure"] != second["closure"]:
        raise ValueError("M08: swapping the results would change a grade count")
    names = {"id", "profile", "condition"}
    for key in first.keys() - names:
        first[key], second[key] = second[key], first[key]
    result = args.out / "M08-equal-tip-different-stops"
    claim_campaign(result, claimed, swapped)
    reject(receipts, "M08", "swapped real receipt fields between equal tips with different stops",
           "P158-NZ/native_proof", lambda: same_campaign(result, trusted))


def theorem_controls(args, receipts):
    parent = args.parent_release / "evidence/theorems"
    packed, declared = parent / "packed.json", parent / "verified.json"
    physical = args.physical / "inherited"
    authenticated = theory(physical, packed, declared)
    if canonical(authenticated) != read_json(args.trusted / "theorems.json"):
        raise ValueError("fresh parent theorem proof and accepted evidence differ")
    original = read_json(packed)
    for mutation, cell in (("M03", "G001"), ("M04", "G040")):
        altered = deepcopy(original)
        conditions = altered["cells"][cell]["conditions"]["finite"]
        if conditions["status"] != "MIXED":
            raise ValueError(f"{mutation}: expected an authorized MIXED control")
        conditions["status"] = "EMPTY"
        output = args.out / f"{mutation}-{cell}-empty.json"
        write(output, seal({k: v for k, v in altered.items() if k != "sha256"}))
        reject(receipts, mutation, f"resealed {cell} as EMPTY, preserving checked inputs and cuts",
               f"cell evidence or its result changed at {cell}",
               lambda: theory(physical, output, declared))

    altered = deepcopy(original)
    if len(altered["boundaries"]["G040"]) != 34:
        raise ValueError("M05: expected the authorized 34-cut cell")
    altered["boundaries"]["G040"] = altered["boundaries"]["G040"][:1]
    output = args.out / "M05-G040-one-cut.json"
    write(output, seal({k: v for k, v in altered.items() if k != "sha256"}))
    reject(receipts, "M05", "resealed G040 after removing 33 cuts",
           "missing, duplicated or misordered finger cut at G040", lambda: theory(physical, output, declared))

    fake = deepcopy(authenticated)
    for condition in ("finite", "free"):
        fake["profile_theorem_only"][condition] = {"EMPTY": 0, "NONEMPTY": 189}
    for name, changed, context in (
            ("inflated-counts", fake, "profile_theorem_only"),
            ("zero-antipodal", {**authenticated, "antipodal_tip_readbacks": 0}, "antipodal_tip_readbacks")):
        output = args.out / f"M06-{name}.json"
        write(output, changed)
        reject(receipts, "M06", name, "theorem readback/" + context,
               lambda: theory(physical, packed, output))


def story_controls(atlas, out, receipts):
    stories = read_json(atlas / "stories.json")
    replay = read_json(atlas / "atlas-replay.json")
    verify_native(stories, replay)
    selected = next(r for r in stories if r["id"] == "P046-swap")
    request = selected["input"]
    at = next(i for i, row in enumerate(replay) if row["request"] == request)
    alternate = next(r for r in stories if r["id"] == "P154-swap")
    sibling = next(p for p in replay if p["request"] == alternate["input"])
    if request["p"] != sibling["request"]["p"] or request["abc"] == sibling["request"]["abc"]:
        raise ValueError("M07: wrong physical swap control")
    for mode, changed, expected in (
            ("missing", [*replay[:at], *replay[at + 1:]], "P046-swap: missing browser replay input"),
            ("duplicate", [*replay, replay[at]], "duplicate browser replay input")):
        write(out / f"M07-{mode}.json", changed)
        reject(receipts, "M07", mode + " browser proof for the selected P046 story",
               expected, lambda: verify_native(stories, changed))
    changed = deepcopy(replay)
    changed[at]["record"] = sibling["record"]
    write(out / "M07-cross-profile-point.json", changed)
    reject(receipts, "M07", "P154 native proof substituted under the selected P046 request",
           "P046-swap: invalid native browser proof", lambda: verify_native(stories, changed))
    changed = deepcopy(stories)
    row = next(r for r in changed if r["id"] == selected["id"])
    matching = next(r for r in row["choices"] if r["input"] == row["input"])
    matching["proof"] = alternate["proof"]
    row["proof"] = alternate["proof"]
    write(out / "M07-cross-profile-embedding.json", seal({"stories": changed, "source": digest(stories)}))
    reject(receipts, "M07", "P154 proof ID substituted into the P046 embedding at the same tip",
           "P046-swap: displayed story or proof differs", lambda: verify_native(changed, replay))


def physical_controls(args, receipts):
    original = read_json(args.physical / "tangent_controls.json")
    physical_rows(original)
    for key, bad in (("heading", [0, 1, 0]), ("grade", "NO")):
        altered = deepcopy(original)
        altered[0][key] = bad
        write(args.out / f"M09-authored-{key}.json", altered)
        reject(receipts, "M09", f"added reviewed {key} to authentic solver input",
               "without headings, grades or answer fields", lambda: physical_rows(altered))


def reseal(archive, removed, output):
    with zipfile.ZipFile(archive) as original:
        ledger = safe_manifest(original)
        if removed not in ledger:
            raise ValueError(f"required M32 input absent: {removed}")
        old = json.loads(original.read("offline-manifest.json"))
        kept = {name: sha for name, sha in ledger.items()
                if name not in {removed, "offline-manifest.json"}}
        metadata = encoded({**old, "files": kept})
        checksums = {**kept, "offline-manifest.json": hashlib.sha256(metadata).hexdigest()}
        with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED, compresslevel=1) as successor:
            for name in kept:
                with original.open(name) as data, successor.open(name, "w") as dst:
                    shutil.copyfileobj(data, dst)
            successor.writestr("offline-manifest.json", metadata)
            successor.writestr("SHA256SUMS", "".join(f"{sha}  {name}\n" for name, sha in sorted(checksums.items())))
    with zipfile.ZipFile(output) as fresh:
        safe_manifest(fresh)


def archive_controls(args, receipts):
    for key, member, expected in (
            ("grid", ATLAS + "data/P047-detail.js", "required voxel shard absent"),
            ("figure", RESEARCH + "figures/xz.png", "required offline asset absent")):
        archive = args.out / f"M32-without-{key}.zip"
        reseal(args.archive, member, archive)
        reject(receipts, "M32", f"omitted {member} and independently validated the replacement hash ledger",
               expected, lambda: verify_archive(archive))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-release", type=Path)
    parser.add_argument("--trusted", type=Path)
    parser.add_argument("--physical", type=Path)
    parser.add_argument("--atlas", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    campaign = (args.parent_release, args.trusted, args.physical)
    if (any(campaign) and not all(campaign)) or not (all(campaign) or args.atlas or args.archive):
        parser.error("supply all campaign paths, --atlas or --archive")
    args.out.mkdir()
    receipts = []
    if all(campaign):
        campaign_controls(args, receipts)
        theorem_controls(args, receipts)
        physical_controls(args, receipts)
    if args.atlas:
        story_controls(args.atlas, args.out, receipts)
    if args.archive:
        archive_controls(args, receipts)
    write(args.out / "mutations.json", seal({"receipts": receipts, "gate": "PASS"}))


if __name__ == "__main__":
    main()
