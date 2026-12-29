#!/usr/bin/env python3
"""Assemble and independently reopen the local 02H.5 research sheet."""

import argparse
import gzip
import json
import re
import struct
from base64 import b64decode
from fractions import Fraction as Q
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from shutil import copyfile
from tempfile import TemporaryDirectory, mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from grashof_workspace.pointing_families.uru_02g1.archives import recover
from grashof_workspace.pointing_families.uru_02g2 import records

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "docs/paper/interactive"
RESEARCH_DIR = "uru_02h5"
STAGE = "02H.5"
CORRECTIVE_STAGE = "02H.5A"
CORRECTIVE_BASE = "ad4ec4174555133c8103a1a785c3f1a01993aeed"
SCHEMA = "uru.02h5.offline-release.v1"
PARENT_HEAD = "f75ff5e482f069d5b555056b1c8a7a6c26b4d1f5"
PARENT_PIN = "b5447073da87608771dc78353384d62d0bd3037c70925c2899d147b4d8f0e709"
PARENT_LEDGER = "a20eaab806837320ae49a413a0f2c931a60b7edafde3538d55857d70a61917d8"
FROZEN_LEDGER = "d7ce17c10a07fa215bfff8fc77bac016732630f32cfb088ba045136302682c7f"
LEGACY_DIGEST = "8e3aef2e3197149d19ed7cf4558c1ad70e485d1ac8d972e71b45c2ed290abca6"
ROBOT_ARMS = ("01", "02", "06")
BROWSER_READERS = {
    "analysis.js": "uru_joint_workspace_atlas_02g5/analysis.js",
    "uru_inverse.js": "pointing_lab/uru_inverse.js",
    "render.js": "uru_joint_workspace_atlas_02g/render.js",
    "point.js": "uru_02h/point.js",
}
SUPPORTING_EVIDENCE = {
    "evidence/02h4-report.md": "REPORT.md",
    "evidence/02h4-holdout-summary.csv": "results/holdout-summary.csv",
    "evidence/02h4-transfer-geometry.json": "verification/wire-transfer-summary.json",
    "evidence/02h4-smallest-polar-mismatch.json": "verification/smallest-polar-mismatch.json",
}


def ledger_digest(path, expected):
    if records.sha(path) != expected:
        raise ValueError(f"wrong frozen inventory: {path.name}")
    entries = {}
    for line in path.read_text().splitlines():
        digest, name = line.split("  ", 1)
        if name in entries:
            raise ValueError(f"duplicate archived inventory member: {name}")
        entries[name] = digest
    return entries


def pinned(root, name, digest):
    path = records.member(root, name)
    if records.sha(path) != digest:
        raise ValueError(f"changed published evidence or source asset: {name}")
    return path


def verify_parent(path):
    if records.sha(path) != PARENT_PIN:
        raise ValueError("wrong 02H.4 handoff bytes")
    doc = records.read(path)
    if (doc["stage"], doc["branch"], doc["head_commit"], doc["decision"]) != (
            "02H.4", "codex/pointing-02h-4", PARENT_HEAD, "PARTIAL"):
        raise ValueError("wrong verified 02H.4 release checkpoint or scope")
    ledger = ledger_digest(records.member(path.parent, "SHA256SUMS"), PARENT_LEDGER)
    result = {}
    for entry in doc["evidence"]:
        name, sha = entry["path"], entry["sha256"]
        if name in result or ledger[name] != sha:
            raise ValueError(f"detached 02H.4 decision evidence: {name}")
        result[name] = pinned(path.parent, name, sha)
    return result


def original_routes(web):
    original = {name: digest for name, digest in records.inventory(web).items()
                if not name.startswith(RESEARCH_DIR + "/")}
    observed = records.digest(original)
    if observed != LEGACY_DIGEST or len(original) != 305:
        raise ValueError("the existing interactive routes differ from the frozen parent")
    return {"files": len(original), "sha256": observed}


