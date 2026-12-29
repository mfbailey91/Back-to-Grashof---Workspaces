#!/usr/bin/env python3
"""Build and independently reopen the separate 02H.0 offline point inspector."""

import json
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from uru_02g5_atlas import chart_for

from grashof_workspace.pointing_families.uru_02f5e.registry import physical_id
from grashof_workspace.pointing_families.uru_02g1.archives import recover
from grashof_workspace.pointing_families.uru_02g2 import records

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "docs/paper/interactive"
PREVIEW = WEB / "uru_02h"
PARENT_PIN = "d7ce17c10a07fa215bfff8fc77bac016732630f32cfb088ba045136302682c7f"
PARENT_MODEL = "delivery/atlas/research-data.json"
MODEL_ID = "06162d96c477df6b62af0a4c4fa2253c90207598eab3e56467b27cf04cabb3c2"
CASE = "02-typical90"
ASSETS = {
    "index.html": PREVIEW / "index.html",
    "style.css": PREVIEW / "style.css",
    "page.js": PREVIEW / "page.js",
    "point.js": PREVIEW / "point.js",
    "analysis.js": WEB / "uru_joint_workspace_atlas_02g5/analysis.js",
    "render.js": WEB / "uru_joint_workspace_atlas_02g/render.js",
    "uru_inverse.js": WEB / "pointing_lab/uru_inverse.js",
}


def admitted_row(parent_receipt, inputs):
    """Read only the pilot mechanism's physical card from the pinned parent."""
    expected = parent_receipt.resolve().parent / PARENT_MODEL
    if inputs.resolve() != expected or records.sha(parent_receipt) != PARENT_PIN:
        raise ValueError("wrong 02G.5 receipt or physical-card source")
    hashes = dict(reversed(line.split("  ", 1)) for line in parent_receipt.read_text().splitlines())
    if records.sha(inputs) != hashes[PARENT_MODEL]:
        raise ValueError("parent physical card file changed")
    matches = [row for row in records.read(inputs)["cases"] if row["case"] == CASE]
    if len(matches) != 1:
        raise ValueError("the pilot physical card must occur once")
    physical = matches[0]["physical"]
    if physical_id(physical) != MODEL_ID or matches[0]["physical_id"] != MODEL_ID:
        raise ValueError("the pilot's ordered axes, link lengths or travel differ")
    chart, chart_evidence, _ = chart_for(CASE, physical, None)
    return {
        "case": CASE,
        "physical": physical,
        "physical_id": MODEL_ID,
        "chart": chart,
        "chart_evidence": chart_evidence,
        "blocked": [],
    }


def contents(row):
    model = records.encoded(row)
    members = {name: path.read_bytes() for name, path in ASSETS.items()}
    members["model.json"] = model
    members["model.js"] = b"window.Uru02hModel = " + model.strip() + b";\n"
    return members


def reopen(folder, row):
    expected = contents(row)
    if set(records.inventory(folder)) != set(expected):
        raise ValueError("preview member list differs")
    for name, value in expected.items():
        if records.member(folder, name).read_bytes() != value:
            raise ValueError(f"preview member does not match the verified inputs: {name}")


def open_archive(archive_path, row, *, recover_to=None):
    if recover_to is not None:
        recover_to.mkdir(parents=True, exist_ok=False)
        with ZipFile(archive_path) as archive:
            recover(archive, recover_to)
        reopen(recover_to, row)
        return
    with TemporaryDirectory(prefix="URU 02H clean preview ") as folder:
        open_archive(archive_path, row, recover_to=Path(folder) / "inspection")