class EntryDependencies(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = set()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        remote = [(key, value) for key, value in attrs if key in {"src", "href", "action"}
                  and value and re.match(r"^(?:https?:|//)", value, flags=re.IGNORECASE)]
        if remote:
            raise ValueError(f"remote offline dependency in index: {remote[0][1]}")
        if tag == "base":
            raise ValueError("an offline dependency cannot change the document base")
        name = fields.get("src") if tag in {"script", "img", "iframe"} else None
        if tag == "link" and fields.get("rel", "").lower() in {"stylesheet", "icon", "preload"}:
            name = fields.get("href")
        if name:
            self.paths.add(name)


def check_entry(html, files):
    parser = EntryDependencies()
    parser.feed(html)
    for name in parser.paths:
        relative = PurePosixPath(name)
        if (relative.is_absolute() or ".." in relative.parts or relative.as_posix() != name or name not in files):
            raise ValueError(f"missing or escaped offline dependency: {name}")
    return sorted(parser.paths)


def robot_binding(arm, raw, wrapper, card):
    prefix = b"UruModel("
    body = wrapper.strip()
    if not body.startswith(prefix) or not body.endswith(b");"):
        raise ValueError("wrong offline model wrapper")
    parsed_arm, encoded = json.loads(b"[" + body[len(prefix):-2] + b"]")
    if parsed_arm != arm:
        raise ValueError("offline wrapper arm identity changed")
    if gzip.decompress(b64decode(encoded, validate=True)) != raw:
        raise ValueError("offline model wrapper lost the original articulated GLB bytes")
    if len(raw) < 20:
        raise ValueError("invalid local articulated GLB")
    mark, version, size, meta_size, kind = struct.unpack("<III I4s", raw[:20])
    if (mark, version, size, kind) != (0x46546C67, 2, len(raw), b"JSON") or 20+meta_size > len(raw):
        raise ValueError("invalid local articulated GLB")
    model = json.loads(raw[20:20+meta_size])
    nodes = model["nodes"]
    main = nodes[model["scenes"][model["scene"]]["nodes"][0]]["extras"]
    axes, lengths = card["axes"], tuple(map(Q, card["abc"]))
    axes_actual, shifts = [], []
    for i in range(1, 7):
        joints = [node for node in nodes if node.get("name") == f"J{i}"]
        if len(joints) != 1:
            raise ValueError("articulated model joint roster changed")
        joint = joints[0]
        axes_actual.append(joint["extras"]["axis"])
        shifts.append(tuple(Q(str(x)) for x in joint["translation"]))
    expected = [(length, 0, 0) for length in (0, 0, *lengths[:2], 0, lengths[2])]
    if (main["id"] != arm or tuple(map(Q, main["abc"])) != lengths
            or axes_actual != axes or shifts != expected):
        raise ValueError("GLB does not visualize the admitted ordered physical arm")
    return {"abc": list(map(str, lengths)), "axes": axes}


def admitted_assets(frozen, parent):
    inventory = ledger_digest(records.member(frozen, "SHA256SUMS"), FROZEN_LEDGER)
    selection, robots = {}, {}
    for arm in ROBOT_ARMS:
        graph = records.unseal(records.read(parent[f"results/graphs/{arm}-typical90.json"]))
        card = graph["graph"]["model"]["physical"]
        by_suffix = {}
        for extension in ("glb", "js"):
            name = f"arms/{arm}.{extension}"
            orig = "delivery/atlas/" + name
            path = pinned(frozen, orig, inventory[orig])
            selection[name] = path
            by_suffix[extension] = path
        entry = robot_binding(arm, by_suffix["glb"].read_bytes(), by_suffix["js"].read_bytes(), card)
        robots[arm] = {**entry, "physical_id": graph["graph"]["model"]["physical_id"],
                       "glb_sha256": records.sha(by_suffix["glb"]), "wrapper_sha256": records.sha(by_suffix["js"])}
    return selection, robots


def intake(folder, name):
    receipt = records.member(folder, "receipt.json")
    doc = records.unseal(records.read(receipt))
    if name == "science":
        upstream = doc["source_inputs"]["02H.4"]
        if (doc["schema"], upstream["manifest_sha256"], upstream["members"]["handoff.json"]) != (
                "uru.02h5.science-receipt.v1", PARENT_LEDGER, PARENT_PIN):
            raise ValueError("science intake binds a different parent or receipt schema")
    elif (doc["schema"], doc["stage"], doc["parent_handoff_sha256"]) != (
            "uru.02h5.research-comparisons.v1", STAGE, PARENT_PIN):
        raise ValueError("comparison intake binds a different parent or receipt schema")
    claimed = doc["files"]
    actual = records.inventory(folder, exclude=("receipt.json",))
    if actual != claimed or f"{name}.js" not in actual or f"{name}.json" not in actual:
        raise ValueError(f"detached or incomplete {name} intake inventory")
    files = {key: records.member(folder, key) for key in actual}
    files[f"evidence/{name}-receipt.json"] = receipt
    return files, {"sha256": records.sha(receipt), "files": len(actual)}


def contents(args):
    parent = verify_parent(args.parent_receipt)
    legacy = original_routes(WEB)
    files = {name: records.member(WEB / RESEARCH_DIR, name) for name in ("index.html", "style.css", "app.js")}
    files.update({name: records.member(WEB, original) for name, original in BROWSER_READERS.items()})
    assets, arms = admitted_assets(args.frozen, parent)
    science, science_source = intake(args.science, "science")
    comparison, comparison_source = intake(args.comparisons, "comparisons")
    catalog = records.unseal(records.read(comparison["comparisons.json"]))
    correction = catalog.get("corrected_measurements")
    if args.stage == CORRECTIVE_STAGE:
        if not correction or correction["stage"] != CORRECTIVE_STAGE:
            raise ValueError("02H.5A requires the corrected holdout replay")
        holdout = comparison[catalog["links"]["holdout_matrix"]]
        if records.sha(holdout) != correction["holdout_summary_sha256"]:
            raise ValueError("corrected comparison summary is detached from the catalog")
        corrected = records.unseal(records.read(holdout))
        if corrected["references_file_sha256"] != correction["references_sha256"]:
            raise ValueError("corrected comparison references are detached from the summary")
    elif correction:
        raise ValueError("corrected holdout replay requires stage 02H.5A")
    supports = {name: parent[original] for name, original in SUPPORTING_EVIDENCE.items()}
    for group in (assets, science, comparison, supports):
        if files.keys() & group.keys():
            raise ValueError("duplicate destination in offline deliverable")
        files.update(group)
    static_paths = check_entry(files["index.html"].read_text(), files)
    payload = {
        "schema": SCHEMA, "stage": args.stage, "parent_stage": "02H.4", "parent_commit": PARENT_HEAD,
        "parent_handoff_sha256": PARENT_PIN, "frozen_robot_inventory_sha256": FROZEN_LEDGER,
        "original_routes": legacy, "startup_dependencies": static_paths,
        "files": {name: records.sha(path) for name, path in files.items()}, "robots": arms,
        "inputs": {"science": science_source, "comparisons": comparison_source},
        "scope": {"default": "analytical sections", "mesh": "diagnostic overlays",
                  "continuous_fidelity": "held", "general_oblique_loop_topology": "open"},
    }
    if correction:
        payload["correction_base_commit"] = CORRECTIVE_BASE
        payload["corrected_measurements"] = correction
    return files, records.sealed(payload)


def reopen(folder, files, manifest):
    receipt = records.member(folder, "release.json")
    if receipt.read_bytes() != records.encoded(manifest):
        raise ValueError("offline release manifest differs from the verified sources")
    expected = {"release.json": records.sha(receipt), **{name: records.sha(path) for name, path in files.items()}}
    if records.inventory(folder) != expected:
        raise ValueError("offline release member inventory or file bytes differ")


def build(folder, files, manifest):
    if folder.exists():
        raise FileExistsError(folder)
    folder.parent.mkdir(parents=True, exist_ok=True)
    staged = Path(mkdtemp(prefix=folder.name + "-attempt-", dir=folder.parent))
    for name, path in sorted(files.items()):
        destination = staged / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(path, destination)
    records.write(staged / "release.json", manifest)
    reopen(staged, files, manifest)
    staged.rename(folder)


def recover_archive(archive, folder, files, manifest):
    folder.mkdir(parents=True, exist_ok=False)
    with ZipFile(archive) as zip_file:
        recover(zip_file, folder)
    reopen(folder, files, manifest)


def package(args, files, manifest):
    if args.action == "package":
        with ZipFile(args.archive, "x") as archive:
            for name in sorted((*files, "release.json")):
                archive.writestr(ZipInfo(name), records.member(args.output, name).read_bytes(),
                                compress_type=ZIP_DEFLATED)
    if args.recover_to is not None:
        recover_archive(args.archive, args.recover_to, files, manifest)
    else:
        with TemporaryDirectory(prefix="uru02h5 archive replay ") as scratch:
            recover_archive(args.archive, Path(scratch) / "research-sheet", files, manifest)


def reopen_browser_downloads(directory, site, manifest):
    from uru_02h5_science import verify_download

    transcript_path = records.member(directory, "browser.json")
    log = records.read(transcript_path)
    if (log["schema"], log["offline"], log["release_sha256"]) != (
            "uru.02h5.offline-browser.v1", True, manifest["sha256"]):
        raise ValueError("browser receipt differs from this extracted offline release")
    for mode in ("native", "fallback"):
        if not log[mode]["local"] or any(log[mode][key] for key in ("remote", "escaped", "failed", "errors")):
            raise ValueError(f"{mode} renderer browser replay was incomplete or attempted external reads")
    records_seen = set()
    downloads = []
    science = records.read(records.member(site, "science.json"))
    catalog = records.unseal(records.read(records.member(site, "comparisons.json")))
    for report in log["downloads"]:
        name = report["file"]
        if name in records_seen:
            raise ValueError(f"duplicate saved inspection download: {name}")
        records_seen.add(name)
        path = records.member(directory, name)
        packet = records.read(path)
        result = verify_download(packet, science, catalog)
        select = packet["selection"]
        point = packet["point"]
        shown = {"case": select["case"], "tip": point["tip"], "reach": point["reach"],
                 "full_pointing": point["full_pointing"], "method": select["method"], "format": select["format"],
                 "section_id": select["section_id"], "mesh_sha256": select["mesh_sha256"]}
        if report != {"file": name, **shown}:
            raise ValueError(f"browser transcript differs from the verified download: {name}")
        downloads.append({"file": name, "sha256": records.sha(path), **shown, **result})
    found = {entry["case"] for entry in downloads}
    if found != {f"{arm}-typical90" for arm in ROBOT_ARMS} or not any(e["format"] == "OBJ" for e in downloads):
        raise ValueError("independent download reopen requires all three mechanisms and literal OBJ selection")
    return {"browser": log["browser"], "offline": True, "browser_sha256": records.sha(transcript_path),
            "checks": log["checks"], "downloads": downloads}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify", "resume", "package"))
    parser.add_argument("--stage", required=True, choices=(STAGE, CORRECTIVE_STAGE))
    parser.add_argument("--parent-receipt", required=True, type=Path)
    parser.add_argument("--frozen", required=True, type=Path)
    parser.add_argument("--science", required=True, type=Path)
    parser.add_argument("--comparisons", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--recover-to", type=Path)
    parser.add_argument("--downloads", type=Path)
    args = parser.parse_args()
    if args.action == "package" and args.archive is None:
        parser.error("package requires --archive")
    if args.recover_to is not None and (args.action != "verify" or args.archive is None):
        parser.error("--recover-to requires verify --archive")
    if args.downloads and args.action != "verify":
        parser.error("--downloads requires verify")
    files, manifest = contents(args)
    if args.action == "build" or (args.action == "resume" and not args.output.exists()):
        build(args.output, files, manifest)
    else:
        reopen(args.output, files, manifest)
    if args.archive:
        package(args, files, manifest)
    result = {"stage": args.stage, "action": args.action, "release_sha256": manifest["sha256"],
              "members": len(files)+1, "robots": sorted(manifest["robots"]),
              "archive_readback": args.archive is not None}
    if args.archive is not None:
        result["archive_sha256"] = records.sha(args.archive)
    if args.downloads:
        result["download_readback"] = reopen_browser_downloads(args.downloads, args.recover_to or args.output,
                                                               manifest)
    print(records.encoded(result).decode().strip())


if __name__ == "__main__":
    main()