# Independent expectations for check_uru_02h0_preview.cjs. Checking a
# self-reported subset cannot establish the complete offline regression.
DOWNLOADS = {
    "rear-equality.json": (["-1.4", "0", "1.6"], "YES", "NO"),
    "rear-equality-reflected.json": (["-1.4", "0", "-1.6"], "YES", "NO"),
    "rear-equality-exterior.json": (["-1.4000000000000000000000000001", "0", "1.6"], "NO", "NO"),
    "cap-neighbor.json": (["-1.399", "0", "1.65"], "YES", "NO"),
    "cap-neighbor-reflected.json": (["-1.399", "0", "-1.65"], "YES", "NO"),
    "rear-y-gap.json": (["-.99", ".2", "1.6"], "YES", "NO"),
    "rear-y-gap-reflected.json": (["-.99", "-.2", "1.6"], "YES", "NO"),
    "full-pointing.json": (["-1", "0", "1.6"], "YES", "YES"),
    "outside.json": (["3.000001", "0", "0"], "NO", "NO"),
}


def replay_downloads(folder, row):
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    result = records.read(folder / "browser.json")
    if (result["offline"] is not True or result["errors"] != [] or result["remote"] != []
            or not isinstance(result["browser"], str) or not result["browser"].strip()):
        raise ValueError("browser did not run cleanly offline")
    if not isinstance(result["downloads"], list) or len(result["downloads"]) != len(DOWNLOADS):
        raise ValueError("incomplete offline download roster")
    summary = []
    seen = set()
    for report in result["downloads"]:
        file = report["file"]
        if file not in DOWNLOADS or file in seen:
            raise ValueError("invalid or duplicate download identifier")
        if (report["submitted_tip"], report["reach"], report["full_pointing"]) != DOWNLOADS[file]:
            raise ValueError("detached offline tip or expected grades")
        seen.add(file)
        download = records.member(folder, file)
        packet = records.read(download)
        readback = verify_point(packet, row, expected_tip=report["submitted_tip"])
        if readback["status"] != "COMPLETE":
            raise ValueError("incomplete offline witness or proof")
        if packet["reach"] != report["reach"] or packet["full_pointing"] != report["full_pointing"]:
            raise ValueError("the downloaded grade differs from browser evidence")
        summary.append({"file": file, "sha256": records.sha(download), "reach": packet["reach"],
                        "full_pointing": packet["full_pointing"], "tip": packet["tip"],
                        "status": readback["status"], "active_features": readback["active_features"],
                        "residuals": readback["residuals"]})
    return {"browser": result["browser"], "offline": True, "downloads": summary}


def build(folder, row):
    folder.parent.mkdir(parents=True, exist_ok=True)
    if folder.exists():
        raise FileExistsError(folder)
    # An incomplete or rejected staging tree remains available for inspection.
    staging = Path(mkdtemp(prefix=folder.name + "-attempt-", dir=folder.parent))
    for name, value in contents(row).items():
        (staging / name).write_bytes(value)
    reopen(staging, row)
    staging.rename(folder)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify", "resume", "package"))
    parser.add_argument("--stage", required=True, choices=("02H.0",))
    parser.add_argument("--parent-receipt", type=Path, required=True)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Preview directory")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--recover-to", type=Path)
    parser.add_argument("--downloads", type=Path)
    args = parser.parse_args()
    if args.action == "package" and args.archive is None:
        parser.error("package requires --archive")
    if args.recover_to is not None and (args.action != "verify" or args.archive is None):
        parser.error("--recover-to requires verify --archive")
    row = admitted_row(args.parent_receipt, args.inputs)
    if args.action == "build" or args.action == "resume" and not args.output.exists():
        build(args.output, row)
    else:
        reopen(args.output, row)
    if args.action == "package":
        with ZipFile(args.archive, "x") as archive:
            for name, value in sorted(contents(row).items()):
                archive.writestr(ZipInfo(name), value, compress_type=ZIP_DEFLATED)
    if args.archive is not None:
        open_archive(args.archive, row, recover_to=args.recover_to)
    result = {"stage": args.stage, "action": args.action, "physical_id": MODEL_ID,
              "preview_members": len(contents(row)), "archive_reopened": args.archive is not None}
    if args.archive is not None:
        result["archive_sha256"] = records.sha(args.archive)
    if args.downloads:
        result["download_replay"] = replay_downloads(args.downloads, row)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
